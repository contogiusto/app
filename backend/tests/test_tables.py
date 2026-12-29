from decimal import Decimal

import pytest

from app.config import settings
from app.models import (
    MenuItem,
    OrderItem,
    Restaurant,
    RestaurantTable,
    Room,
    TableSession,
    UserRole,
)
from app.routers.tables import qr_url


@pytest.fixture
def ristorante(db):
    r = Restaurant(name="Trattoria Test")
    db.add(r)
    db.flush()
    return r


@pytest.fixture
def tavolo(db, ristorante):
    t = RestaurantTable(restaurant_id=ristorante.id, number=1, qr_token="token-iniziale")
    db.add(t)
    db.flush()
    return t


def test_elenco_tavoli_per_staff(client, tavolo, auth_header):
    assert client.get("/api/tables").status_code == 401
    r = client.get("/api/tables", headers=auth_header(UserRole.WAITER))
    assert r.status_code == 200
    assert r.json() == [{"id": tavolo.id, "number": 1, "room": None, "open_session_id": None}]


def test_elenco_non_espone_il_token_qr(client, tavolo, auth_header):
    r = client.get("/api/tables", headers=auth_header(UserRole.ADMIN))
    assert "qr_token" not in r.json()[0]


def test_crea_tavolo_solo_admin(client, auth_header):
    assert client.post("/api/tables", json={"number": 1}).status_code == 401
    r = client.post("/api/tables", json={"number": 1}, headers=auth_header(UserRole.WAITER))
    assert r.status_code == 403


