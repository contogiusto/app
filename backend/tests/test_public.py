from decimal import Decimal

import pytest

from app.models import (
    MenuItem,
    OrderItem,
    Payment,
    Restaurant,
    RestaurantTable,
    SessionStatus,
    TableSession,
)

TOKEN = "token-del-tavolo"
H = {"X-Table-Token": TOKEN}


@pytest.fixture
def tavolo(db):
    r = Restaurant(name="Trattoria Test")
    db.add(r)
    db.flush()
    t = RestaurantTable(restaurant_id=r.id, number=5, qr_token=TOKEN)
    db.add(t)
    db.flush()
    return t


@pytest.fixture
def sessione(db, tavolo):
    s = TableSession(table_id=tavolo.id, coperti=2)
    db.add(s)
    db.flush()
    return s


@pytest.fixture
def piatto(db, tavolo):
    m = MenuItem(
        restaurant_id=tavolo.restaurant_id, name="Pizza", category="X", price=Decimal("10.00")
    )
    db.add(m)
    db.flush()
    return m


def _ordina(db, sessione, piatto, quantita=1):
    item = OrderItem(
        session_id=sessione.id,
        menu_item_id=piatto.id,
        quantity=quantita,
        unit_price=piatto.price,
    )
    db.add(item)
    db.flush()
    return item


def _url(tavolo, suffisso=""):
    return f"/api/public/tables/{tavolo.id}{suffisso}"


# --- accesso con token ---------------------------------------------------------------------


