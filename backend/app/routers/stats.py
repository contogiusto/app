"""Statistiche del ristoratore (intent 0010): solo ADMIN, solo il proprio ristorante."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app import stats
from app.deps import AdminUser, DbSession, RestaurantId
from app.models import Restaurant
from app.schemas import StatsOut

router = APIRouter(prefix="/api/stats", tags=["stats"])

Dal = Annotated[date, Query(alias="from", description="Primo giorno (incluso), AAAA-MM-GG")]
Al = Annotated[date, Query(alias="to", description="Ultimo giorno (incluso), AAAA-MM-GG")]


def _calcola(db: DbSession, restaurant_id: int, dal: date, al: date) -> StatsOut:
    return stats.statistiche(db, restaurant_id, dal, al, stats.oggi_in_italia(db))


@router.get("")
def leggi_statistiche(
    dal: Dal, al: Al, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> StatsOut:
    return _calcola(db, restaurant_id, dal, al)


@router.get(
    "/export.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "CSV per foglio di calcolo"}},
)
def esporta_statistiche(
    dal: Dal, al: Al, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    slug = db.get(Restaurant, restaurant_id).slug
    testo = stats.csv_statistiche(_calcola(db, restaurant_id, dal, al), slug)
    nome = f"statistiche-{slug}-{dal.isoformat()}-{al.isoformat()}.csv"
    return Response(
        content=testo.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )
