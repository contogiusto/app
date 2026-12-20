from fastapi import APIRouter, status
from sqlalchemy import select

from app import payments
from app.deps import DbSession, RestaurantId, SessioneDelRistorante, StaffUser
from app.errors import NotFound
from app.models import AppUser, Payment, RestaurantTable, TableSession
from app.routers.sessions import esito_sessione
from app.schemas import (
    CashierPaymentIn,
    ModeIn,
    PaymentIn,
    PaymentListOut,
    PaymentOut,
    SessionOut,
)

router = APIRouter(prefix="/api", tags=["payments"])


@router.put("/sessions/{session_id}/mode", dependencies=[SessioneDelRistorante])
def imposta_modalita(session_id: int, data: ModeIn, db: DbSession, _staff: StaffUser) -> SessionOut:
    session = payments.imposta_modalita(db, session_id, data.payment_mode)
    db.commit()
    return esito_sessione(db, session)


@router.post(
    "/sessions/{session_id}/payments",
    status_code=status.HTTP_201_CREATED,
    dependencies=[SessioneDelRistorante],
)
def crea_pagamento(
    session_id: int, data: PaymentIn, db: DbSession, _staff: StaffUser
) -> PaymentOut:
    selezione = (
        [(i.order_item_id, i.quantity) for i in data.items] if data.items is not None else None
    )
    payment = payments.crea_pagamento(
        db,
        session_id,
        data.method,
        data.customer_nickname,
        selezione,
        mode=data.mode,
        split_count=data.split_count,
        shares=data.shares,
        expected_amount=data.expected_amount,
    )
    db.commit()
    return PaymentOut.model_validate(payment)


@router.post(
    "/sessions/{session_id}/cashier-payments",
    status_code=status.HTTP_201_CREATED,
    dependencies=[SessioneDelRistorante],
)
def registra_alla_cassa(
    session_id: int, data: CashierPaymentIn, db: DbSession, staff: StaffUser
) -> PaymentOut:
    """Il cameriere registra chi ha pagato direttamente alla cassa (voci o importo libero)."""
    selezione = (
        [(i.order_item_id, i.quantity) for i in data.items] if data.items is not None else None
    )
    payment = payments.registra_alla_cassa(
        db, session_id, staff.id, selezione, data.amount, data.people
    )
    db.commit()
    return _con_autore(db, payment)


def _con_autore(db: DbSession, payment: Payment) -> PaymentOut:
    out = PaymentOut.model_validate(payment)
    if payment.recorded_by is not None:
        autore = db.get(AppUser, payment.recorded_by)
        out.recorded_by_username = autore.username if autore else None
    return out


@router.get("/sessions/{session_id}/payments", dependencies=[SessioneDelRistorante])
def elenco_pagamenti(session_id: int, db: DbSession, _staff: StaffUser) -> PaymentListOut:
    if db.get(TableSession, session_id) is None:
        raise NotFound("Sessione non trovata")
    pagamenti, pagato, residuo = payments.riepilogo(db, session_id)
    return PaymentListOut(
        items=[_con_autore(db, p) for p in pagamenti],
        paid_total=pagato,
        remaining=residuo,
    )


@router.put("/payments/{payment_id}/confirm")
def conferma_contanti(
    payment_id: int, db: DbSession, _staff: StaffUser, restaurant_id: RestaurantId
) -> PaymentOut:
    mio = db.scalar(
        select(Payment.id)
        .join(TableSession, TableSession.id == Payment.session_id)
        .join(RestaurantTable, RestaurantTable.id == TableSession.table_id)
        .where(Payment.id == payment_id, RestaurantTable.restaurant_id == restaurant_id)
    )
    if mio is None:
        raise NotFound("Pagamento non trovato")
    payment = payments.conferma_contanti(db, payment_id)
    db.commit()
    return PaymentOut.model_validate(payment)


@router.post("/sessions/{session_id}/close", dependencies=[SessioneDelRistorante])
def chiudi_sessione(session_id: int, db: DbSession, _staff: StaffUser) -> SessionOut:
    session = payments.chiudi_forzatamente(db, session_id)
    db.commit()
    return esito_sessione(db, session)
