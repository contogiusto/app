"""Ordini extra dopo il primo pagamento (intent 0009, ADR 0005)."""

from decimal import Decimal

import pytest

from app.models import (
    MenuItem,
    OrderItem,
    PaymentItem,
    Restaurant,
    RestaurantTable,
    SessionStatus,
    TableSession,
    UserRole,
)
from app.payments import conti


@pytest.fixture
def ristorante(db):
    r = Restaurant(name="Trattoria Test")
    db.add(r)
    db.flush()
    return r


@pytest.fixture
def waiter(auth_header):
    return auth_header(UserRole.WAITER)


@pytest.fixture
def nuova_sessione(db, ristorante):
    contatore = {"n": 0}

    def _crea(coperti=4):
        contatore["n"] += 1
        t = RestaurantTable(
            restaurant_id=ristorante.id, number=contatore["n"], qr_token=f"tok{contatore['n']}"
        )
        db.add(t)
        db.flush()
        s = TableSession(table_id=t.id, coperti=coperti)
        db.add(s)
        db.flush()
        return s

    return _crea


def _piatto(db, ristorante, nome, prezzo):
    m = MenuItem(restaurant_id=ristorante.id, name=nome, category="X", price=Decimal(prezzo))
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def pizza(db, ristorante):
    return _piatto(db, ristorante, "Pizza", "10.00")


@pytest.fixture
def caffe(db, ristorante):
    return _piatto(db, ristorante, "Caffè", "1.50")


def _ordina(client, sessione, piatto, header, quantita=1):
    r = client.post(
        f"/api/sessions/{sessione.id}/orders",
        json={"menu_item_id": piatto.id, "quantity": quantita},
        headers=header,
    )
    assert r.status_code == 201, r.text
    return r.json()


def _paga(client, sessione, header, modo, nome="Mario", **extra):
    corpo = {"method": "ONLINE", "customer_nickname": nome, "mode": modo, **extra}
    return client.post(f"/api/sessions/{sessione.id}/payments", json=corpo, headers=header)


def _cassa(client, sessione, header, **corpo):
    return client.post(f"/api/sessions/{sessione.id}/cashier-payments", json=corpo, headers=header)


def _pubblica(client, sessione, suffisso=""):
    return client.get(
        f"/api/public/tables/{sessione.table_id}{suffisso}",
        headers={"X-Table-Token": sessione.table.qr_token},
    )


def _tavolo_con_extra(client, sessione, pizza, caffe, waiter):
    """4 coperti, conto iniziale 100,00; A paga una quota; poi 2 caffè extra da 1,50."""
    _ordina(client, sessione, pizza, waiter, 10)
    assert _paga(client, sessione, waiter, "ROMANA", "A").json()["amount"] == "25.00"
    return _ordina(client, sessione, caffe, waiter, 2)


# --- conti ---------------------------------------------------------------------------------


def test_conti_separano_conto_iniziale_ed_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    assert caffe_extra["extra"] is True
    c = conti(db, s)
    assert (c.totale_iniziale, c.totale_extra) == (Decimal("100.00"), Decimal("3.00"))
    assert (c.residuo_iniziale, c.residuo_extra) == (Decimal("75.00"), Decimal("3.00"))
    assert c.residuo == Decimal("78.00")


# --- romana sul conto iniziale -------------------------------------------------------------


def test_la_quota_non_cambia_con_gli_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    r = _paga(client, s, waiter, "ROMANA", "B")
    assert (r.status_code, r.json()["amount"]) == (201, "25.00")


def test_l_ultima_quota_paga_gli_extra_rimasti(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    # A torna a pagare il suo caffè: tavolo alla romana, ma gli extra si pagano per voce.
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 1}]
    r = _paga(client, s, waiter, "OWN", "A", items=voci)
    assert (r.status_code, r.json()["amount"], r.json()["people"]) == (201, "1.50", 0)
    assert [_paga(client, s, waiter, "ROMANA", n).json()["amount"] for n in "BC"] == [
        "25.00",
        "25.00",
    ]
    r = _paga(client, s, waiter, "ROMANA", "D", expected_amount="26.50")
    assert (r.status_code, r.json()["amount"]) == (201, "26.50")
    db.refresh(s)
    assert s.status == SessionStatus.CLOSED
    # l'altro caffè risulta pagato voce per voce
    pagati = db.query(PaymentItem).filter(PaymentItem.order_item_id == caffe_extra["id"]).all()
    assert sum(p.quantity for p in pagati) == 2


