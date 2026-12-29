"""Sale di un ristorante e operazioni sui tavoli che le riguardano (intent 0013).

Una sala raggruppa i tavoli ed è facoltativa: `room_id` nullo vuol dire «Senza sala». Le funzioni
non fanno commit; gli errori sono quelli di dominio (`app/errors.py`).
"""

import secrets

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import Conflict, Invalid, NotFound
from app.models import RestaurantTable, Room
from app.names import pulisci_nome

MAX_NUMERO = 9999
MAX_TAVOLI_PER_VOLTA = 100
# Quanti numeri occupati elencare nel messaggio prima di riassumere.
MAX_NUMERI_NEL_MESSAGGIO = 10


def nuovo_token() -> str:
    """Token del QR di un tavolo."""
    return secrets.token_urlsafe(16)


# ---------- sale ----------


def elenco(db: Session, restaurant_id: int) -> list[Room]:
    return list(
        db.scalars(
            select(Room).where(Room.restaurant_id == restaurant_id).order_by(Room.position, Room.id)
        )
    )


def conteggi(db: Session, restaurant_id: int) -> dict[int, int]:
    """Tavoli per sala."""
    righe = db.execute(
        select(RestaurantTable.room_id, func.count())
        .where(
            RestaurantTable.restaurant_id == restaurant_id,
            RestaurantTable.room_id.is_not(None),
        )
        .group_by(RestaurantTable.room_id)
    )
    return {sala: n for sala, n in righe}


def _per_nome(db: Session, restaurant_id: int, nome: str) -> Room | None:
    return db.scalar(
        select(Room).where(
            Room.restaurant_id == restaurant_id, func.lower(Room.name) == nome.lower()
        )
    )


