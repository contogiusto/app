from decimal import Decimal

import pytest

from app.models import (
    MenuItem,
    OrderItem,
    Restaurant,
    RestaurantTable,
    SessionStatus,
    TableSession,
    UserRole,
)
from app.payments import importo_quote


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

    def _crea(coperti=3):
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


@pytest.fixture
def sessione(nuova_sessione):
    return nuova_sessione(3)


@pytest.fixture
def piatto(db, ristorante):
    m = MenuItem(restaurant_id=ristorante.id, name="Piatto", category="X", price=Decimal("10.00"))
    db.add(m)
    db.flush()
    return m


def _ordina(db, sessione, piatto, quantita=1, prezzo="10.00"):
    item = OrderItem(
        session_id=sessione.id,
        menu_item_id=piatto.id,
        quantity=quantita,
        unit_price=Decimal(prezzo),
    )
    db.add(item)
    db.flush()
    return item


def _modalita(client, sessione, modo, header):
    return client.put(
        f"/api/sessions/{sessione.id}/mode", json={"payment_mode": modo}, headers=header
    )


def _paga(client, sessione, header, metodo="ONLINE", nome="Mario", voci=None):
    corpo = {"method": metodo, "customer_nickname": nome}
    if voci is not None:
        corpo["items"] = voci
    return client.post(f"/api/sessions/{sessione.id}/payments", json=corpo, headers=header)


def _stato(client, sessione, header):
    return client.get(f"/api/sessions/{sessione.id}", headers=header).json()["status"]


# --- modalità del tavolo -------------------------------------------------------------------


def test_imposta_modalita(client, sessione, waiter):
    r = _modalita(client, sessione, "ROMANA", waiter)
    assert r.status_code == 200
    assert r.json()["payment_mode"] == "ROMANA"


def test_modalita_idempotente_vince_la_prima(client, sessione, waiter):
    _modalita(client, sessione, "ROMANA", waiter)
    r = _modalita(client, sessione, "OWN", waiter)
    assert r.status_code == 200
    assert r.json()["payment_mode"] == "ROMANA"


def test_modalita_richiede_staff_e_sessione_valida(client, db, sessione, waiter):
    assert (
        client.put(f"/api/sessions/{sessione.id}/mode", json={"payment_mode": "OWN"}).status_code
        == 401
    )
    assert _modalita(client, TableSession(id=999999), "OWN", waiter).status_code == 404
    sessione.status = SessionStatus.CLOSED
    db.flush()
    assert _modalita(client, sessione, "OWN", waiter).status_code == 409


def test_modalita_non_valida_422(client, sessione, waiter):
    assert _modalita(client, sessione, "ALTRO", waiter).status_code == 422


# --- alla romana ---------------------------------------------------------------------------