def test_crea_tavolo_genera_token_e_ristorante(client, db, auth_header):
    r = client.post("/api/tables", json={"number": 7}, headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 201
    assert r.json()["number"] == 7
    assert db.query(Restaurant).count() == 1
    assert len(db.query(RestaurantTable).one().qr_token) >= 20


def test_crea_tavolo_numero_duplicato_409(client, tavolo, auth_header):
    r = client.post("/api/tables", json={"number": 1}, headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 409


@pytest.mark.parametrize("numero", [0, -3, 10000])
def test_crea_tavolo_valida_numero(client, auth_header, numero):
    r = client.post("/api/tables", json={"number": numero}, headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 422


def test_rigenera_qr_cambia_il_token(client, db, tavolo, auth_header):
    r = client.post(f"/api/tables/{tavolo.id}/qr/regenerate", headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 204
    db.refresh(tavolo)
    assert tavolo.qr_token != "token-iniziale"


def test_rigenera_qr_solo_admin_e_404(client, tavolo, auth_header):
    url = f"/api/tables/{tavolo.id}/qr/regenerate"
    assert client.post(url, headers=auth_header(UserRole.WAITER)).status_code == 403
    r = client.post("/api/tables/999999/qr/regenerate", headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 404


def test_qr_svg_per_admin(client, tavolo, auth_header):
    r = client.get(f"/api/tables/{tavolo.id}/qr.svg", headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in r.text
    # Senza namespace il browser non disegna il file: lo mostra come testo.
    assert 'xmlns="http://www.w3.org/2000/svg"' in r.text


def test_qr_svg_negato_a_cameriere_e_anonimi(client, tavolo, auth_header):
    url = f"/api/tables/{tavolo.id}/qr.svg"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth_header(UserRole.WAITER)).status_code == 403


def test_url_del_qr_punta_alla_pagina_cliente(tavolo):
    assert qr_url(tavolo, None) == f"{settings.frontend_url}/table/{tavolo.id}?token=token-iniziale"


def test_il_qr_punta_alla_pagina_del_ristorante(db, ristorante, tavolo):
    ristorante.slug = "da-gino"
    db.flush()
    atteso = f"{settings.frontend_url}/ristorante/da-gino/tavolo/{tavolo.id}?token=token-iniziale"
    assert qr_url(tavolo, ristorante.slug) == atteso


def test_il_qr_di_un_ristorante_senza_slug_usa_il_vecchio_indirizzo(tavolo):
    atteso = f"{settings.frontend_url}/table/{tavolo.id}?token=token-iniziale"
    assert qr_url(tavolo, None) == atteso


# ---------- sale e operazioni su più tavoli (intent 0013) ----------


@pytest.fixture
def sala(db, ristorante):
    s = Room(restaurant_id=ristorante.id, name="Terrazza", position=0)
    db.add(s)
    db.flush()
    return s


def test_crea_tavolo_in_una_sala(client, sala, auth_header):
    admin = auth_header(UserRole.ADMIN)
    r = client.post("/api/tables", json={"number": 7, "room_id": sala.id}, headers=admin)
    assert r.status_code == 201
    attesa = {"id": sala.id, "name": "Terrazza", "position": 0}
    assert r.json()["room"] == attesa
    assert client.get("/api/tables", headers=admin).json()[0]["room"] == attesa


def test_crea_tavolo_in_una_sala_inesistente_404(client, db, ristorante, auth_header):
    r = client.post(
        "/api/tables", json={"number": 7, "room_id": 999999}, headers=auth_header(UserRole.ADMIN)
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Sala non trovata"
    assert db.query(RestaurantTable).count() == 0


def test_crea_un_intervallo_di_tavoli(client, db, sala, auth_header):
    r = client.post(
        "/api/tables/bulk",
        json={"first": 101, "last": 120, "room_id": sala.id},
        headers=auth_header(UserRole.ADMIN),
    )
    assert r.status_code == 201
    assert [t["number"] for t in r.json()] == list(range(101, 121))
    tavoli = db.query(RestaurantTable).all()
    assert {t.room_id for t in tavoli} == {sala.id}
    assert len({t.qr_token for t in tavoli}) == 20


def test_intervallo_con_numeri_occupati_non_crea_nulla(client, db, ristorante, auth_header):
    for n in (3, 5):
        db.add(RestaurantTable(restaurant_id=ristorante.id, number=n, qr_token=f"t{n}"))
    db.flush()
    admin = auth_header(UserRole.ADMIN)
    r = client.post("/api/tables/bulk", json={"first": 1, "last": 10}, headers=admin)
    assert r.status_code == 409
    assert r.json()["detail"] == "Esistono già i tavoli 3, 5: non ne è stato creato nessuno"
    r = client.post("/api/tables/bulk", json={"first": 5, "last": 6}, headers=admin)
    assert r.json()["detail"] == "Esiste già il tavolo 5: non ne è stato creato nessuno"
    assert db.query(RestaurantTable).count() == 2


def test_intervallo_con_molti_numeri_occupati_li_riassume(client, auth_header):
    admin = auth_header(UserRole.ADMIN)
    corpo = {"first": 1, "last": 12}
    assert client.post("/api/tables/bulk", json=corpo, headers=admin).status_code == 201
    r = client.post("/api/tables/bulk", json=corpo, headers=admin)
    assert "9, 10 e altri 2:" in r.json()["detail"]


@pytest.mark.parametrize(
    ("primo", "ultimo", "messaggio"),
    [
        (5, 4, "primo numero"),
        (0, 4, "da 1 a 9999"),
        (9990, 10000, "da 1 a 9999"),
        (1, 101, "al massimo 100"),
    ],
)
def test_intervallo_non_valido_422(client, db, auth_header, primo, ultimo, messaggio):
    r = client.post(
        "/api/tables/bulk",
        json={"first": primo, "last": ultimo},
        headers=auth_header(UserRole.ADMIN),
    )
    assert r.status_code == 422
    assert messaggio in r.json()["detail"]
    assert db.query(RestaurantTable).count() == 0


def test_intervallo_di_100_tavoli_ammesso(client, auth_header):
    r = client.post(
        "/api/tables/bulk", json={"first": 1, "last": 100}, headers=auth_header(UserRole.ADMIN)
    )
    assert r.status_code == 201


def test_sposta_piu_tavoli_senza_toccare_numero_qr_e_conto(client, db, tavolo, sala, auth_header):
    altro = RestaurantTable(restaurant_id=tavolo.restaurant_id, number=2, qr_token="t2")
    fermo = RestaurantTable(restaurant_id=tavolo.restaurant_id, number=3, qr_token="t3")
    db.add_all([altro, fermo])
    db.flush()
    sessione = TableSession(table_id=tavolo.id, coperti=2)
    db.add(sessione)
    db.flush()
    admin = auth_header(UserRole.ADMIN)

    corpo = {"table_ids": [tavolo.id, altro.id], "room_id": sala.id}
    assert client.put("/api/tables/room", json=corpo, headers=admin).status_code == 204

    elenco = client.get("/api/tables", headers=admin).json()
    assert [(t["number"], t["room"] and t["room"]["id"]) for t in elenco] == [
        (1, sala.id),
        (2, sala.id),
        (3, None),
    ]
    assert elenco[0]["open_session_id"] == sessione.id
    db.refresh(tavolo)
    assert tavolo.qr_token == "token-iniziale"
    pubblica = client.get(
        f"/api/public/tables/{tavolo.id}", headers={"X-Table-Token": "token-iniziale"}
    )
    assert pubblica.status_code == 200
    # Il cliente non solo vede il tavolo: ci paga anche.
    piatto = MenuItem(
        restaurant_id=tavolo.restaurant_id, name="Pizza", category="Primi", price=Decimal("8")
    )
    db.add(piatto)
    db.flush()
    db.add(
        OrderItem(
            session_id=sessione.id, menu_item_id=piatto.id, quantity=1, unit_price=piatto.price
        )
    )
    db.flush()
    pagamento = client.post(
        f"/api/public/tables/{tavolo.id}/payments",
        json={"method": "ONLINE", "customer_nickname": "Anna", "mode": "ROMANA"},
        headers={"X-Table-Token": "token-iniziale"},
    )
    assert pagamento.status_code == 201
    assert pagamento.json()["amount"] == "4.00"

    corpo = {"table_ids": [tavolo.id], "room_id": None}
    assert client.put("/api/tables/room", json=corpo, headers=admin).status_code == 204
    assert client.get("/api/tables", headers=admin).json()[0]["room"] is None


def test_sposta_con_un_tavolo_o_una_sala_sconosciuti_non_sposta_nulla(
    client, db, tavolo, sala, auth_header
):
    admin = auth_header(UserRole.ADMIN)
    for corpo in (
        {"table_ids": [tavolo.id, 999999], "room_id": sala.id},
        {"table_ids": [tavolo.id], "room_id": 999999},
    ):
        assert client.put("/api/tables/room", json=corpo, headers=admin).status_code == 404
    db.refresh(tavolo)
    assert tavolo.room_id is None


def test_sposta_richiede_la_sala_esplicita(client, tavolo, auth_header):
    r = client.put(
        "/api/tables/room", json={"table_ids": [tavolo.id]}, headers=auth_header(UserRole.ADMIN)
    )
    assert r.status_code == 422
