from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app import menu_categories
from app.deps import AdminUser, DbSession, RestaurantId, StaffUser
from app.models import MenuCategory, MenuItem, OrderItem
from app.schemas import (
    MenuCategoryIn,
    MenuCategoryOrderIn,
    MenuCategoryOut,
    MenuItemIn,
    MenuItemOut,
)

router = APIRouter(prefix="/api/menu", tags=["menu"])


def _piatto_o_404(db: DbSession, item_id: int, restaurant_id: int) -> MenuItem:
    item = db.get(MenuItem, item_id)
    if item is None or item.restaurant_id != restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Piatto non trovato")
    return item


def elenco_menu(db: Session, restaurant_id: int, *, solo_disponibili: bool) -> list[MenuItem]:
    # Nell'ordine delle categorie scelto dal ristoratore; quelle sconosciute (dati vecchi) in fondo.
    query = (
        select(MenuItem)
        .outerjoin(
            MenuCategory,
            and_(
                MenuCategory.restaurant_id == MenuItem.restaurant_id,
                func.lower(MenuCategory.name) == func.lower(MenuItem.category),
            ),
        )
        .where(MenuItem.restaurant_id == restaurant_id)
        .order_by(
            MenuCategory.position.asc().nulls_last(),
            MenuItem.category,
            MenuItem.name,
            MenuItem.id,
        )
    )
    if solo_disponibili:
        query = query.where(MenuItem.available.is_(True))
    return list(db.scalars(query))


@router.get("")
def menu_disponibile(
    db: DbSession, _staff: StaffUser, restaurant_id: RestaurantId
) -> list[MenuItemOut]:
    """Piatti disponibili del ristorante dell'utente (il menu per i clienti è sotto /api/public)."""
    piatti = elenco_menu(db, restaurant_id, solo_disponibili=True)
    return [MenuItemOut.model_validate(i) for i in piatti]


@router.get("/all")
def menu_completo(
    db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> list[MenuItemOut]:
    piatti = elenco_menu(db, restaurant_id, solo_disponibili=False)
    return [MenuItemOut.model_validate(i) for i in piatti]


def _categorie_out(db: Session, restaurant_id: int) -> list[MenuCategoryOut]:
    conteggi = menu_categories.conteggi(db, restaurant_id)
    return [
        MenuCategoryOut(
            id=c.id, name=c.name, position=c.position, item_count=conteggi.get(c.name.lower(), 0)
        )
        for c in menu_categories.elenco(db, restaurant_id)
    ]


def _categoria_out(db: Session, restaurant_id: int, categoria: MenuCategory) -> MenuCategoryOut:
    conteggi = menu_categories.conteggi(db, restaurant_id)
    return MenuCategoryOut(
        id=categoria.id,
        name=categoria.name,
        position=categoria.position,
        item_count=conteggi.get(categoria.name.lower(), 0),
    )


@router.get("/categories")
def elenco_categorie(
    db: DbSession, _staff: StaffUser, restaurant_id: RestaurantId
) -> list[MenuCategoryOut]:
    """Categorie del ristorante nell'ordine scelto, con il numero di piatti di ciascuna."""
    return _categorie_out(db, restaurant_id)


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def crea_categoria(
    data: MenuCategoryIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> MenuCategoryOut:
    categoria = menu_categories.crea(db, restaurant_id, data.name)
    db.commit()
    return _categoria_out(db, restaurant_id, categoria)


# Prima di /categories/{category_id}: altrimenti "order" verrebbe letto come id.
@router.put("/categories/order")
def riordina_categorie(
    data: MenuCategoryOrderIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> list[MenuCategoryOut]:
    menu_categories.riordina(db, restaurant_id, data.ids)
    db.commit()
    return _categorie_out(db, restaurant_id)


@router.put("/categories/{category_id}")
def rinomina_categoria(
    category_id: int,
    data: MenuCategoryIn,
    db: DbSession,
    _admin: AdminUser,
    restaurant_id: RestaurantId,
) -> MenuCategoryOut:
    categoria = menu_categories.rinomina(db, restaurant_id, category_id, data.name)
    db.commit()
    return _categoria_out(db, restaurant_id, categoria)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_categoria(
    category_id: int, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    menu_categories.elimina(db, restaurant_id, category_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", status_code=status.HTTP_201_CREATED)
def crea_piatto(
    data: MenuItemIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> MenuItemOut:
    valori = data.model_dump()
    valori["category"] = menu_categories.per_piatto(db, restaurant_id, data.category)
    item = MenuItem(restaurant_id=restaurant_id, **valori)
    db.add(item)
    db.commit()
    return MenuItemOut.model_validate(item)


@router.put("/{item_id}")
def modifica_piatto(
    item_id: int, data: MenuItemIn, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> MenuItemOut:
    item = _piatto_o_404(db, item_id, restaurant_id)
    valori = data.model_dump()
    valori["category"] = menu_categories.per_piatto(db, restaurant_id, data.category)
    for campo, valore in valori.items():
        setattr(item, campo, valore)
    db.commit()
    return MenuItemOut.model_validate(item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_piatto(
    item_id: int, db: DbSession, _admin: AdminUser, restaurant_id: RestaurantId
) -> Response:
    item = _piatto_o_404(db, item_id, restaurant_id)
    if db.scalar(select(exists().where(OrderItem.menu_item_id == item_id))):
        # I conti passati puntano a questo piatto: si nasconde invece di cancellarlo.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Piatto già ordinato: impostalo come non disponibile invece di eliminarlo",
        )
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
