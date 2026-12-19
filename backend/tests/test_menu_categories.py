"""Categorie del menù gestite dal ristoratore (intent 0006)."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import MenuCategory, MenuItem, Restaurant, UserRole

URL = "/api/menu/categories"


@pytest.fixture
def ristorante(db):
    r = Restaurant(name="Trattoria Test")
    db.add(r)
    db.flush()
    return r


@pytest.fixture
def admin(auth_header, ristorante):
    return auth_header(UserRole.ADMIN)


def _crea(client, admin, name):
    r = client.post(URL, json={"name": name}, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()


def _piatto(db, ristorante, name, category):
    item = MenuItem(
        restaurant_id=ristorante.id, name=name, category=category, price=Decimal("5.00")
    )
    db.add(item)
    db.flush()
    return item


def test_crea_categoria_vuota_e_la_elenca(client, admin):
    creata = _crea(client, admin, "  Antipasti   di  mare ")
    assert creata["name"] == "Antipasti di mare"
    assert creata["item_count"] == 0
    r = client.get(URL, headers=admin)
    assert [c["name"] for c in r.json()] == ["Antipasti di mare"]


def test_nuove_categorie_in_fondo(client, admin):
    _crea(client, admin, "Primi")
    _crea(client, admin, "Antipasti")
    assert [c["name"] for c in client.get(URL, headers=admin).json()] == ["Primi", "Antipasti"]


def test_scrittura_solo_admin_lettura_anche_cameriere(client, auth_header, ristorante):
    cameriere = auth_header(UserRole.WAITER)
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=cameriere).status_code == 200
    assert client.post(URL, json={"name": "Primi"}, headers=cameriere).status_code == 403


def test_nome_doppione_senza_maiuscole(client, admin):
    _crea(client, admin, "Bevande")
    r = client.post(URL, json={"name": " bevande "}, headers=admin)
    assert r.status_code == 409
    assert "Bevande" in r.json()["detail"]


def test_nome_vuoto_o_troppo_lungo(client, admin):
    assert client.post(URL, json={"name": "   "}, headers=admin).status_code == 422
    assert client.post(URL, json={"name": "x" * 61}, headers=admin).status_code == 422


def test_rinomina_sposta_i_piatti(client, db, ristorante, admin):
    cat = _crea(client, admin, "Primi")
    piatto = _piatto(db, ristorante, "Carbonara", "Primi")
    r = client.put(f"{URL}/{cat['id']}", json={"name": "Primi piatti"}, headers=admin)
    assert r.status_code == 200
    assert r.json()["item_count"] == 1
    db.refresh(piatto)
    assert piatto.category == "Primi piatti"


def test_rinomina_cambiando_solo_le_maiuscole(client, admin):
    cat = _crea(client, admin, "primi")
    r = client.put(f"{URL}/{cat['id']}", json={"name": "Primi"}, headers=admin)
    assert r.status_code == 200
    assert r.json()["name"] == "Primi"


def test_rinomina_su_un_nome_esistente(client, admin):
    _crea(client, admin, "Primi")
    cat = _crea(client, admin, "Secondi")
    r = client.put(f"{URL}/{cat['id']}", json={"name": "PRIMI"}, headers=admin)
    assert r.status_code == 409


def test_elimina_categoria_vuota(client, db, admin):
    cat = _crea(client, admin, "Dolci")
    assert client.delete(f"{URL}/{cat['id']}", headers=admin).status_code == 204
    assert db.get(MenuCategory, cat["id"]) is None


def test_non_elimina_categoria_con_piatti(client, db, ristorante, admin):
    cat = _crea(client, admin, "Dolci")
    _piatto(db, ristorante, "Tiramisù", "Dolci")
    r = client.delete(f"{URL}/{cat['id']}", headers=admin)
    assert r.status_code == 409
    assert "1 piatto" in r.json()["detail"]


def test_riordina(client, admin):
    a = _crea(client, admin, "Primi")
    b = _crea(client, admin, "Antipasti")
    c = _crea(client, admin, "Dolci")
    r = client.put(f"{URL}/order", json={"ids": [b["id"], a["id"], c["id"]]}, headers=admin)
    assert r.status_code == 200
    assert [x["name"] for x in r.json()] == ["Antipasti", "Primi", "Dolci"]
    assert [x["position"] for x in r.json()] == [0, 1, 2]


def test_riordina_con_elenco_incompleto(client, admin):
    a = _crea(client, admin, "Primi")
    _crea(client, admin, "Antipasti")
    r = client.put(f"{URL}/order", json={"ids": [a["id"]]}, headers=admin)
    assert r.status_code == 422
    r = client.put(f"{URL}/order", json={"ids": [a["id"], a["id"]]}, headers=admin)
    assert r.status_code == 422


def test_salvare_un_piatto_crea_la_categoria_mancante(client, db, ristorante, admin):
    _crea(client, admin, "Bevande")
    nuovo = {"name": "Spritz", "category": "Aperitivi", "price": "6.00"}
    assert client.post("/api/menu", json=nuovo, headers=admin).status_code == 201
    nomi = [c["name"] for c in client.get(URL, headers=admin).json()]
    assert nomi == ["Bevande", "Aperitivi"]


def test_salvare_un_piatto_usa_il_nome_esatto_della_categoria(client, db, ristorante, admin):
    _crea(client, admin, "Bevande")
    nuovo = {"name": "Acqua", "category": " bevande", "price": "1.00"}
    r = client.post("/api/menu", json=nuovo, headers=admin)
    assert r.json()["category"] == "Bevande"
    cat = db.scalars(select(MenuCategory).where(MenuCategory.restaurant_id == ristorante.id))
    assert len(list(cat)) == 1

    r = client.put(
        f"/api/menu/{r.json()['id']}", json={**nuovo, "category": "BEVANDE"}, headers=admin
    )
    assert r.json()["category"] == "Bevande"


def test_il_menu_segue_l_ordine_delle_categorie(client, db, ristorante, admin):
    b = _crea(client, admin, "Bevande")
    p = _crea(client, admin, "Primi")
    _piatto(db, ristorante, "Acqua", "Bevande")
    _piatto(db, ristorante, "Carbonara", "Primi")
    _piatto(db, ristorante, "Senza categoria", "Zzz")  # vecchio dato: in fondo
    client.put(f"{URL}/order", json={"ids": [p["id"], b["id"]]}, headers=admin)

    nomi = [i["name"] for i in client.get("/api/menu/all", headers=admin).json()]
    assert nomi == ["Carbonara", "Acqua", "Senza categoria"]
    ristorante_slug = db.get(Restaurant, ristorante.id).slug
    pubblico = client.get(f"/api/public/restaurants/{ristorante_slug}/menu").json()
    assert [i["name"] for i in pubblico] == ["Carbonara", "Acqua", "Senza categoria"]
