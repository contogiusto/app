"""Prenotazioni per i clienti: richiesta (anche da ospite), link personale, area del cliente.

Il token del link viaggia nell'header `X-Reservation-Token`, mai nell'URL. Token sbagliato,
assente o di una prenotazione anonimizzata: sempre lo stesso 404. Una prenotazione da ospite non
si collega mai a un account con la stessa email, perché le email non sono verificate (ADR 0007).
"""

import hashlib
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, status
from sqlalchemy import select

from app import ratelimit, reservation_emails, reservations
from app.config import settings
from app.deps import CurrentCustomer, DbSession, OptionalCustomer
from app.errors import NotFound
from app.models import Customer, Reservation, Restaurant
from app.routers.public import _ristorante_attivo
from app.schemas import (
    ReservationCreatedOut,
    ReservationDaysOut,
    ReservationIn,
    ReservationOut,
    ReservationTimesOut,
)

restaurant_router = APIRouter(
    prefix="/api/public/restaurants/{slug}/reservations", tags=["reservations"]
)
link_router = APIRouter(prefix="/api/public/reservation", tags=["reservations"])
customer_router = APIRouter(prefix="/api/customer/reservations", tags=["reservations"])


def _campi(r: Reservation, ora: datetime) -> dict:
    giorno, orario = reservations.data_e_ora(r)
    return {
        "id": r.id,
        "restaurant_name": r.restaurant.name,
        "restaurant_slug": r.restaurant.slug,
        "people": r.people,
        "date": giorno,
        "time": orario,
        "status": reservations.stato(r, ora),
        "name": r.name,
        "email": r.email,
        "phone": r.phone,
        "note": r.note,
        "reason": r.reason,
        "can_cancel": reservations.annullabile(r, ora),
    }


def _out(r: Reservation, ora: datetime) -> ReservationOut:
    return ReservationOut(**_campi(r, ora))


def _ip(request: Request) -> str:
    return ratelimit.ip_client(request.headers, request.client and request.client.host)


# ---------- richiesta ----------


def _con_modulo(slug: str, db: DbSession) -> Restaurant:
    restaurant = _ristorante_attivo(db, slug)
    if not restaurant.reservations_enabled:
        raise NotFound("Questo ristorante non accetta prenotazioni dall'app")
    return restaurant


ConModulo = Annotated[Restaurant, Depends(_con_modulo)]


@restaurant_router.get("/days")
def giorni(restaurant: ConModulo, db: DbSession) -> ReservationDaysOut:
    regole = reservations.leggi_regole(db, restaurant.id)
    return ReservationDaysOut(
        max_people=regole.max_people,
        configured=bool(regole.fasce),
        days=reservations.giorni_prenotabili(regole, reservations.adesso()),
    )


@restaurant_router.get("/times")
def orari(restaurant: ConModulo, date: date, db: DbSession) -> ReservationTimesOut:
    regole = reservations.leggi_regole(db, restaurant.id)
    trovati = reservations.orari_prenotabili(regole, date, reservations.adesso())
    return ReservationTimesOut(times=[t.strftime("%H:%M") for t in trovati])


@restaurant_router.post("", status_code=status.HTTP_201_CREATED)
def prenota(
    slug: str,
    data: ReservationIn,
    request: Request,
    db: DbSession,
    customer: OptionalCustomer,
    background: BackgroundTasks,
) -> ReservationCreatedOut:
    restaurant = _ristorante_attivo(db, slug)
    ora = reservations.adesso()
    # Blocco condiviso con l'eliminazione dell'account: se è appena stato eliminato si prenota
    # da ospite, se si elimina adesso aspetta questa prenotazione e la anonimizza.
    customer_id = (
        db.scalar(
            select(Customer.id)
            .where(Customer.id == customer.id)
            .with_for_update(read=True, key_share=True)
        )
        if customer
        else None
    )
    r = reservations.crea(
        db,
        restaurant,
        ora,
        people=data.people,
        giorno=data.date,
        orario=time.fromisoformat(data.time),
        name=data.name,
        email=data.email,
        phone=data.phone,
        note=data.note,
        note_consent=data.note_consent,
        customer_id=customer_id,
    )
    # Si contano solo le richieste valide, prima di salvarle: correggere un errore non consuma
    # tentativi. Per email oltre che per IP, così non si usa il modulo per riempire una casella.
    finestra = settings.rate_limit_reservation_window
    nome = hashlib.sha256(data.email.encode()).hexdigest()[:32]
    ratelimit.colpisci(
        f"reservation-ip:{_ip(request)}", settings.rate_limit_reservation_ip_max, finestra
    )
    ratelimit.colpisci(
        f"reservation-email:{nome}", settings.rate_limit_reservation_email_max, finestra
    )
    db.commit()
    reservation_emails.avvisa(background, r)
    return ReservationCreatedOut(**_campi(r, ora), token=r.token)


# ---------- link personale ----------


def _token_con_limite(
    request: Request, x_reservation_token: Annotated[str | None, Header()] = None
) -> tuple[str, str]:
    chiave = f"reservation-fail:{_ip(request)}"
    ratelimit.verifica(
        chiave, settings.rate_limit_public_fail_max, settings.rate_limit_public_fail_window
    )
    return x_reservation_token or "", chiave


Token = Annotated[tuple[str, str], Depends(_token_con_limite)]


def _dal_link(db: DbSession, token: tuple[str, str], ora: datetime, blocca: bool) -> Reservation:
    valore, chiave = token
    try:
        return reservations.dal_token(db, valore, ora, blocca=blocca)
    except NotFound:
        ratelimit.colpisci(
            chiave, settings.rate_limit_public_fail_max, settings.rate_limit_public_fail_window
        )
        raise


@link_router.get("")
def leggi_dal_link(token: Token, db: DbSession) -> ReservationOut:
    ora = reservations.adesso()
    return _out(_dal_link(db, token, ora, blocca=False), ora)


@link_router.post("/cancel")
def annulla_dal_link(token: Token, db: DbSession) -> ReservationOut:
    ora = reservations.adesso()
    r = _dal_link(db, token, ora, blocca=True)
    reservations.annulla(r, ora)
    db.commit()
    return _out(r, ora)


@link_router.delete("/note")
def togli_nota_dal_link(token: Token, db: DbSession) -> ReservationOut:
    ora = reservations.adesso()
    r = _dal_link(db, token, ora, blocca=True)
    reservations.rimuovi_nota(r)
    db.commit()
    return _out(r, ora)


# ---------- area del cliente registrato ----------


@customer_router.get("")
def le_mie(customer: CurrentCustomer, db: DbSession) -> list[ReservationOut]:
    ora = reservations.adesso()
    return [_out(r, ora) for r in reservations.elenco_cliente(db, customer.id, ora)]


@customer_router.post("/{reservation_id}/cancel")
def annulla_mia(reservation_id: int, customer: CurrentCustomer, db: DbSession) -> ReservationOut:
    ora = reservations.adesso()
    r = reservations.del_cliente(db, customer.id, reservation_id, ora)
    reservations.annulla(r, ora)
    db.commit()
    return _out(r, ora)


@customer_router.delete("/{reservation_id}/note")
def togli_mia_nota(reservation_id: int, customer: CurrentCustomer, db: DbSession) -> ReservationOut:
    ora = reservations.adesso()
    r = reservations.del_cliente(db, customer.id, reservation_id, ora)
    reservations.rimuovi_nota(r)
    db.commit()
    return _out(r, ora)