def test_l_ultima_quota_con_piu_quote(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    r = _paga(client, s, waiter, "ROMANA", "B", shares=3)
    assert (r.status_code, r.json()["amount"]) == (201, "78.00")
    db.refresh(s)
    assert s.status == SessionStatus.CLOSED


def test_quota_con_i_propri_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 1}]
    r = _paga(client, s, waiter, "ROMANA", "B", items=voci, expected_amount="26.50")
    assert (r.status_code, r.json()["amount"], r.json()["people"]) == (201, "26.50", 1)
    # le persone mancanti scendono di una sola, la quota resta 25,00
    assert _paga(client, s, waiter, "ROMANA", "C").json()["amount"] == "25.00"
    # l'ultimo paga 25,00 + il caffè rimasto
    assert _paga(client, s, waiter, "ROMANA", "D").json()["amount"] == "26.50"


def test_quota_con_extra_oltre_il_disponibile(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 3}]
    assert _paga(client, s, waiter, "ROMANA", "B", items=voci).status_code == 409


def test_la_quota_include_solo_voci_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    pizze = db.query(OrderItem).filter_by(session_id=s.id, extra=False).one()
    voci = [{"order_item_id": pizze.id, "quantity": 1}]
    r = _paga(client, s, waiter, "ROMANA", "B", items=voci)
    assert r.status_code == 422
    assert "extra" in r.json()["detail"]


def test_dividi_per_con_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _ordina(client, s, pizza, waiter, 10)  # 100.00
    primo = _paga(client, s, waiter, "SPLIT", "A", split_count=2)
    assert primo.json()["amount"] == "50.00"
    _ordina(client, s, caffe, waiter, 1)
    r = _paga(client, s, waiter, "SPLIT", "B", split_count=2)
    assert (r.status_code, r.json()["amount"]) == (201, "51.50")


def test_cambio_degli_extra_prima_dell_ultima_quota(
    client, db, nuova_sessione, pizza, caffe, waiter
):
    s = nuova_sessione(2)
    _ordina(client, s, pizza, waiter, 2)  # 20.00
    _paga(client, s, waiter, "ROMANA", "A")
    _ordina(client, s, caffe, waiter, 1)
    r = _paga(client, s, waiter, "ROMANA", "B", expected_amount="10.00")
    assert (r.status_code, r.json()["detail"]) == (409, "Il conto è cambiato: ora paghi 11.50")


# --- propri piatti -------------------------------------------------------------------------


def test_own_prima_della_romana_con_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione(2)
    pizze = _ordina(client, s, pizza, waiter, 2)  # 20.00
    voci = [{"order_item_id": pizze["id"], "quantity": 1}]
    assert _paga(client, s, waiter, "OWN", "A", items=voci).json()["people"] == 1
    caffe_extra = _ordina(client, s, caffe, waiter, 1)
    voci = [
        {"order_item_id": pizze["id"], "quantity": 1},
        {"order_item_id": caffe_extra["id"], "quantity": 1},
    ]
    r = _paga(client, s, waiter, "OWN", "B", items=voci)
    assert (r.status_code, r.json()["amount"], r.json()["people"]) == (201, "11.50", 1)
    db.refresh(s)
    assert s.status == SessionStatus.CLOSED


def test_own_a_tavolo_alla_romana_solo_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    pizze = db.query(OrderItem).filter_by(session_id=s.id, extra=False).one()
    voci = [
        {"order_item_id": pizze.id, "quantity": 1},
        {"order_item_id": caffe_extra["id"], "quantity": 1},
    ]
    r = _paga(client, s, waiter, "OWN", "B", items=voci)
    assert r.status_code == 409
    assert r.json()["detail"].startswith("Al tavolo si paga alla romana")


def test_conto_iniziale_pagato_restano_gli_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione(2)
    pizze = _ordina(client, s, pizza, waiter, 2)  # 20.00
    voci = [{"order_item_id": pizze["id"], "quantity": 1}]
    _paga(client, s, waiter, "OWN", "A", items=voci)
    caffe_extra = _ordina(client, s, caffe, waiter, 1)
    _paga(client, s, waiter, "OWN", "B", items=voci)  # conto iniziale pagato
    db.refresh(s)
    assert s.status == SessionStatus.OPEN
    r = _paga(client, s, waiter, "ROMANA", "C")
    assert r.status_code == 409
    assert "restano solo gli extra" in r.json()["detail"]
    v = _pubblica(client, s).json()["session"]
    assert (v["next_share"], v["extras_remaining"]) == (None, "1.50")
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 1}]
    assert _paga(client, s, waiter, "OWN", "C", items=voci).status_code == 201
    db.refresh(s)
    assert s.status == SessionStatus.CLOSED