def test_pagamento_senza_modalita_409(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    assert _paga(client, sessione, waiter).status_code == 409


def test_romana_senza_ordini_409(client, sessione, waiter):
    _modalita(client, sessione, "ROMANA", waiter)
    assert _paga(client, sessione, waiter).status_code == 409


def test_romana_divide_per_coperti_e_chiude(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)  # 30.00 su 3 coperti
    _modalita(client, sessione, "ROMANA", waiter)
    importi = []
    for nome in ("A", "B", "C"):
        assert _stato(client, sessione, waiter) == "OPEN"
        r = _paga(client, sessione, waiter, nome=nome)
        assert r.status_code == 201
        importi.append(r.json()["amount"])
    assert importi == ["10.00", "10.00", "10.00"]
    assert _stato(client, sessione, waiter) == "CLOSED"


def test_romana_il_resto_va_all_ultimo(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 1)  # 10.00 su 3 coperti
    _modalita(client, sessione, "ROMANA", waiter)
    importi = [_paga(client, sessione, waiter, nome=n).json()["amount"] for n in "ABC"]
    assert importi == ["3.33", "3.33", "3.34"]
    assert sum(Decimal(i) for i in importi) == Decimal("10.00")


def test_romana_dopo_la_chiusura_409(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(1)
    _ordina(db, s, piatto)
    _modalita(client, s, "ROMANA", waiter)
    assert _paga(client, s, waiter).status_code == 201
    assert _paga(client, s, waiter).status_code == 409


def test_romana_quota_sotto_il_centesimo_paga_il_residuo(
    client, db, nuova_sessione, piatto, waiter
):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 1, prezzo="0.03")  # 0.03 / 4 = 0.00: nessuno resta bloccato
    _modalita(client, s, "ROMANA", waiter)
    r = _paga(client, s, waiter)
    assert r.status_code == 201
    assert r.json()["amount"] == "0.03"
    assert _stato(client, s, waiter) == "CLOSED"


def test_metodo_online_completato_cassa_in_attesa(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)
    _modalita(client, sessione, "ROMANA", waiter)
    assert _paga(client, sessione, waiter, "ONLINE").json()["status"] == "COMPLETED"
    assert _paga(client, sessione, waiter, "CASH").json()["status"] == "CASH"


def test_pagamento_richiede_staff_e_nome(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    _modalita(client, sessione, "ROMANA", waiter)
    r = client.post(
        f"/api/sessions/{sessione.id}/payments",
        json={"method": "CASH", "customer_nickname": "A"},
    )
    assert r.status_code == 401
    assert _paga(client, sessione, waiter, nome="").status_code == 422


# --- proprio conto -------------------------------------------------------------------------


def test_own_richiede_voci(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    _modalita(client, sessione, "OWN", waiter)
    assert _paga(client, sessione, waiter).status_code == 422
    assert _paga(client, sessione, waiter, voci=[]).status_code == 422


def test_own_importo_somma_delle_voci(client, db, sessione, piatto, waiter):
    a = _ordina(db, sessione, piatto, 2, prezzo="10.00")
    b = _ordina(db, sessione, piatto, 1, prezzo="4.50")
    _ordina(db, sessione, piatto, 1)  # resta da pagare a qualcun altro
    _modalita(client, sessione, "OWN", waiter)
    voci = [{"order_item_id": a.id, "quantity": 1}, {"order_item_id": b.id, "quantity": 1}]
    r = _paga(client, sessione, waiter, voci=voci)
    assert r.status_code == 201
    assert r.json()["amount"] == "14.50"
    assert _stato(client, sessione, waiter) == "OPEN"


def test_own_quantita_parziale_e_residuo(client, db, sessione, piatto, waiter):
    item = _ordina(db, sessione, piatto, 2)
    _modalita(client, sessione, "OWN", waiter)
    uno = [{"order_item_id": item.id, "quantity": 1}]
    assert _paga(client, sessione, waiter, voci=uno).status_code == 201
    assert _paga(client, sessione, waiter, voci=uno, nome="B").status_code == 201
    assert _paga(client, sessione, waiter, voci=uno, nome="C").status_code in (404, 409)


def test_own_quantita_oltre_il_residuo_409(client, db, sessione, piatto, waiter):
    item = _ordina(db, sessione, piatto, 1)
    _modalita(client, sessione, "OWN", waiter)
    voci = [{"order_item_id": item.id, "quantity": 2}]
    assert _paga(client, sessione, waiter, voci=voci).status_code == 409


def test_own_chiude_quando_tutto_e_coperto(client, db, sessione, piatto, waiter):
    a = _ordina(db, sessione, piatto, 1)
    b = _ordina(db, sessione, piatto, 1)
    _modalita(client, sessione, "OWN", waiter)
    _paga(client, sessione, waiter, voci=[{"order_item_id": a.id, "quantity": 1}])
    assert _stato(client, sessione, waiter) == "OPEN"
    _paga(client, sessione, waiter, "CASH", "B", [{"order_item_id": b.id, "quantity": 1}])
    assert _stato(client, sessione, waiter) == "CLOSED"


def test_own_voce_di_un_altra_sessione_404(client, db, sessione, nuova_sessione, piatto, waiter):
    altra = nuova_sessione(2)
    estranea = _ordina(db, altra, piatto)
    _ordina(db, sessione, piatto)
    _modalita(client, sessione, "OWN", waiter)
    voci = [{"order_item_id": estranea.id, "quantity": 1}]
    assert _paga(client, sessione, waiter, voci=voci).status_code == 404


def test_own_quantita_non_valida_422(client, db, sessione, piatto, waiter):
    item = _ordina(db, sessione, piatto)
    _modalita(client, sessione, "OWN", waiter)
    voci = [{"order_item_id": item.id, "quantity": 0}]
    assert _paga(client, sessione, waiter, voci=voci).status_code == 422


# --- elenco, conferma contanti, chiusura forzata -------------------------------------------


def test_elenco_pagamenti_con_incassato_e_residuo(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)
    _modalita(client, sessione, "ROMANA", waiter)
    _paga(client, sessione, waiter)
    body = client.get(f"/api/sessions/{sessione.id}/payments", headers=waiter).json()
    assert len(body["items"]) == 1
    assert body["paid_total"] == "10.00"
    assert body["remaining"] == "20.00"
    assert client.get(f"/api/sessions/{sessione.id}/payments").status_code == 401


def test_conferma_contanti(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)
    _modalita(client, sessione, "ROMANA", waiter)
    pagamento = _paga(client, sessione, waiter, "CASH").json()
    r = client.put(f"/api/payments/{pagamento['id']}/confirm", headers=waiter)
    assert r.status_code == 200
    assert r.json()["status"] == "COMPLETED"


def test_conferma_solo_pagamenti_in_attesa_cassa(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)
    _modalita(client, sessione, "ROMANA", waiter)
    online = _paga(client, sessione, waiter, "ONLINE").json()
    assert client.put(f"/api/payments/{online['id']}/confirm", headers=waiter).status_code == 409
    assert client.put("/api/payments/999999/confirm", headers=waiter).status_code == 404
    assert client.put(f"/api/payments/{online['id']}/confirm").status_code == 401


def test_chiusura_forzata(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    r = client.post(f"/api/sessions/{sessione.id}/close", headers=waiter)
    assert r.status_code == 200
    assert r.json()["status"] == "CLOSED"
    db.refresh(sessione)
    assert sessione.closed_at is not None
    assert client.post(f"/api/sessions/{sessione.id}/close", headers=waiter).status_code == 409


def test_chiusura_forzata_richiede_staff_e_sessione(client, sessione, waiter):
    assert client.post(f"/api/sessions/{sessione.id}/close").status_code == 401
    assert client.post("/api/sessions/999999/close", headers=waiter).status_code == 404


# --- modo per pagamento: dividi per X, modalità mista (intent 0005) -----------------------------


def _paga_modo(client, sessione, header, modo, nome="Mario", metodo="ONLINE", **extra):
    corpo = {"method": metodo, "customer_nickname": nome, "mode": modo, **extra}
    return client.post(f"/api/sessions/{sessione.id}/payments", json=corpo, headers=header)


def test_modo_nel_pagamento_senza_modalita_del_tavolo(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)
    r = _paga_modo(client, sessione, waiter, "ROMANA")
    assert r.status_code == 201
    assert r.json()["mode"] == "ROMANA"
    assert r.json()["amount"] == "10.00"


def test_scenario_misto_quattro_coperti(client, db, nuova_sessione, piatto, waiter):
    # I propri piatti si pagano prima della romana (ADR 0004).
    s = nuova_sessione(4)
    piatto_a = _ordina(db, s, piatto, 3, prezzo="10.00")  # 30
    _ordina(db, s, piatto, 7, prezzo="10.00")  # +70 = 100
    voci = [{"order_item_id": piatto_a.id, "quantity": 3}]
    assert _paga_modo(client, s, waiter, "OWN", items=voci).json()["amount"] == "30.00"
    # residuo 70, persone mancanti 4 - 1 = 3
    importi = [_paga_modo(client, s, waiter, "ROMANA").json()["amount"] for _ in "ABC"]
    assert importi == ["23.33", "23.33", "23.34"]  # l'ultimo copre il resto
    assert _stato(client, s, waiter) == "CLOSED"


def test_dividi_per_x_diverso_dai_coperti(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(10)
    _ordina(db, s, piatto, 10)  # 100.00
    primo = _paga_modo(client, s, waiter, "SPLIT", split_count=2)
    assert primo.json()["amount"] == "50.00"
    assert _stato(client, s, waiter) == "OPEN"
    secondo = _paga_modo(client, s, waiter, "ROMANA")  # le parti restano 2
    assert secondo.json()["amount"] == "50.00"
    assert _stato(client, s, waiter) == "CLOSED"


def test_dividi_per_x_il_resto_va_all_ultimo(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(10)
    _ordina(db, s, piatto, 1)  # 10.00 in 3 parti
    importi = [
        _paga_modo(client, s, waiter, "SPLIT", split_count=3).json()["amount"] for _ in "ABC"
    ]
    assert importi == ["3.33", "3.33", "3.34"]


def test_dividi_per_x_non_valido(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 4)
    assert _paga_modo(client, s, waiter, "SPLIT").status_code == 422  # manca X
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=0)
    assert (r.status_code, r.json()["detail"]) == (422, "Il conto si divide in almeno 1 parte")
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=-3)
    assert r.status_code == 422
    assert "almeno 1 parte" in r.json()["detail"]
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=5)  # 4 coperti
    assert (r.status_code, r.json()["detail"]) == (
        422,
        "Al tavolo siete in 4: dividi al massimo in 4 parti",
    )
    _paga_modo(client, s, waiter, "SPLIT", split_count=3)
    # diviso in 3: ogni altro numero è il 409 del vincolo (ADR 0004)
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=1)
    assert r.status_code == 409
    assert "3 parti" in r.json()["detail"]


def test_dividi_per_x_oltre_chi_ha_gia_pagato(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 4)  # 40.00
    # chi ha pagato alla cassa conta: le parti devono essere di più
    assert _cassa(client, s, waiter, amount="10.00", people=2).status_code == 201
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=2)
    assert r.status_code == 422
    assert "già pagato 2" in r.json()["detail"]


def test_dividi_per_i_coperti_e_accettato(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 4)  # 40.00
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=4)
    assert (r.status_code, r.json()["amount"]) == (201, "10.00")