def test_vista_tavolo_con_sessione_aperta(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 2)
    r = client.get(_url(tavolo), headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["table_number"] == 5
    s = body["session"]
    assert s["id"] == sessione.id
    assert s["coperti"] == 2
    assert s["payment_mode"] is None
    assert s["total"] == "20.00"
    assert s["paid_total"] == "0.00"
    assert s["remaining"] == "20.00"
    assert s["items"][0]["name"] == "Pizza"
    assert s["items"][0]["paid_quantity"] == 0
    assert s["payments"] == []


def test_la_vista_non_espone_il_token(client, tavolo, sessione):
    assert TOKEN not in client.get(_url(tavolo), headers=H).text


def test_senza_sessione_aperta_la_vista_e_vuota(client, db, tavolo, sessione):
    sessione.status = SessionStatus.CLOSED
    db.flush()
    r = client.get(_url(tavolo), headers=H)
    assert r.status_code == 200
    assert r.json()["session"] is None


@pytest.mark.parametrize("header", [{"X-Table-Token": "sbagliato"}, {}, {"X-Table-Token": ""}])
def test_token_errato_o_assente_da_sempre_404(client, tavolo, sessione, header):
    r = client.get(_url(tavolo), headers=header)
    assert r.status_code == 404
    inesistente = client.get("/api/public/tables/999999", headers=header)
    # Stessa risposta di un tavolo inesistente: non si scopre quali tavoli esistono.
    assert r.json() == inesistente.json()


def test_il_token_di_un_altro_tavolo_non_vale(client, db, tavolo, sessione):
    altro = RestaurantTable(restaurant_id=tavolo.restaurant_id, number=6, qr_token="altro-token")
    db.add(altro)
    db.flush()
    r = client.get(_url(tavolo), headers={"X-Table-Token": "altro-token"})
    assert r.status_code == 404


# --- modalità -----------------------------------------------------------------------------


def test_prima_persona_sceglie_la_modalita_e_vale_per_tutti(client, tavolo, sessione):
    r = client.put(_url(tavolo, "/mode"), json={"payment_mode": "ROMANA"}, headers=H)
    assert r.status_code == 200
    assert r.json()["session"]["payment_mode"] == "ROMANA"
    r = client.put(_url(tavolo, "/mode"), json={"payment_mode": "OWN"}, headers=H)
    assert r.json()["session"]["payment_mode"] == "ROMANA"


def test_modalita_con_token_errato_404(client, tavolo, sessione):
    r = client.put(
        _url(tavolo, "/mode"),
        json={"payment_mode": "OWN"},
        headers={"X-Table-Token": "no"},
    )
    assert r.status_code == 404


def test_modalita_senza_sessione_aperta_409(client, tavolo):
    r = client.put(_url(tavolo, "/mode"), json={"payment_mode": "OWN"}, headers=H)
    assert r.status_code == 409


# --- pagamenti ----------------------------------------------------------------------------


def _paga(client, tavolo, corpo, header=H):
    return client.post(_url(tavolo, "/payments"), json=corpo, headers=header)


def test_pagamento_alla_romana_del_cliente(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 2)
    client.put(_url(tavolo, "/mode"), json={"payment_mode": "ROMANA"}, headers=H)
    r = _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": "Anna"})
    assert r.status_code == 201
    assert r.json()["amount"] == "10.00"
    vista = client.get(_url(tavolo), headers=H).json()["session"]
    assert vista["paid_total"] == "10.00"
    assert vista["remaining"] == "10.00"
    assert vista["payments"][0]["customer_nickname"] == "Anna"


def test_pagamento_proprio_conto_del_cliente(client, db, tavolo, sessione, piatto):
    item = _ordina(db, sessione, piatto, 2)
    client.put(_url(tavolo, "/mode"), json={"payment_mode": "OWN"}, headers=H)
    corpo = {
        "method": "CASH",
        "customer_nickname": "Luca",
        "items": [{"order_item_id": item.id, "quantity": 1}],
    }
    r = _paga(client, tavolo, corpo)
    assert r.status_code == 201
    assert r.json()["status"] == "CASH"
    vista = client.get(_url(tavolo), headers=H).json()["session"]
    assert vista["items"][0]["paid_quantity"] == 1


def test_pagamento_senza_modalita_409(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto)
    r = _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": "Anna"})
    assert r.status_code == 409


def test_pagamento_con_token_errato_non_crea_nulla(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto)
    client.put(_url(tavolo, "/mode"), json={"payment_mode": "ROMANA"}, headers=H)
    r = _paga(
        client,
        tavolo,
        {"method": "ONLINE", "customer_nickname": "Intruso"},
        header={"X-Table-Token": "no"},
    )
    assert r.status_code == 404
    assert db.query(Payment).count() == 0


def test_pagamento_senza_sessione_aperta_409(client, tavolo):
    r = _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": "Anna"})
    assert r.status_code == 409


def test_nome_obbligatorio_422(client, tavolo, sessione):
    assert _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": ""}).status_code == 422


# --- dati per la schermata cliente ---------------------------------------------------------


def test_la_vista_include_nome_ristorante_e_categoria(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto)
    corpo = client.get(_url(tavolo), headers=H).json()
    assert corpo["restaurant_name"] == "Trattoria Test"
    assert corpo["session"]["items"][0]["category"] == "X"


def test_quota_alla_romana_sempre_disponibile_e_assente_senza_ordini(
    client, db, tavolo, sessione, piatto
):
    assert client.get(_url(tavolo), headers=H).json()["session"]["next_share"] is None
    _ordina(db, sessione, piatto, 1)  # il modo è del pagamento: la quota c'è a prescindere
    assert client.get(_url(tavolo), headers=H).json()["session"]["next_share"] == "5.00"


def test_quota_romana_con_il_resto_all_ultimo(client, db, tavolo, piatto):
    sessione = TableSession(table_id=tavolo.id, coperti=3)
    db.add(sessione)
    db.flush()
    _ordina(db, sessione, piatto, 1)  # 10.00 su 3 coperti
    client.put(_url(tavolo, "/mode"), json={"payment_mode": "ROMANA"}, headers=H)

    def quota():
        return client.get(_url(tavolo), headers=H).json()["session"]["next_share"]

    assert quota() == "3.33"
    _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": "A"})
    assert quota() == "3.33"
    _paga(client, tavolo, {"method": "ONLINE", "customer_nickname": "B"})
    assert quota() == "3.34"  # l ultimo copre la differenza di arrotondamento


def test_quota_romana_assente_senza_ordini(client, tavolo, sessione):
    client.put(_url(tavolo, "/mode"), json={"payment_mode": "ROMANA"}, headers=H)
    assert client.get(_url(tavolo), headers=H).json()["session"]["next_share"] is None


# --- dividi per X, modalità mista (intent 0005) ---------------------------------------------


def test_vista_parti_e_persone(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 4)  # 40.00, 2 coperti
    v = client.get(_url(tavolo), headers=H).json()["session"]
    assert (v["parts"], v["people_paid"], v["people_left"]) == (2, 0, 2)
    assert v["next_share"] == "20.00"


def test_quote_romana_e_split(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 4)  # 40.00
    r = client.get(_url(tavolo, "/quote?mode=ROMANA"), headers=H)
    assert r.json() == {
        "amount": "20.00",
        "parts": 2,
        "people_left": 2,
        "shares": 1,
        "extras_amount": "0.00",
    }
    r = client.get(_url(tavolo, "/quote?mode=SPLIT&parts=1"), headers=H)
    assert r.json() == {
        "amount": "40.00",
        "parts": 1,
        "people_left": 1,
        "shares": 1,
        "extras_amount": "0.00",
    }
    # sola lettura: nessuna parte salvata
    assert client.get(_url(tavolo), headers=H).json()["session"]["parts"] == 2


def test_quote_non_valide(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 4)
    assert client.get(_url(tavolo, "/quote?mode=SPLIT"), headers=H).status_code == 422
    assert client.get(_url(tavolo, "/quote?mode=SPLIT&parts=500"), headers=H).status_code == 422
    r = client.get(_url(tavolo, "/quote?mode=SPLIT&parts=3"), headers=H)  # 2 coperti
    assert (r.status_code, r.json()["detail"]) == (
        422,
        "Al tavolo siete in 2: dividi al massimo in 2 parti",
    )
    assert client.get(_url(tavolo, "/quote?mode=OWN"), headers=H).status_code == 422
    assert client.get(_url(tavolo, "/quote?mode=ROMANA")).status_code == 404  # senza token


def test_quote_senza_sessione_409(client, tavolo):
    assert client.get(_url(tavolo, "/quote?mode=ROMANA"), headers=H).status_code == 409


def test_pagamento_split_dal_cliente_aggiorna_le_parti(client, db, tavolo, sessione, piatto):
    sessione.coperti = 4  # si divide al massimo per i coperti (0008)
    db.flush()
    _ordina(db, sessione, piatto, 4)  # 40.00
    corpo = {
        "method": "ONLINE",
        "customer_nickname": "Anna",
        "mode": "SPLIT",
        "split_count": 4,
        "expected_amount": "10.00",
    }
    r = client.post(_url(tavolo, "/payments"), json=corpo, headers=H)
    assert r.status_code == 201
    assert r.json()["amount"] == "10.00"
    v = client.get(_url(tavolo), headers=H).json()["session"]
    assert (v["parts"], v["people_paid"], v["people_left"]) == (4, 1, 3)
    assert v["next_share"] == "10.00"


def test_pagamento_con_cifra_cambiata_409(client, db, tavolo, sessione, piatto):
    _ordina(db, sessione, piatto, 4)
    corpo = {
        "method": "ONLINE",
        "customer_nickname": "Anna",
        "mode": "ROMANA",
        "expected_amount": "5.00",
    }
    r = client.post(_url(tavolo, "/payments"), json=corpo, headers=H)
    assert r.status_code == 409
    assert db.query(Payment).count() == 0


def test_il_cliente_non_registra_alla_cassa(client, tavolo, sessione):
    r = client.post(
        f"/api/sessions/{sessione.id}/cashier-payments", json={"amount": "1.00"}, headers=H
    )
    assert r.status_code == 401


@pytest.mark.parametrize("modo", ["SPLIT", "AMOUNT"])
def test_modalita_del_tavolo_accetta_solo_romana_e_own(client, tavolo, sessione, modo):
    r = client.put(_url(tavolo, "/mode"), json={"payment_mode": modo}, headers=H)
    assert r.status_code == 422


# --- romana vincolante e più quote (intent 0007) -------------------------------------------


def _paga_cliente(client, tavolo, **corpo):
    corpo = {"method": "ONLINE", "customer_nickname": "Anna", **corpo}
    return client.post(_url(tavolo, "/payments"), json=corpo, headers=H)


def test_la_vista_dice_se_il_tavolo_e_alla_romana(client, db, tavolo, sessione, piatto):
    sessione.coperti = 4
    db.flush()
    item = _ordina(db, sessione, piatto, 4)
    assert client.get(_url(tavolo), headers=H).json()["session"]["romana_locked"] is False
    voci = [{"order_item_id": item.id, "quantity": 1}]
    assert _paga_cliente(client, tavolo, mode="OWN", items=voci).status_code == 201
    assert client.get(_url(tavolo), headers=H).json()["session"]["romana_locked"] is False
    assert _paga_cliente(client, tavolo, mode="ROMANA", method="CASH").status_code == 201
    assert client.get(_url(tavolo), headers=H).json()["session"]["romana_locked"] is True


def test_il_cliente_non_paga_i_suoi_piatti_dopo_la_romana(client, db, tavolo, sessione, piatto):
    item = _ordina(db, sessione, piatto, 4)
    assert _paga_cliente(client, tavolo, mode="ROMANA").status_code == 201
    voci = [{"order_item_id": item.id, "quantity": 1}]
    r = _paga_cliente(client, tavolo, mode="OWN", items=voci)
    assert r.status_code == 409
    assert r.json()["detail"].startswith("Al tavolo si paga alla romana")


def test_anteprima_di_piu_quote(client, db, tavolo, piatto):
    s = TableSession(table_id=tavolo.id, coperti=4)
    db.add(s)
    db.flush()
    _ordina(db, s, piatto, 10)  # 100.00
    r = client.get(_url(tavolo, "/quote?mode=ROMANA&shares=3"), headers=H)
    assert r.json() == {
        "amount": "75.00",
        "parts": 4,
        "people_left": 4,
        "shares": 3,
        "extras_amount": "0.00",
    }
    r = client.get(_url(tavolo, "/quote?mode=SPLIT&parts=2&shares=2"), headers=H)
    assert r.json() == {
        "amount": "100.00",
        "parts": 2,
        "people_left": 2,
        "shares": 2,
        "extras_amount": "0.00",
    }
    assert client.get(_url(tavolo, "/quote?mode=ROMANA&shares=5"), headers=H).status_code == 422
    assert client.get(_url(tavolo, "/quote?mode=ROMANA&shares=0"), headers=H).status_code == 422
    # il pagamento di 2 quote conta come 2 persone
    r = _paga_cliente(client, tavolo, mode="ROMANA", shares=2, expected_amount="50.00")
    assert (r.status_code, r.json()["people"]) == (201, 2)
    v = client.get(_url(tavolo), headers=H).json()["session"]
    assert (v["people_paid"], v["people_left"], v["next_share"]) == (2, 2, "25.00")
