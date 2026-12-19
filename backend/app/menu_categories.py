"""Categorie del menù di un ristorante (intent 0006).

I piatti citano la categoria per nome (`MenuItem.category`, testo): qui si tiene la coerenza.
Le funzioni non fanno commit; gli errori sono quelli di dominio (`app/errors.py`).
"""

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import Conflict, Invalid, NotFound
from app.models import MenuCategory, MenuItem

MAX_NOME = 60


def normalizza(nome: str) -> str:
    """Spazi esterni tolti e spazi interni compressi; vuoto o troppo lungo → 422."""
    pulito = " ".join(nome.split())
    if not pulito:
        raise Invalid("Scrivi il nome della categoria")
    if len(pulito) > MAX_NOME:
        raise Invalid(f"Il nome della categoria può avere al massimo {MAX_NOME} caratteri")
    return pulito


def elenco(db: Session, restaurant_id: int) -> list[MenuCategory]:
    return list(
        db.scalars(
            select(MenuCategory)
            .where(MenuCategory.restaurant_id == restaurant_id)
            .order_by(MenuCategory.position, MenuCategory.id)
        )
    )


def conteggi(db: Session, restaurant_id: int) -> dict[str, int]:
    """Piatti per categoria, con il nome in minuscolo come chiave."""
    righe = db.execute(
        select(func.lower(MenuItem.category), func.count())
        .where(MenuItem.restaurant_id == restaurant_id)
        .group_by(func.lower(MenuItem.category))
    )
    return {nome: n for nome, n in righe}


def _per_nome(db: Session, restaurant_id: int, nome: str) -> MenuCategory | None:
    return db.scalar(
        select(MenuCategory).where(
            MenuCategory.restaurant_id == restaurant_id,
            func.lower(MenuCategory.name) == nome.lower(),
        )
    )


def _o_404(db: Session, restaurant_id: int, category_id: int) -> MenuCategory:
    categoria = db.get(MenuCategory, category_id)
    if categoria is None or categoria.restaurant_id != restaurant_id:
        raise NotFound("Categoria non trovata")
    return categoria


def _in_fondo(db: Session, restaurant_id: int, nome: str) -> MenuCategory:
    ultima = db.scalar(
        select(func.max(MenuCategory.position)).where(MenuCategory.restaurant_id == restaurant_id)
    )
    categoria = MenuCategory(
        restaurant_id=restaurant_id, name=nome, position=0 if ultima is None else ultima + 1
    )
    # Savepoint: se un'altra richiesta l'ha appena creata, l'indice unico ci ferma senza
    # annullare il resto della transazione.
    try:
        with db.begin_nested():
            db.add(categoria)
    except IntegrityError:
        raise Conflict(f"Esiste già la categoria «{nome}»") from None
    return categoria


def crea(db: Session, restaurant_id: int, nome: str) -> MenuCategory:
    nome = normalizza(nome)
    esistente = _per_nome(db, restaurant_id, nome)
    if esistente is not None:
        raise Conflict(f"Esiste già la categoria «{esistente.name}»")
    return _in_fondo(db, restaurant_id, nome)


def rinomina(db: Session, restaurant_id: int, category_id: int, nome: str) -> MenuCategory:
    categoria = _o_404(db, restaurant_id, category_id)
    nome = normalizza(nome)
    altra = _per_nome(db, restaurant_id, nome)
    if altra is not None and altra.id != categoria.id:
        raise Conflict(f"Esiste già la categoria «{altra.name}»")
    vecchio = categoria.name
    categoria.name = nome
    db.execute(
        update(MenuItem)
        .where(
            MenuItem.restaurant_id == restaurant_id,
            func.lower(MenuItem.category) == vecchio.lower(),
        )
        .values(category=nome)
    )
    db.flush()
    return categoria


def elimina(db: Session, restaurant_id: int, category_id: int) -> None:
    categoria = _o_404(db, restaurant_id, category_id)
    n = conteggi(db, restaurant_id).get(categoria.name.lower(), 0)
    if n:
        piatti = "1 piatto" if n == 1 else f"{n} piatti"
        raise Conflict(f"La categoria «{categoria.name}» ha {piatti}: spostali o eliminali prima")
    db.delete(categoria)
    db.flush()


def riordina(db: Session, restaurant_id: int, ids: list[int]) -> list[MenuCategory]:
    categorie = {c.id: c for c in elenco(db, restaurant_id)}
    if len(ids) != len(set(ids)) or set(ids) != set(categorie):
        raise Invalid("L'elenco delle categorie è cambiato: ricarica la pagina e riprova")
    for posizione, category_id in enumerate(ids):
        categorie[category_id].position = posizione
    db.flush()
    return elenco(db, restaurant_id)


def per_piatto(db: Session, restaurant_id: int, nome: str) -> str:
    """Nome esatto della categoria di un piatto; se non esiste ancora la crea in fondo."""
    nome = normalizza(nome)
    esistente = _per_nome(db, restaurant_id, nome)
    if esistente is not None:
        return esistente.name
    try:
        return _in_fondo(db, restaurant_id, nome).name
    except Conflict:  # creata nel frattempo da un'altra richiesta
        trovata = _per_nome(db, restaurant_id, nome)
        if trovata is None:
            raise
        return trovata.name