def test_parti_gia_in_vigore_oltre_i_coperti_restano_valide(
    client, db, nuova_sessione, piatto, waiter
):
    # Tavolo diviso prima del tetto ai coperti (0008): si finisce di pagare con le stesse parti.
    s = nuova_sessione(2)
    _ordina(db, s, piatto, 4)  # 40.00
    s.parts = 4
    db.flush()
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=4)
    assert (r.status_code, r.json()["amount"]) == (201, "10.00")
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=3)
    assert r.status_code == 409


def test_dividi_per_i_coperti_e_accettato(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 4)  # 40.00
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=4)
    assert (r.status_code, r.json()["amount"]) == (201, "10.00")


def test_parti_gia_in_vigore_oltre_i_coperti_restano_valide(
    client, db, nuova_sessione, piatto, waiter
):
    # Tavolo diviso prima del tetto ai coperti (0008): si finisce di pagare con le stesse parti.
    s = nuova_sessione(2)
    _ordina(db, s, piatto, 4)  # 40.00
    s.parts = 4
    db.flush()
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=4)
    assert (r.status_code, r.json()["amount"]) == (201, "10.00")
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=3)
    assert r.status_code == 422


def test_own_non_supera_il_residuo(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(2)
    item = _ordina(db, s, piatto, 2)  # 20.00
    _cassa(client, s, waiter, amount="15.00")  # residuo 5.00
    voci = [{"order_item_id": item.id, "quantity": 2}]
    r = _paga_modo(client, s, waiter, "OWN", items=voci)
    assert r.status_code == 409
    assert "residuo" in r.json()["detail"]


def test_expected_amount_diverso_409_e_giusto_passa(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)  # quota 10.00
    r = _paga_modo(client, sessione, waiter, "ROMANA", expected_amount="9.00")
    assert r.status_code == 409
    assert "ora paghi 10.00" in r.json()["detail"]
    ok = _paga_modo(client, sessione, waiter, "ROMANA", expected_amount="10.00")
    assert ok.status_code == 201


def test_importo_libero_non_si_paga_da_qui(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    assert _paga_modo(client, sessione, waiter, "AMOUNT").status_code == 422


def test_conto_coperto_non_si_paga_di_nuovo(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(1)
    _ordina(db, s, piatto)
    assert _paga_modo(client, s, waiter, "ROMANA").status_code == 201
    assert _paga_modo(client, s, waiter, "ROMANA").status_code == 409


def test_somma_dei_pagamenti_sempre_uguale_al_totale(client, db, nuova_sessione, piatto, waiter):
    for coperti, prezzo, x in [(3, "100.01", 3), (7, "99.99", 7), (6, "0.07", 4), (10, "5.55", 2)]:
        s = nuova_sessione(coperti)
        _ordina(db, s, piatto, 1, prezzo=prezzo)
        pagati = []
        while _stato(client, s, waiter) == "OPEN":
            r = _paga_modo(client, s, waiter, "SPLIT", split_count=x)
            if r.status_code != 201:  # più persone di X: chi resta paga il residuo
                r = _paga_modo(client, s, waiter, "ROMANA")
            assert r.status_code == 201, r.text
            pagati.append(Decimal(r.json()["amount"]))
        assert sum(pagati) == Decimal(prezzo)


# --- cassa: pagamento registrato dal cameriere ---------------------------------------------


def _cassa(client, sessione, header, **corpo):
    return client.post(f"/api/sessions/{sessione.id}/cashier-payments", json=corpo, headers=header)


def test_cassa_importo_libero(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto, 3)  # 30.00
    r = _cassa(client, sessione, waiter, amount="12.50")
    assert r.status_code == 201
    body = r.json()
    assert body["amount"] == "12.50"
    assert body["mode"] == "AMOUNT"
    assert body["method"] == "CASH"
    assert body["status"] == "COMPLETED"  # già confermato
    assert body["customer_nickname"] == "Cliente alla cassa"
    assert body["recorded_by_username"]
    elenco = client.get(f"/api/sessions/{sessione.id}/payments", headers=waiter).json()
    assert elenco["remaining"] == "17.50"
    assert elenco["items"][0]["recorded_by_username"] == body["recorded_by_username"]


def test_cassa_a_voci(client, db, sessione, piatto, waiter):
    a = _ordina(db, sessione, piatto, 2)
    _ordina(db, sessione, piatto, 1)
    r = _cassa(client, sessione, waiter, items=[{"order_item_id": a.id, "quantity": 2}])
    assert r.status_code == 201
    assert r.json()["amount"] == "20.00"
    assert r.json()["mode"] == "OWN"


def test_cassa_non_supera_il_residuo_e_chiude(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(2)
    _ordina(db, s, piatto, 1)
    assert _cassa(client, s, waiter, amount="10.01").status_code == 409
    assert _cassa(client, s, waiter, amount="10.00").status_code == 201
    assert _stato(client, s, waiter) == "CLOSED"
    assert _cassa(client, s, waiter, amount="1.00").status_code == 409


def test_cassa_voci_oppure_importo(client, db, sessione, piatto, waiter):
    a = _ordina(db, sessione, piatto)
    assert _cassa(client, sessione, waiter).status_code == 422
    voci = [{"order_item_id": a.id, "quantity": 1}]
    assert _cassa(client, sessione, waiter, amount="1.00", items=voci).status_code == 422
    assert _cassa(client, sessione, waiter, amount="0").status_code == 422
    assert _cassa(client, sessione, waiter, amount="-3").status_code == 422


def test_cassa_persone_contano_nelle_quote(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 10)  # 100.00
    _cassa(client, s, waiter, amount="50.00", people=2)  # 2 persone al banco
    r = _paga_modo(client, s, waiter, "ROMANA")  # residuo 50 / 2 mancanti
    assert r.json()["amount"] == "25.00"


def test_cassa_richiede_staff(client, db, sessione, piatto):
    _ordina(db, sessione, piatto)
    r = client.post(f"/api/sessions/{sessione.id}/cashier-payments", json={"amount": "1.00"})
    assert r.status_code == 401


def test_cassa_sessione_chiusa_o_inesistente(client, db, sessione, piatto, waiter):
    _ordina(db, sessione, piatto)
    sessione.status = SessionStatus.CLOSED
    db.flush()
    assert _cassa(client, sessione, waiter, amount="1.00").status_code == 409
    assert _cassa(client, TableSession(id=999999), waiter, amount="1.00").status_code == 404


def test_cassa_persone_non_oltre_quelle_che_mancano(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 10)
    r = _cassa(client, s, waiter, amount="10.00", people=5)
    assert r.status_code == 422
    assert "Mancano 4 persone" in r.json()["detail"]
    assert _cassa(client, s, waiter, amount="10.00", people=4).status_code == 201
    # ora ne manca una sola
    r = _cassa(client, s, waiter, amount="10.00", people=2)
    assert r.status_code == 422
    assert "Manca 1 persona" in r.json()["detail"]
    assert _cassa(client, s, waiter, amount="10.00", people=1).status_code == 201


# --- romana vincolante e più quote (intent 0007, ADR 0004) ---------------------------------


@pytest.mark.parametrize("primo", [{"mode": "ROMANA"}, {"mode": "SPLIT", "split_count": 3}])
def test_dopo_la_romana_niente_propri_piatti(client, db, nuova_sessione, piatto, waiter, primo):
    s = nuova_sessione(4)
    item = _ordina(db, s, piatto, 4)
    modo = primo.pop("mode")
    assert _paga_modo(client, s, waiter, modo, metodo="CASH", **primo).status_code == 201
    r = _paga_modo(client, s, waiter, "OWN", items=[{"order_item_id": item.id, "quantity": 1}])
    assert r.status_code == 409
    assert "alla romana" in r.json()["detail"]


def test_propri_piatti_prima_della_romana_valgono(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(3)
    item = _ordina(db, s, piatto, 3)  # 30.00
    voci = [{"order_item_id": item.id, "quantity": 1}]
    assert _paga_modo(client, s, waiter, "OWN", items=voci).status_code == 201
    assert _paga_modo(client, s, waiter, "ROMANA").json()["amount"] == "10.00"  # 20 / 2
    elenco = client.get(f"/api/sessions/{s.id}/payments", headers=waiter).json()
    assert [p["mode"] for p in elenco["items"]] == ["OWN", "ROMANA"]


def test_dopo_la_romana_le_parti_non_cambiano(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(10)
    _ordina(db, s, piatto, 10)  # 100.00
    assert _paga_modo(client, s, waiter, "SPLIT", split_count=4).json()["amount"] == "25.00"
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=2)
    assert r.status_code == 409
    assert "4 parti" in r.json()["detail"]
    # stesso numero di parti: è la stessa quota
    assert _paga_modo(client, s, waiter, "SPLIT", split_count=4).json()["amount"] == "25.00"


def test_dopo_la_romana_niente_split_diverso(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 4)
    assert _paga_modo(client, s, waiter, "ROMANA").status_code == 201
    assert _paga_modo(client, s, waiter, "SPLIT", split_count=2).status_code == 409
    # oltre i coperti vale lo stesso 409 del vincolo, non il 422 sui coperti
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=6)
    assert r.status_code == 409
    assert "4 parti" in r.json()["detail"]
    assert _paga_modo(client, s, waiter, "SPLIT", split_count=4).status_code == 201


def test_la_cassa_resta_libera_dopo_la_romana(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    item = _ordina(db, s, piatto, 4)  # 40.00
    assert _paga_modo(client, s, waiter, "ROMANA").status_code == 201
    voci = [{"order_item_id": item.id, "quantity": 1}]
    assert _cassa(client, s, waiter, items=voci).status_code == 201
    assert _cassa(client, s, waiter, amount="5.00").status_code == 201


def test_piu_quote_alla_romana(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 10)  # 100.00
    a = _paga_modo(client, s, waiter, "ROMANA", shares=2)
    assert (a.status_code, a.json()["amount"], a.json()["people"]) == (201, "50.00", 2)
    assert _paga_modo(client, s, waiter, "ROMANA").json()["amount"] == "25.00"
    assert _paga_modo(client, s, waiter, "ROMANA").json()["amount"] == "25.00"
    assert _stato(client, s, waiter) == "CLOSED"


def test_piu_quote_l_ultima_copre_il_resto(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(3)
    _ordina(db, s, piatto, 1)  # 10.00
    assert _paga_modo(client, s, waiter, "ROMANA", shares=2).json()["amount"] == "6.66"
    assert _paga_modo(client, s, waiter, "ROMANA").json()["amount"] == "3.34"
    assert _stato(client, s, waiter) == "CLOSED"


def test_tutte_le_quote_mancanti_pagano_il_residuo(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(3)
    _ordina(db, s, piatto, 1)  # 10.00
    assert _paga_modo(client, s, waiter, "ROMANA", shares=3).json()["amount"] == "10.00"
    assert _stato(client, s, waiter) == "CLOSED"


def test_piu_quote_con_dividi_per_x(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(10)
    _ordina(db, s, piatto, 9)  # 90.00
    r = _paga_modo(client, s, waiter, "SPLIT", split_count=3, shares=2)
    assert (r.json()["amount"], r.json()["people"]) == ("60.00", 2)
    assert _paga_modo(client, s, waiter, "ROMANA").json()["amount"] == "30.00"
    assert _stato(client, s, waiter) == "CLOSED"


def test_quote_non_valide_422(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    item = _ordina(db, s, piatto, 4)
    for quote in (0, -1, 5):
        r = _paga_modo(client, s, waiter, "ROMANA", shares=quote)
        assert r.status_code == 422, quote
    assert "da 1 a 4 quote" in _paga_modo(client, s, waiter, "ROMANA", shares=5).json()["detail"]
    voci = [{"order_item_id": item.id, "quantity": 1}]
    assert _paga_modo(client, s, waiter, "OWN", items=voci, shares=2).status_code == 422
    assert _paga_modo(client, s, waiter, "SPLIT", split_count=2, shares=3).status_code == 422


def test_piu_quote_e_cifra_attesa(client, db, nuova_sessione, piatto, waiter):
    s = nuova_sessione(4)
    _ordina(db, s, piatto, 10)
    r = _paga_modo(client, s, waiter, "ROMANA", shares=2, expected_amount="25.00")
    assert r.status_code == 409
    assert "ora paghi 50.00" in r.json()["detail"]
    ok = _paga_modo(client, s, waiter, "ROMANA", shares=2, expected_amount="50.00")
    assert ok.status_code == 201


@pytest.mark.parametrize(
    ("residuo", "mancanti", "quote", "atteso"),
    [
        ("100.00", 4, 1, "25.00"),
        ("100.00", 4, 2, "50.00"),
        ("10.00", 3, 2, "6.66"),
        ("10.00", 3, 3, "10.00"),
        ("10.00", 3, 5, "10.00"),
        ("0.02", 3, 1, "0.02"),  # quota sotto il centesimo: si paga il residuo
        ("0.02", 3, 2, "0.02"),
    ],
)
def test_importo_quote(residuo, mancanti, quote, atteso):
    assert importo_quote(Decimal(residuo), mancanti, quote) == Decimal(atteso)
