from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.deps import DbSession, RestaurantId, SessioneDelRistorante, StaffUser
from app.models import MenuItem, OrderItem, Payment, PaymentItem, SessionStatus, TableSession
from app.schemas import OrderIn, OrderItemOut, OrderListOut

router = APIRouter(
    prefix="/api/sessions/{session_id}/orders",
    tags=["orders"],
    # Sessione di un altro ristorante (o inesistente): 404 prima di qualsiasi altra cosa.
    dependencies=[SessioneDelRistorante],
)


def _riga(item: OrderItem) -> OrderItemOut:
    return OrderItemOut(
        id=item.id,
        menu_item_id=item.menu_item_id,
        name=item.menu_item.name,
        quantity=item.quantity,
        unit_price=item.unit_price,
        line_total=item.unit_price * item.quantity,
        extra=item.extra,
    )


def totale_sessione(db: Session, session_id: int) -> Decimal:
    """Somma dei prezzi congelati all'ordine (quantità × prezzo unitario)."""
    items = db.scalars(select(OrderItem).where(OrderItem.session_id == session_id))
    return sum((i.unit_price * i.quantity for i in items), Decimal("0.00"))


def _sessione_o_404(db: Session, session_id: int) -> TableSession:
    session = db.get(TableSession, session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessione non trovata")
    return session


def _sessione_aperta_bloccata(db: Session, session_id: int) -> TableSession:
    """Sessione aperta, bloccata con FOR UPDATE come per i pagamenti: un ordine e un pagamento
    dello stesso tavolo si mettono in fila (niente extra su un tavolo appena chiuso)."""
    session = db.get(TableSession, session_id, with_for_update=True)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessione non trovata")
    if session.status != SessionStatus.OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "La sessione è chiusa")
    return session


def _ci_sono_pagamenti(db: Session, session_id: int) -> bool:
    return bool(db.scalar(select(exists().where(Payment.session_id == session_id))))


@router.get("")
def elenco_ordini(session_id: int, db: DbSession, _staff: StaffUser) -> OrderListOut:
    _sessione_o_404(db, session_id)
    items = db.scalars(
        select(OrderItem).where(OrderItem.session_id == session_id).order_by(OrderItem.id)
    ).all()
    pagate = dict(
        db.execute(
            select(PaymentItem.order_item_id, func.sum(PaymentItem.quantity))
            .join(Payment, Payment.id == PaymentItem.payment_id)
            .where(Payment.session_id == session_id)
            .group_by(PaymentItem.order_item_id)
        ).all()
    )
    righe = []
    for i in items:
        riga = _riga(i)
        riga.paid_quantity = int(pagate.get(i.id, 0))
        righe.append(riga)
    zero = Decimal("0.00")
    iniziale = sum((r.line_total for r in righe if not r.extra), zero)
    extra = sum((r.line_total for r in righe if r.extra), zero)
    extra_da_pagare = sum(
        (r.unit_price * (r.quantity - r.paid_quantity) for r in righe if r.extra), zero
    )
    return OrderListOut(
        items=righe,
        total=iniziale + extra,
        initial_total=iniziale,
        extras_total=extra,
        extras_remaining=extra_da_pagare,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def aggiungi_ordine(
    session_id: int, data: OrderIn, db: DbSession, staff: StaffUser, restaurant_id: RestaurantId
) -> OrderItemOut:
    _sessione_aperta_bloccata(db, session_id)
    piatto = db.get(MenuItem, data.menu_item_id)
    if piatto is None or piatto.restaurant_id != restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Piatto non trovato")
    if not piatto.available:
        raise HTTPException(status.HTTP_409_CONFLICT, "Piatto non disponibile")

    item = OrderItem(
        session_id=session_id,
        menu_item_id=piatto.id,
        quantity=data.quantity,
        unit_price=piatto.price,  # congelato: un cambio di menu non altera il conto
        added_by=staff.id,
        # Dopo il primo pagamento il conto iniziale non cambia più: la voce è un extra (ADR 0005).
        extra=_ci_sono_pagamenti(db, session_id),
    )
    db.add(item)
    db.commit()
    return _riga(item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def rimuovi_ordine(session_id: int, item_id: int, db: DbSession, _staff: StaffUser) -> Response:
    _sessione_aperta_bloccata(db, session_id)
    item = db.get(OrderItem, item_id)
    if item is None or item.session_id != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ordine non trovato")
    if not item.extra and _ci_sono_pagamenti(db, session_id):
        # Cambiare il conto iniziale dopo che qualcuno ha pagato falserebbe le quote già versate.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ci sono già pagamenti: la comanda iniziale non si può più modificare",
        )
    if db.scalar(select(exists().where(PaymentItem.order_item_id == item_id))):
        raise HTTPException(status.HTTP_409_CONFLICT, "La voce è già stata pagata")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