# --- cassa ---------------------------------------------------------------------------------


def test_cassa_extra_per_voce_senza_persone(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 2}]
    r = _cassa(client, s, waiter, items=voci, people=1)
    assert (r.status_code, r.json()["amount"], r.json()["people"]) == (201, "3.00", 0)
    v = _pubblica(client, s).json()["session"]
    assert (v["people_left"], v["next_share"]) == (3, "25.00")


def test_cassa_importo_libero_solo_sul_conto_iniziale(
    client, db, nuova_sessione, pizza, caffe, waiter
):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    r = _cassa(client, s, waiter, amount="76.00", people=3)
    assert r.status_code == 409
    assert "75.00" in r.json()["detail"]
    assert _cassa(client, s, waiter, amount="75.00", people=3).status_code == 201
    db.refresh(s)
    assert s.status == SessionStatus.OPEN  # restano i caffè


def test_cassa_persone_zero_solo_con_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _ordina(client, s, pizza, waiter, 4)
    assert _cassa(client, s, waiter, amount="10.00", people=0).status_code == 422


def test_cassa_soli_extra_ignora_le_persone(client, db, nuova_sessione, pizza, caffe, waiter):
    """Con soli extra il numero di persone si ignora, anche se supera quelle mancanti."""
    s = nuova_sessione()
    caffe_extra = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    voci = [{"order_item_id": caffe_extra["id"], "quantity": 1}]
    r = _cassa(client, s, waiter, items=voci, people=9)
    assert (r.status_code, r.json()["people"]) == (201, 0)


def test_cassa_per_piatti_non_supera_il_conto_iniziale(
    client, db, nuova_sessione, pizza, caffe, waiter
):
    """Le quote non registrano piatti: senza questo limite la cassa incasserebbe pizze già
    coperte dalle quote e gli extra non si potrebbero più pagare."""
    s = nuova_sessione()
    pizze = _ordina(client, s, pizza, waiter, 10)
    for nome in ("A", "B", "C"):
        assert _paga(client, s, waiter, "ROMANA", nome).status_code == 201  # 75,00
    caffe_extra = _ordina(client, s, caffe, waiter, 2)
    oltre = [{"order_item_id": pizze["id"], "quantity": 3}]  # 30,00 > 25,00
    r = _cassa(client, s, waiter, items=oltre, people=1)
    assert r.status_code == 409
    assert "25.00" in r.json()["detail"]
    # due pizze e i caffè stanno nel residuo: 20,00 + 3,00
    voci = [
        {"order_item_id": pizze["id"], "quantity": 2},
        {"order_item_id": caffe_extra["id"], "quantity": 2},
    ]
    assert _cassa(client, s, waiter, items=voci, people=1).status_code == 201
    c = conti(db, s)
    assert (c.residuo_iniziale, c.residuo_extra) == (Decimal("5.00"), Decimal("0.00"))


def test_own_non_supera_il_conto_iniziale(client, db, nuova_sessione, pizza, caffe, waiter):
    """Dopo un importo libero alla cassa i piatti restano "liberi": OWN non deve pagarli due
    volte sul conto iniziale."""
    s = nuova_sessione()
    pizze = _ordina(client, s, pizza, waiter, 4)  # 40,00
    assert _cassa(client, s, waiter, amount="30.00", people=1).status_code == 201
    _ordina(client, s, caffe, waiter, 2)  # extra: 3,00
    voci = [{"order_item_id": pizze["id"], "quantity": 2}]  # 20,00 > 10,00
    r = _paga(client, s, waiter, "OWN", items=voci)
    assert r.status_code == 409
    assert "10.00" in r.json()["detail"]


# --- vista pubblica e anteprima ------------------------------------------------------------


def test_vista_pubblica_con_extra(client, db, nuova_sessione, pizza, caffe, waiter):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    v = _pubblica(client, s).json()["session"]
    assert [i["extra"] for i in v["items"]] == [False, True]
    assert (v["total"], v["initial_total"], v["extras_total"], v["extras_remaining"]) == (
        "103.00",
        "100.00",
        "3.00",
        "3.00",
    )
    assert v["next_share"] == "25.00"
    assert [p["people"] for p in v["payments"]] == [1]


