"""Email al cliente sulle prenotazioni.

Non riportano mai testo scritto da chi prenota (nome, nota): può aver indicato l'indirizzo di
un'altra persona, e la nota può contenere dati sulla salute (ADR 0007).
"""

from fastapi import BackgroundTasks

from app.config import settings
from app.email import send_email
from app.models import Reservation, ReservationStatus
from app.reservations import data_e_ora

_GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_MESI = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)

_TESTI = {
    ReservationStatus.PENDING: (
        "Richiesta di prenotazione ricevuta",
        "abbiamo ricevuto la richiesta. Il tavolo non è ancora confermato: ti scriviamo quando "
        "il ristorante risponde.",
    ),
    ReservationStatus.CONFIRMED: (
        "Prenotazione confermata",
        "il ristorante ha confermato la prenotazione.",
    ),
    ReservationStatus.REJECTED: (
        "Prenotazione non accettata",
        "il ristorante non può accettare la prenotazione.",
    ),
    ReservationStatus.REVOKED: (
        "Prenotazione disdetta dal ristorante",
        "il ristorante ha dovuto disdire la prenotazione che aveva confermato.",
    ),
}


def link(token: str) -> str:
    # Nel frammento (#): il browser non lo manda al server né nel Referer.
    return f"{settings.frontend_url}/prenotazione#token={token}"


def componi(r: Reservation) -> tuple[str, str]:
    titolo, frase = _TESTI[r.status]
    giorno, ora = data_e_ora(r)
    persone = "1 persona" if r.people == 1 else f"{r.people} persone"
    righe = [
        f"Ciao,\n\n{frase}\n",
        f"Ristorante: {r.restaurant.name}",
        f"Quando: {_GIORNI[giorno.weekday()]} {giorno.day} {_MESI[giorno.month - 1]} "
        f"{giorno.year}, ore {ora}",
        f"Per: {persone}",
    ]
    if r.reason:
        righe.append(f"Messaggio del ristorante: {r.reason}")
    righe.append(
        f"\nPuoi rivedere la prenotazione da questo link (tienilo per te):\n\n{link(r.token)}\n\n"
        "Se non hai chiesto tu questa prenotazione, ignora il messaggio o annullala dal link."
    )
    return f"{titolo} · {r.restaurant.name}", "\n".join(righe)


def avvisa(background: BackgroundTasks, r: Reservation) -> None:
    """Prepara l'email dello stato attuale; parte dopo la risposta e un errore non la cambia."""
    if r.email and r.token:
        oggetto, testo = componi(r)
        background.add_task(send_email, r.email, oggetto, testo)
