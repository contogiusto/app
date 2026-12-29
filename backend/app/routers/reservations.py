"""Prenotazioni per lo staff del ristorante. Ogni accesso filtra per `RestaurantId`."""

from datetime import time
from typing import Literal

from fastapi import APIRouter, BackgroundTasks

from app import reservation_emails, reservations
from app.deps import AdminUser, DbSession, RestaurantId, StaffUser
from app.errors import Conflict
from app.models import Reservation, Restaurant
from app.schemas import (
    ReservationReasonIn,
    ReservationSettingsSchema,
    ReservationSummaryOut,
    ReservationWindowSchema,
    StaffReservationOut,
)

router = APIRouter(prefix="/api/reservations", tags=["reservations"])


def _out(r: Reservation, ora) -> StaffReservationOut:
    giorno, orario = reservations.data_e_ora(r)
    return StaffReservationOut(
        id=r.id,
        people=r.people,
        date=giorno,
        time=orario,
        status=reservations.stato(r, ora),
        name=r.name,
        email=r.email,
        phone=r.phone,
        note=r.note,
        note_removed=r.note is None and r.note_consent_at is not None,
        reason=r.reason,
        created_at=r.created_at,
        open=r.starts_at > ora,
    )


@router.get("/summary")
def riepilogo(db: DbSession, restaurant_id: RestaurantId) -> ReservationSummaryOut:
    ora = reservations.adesso()
    acceso = db.get(Restaurant, restaurant_id).reservations_enabled
    return ReservationSummaryOut(
        enabled=acceso,
        visible=acceso or reservations.ha_aperte(db, restaurant_id, ora),
        pending=reservations.in_attesa(db, restaurant_id, ora),
    )


@router.get("/settings")
def leggi_impostazioni(db: DbSession, restaurant_id: RestaurantId) -> ReservationSettingsSchema:
    regole = reservations.leggi_regole(db, restaurant_id)
    return ReservationSettingsSchema(
        max_people=regole.max_people,
        min_notice_hours=regole.min_notice_hours,
        max_advance_days=regole.max_advance_days,
        windows=[
            ReservationWindowSchema(
                weekday=g, first_time=a.strftime("%H:%M"), last_time=b.strftime("%H:%M")
            )
            for g, a, b in regole.fasce
        ],
    )


@router.put("/settings")
def salva_impostazioni(
    data: ReservationSettingsSchema, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> ReservationSettingsSchema:
    if not db.get(Restaurant, restaurant_id).reservations_enabled:
        raise Conflict("Il modulo prenotazioni non è attivo per questo ristorante")
    regole = reservations.Regole(
        max_people=data.max_people,
        min_notice_hours=data.min_notice_hours,
        max_advance_days=data.max_advance_days,
        fasce=tuple(
            (w.weekday, time.fromisoformat(w.first_time), time.fromisoformat(w.last_time))
            for w in data.windows
        ),
    )
    reservations.salva_regole(db, restaurant_id, regole)
    db.commit()
    return leggi_impostazioni(db, restaurant_id)


@router.get("")
def elenco(
    db: DbSession, restaurant_id: RestaurantId, scope: Literal["upcoming", "past"] = "upcoming"
) -> list[StaffReservationOut]:
    ora = reservations.adesso()
    trovate = reservations.elenco_locale(db, restaurant_id, scope == "past", ora)
    return [_out(r, ora) for r in trovate]


@router.post("/{reservation_id}/confirm")
def conferma(
    reservation_id: int,
    db: DbSession,
    user: StaffUser,
    restaurant_id: RestaurantId,
    background: BackgroundTasks,
) -> StaffReservationOut:
    ora = reservations.adesso()
    r = reservations.del_locale(db, restaurant_id, reservation_id, ora)
    reservations.conferma(r, ora, user.id)
    return _salva_e_avvisa(db, r, background, ora)


@router.post("/{reservation_id}/reject")
def rifiuta(
    reservation_id: int,
    data: ReservationReasonIn,
    db: DbSession,
    user: StaffUser,
    restaurant_id: RestaurantId,
    background: BackgroundTasks,
) -> StaffReservationOut:
    ora = reservations.adesso()
    r = reservations.del_locale(db, restaurant_id, reservation_id, ora)
    reservations.rifiuta(r, ora, user.id, data.reason or None)
    return _salva_e_avvisa(db, r, background, ora)


@router.post("/{reservation_id}/revoke")
def disdici(
    reservation_id: int,
    data: ReservationReasonIn,
    db: DbSession,
    user: StaffUser,
    restaurant_id: RestaurantId,
    background: BackgroundTasks,
) -> StaffReservationOut:
    """Il locale disdice una prenotazione che aveva già confermato."""
    ora = reservations.adesso()
    r = reservations.del_locale(db, restaurant_id, reservation_id, ora)
    reservations.disdici(r, ora, user.id, data.reason or None)
    return _salva_e_avvisa(db, r, background, ora)


def _salva_e_avvisa(
    db: DbSession, r: Reservation, background: BackgroundTasks, ora
) -> StaffReservationOut:
    db.commit()
    reservation_emails.avvisa(background, r)
    return _out(r, ora)
