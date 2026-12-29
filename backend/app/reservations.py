"""Prenotazioni: giorni e orari disponibili, passaggi di stato, dati personali.

Non fa commit (lo fa chi chiama). Le regole sono in docs/design/0011-prenotazioni.md, quelle sui
dati personali nell'ADR 0007. Data e ora scambiate con i client sono sempre **italiane** e senza
fuso; nel DB c'è l'istante. Ogni passaggio di stato blocca la riga con `FOR UPDATE`: se il cliente
annulla mentre il locale conferma, vale il primo e l'altro riceve un 409 che dice cos'è successo.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.orm import Session

from app.errors import Conflict, Invalid, NotFound
from app.models import (
    Reservation,
    ReservationSettings,
    ReservationStatus,
    ReservationWindow,
    Restaurant,
)

ROMA = ZoneInfo("Europe/Rome")
PASSO = timedelta(minutes=15)
# Dopo questi giorni dalla data prenotata i dati personali si cancellano (ADR 0007).
GIORNI_CONSERVAZIONE = 30
SCADUTA = "EXPIRED"
APERTE = (ReservationStatus.PENDING, ReservationStatus.CONFIRMED)

_NON_TROVATA = "Prenotazione non trovata"


def adesso() -> datetime:
    return datetime.now(UTC)


# ---------- giorni e orari ----------


@dataclass(frozen=True)
class Regole:
    max_people: int
    min_notice_hours: int
    max_advance_days: int
    fasce: tuple[tuple[int, time, time], ...]  # (giorno della settimana, prima ora, ultima ora)


def leggi_regole(db: Session, restaurant_id: int) -> Regole:
    s = db.get(ReservationSettings, restaurant_id)
    fasce = db.execute(
        select(ReservationWindow.weekday, ReservationWindow.first_time, ReservationWindow.last_time)
        .where(ReservationWindow.restaurant_id == restaurant_id)
        .order_by(ReservationWindow.weekday, ReservationWindow.first_time)
    ).all()
    return Regole(
        max_people=s.max_people if s else 20,
        min_notice_hours=s.min_notice_hours if s else 2,
        max_advance_days=s.max_advance_days if s else 60,
        fasce=tuple((g, a, b) for g, a, b in fasce),
    )


def salva_regole(db: Session, restaurant_id: int, regole: Regole) -> None:
    ordinate = sorted(regole.fasce)
    for g, prima, ultima in ordinate:
        if prima > ultima:
            raise Invalid("In ogni fascia il primo orario viene prima dell'ultimo")
        if not 0 <= g <= 6:
            raise Invalid("Giorno della settimana non valido")
    for (g1, _a1, b1), (g2, a2, _b2) in zip(ordinate, ordinate[1:], strict=False):
        if g1 == g2 and a2 <= b1:
            raise Invalid("Due fasce dello stesso giorno si sovrappongono")

    # Blocca il ristorante: due salvataggi insieme non mescolano le loro fasce.
    db.execute(select(Restaurant.id).where(Restaurant.id == restaurant_id).with_for_update())
    s = db.get(ReservationSettings, restaurant_id)
    if s is None:
        s = ReservationSettings(restaurant_id=restaurant_id)
        db.add(s)
    s.max_people = regole.max_people
    s.min_notice_hours = regole.min_notice_hours
    s.max_advance_days = regole.max_advance_days
    db.execute(delete(ReservationWindow).where(ReservationWindow.restaurant_id == restaurant_id))
    db.add_all(
        ReservationWindow(restaurant_id=restaurant_id, weekday=g, first_time=a, last_time=b)
        for g, a, b in ordinate
    )
    db.flush()


def istante(giorno: date, ora: time) -> datetime | None:
    """L'istante di una data e ora italiane; None se quell'ora non esiste (cambio d'ora di marzo).
    Per l'ora doppia di ottobre vale la prima."""
    locale = datetime.combine(giorno, ora, tzinfo=ROMA)
    utc = locale.astimezone(UTC)
    if utc.astimezone(ROMA).replace(tzinfo=None) != locale.replace(tzinfo=None):
        return None
    return utc


def orari_prenotabili(regole: Regole, giorno: date, ora: datetime) -> list[time]:
    """Gli orari proponibili per `giorno`: gli stessi che `crea` accetta."""
    oggi = ora.astimezone(ROMA).date()
    if not oggi <= giorno <= oggi + timedelta(days=regole.max_advance_days):
        return []
    minimo = ora + timedelta(hours=regole.min_notice_hours)
    orari = []
    for g, prima, ultima in regole.fasce:
        if g != giorno.weekday():
            continue
        t, fine = datetime.combine(giorno, prima), datetime.combine(giorno, ultima)
        while t <= fine:
            quando = istante(giorno, t.time())
            if quando is not None and quando > ora and quando >= minimo:
                orari.append(t.time())
            t += PASSO
    return sorted(orari)


def giorni_prenotabili(regole: Regole, ora: datetime) -> list[date]:
    oggi = ora.astimezone(ROMA).date()
    giorni = (oggi + timedelta(days=n) for n in range(regole.max_advance_days + 1))
    return [g for g in giorni if orari_prenotabili(regole, g, ora)]


# ---------- lettura ----------


def data_e_ora(r: Reservation) -> tuple[date, str]:
    locale = r.starts_at.astimezone(ROMA)
    return locale.date(), locale.strftime("%H:%M")


def stato(r: Reservation, ora: datetime) -> str:
    if r.status == ReservationStatus.PENDING and r.starts_at <= ora:
        return SCADUTA
    return r.status.value


def annullabile(r: Reservation, ora: datetime) -> bool:
    return r.status in APERTE and r.starts_at > ora


def _limite(ora: datetime) -> datetime:
    return ora - timedelta(days=GIORNI_CONSERVAZIONE)


def elenco_locale(
    db: Session, restaurant_id: int, passate: bool, ora: datetime
) -> Sequence[Reservation]:
    """Da oggi in avanti, oppure i giorni passati ancora conservati (dal più recente)."""
    inizio_oggi = datetime.combine(ora.astimezone(ROMA).date(), time(), tzinfo=ROMA)
    query = select(Reservation).where(Reservation.restaurant_id == restaurant_id)
    if passate:
        query = query.where(
            Reservation.starts_at < inizio_oggi, Reservation.starts_at > _limite(ora)
        ).order_by(Reservation.starts_at.desc(), Reservation.id)
    else:
        query = query.where(Reservation.starts_at >= inizio_oggi).order_by(
            Reservation.starts_at, Reservation.id
        )
    return db.scalars(query).all()


def elenco_cliente(db: Session, customer_id: int, ora: datetime) -> Sequence[Reservation]:
    return db.scalars(
        select(Reservation)
        .where(Reservation.customer_id == customer_id, Reservation.starts_at > _limite(ora))
        .order_by(Reservation.starts_at, Reservation.id)
    ).all()


def in_attesa(db: Session, restaurant_id: int, ora: datetime) -> int:
    return db.scalar(
        select(func.count()).where(
            Reservation.restaurant_id == restaurant_id,
            Reservation.status == ReservationStatus.PENDING,
            Reservation.starts_at > ora,
        )
    )


def ha_aperte(db: Session, restaurant_id: int, ora: datetime) -> bool:
    """Ci sono prenotazioni future da gestire? A modulo spento la sezione resta per queste."""
    return db.scalar(
        select(
            exists().where(
                Reservation.restaurant_id == restaurant_id,
                Reservation.status.in_(APERTE),
                Reservation.starts_at > ora,
            )
        )
    )


def _trova(db: Session, ora: datetime, *filtri, blocca: bool = False) -> Reservation:
    query = select(Reservation).where(*filtri, Reservation.starts_at > _limite(ora))
    if blocca:
        # populate_existing: dopo l'attesa del blocco si leggono i valori nuovi, non quelli in cache
        query = query.with_for_update().execution_options(populate_existing=True)
    r = db.scalar(query)
    if r is None:
        raise NotFound(_NON_TROVATA)
    return r


def del_locale(db: Session, restaurant_id: int, reservation_id: int, ora: datetime) -> Reservation:
    """Prenotazione di quel ristorante, bloccata; di un altro → 404."""
    return _trova(
        db,
        ora,
        Reservation.id == reservation_id,
        Reservation.restaurant_id == restaurant_id,
        blocca=True,
    )


def del_cliente(db: Session, customer_id: int, reservation_id: int, ora: datetime) -> Reservation:
    return _trova(
        db,
        ora,
        Reservation.id == reservation_id,
        Reservation.customer_id == customer_id,
        blocca=True,
    )


def dal_token(db: Session, token: str, ora: datetime, blocca: bool = False) -> Reservation:
    if not token:
        raise NotFound(_NON_TROVATA)
    return _trova(db, ora, Reservation.token == token, blocca=blocca)


# ---------- creazione e passaggi di stato ----------


def crea(
    db: Session,
    restaurant: Restaurant,
    ora: datetime,
    *,
    people: int,
    giorno: date,
    orario: time,
    name: str,
    email: str,
    phone: str,
    note: str | None = None,
    note_consent: bool = False,
    customer_id: int | None = None,
) -> Reservation:
    if not restaurant.reservations_enabled:
        raise Conflict("Questo ristorante non accetta prenotazioni dall'app")
    regole = leggi_regole(db, restaurant.id)
    if not regole.fasce:
        raise Conflict("Le prenotazioni di questo ristorante non sono ancora aperte")
    if people < 1:
        raise Invalid("Indica almeno una persona")
    if people > regole.max_people:
        raise Invalid(f"Si può prenotare per al massimo {regole.max_people} persone")
    orari = orari_prenotabili(regole, giorno, ora)
    if not orari:
        raise Invalid("In questo giorno non si può prenotare: scegline un altro")
    if orario not in orari:
        raise Invalid("Questo orario non è più disponibile: scegline un altro")
    if note and not note_consent:
        raise Invalid("Per inviare la nota serve il tuo consenso")

    anonimizza_scadute(db, ora)
    r = Reservation(
        restaurant_id=restaurant.id,
        customer_id=customer_id,
        people=people,
        starts_at=istante(giorno, orario),
        name=name,
        email=email,
        phone=phone,
        note=note or None,
        note_consent_at=ora if note else None,
        status=ReservationStatus.PENDING,
        token=secrets.token_urlsafe(32),
    )
    db.add(r)
    db.flush()
    return r


_MOTIVI = {
    ReservationStatus.PENDING: "Questa prenotazione è ancora in attesa",
    ReservationStatus.CONFIRMED: "Questa prenotazione è già confermata",
    ReservationStatus.REJECTED: "Questa prenotazione è già stata rifiutata",
    ReservationStatus.CANCELLED: "Il cliente ha annullato questa prenotazione",
    ReservationStatus.REVOKED: "Questa prenotazione è già stata disdetta dal ristorante",
}


def _passa(
    r: Reservation,
    ora: datetime,
    da: tuple[ReservationStatus, ...],
    a: ReservationStatus,
    motivi: dict[ReservationStatus, str] = _MOTIVI,
) -> None:
    """Cambia stato a una prenotazione già bloccata da `_trova(blocca=True)`."""
    if r.status not in da:
        raise Conflict(motivi[r.status])
    if r.starts_at <= ora:
        raise Conflict("L'orario di questa prenotazione è già passato")
    r.status = a
    r.decided_at = ora


def conferma(r: Reservation, ora: datetime, user_id: int) -> None:
    _passa(r, ora, (ReservationStatus.PENDING,), ReservationStatus.CONFIRMED)
    r.decided_by = user_id


def rifiuta(r: Reservation, ora: datetime, user_id: int, motivo: str | None) -> None:
    _passa(r, ora, (ReservationStatus.PENDING,), ReservationStatus.REJECTED)
    r.decided_by, r.reason = user_id, motivo


def disdici(r: Reservation, ora: datetime, user_id: int, motivo: str | None) -> None:
    _passa(r, ora, (ReservationStatus.CONFIRMED,), ReservationStatus.REVOKED)
    r.decided_by, r.reason = user_id, motivo


def annulla(r: Reservation, ora: datetime) -> None:
    motivi = _MOTIVI | {
        ReservationStatus.REJECTED: "Il ristorante ha rifiutato questa prenotazione",
        ReservationStatus.CANCELLED: "Hai già annullato questa prenotazione",
        ReservationStatus.REVOKED: "Il ristorante ha disdetto questa prenotazione",
    }
    _passa(r, ora, APERTE, ReservationStatus.CANCELLED, motivi)


def rimuovi_nota(r: Reservation) -> None:
    """Revoca del consenso: la nota sparisce, resta la traccia che c'era (`note_consent_at`)."""
    r.note = None


# ---------- dati personali (ADR 0007) ----------


def _senza_dati(ora: datetime) -> dict:
    campi = (
        "name",
        "email",
        "phone",
        "note",
        "note_consent_at",
        "reason",
        "token",
        "customer_id",
        "decided_by",
    )
    return dict.fromkeys(campi) | {"anonymized_at": ora}


def anonimizza_scadute(db: Session, ora: datetime) -> int:
    """Cancella i dati personali delle prenotazioni oltre i 30 giorni; restituisce quante."""
    return db.execute(
        update(Reservation)
        .where(Reservation.starts_at <= _limite(ora), Reservation.anonymized_at.is_(None))
        .values(**_senza_dati(ora))
    ).rowcount


def anonimizza_cliente(db: Session, customer_id: int, ora: datetime) -> None:
    """Prima di eliminare un account: annulla le sue prenotazioni future e ne cancella i dati."""
    sue = Reservation.customer_id == customer_id
    db.execute(
        update(Reservation)
        .where(sue, Reservation.status.in_(APERTE), Reservation.starts_at > ora)
        .values(status=ReservationStatus.CANCELLED, decided_at=ora)
    )
    db.execute(update(Reservation).where(sue).values(**_senza_dati(ora)))