def test_anteprima_dell_ultima_quota_dice_gli_extra(
    client, db, nuova_sessione, pizza, caffe, waiter
):
    s = nuova_sessione()
    _tavolo_con_extra(client, s, pizza, caffe, waiter)
    r = _pubblica(client, s, "/quote?mode=ROMANA&shares=1").json()
    assert (r["amount"], r["extras_amount"]) == ("25.00", "0.00")
    r = _pubblica(client, s, "/quote?mode=ROMANA&shares=3").json()
    assert (r["amount"], r["extras_amount"]) == ("78.00", "3.00")
    for n in "BC":
        _paga(client, s, waiter, "ROMANA", n)
    v = _pubblica(client, s).json()["session"]
    assert v["next_share"] == "28.00"


# --- piatti coperti da ogni pagamento (0012) ------------------------------------------------

PIZZA = {"name": "Pizza", "unit_price": "10.00", "extra": False}
CAFFE = {"name": "Caffè", "unit_price": "1.50", "extra": True}


def _elenco(client, sessione, header):
    r = client.get(f"/api/sessions/{sessione.id}/payments", headers=header)
    assert r.status_code == 200
    return r.json()["items"]


def test_propri_piatti_al_prezzo_dell_ordine(
    client,
    db,
    nuova_sessione,
    pizza,
    waiter,
):
    s = nuova_sessione()
    riga = _ordina(client, s, pizza, waiter, 4)
    pizza.price = Decimal("12.00")
    db.flush()
    r = client.post(
        f"/api/public/tables/{s.table_id}/payments",
        json={
            "method": "CASH",
            "customer_nickname": "Anna",
            "mode": "OWN",
            "items": [{"order_item_id": riga["id"], "quantity": 2}],
        },
        headers={"X-Table-Token": s.table.qr_token},
    )
    assert r.status_code == 201
    assert r.json()["items"] == [{**PIZZA, "quantity": 2}]
    assert r.json()["amount"] == "20.00"
    assert _elenco(client, s, waiter)[0]["items"] == [{**PIZZA, "quantity": 2}]
    # Anche la conferma dei contanti risponde con i piatti.
    r = client.put(f"/api/payments/{r.json()['id']}/confirm", headers=waiter)
    assert (r.json()["status"], r.json()["items"]) == ("COMPLETED", [{**PIZZA, "quantity": 2}])


def test_la_vista_pubblica_non_dice_i_piatti_degli_altri(
    client,
    nuova_sessione,
    pizza,
    waiter,
):
    s = nuova_sessione()
    riga = _ordina(client, s, pizza, waiter, 4)
    voci = [{"order_item_id": riga["id"], "quantity": 1}]
    assert _paga(client, s, waiter, "OWN", items=voci).status_code == 201
    pagamento = _pubblica(client, s).json()["session"]["payments"][0]
    assert "items" not in pagamento


def test_quota_ed_extra_e_ultima_quota(
    client,
    nuova_sessione,
    pizza,
    caffe,
    waiter,
):
    s = nuova_sessione()
    riga = _tavolo_con_extra(client, s, pizza, caffe, waiter)
    voci = [{"order_item_id": riga["id"], "quantity": 1}]
    assert _paga(client, s, waiter, "ROMANA", "B", items=voci).json()["items"] == [
        {**CAFFE, "quantity": 1}
    ]
    ultima = _paga(client, s, waiter, "ROMANA", "C", shares=2).json()
    assert ultima["items"] == [{**CAFFE, "quantity": 1}]
    # A sessione chiusa l'elenco resta; la quota semplice di A non ha piatti.
    assert [[i["quantity"] for i in p["items"]] for p in _elenco(client, s, waiter)] == [
        [],
        [1],
        [1],
    ]


def test_cassa_a_piatti_e_a_importo(
    client,
    nuova_sessione,
    pizza,
    waiter,
):
    s = nuova_sessione()
    riga = _ordina(client, s, pizza, waiter, 4)
    piatti = _cassa(client, s, waiter, items=[{"order_item_id": riga["id"], "quantity": 3}])
    assert piatti.json()["items"] == [{**PIZZA, "quantity": 3}]
    assert piatti.json()["recorded_by_username"]
    libero = _cassa(client, s, waiter, amount="5.00")
    assert libero.json()["items"] == []
