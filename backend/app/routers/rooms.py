from fastapi import APIRouter, Response, status
from sqlalchemy.orm import Session

from app import rooms
from app.deps import AdminUser, DbSession, RestaurantId, StaffUser
from app.models import Room
from app.schemas import RoomIn, RoomOrderIn, RoomOut

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def _out(db: Session, restaurant_id: int, sale: list[Room]) -> list[RoomOut]:
    conteggi = rooms.conteggi(db, restaurant_id)
    return [
        RoomOut(id=s.id, name=s.name, position=s.position, table_count=conteggi.get(s.id, 0))
        for s in sale
    ]


@router.get("")
def elenco_sale(db: DbSession, _staff: StaffUser, restaurant_id: RestaurantId) -> list[RoomOut]:
    """Sale del ristorante nell'ordine scelto, anche quelle senza tavoli."""
    return _out(db, restaurant_id, rooms.elenco(db, restaurant_id))


@router.post("", status_code=status.HTTP_201_CREATED)
def crea_sala(
    data: RoomIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> RoomOut:
    sala = rooms.crea(db, restaurant_id, data.name)
    db.commit()
    return _out(db, restaurant_id, [sala])[0]


# Prima di /{room_id}: altrimenti "order" verrebbe letto come id.
@router.put("/order")
def riordina_sale(
    data: RoomOrderIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> list[RoomOut]:
    sale = rooms.riordina(db, restaurant_id, data.ids)
    db.commit()
    return _out(db, restaurant_id, sale)


@router.put("/{room_id}")
def rinomina_sala(
    room_id: int, data: RoomIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> RoomOut:
    sala = rooms.rinomina(db, restaurant_id, room_id, data.name)
    db.commit()
    return _out(db, restaurant_id, [sala])[0]


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_sala(
    room_id: int, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    """Elimina la sala; i suoi tavoli restano, senza sala."""
    rooms.elimina(db, restaurant_id, room_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