def _o_404(db: Session, restaurant_id: int, room_id: int) -> Room:
    """La sala da modificare, bloccata: se un altro admin l'ha appena eliminata è un 404."""
    sala = db.scalar(
        select(Room)
        .where(Room.id == room_id, Room.restaurant_id == restaurant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if sala is None:
        raise NotFound("Sala non trovata")
    return sala


def _blocca_tavoli(db: Session, *condizioni) -> list[int]:
    """Blocca i tavoli sempre in ordine di id: due scritture sugli stessi non si incrociano."""
    return list(
        db.scalars(
            select(RestaurantTable.id)
            .where(*condizioni)
            .order_by(RestaurantTable.id)
            .with_for_update(key_share=True)
        )
    )


def blocca_sala(db: Session, restaurant_id: int, room_id: int | None) -> Room | None:
    """La sala in cui mettere dei tavoli, bloccata: se un altro admin la elimina adesso aspetta
    noi; se l'ha appena eliminata si risponde 404 invece di violare la chiave esterna."""
    if room_id is None:
        return None
    sala = db.scalar(
        select(Room)
        .where(Room.id == room_id, Room.restaurant_id == restaurant_id)
        .with_for_update(read=True, key_share=True)
    )
    if sala is None:
        raise NotFound("Sala non trovata")
    return sala


def crea(db: Session, restaurant_id: int, nome: str) -> Room:
    nome = pulisci_nome(nome, "della sala")
    esistente = _per_nome(db, restaurant_id, nome)
    if esistente is not None:
        raise Conflict(f"Esiste già la sala «{esistente.name}»")
    ultima = db.scalar(select(func.max(Room.position)).where(Room.restaurant_id == restaurant_id))
    sala = Room(
        restaurant_id=restaurant_id, name=nome, position=0 if ultima is None else ultima + 1
    )
    try:
        with db.begin_nested():
            db.add(sala)
    except IntegrityError:
        raise Conflict(f"Esiste già la sala «{nome}»") from None
    return sala


def rinomina(db: Session, restaurant_id: int, room_id: int, nome: str) -> Room:
    sala = _o_404(db, restaurant_id, room_id)
    nome = pulisci_nome(nome, "della sala")
    altra = _per_nome(db, restaurant_id, nome)
    if altra is not None and altra.id != sala.id:
        raise Conflict(f"Esiste già la sala «{altra.name}»")
    try:
        with db.begin_nested():
            sala.name = nome
    except IntegrityError:
        raise Conflict(f"Esiste già la sala «{nome}»") from None
    return sala


def elimina(db: Session, restaurant_id: int, room_id: int) -> None:
    """I tavoli restano: il DB li mette in «Senza sala» (ON DELETE SET NULL)."""
    sala = _o_404(db, restaurant_id, room_id)
    _blocca_tavoli(db, RestaurantTable.room_id == room_id)
    db.delete(sala)
    db.flush()


def riordina(db: Session, restaurant_id: int, ids: list[int]) -> list[Room]:
    # Bloccate, in ordine di id: una sala eliminata nel frattempo dà 422, non un errore.
    bloccate = db.scalars(
        select(Room)
        .where(Room.restaurant_id == restaurant_id)
        .order_by(Room.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    sale = {s.id: s for s in bloccate}
    if len(ids) != len(set(ids)) or set(ids) != set(sale):
        raise Invalid("L'elenco delle sale è cambiato: ricarica la pagina e riprova")
    for posizione, room_id in enumerate(ids):
        sale[room_id].position = posizione
    db.flush()
    return elenco(db, restaurant_id)


# ---------- tavoli ----------


def _occupati(db: Session, restaurant_id: int, primo: int, ultimo: int) -> list[int]:
    return list(
        db.scalars(
            select(RestaurantTable.number)
            .where(
                RestaurantTable.restaurant_id == restaurant_id,
                RestaurantTable.number.between(primo, ultimo),
            )
            .order_by(RestaurantTable.number)
        )
    )


def _conflitto(numeri: list[int]) -> Conflict:
    if len(numeri) == 1:
        inizio = f"Esiste già il tavolo {numeri[0]}"
    else:
        inizio = "Esistono già i tavoli " + ", ".join(map(str, numeri[:MAX_NUMERI_NEL_MESSAGGIO]))
        altri = len(numeri) - MAX_NUMERI_NEL_MESSAGGIO
        if altri > 0:
            inizio += " e un altro" if altri == 1 else f" e altri {altri}"
    return Conflict(f"{inizio}: non ne è stato creato nessuno")


def crea_tavoli(
    db: Session, restaurant_id: int, primo: int, ultimo: int, room_id: int | None
) -> tuple[list[RestaurantTable], Room | None]:
    """Crea i tavoli da `primo` a `ultimo`: tutti, oppure nessuno se un numero è occupato."""
    if primo > ultimo:
        raise Invalid("Il primo numero non può essere più grande dell'ultimo")
    if primo < 1 or ultimo > MAX_NUMERO:
        raise Invalid(f"I numeri dei tavoli vanno da 1 a {MAX_NUMERO}")
    if ultimo - primo + 1 > MAX_TAVOLI_PER_VOLTA:
        raise Invalid(f"Puoi creare al massimo {MAX_TAVOLI_PER_VOLTA} tavoli per volta")
    sala = blocca_sala(db, restaurant_id, room_id)
    occupati = _occupati(db, restaurant_id, primo, ultimo)
    if occupati:
        raise _conflitto(occupati)
    tavoli = [
        RestaurantTable(
            restaurant_id=restaurant_id, number=n, qr_token=nuovo_token(), room_id=room_id
        )
        for n in range(primo, ultimo + 1)
    ]
    # Savepoint: se un'altra richiesta ha appena preso uno dei numeri, il vincolo unico ferma tutto.
    try:
        with db.begin_nested():
            db.add_all(tavoli)
    except IntegrityError:
        raise _conflitto(_occupati(db, restaurant_id, primo, ultimo)) from None
    return tavoli, sala


def sposta_tavoli(
    db: Session, restaurant_id: int, table_ids: list[int], room_id: int | None
) -> None:
    """Cambia solo la sala: numero, QR e conto aperto restano com'erano."""
    blocca_sala(db, restaurant_id, room_id)
    ids = set(table_ids)
    trovati = _blocca_tavoli(
        db, RestaurantTable.id.in_(ids), RestaurantTable.restaurant_id == restaurant_id
    )
    if len(trovati) != len(ids):
        raise NotFound("Tavolo non trovato")
    db.execute(
        update(RestaurantTable)
        .where(RestaurantTable.id.in_(ids), RestaurantTable.restaurant_id == restaurant_id)
        .values(room_id=room_id)
    )
