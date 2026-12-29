import io

import segno
from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import rooms
from app.config import settings
from app.deps import AdminUser, DbSession, RestaurantId, StaffUser
from app.models import Restaurant, RestaurantTable, Room, SessionStatus, TableSession
from app.schemas import TableIn, TableOut, TableRoomOut, TablesBulkIn, TablesRoomIn

router = APIRouter(prefix="/api/tables", tags=["tables"])


def qr_url(table: RestaurantTable, slug: str | None) -> str:
    """Indirizzo della pagina cliente che il QR del tavolo deve aprire (quella del ristorante)."""
    if slug is None:  # ristorante senza indirizzo (non dovrebbe capitare): vecchio formato
        return f"{settings.frontend_url}/table/{table.id}?token={table.qr_token}"
    return f"{settings.frontend_url}/ristorante/{slug}/tavolo/{table.id}?token={table.qr_token}"


def _tavolo_out(
    table: RestaurantTable, room: Room | None, open_session_id: int | None = None
) -> TableOut:
    return TableOut(
        id=table.id,
        number=table.number,
        room=TableRoomOut.model_validate(room) if room else None,
        open_session_id=open_session_id,
    )


def _tavolo_o_404(db: DbSession, table_id: int, restaurant_id: int) -> RestaurantTable:
    table = db.get(RestaurantTable, table_id)
    if table is None or table.restaurant_id != restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tavolo non trovato")
    return table


@router.get("")
def elenco_tavoli(db: DbSession, _staff: StaffUser, restaurant_id: RestaurantId) -> list[TableOut]:
    """Tavoli in ordine di numero, ognuno con la sua sala (il cameriere li legge a ogni polling)."""
    tavoli = db.execute(
        select(RestaurantTable, Room)
        .outerjoin(Room, Room.id == RestaurantTable.room_id)
        .where(RestaurantTable.restaurant_id == restaurant_id)
        .order_by(RestaurantTable.number)
    ).all()
    aperte = dict(
        db.execute(
            select(TableSession.table_id, TableSession.id)
            .join(RestaurantTable, RestaurantTable.id == TableSession.table_id)
            .where(
                TableSession.status == SessionStatus.OPEN,
                RestaurantTable.restaurant_id == restaurant_id,
            )
        ).all()
    )
    return [_tavolo_out(t, sala, aperte.get(t.id)) for t, sala in tavoli]


@router.post("", status_code=status.HTTP_201_CREATED)
def crea_tavolo(
    data: TableIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> TableOut:
    sala = rooms.blocca_sala(db, restaurant_id, data.room_id)
    table = RestaurantTable(
        restaurant_id=restaurant_id,
        number=data.number,
        qr_token=rooms.nuovo_token(),
        room_id=data.room_id,
    )
    db.add(table)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Esiste già un tavolo con questo numero"
        ) from None
    return _tavolo_out(table, sala)


@router.post("/bulk", status_code=status.HTTP_201_CREATED)
def crea_tavoli(
    data: TablesBulkIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> list[TableOut]:
    """Crea un intervallo di tavoli: tutti, oppure nessuno se un numero esiste già (409)."""
    tavoli, sala = rooms.crea_tavoli(db, restaurant_id, data.first, data.last, data.room_id)
    db.commit()
    return [_tavolo_out(t, sala) for t in tavoli]


@router.put("/room", status_code=status.HTTP_204_NO_CONTENT)
def sposta_tavoli(
    data: TablesRoomIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    """Mette i tavoli in una sala, o in «Senza sala» con `room_id` nullo."""
    rooms.sposta_tavoli(db, restaurant_id, data.table_ids, data.room_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{table_id}/qr/regenerate", status_code=status.HTTP_204_NO_CONTENT)
def rigenera_qr(
    table_id: int, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    """Invalida il vecchio QR (es. foto diffusa fuori dal locale) e ne attiva uno nuovo."""
    _tavolo_o_404(db, table_id, restaurant_id).qr_token = rooms.nuovo_token()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{table_id}/qr.svg")
def qr_svg(
    table_id: int, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    table = _tavolo_o_404(db, table_id, restaurant_id)
    # `save(kind="svg")` produce un file SVG completo (con xmlns); `svg_inline` è pensato per
    # essere incollato in una pagina HTML e, servito come immagine, il browser non lo disegna.
    buffer = io.BytesIO()
    slug = db.get(Restaurant, table.restaurant_id).slug
    segno.make(qr_url(table, slug), error="m").save(buffer, kind="svg", scale=8, border=2)
    return Response(content=buffer.getvalue(), media_type="image/svg+xml")
