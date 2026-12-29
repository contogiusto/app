"""Richieste parallele vere: connessioni separate e dati committati, non la sessione di test.

A fine test le tabelle vengono svuotate: gli altri test contano le righe e non devono vedere
nulla di questi.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app
from app.models import (
    MenuItem,
    OrderItem,
    Payment,
    Restaurant,
    RestaurantTable,
    SessionStatus,
    TableSession,
)

TOKEN = "token-concorrenza"
H = {"X-Table-Token": TOKEN}
TABELLE = (
    "payment_item, payment, order_item, table_session, restaurant_table, room, menu_item, "
    "restaurant, rate_limit_counter"
)


@pytest.fixture
def dati_committati(engine):
    def _svuota():
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {TABELLE} RESTART IDENTITY CASCADE"))

    _svuota()

    def _crea(coperti: int, quantita: int, prezzo: str = "10.00"):
        with SessionLocal() as db:
            r = Restaurant(name="Concorrenza")
            db.add(r)
            db.flush()
            tavolo = RestaurantTable(restaurant_id=r.id, number=1, qr_token=TOKEN)
            piatto = MenuItem(restaurant_id=r.id, name="Pizza", category="X", price=Decimal(prezzo))
            db.add_all([tavolo, piatto])
            db.flush()
            sessione = TableSession(table_id=tavolo.id, coperti=coperti)
            db.add(sessione)
            db.flush()
            riga = OrderItem(
                session_id=sessione.id,
                menu_item_id=piatto.id,
                quantity=quantita,
                unit_price=piatto.price,
            )
            db.add(riga)
            db.commit()
            return tavolo.id, sessione.id, riga.id

    yield _crea
    _svuota()


def _in_parallelo(n, funzione):
    with ThreadPoolExecutor(max_workers=n) as pool:
        return [f.result() for f in [pool.submit(funzione, i) for i in range(n)]]


def _paga(tavolo_id, corpo):
    # Un client per thread, come farebbero utenti diversi.
    with TestClient(app) as client:
        return client.post(f"/api/public/tables/{tavolo_id}/payments", json=corpo, headers=H)


def test_alla_romana_non_si_superano_i_coperti(dati_committati):
    tavolo_id, sessione_id, _ = dati_committati(coperti=2, quantita=1, prezzo="10.01")
    with TestClient(app) as client:
        client.put(
            f"/api/public/tables/{tavolo_id}/mode", json={"payment_mode": "ROMANA"}, headers=H
        )

    risposte = _in_parallelo(
        6, lambda i: _paga(tavolo_id, {"method": "ONLINE", "customer_nickname": f"P{i}"})
    )

    esiti = sorted(r.status_code for r in risposte)
    assert esiti == [201, 201, 409, 409, 409, 409]
    importi = [Decimal(r.json()["amount"]) for r in risposte if r.status_code == 201]
    assert sum(importi) == Decimal("10.01")  # il resto dell'arrotondamento è stato assegnato
    with SessionLocal() as db:
        assert db.get(TableSession, sessione_id).status == SessionStatus.CLOSED


def test_proprio_conto_la_stessa_voce_si_paga_una_volta_sola(dati_committati):
    tavolo_id, _, riga_id = dati_committati(coperti=4, quantita=1)
    with TestClient(app) as client:
        client.put(f"/api/public/tables/{tavolo_id}/mode", json={"payment_mode": "OWN"}, headers=H)

    corpo = {
        "method": "ONLINE",
        "customer_nickname": "Gara",
        "items": [{"order_item_id": riga_id, "quantity": 1}],
    }
    risposte = _in_parallelo(5, lambda _i: _paga(tavolo_id, corpo))

    assert sorted(r.status_code for r in risposte).count(201) == 1
    assert all(r.status_code in (201, 409) for r in risposte)


def test_rate_limit_richieste_parallele_non_superano_il_limite(orologio, engine):
    from app import ratelimit
    from app.errors import TooManyRequests

    def _colpo(_i):
        try:
            ratelimit.colpisci("concorrenza", limite=5, finestra=3600)
            return "ok"
        except TooManyRequests:
            return "429"

    try:
        esiti = _in_parallelo(20, _colpo)
        assert esiti.count("ok") == 5
        assert esiti.count("429") == 15
    finally:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE rate_limit_counter"))


def test_login_sbagliato_parallelo_non_supera_il_limite(orologio, engine, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "rate_limit_login_user_max", 3)
    monkeypatch.setattr(settings, "rate_limit_login_ip_max", 1000)

    def _login(_i):
        with TestClient(app) as client:
            return client.post(
                "/api/auth/login", json={"username": "ignoto", "password": "x"}
            ).status_code

    try:
        esiti = _in_parallelo(12, _login)
        # Solo tre tentativi ottengono 401 (e quindi una verifica della password): gli altri 429.
        assert esiti.count(401) == 3
        assert esiti.count(429) == 9
    finally:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE rate_limit_counter"))


def _header_staff(sessione_id, ruolo="WAITER"):
    from app.models import AppUser, UserRole
    from app.security import create_access_token, hash_password

    with SessionLocal() as db:
        sessione = db.get(TableSession, sessione_id)
        ristorante_id = sessione.table.restaurant_id
        utente = AppUser(
            username=f"cassa-{ruolo.lower()}",
            password_hash=hash_password("pw-di-test"),
            role=UserRole(ruolo),
            restaurant_id=ristorante_id,
        )
        db.add(utente)
        db.commit()
        return {"Authorization": f"Bearer {create_access_token(utente)}"}


def test_misto_romana_e_dividi_per_x_non_superano_il_residuo(dati_committati):
    tavolo_id, sessione_id, _ = dati_committati(coperti=4, quantita=1, prezzo="10.01")

    def _colpo(i):
        if i % 2:
            corpo = {"method": "ONLINE", "customer_nickname": f"P{i}", "mode": "ROMANA"}
        else:
            corpo = {
                "method": "ONLINE",
                "customer_nickname": f"P{i}",
                "mode": "SPLIT",
                "split_count": 3,
            }
        return _paga(tavolo_id, corpo)

    risposte = _in_parallelo(8, _colpo)

    importi = [Decimal(r.json()["amount"]) for r in risposte if r.status_code == 201]
    assert sum(importi) == Decimal("10.01")  # mai oltre il totale, mai meno a conto chiuso
    assert all(r.status_code in (201, 409, 422) for r in risposte)
    with SessionLocal() as db:
        assert db.get(TableSession, sessione_id).status == SessionStatus.CLOSED


def test_cassa_e_clienti_in_parallelo_non_superano_il_residuo(dati_committati):
    tavolo_id, sessione_id, _ = dati_committati(coperti=2, quantita=1, prezzo="10.00")
    header = _header_staff(sessione_id)

    def _colpo(i):
        if i % 2:
            return _paga(
                tavolo_id, {"method": "ONLINE", "customer_nickname": f"P{i}", "mode": "ROMANA"}
            )
        with TestClient(app) as client:
            return client.post(
                f"/api/sessions/{sessione_id}/cashier-payments",
                json={"amount": "6.00"},
                headers=header,
            )

    risposte = _in_parallelo(6, _colpo)

    with SessionLocal() as db:
        pagato = sum(
            (p.amount for p in db.query(Payment).filter(Payment.session_id == sessione_id)),
            Decimal("0.00"),
        )
        assert pagato == Decimal("10.00")
        assert db.get(TableSession, sessione_id).status == SessionStatus.CLOSED
    assert all(r.status_code in (201, 409) for r in risposte)


def test_propri_piatti_e_romana_in_parallelo_mai_piatti_dopo_la_romana(dati_committati):
    tavolo_id, sessione_id, riga_id = dati_committati(coperti=6, quantita=6, prezzo="10.00")

    def _colpo(i):
        corpo = {"method": "ONLINE", "customer_nickname": f"P{i}"}
        if i % 2:
            corpo |= {"mode": "ROMANA"}
        else:
            corpo |= {"mode": "OWN", "items": [{"order_item_id": riga_id, "quantity": 1}]}
        return _paga(tavolo_id, corpo)

    risposte = _in_parallelo(6, _colpo)

    assert all(r.status_code in (201, 409) for r in risposte)
    with SessionLocal() as db:
        pagamenti = db.query(Payment).filter(Payment.session_id == sessione_id)
        modi = [p.mode for p in pagamenti.order_by(Payment.id)]
    assert "ROMANA" in modi
    # Il lock mette in fila i pagamenti: nessun OWN viene registrato dopo la prima romana.
    assert "OWN" not in modi[modi.index("ROMANA") :]


def test_extra_e_ultima_quota_in_parallelo_mai_extra_non_pagati(dati_committati):
    # ADR 0005: un extra arriva prima dell'ultima quota (e lei lo paga) o dopo (e trova il
    # tavolo chiuso). Senza il lock sugli ordini un extra potrebbe restare non pagato a tavolo
    # chiuso.
    tavolo_id, sessione_id, riga_id = dati_committati(coperti=2, quantita=1, prezzo="10.00")
    header = _header_staff(sessione_id)
    with SessionLocal() as db:
        piatto_id = db.get(OrderItem, riga_id).menu_item_id
    primo = _paga(tavolo_id, {"method": "ONLINE", "customer_nickname": "A", "mode": "ROMANA"})
    assert primo.status_code == 201

    def _colpo(i):
        if i % 3 == 0:
            return _paga(
                tavolo_id, {"method": "ONLINE", "customer_nickname": f"P{i}", "mode": "ROMANA"}
            )
        with TestClient(app) as client:
            return client.post(
                f"/api/sessions/{sessione_id}/orders",
                json={"menu_item_id": piatto_id, "quantity": 1},
                headers=header,
            )

    risposte = _in_parallelo(9, _colpo)

    assert all(r.status_code in (201, 409) for r in risposte)
    with SessionLocal() as db:
        assert db.get(TableSession, sessione_id).status == SessionStatus.CLOSED
        voci = db.query(OrderItem).filter(OrderItem.session_id == sessione_id).all()
        totale = sum((v.unit_price * v.quantity for v in voci), Decimal("0.00"))
        pagato = sum(
            (p.amount for p in db.query(Payment).filter(Payment.session_id == sessione_id)),
            Decimal("0.00"),
        )
        assert pagato == totale  # ogni extra accettato è stato pagato


def _tavolo_con_un_extra(dati_committati, coperti=2):
    """Conto iniziale 10,00 per `coperti` persone, A paga una quota alla romana, poi il
    cameriere aggiunge un caffè extra da 1,50. Dà tavolo, sessione, voce extra e header staff."""
    tavolo_id, sessione_id, _ = dati_committati(coperti=coperti, quantita=1, prezzo="10.00")
    header = _header_staff(sessione_id)
    primo = _paga(tavolo_id, {"method": "ONLINE", "customer_nickname": "A", "mode": "ROMANA"})
    assert primo.status_code == 201
    with SessionLocal() as db:
        ristorante_id = db.get(TableSession, sessione_id).table.restaurant_id
        caffe = MenuItem(
            restaurant_id=ristorante_id, name="Caffè", category="X", price=Decimal("1.50")
        )
        db.add(caffe)
        db.commit()
        caffe_id = caffe.id
    with TestClient(app) as client:
        r = client.post(
            f"/api/sessions/{sessione_id}/orders",
            json={"menu_item_id": caffe_id, "quantity": 1},
            headers=header,
        )
    assert r.status_code == 201 and r.json()["extra"] is True
    return tavolo_id, sessione_id, r.json()["id"], header


def _paga_extra(tavolo_id, extra_id, nome):
    corpo = {
        "method": "ONLINE",
        "customer_nickname": nome,
        "mode": "OWN",
        "items": [{"order_item_id": extra_id, "quantity": 1}],
    }
    return _paga(tavolo_id, corpo)


def _quantita_pagata(db, voce_id):
    from app.models import PaymentItem

    voci = db.query(PaymentItem).filter(PaymentItem.order_item_id == voce_id).all()
    return sum(v.quantity for v in voci)


def test_lo_stesso_extra_si_paga_una_volta_sola(dati_committati):
    # A tavolo alla romana: tutti provano a pagare l'unico caffè extra insieme.
    tavolo_id, _, extra_id, _ = _tavolo_con_un_extra(dati_committati, coperti=4)

    risposte = _in_parallelo(5, lambda i: _paga_extra(tavolo_id, extra_id, f"P{i}"))

    assert sorted(r.status_code for r in risposte) == [201, 409, 409, 409, 409]
    with SessionLocal() as db:
        assert _quantita_pagata(db, extra_id) == 1


def test_extra_pagato_mentre_si_paga_l_ultima_quota(dati_committati):
    # L'ultima quota comprende il caffè: o lo paga lei, o lo ha già pagato qualcun altro e lei
    # paga solo la quota. Mai due volte, e il tavolo si chiude con il conto esatto.
    tavolo_id, sessione_id, extra_id, _ = _tavolo_con_un_extra(dati_committati, coperti=2)

    def _colpo(i):
        if i % 2 == 0:
            return _paga_extra(tavolo_id, extra_id, f"E{i}")
        corpo = {"method": "ONLINE", "customer_nickname": f"Q{i}", "mode": "ROMANA"}
        return _paga(tavolo_id, corpo)

    risposte = _in_parallelo(6, _colpo)

    assert all(r.status_code in (201, 409) for r in risposte)
    with SessionLocal() as db:
        assert db.get(TableSession, sessione_id).status == SessionStatus.CLOSED
        assert _quantita_pagata(db, extra_id) == 1
        pagato = sum(
            (p.amount for p in db.query(Payment).filter(Payment.session_id == sessione_id)),
            Decimal("0.00"),
        )
        assert pagato == Decimal("11.50")


def test_extra_tolto_mentre_qualcuno_lo_paga(dati_committati):
    # O il cameriere lo toglie prima (e il pagamento non lo trova), o qualcuno lo paga prima
    # (e la rimozione riceve 409): mai un extra pagato e sparito, mai tolto e pagato.
    # Controlla l'invariante; a differenza degli altri non è garantito che fallisca senza lock
    # (la finestra è stretta e la chiave esterna di payment_item fa da rete).
    tavolo_id, sessione_id, extra_id, header = _tavolo_con_un_extra(dati_committati, coperti=4)

    def _colpo(i):
        if i == 0:
            with TestClient(app) as client:
                return client.delete(
                    f"/api/sessions/{sessione_id}/orders/{extra_id}", headers=header
                )
        return _paga_extra(tavolo_id, extra_id, f"P{i}")

    risposte = _in_parallelo(5, _colpo)

    rimozione, pagamenti = risposte[0], risposte[1:]
    assert all(r.status_code in (201, 404, 409) for r in pagamenti)
    pagati = [r for r in pagamenti if r.status_code == 201]
    with SessionLocal() as db:
        esiste = db.get(OrderItem, extra_id) is not None
        if rimozione.status_code == 204:
            assert not esiste and not pagati
        else:
            assert rimozione.status_code == 409
            assert esiste and len(pagati) == 1 and _quantita_pagata(db, extra_id) == 1


@pytest.mark.parametrize("contro", ["cancel", "reject"])
def test_prenotazione_due_azioni_insieme_ne_vale_una(dati_committati, contro):
    """Conferma del locale contro annullo del cliente (o rifiuto di un collega): una sola passa e
    lo stato finale è il suo. Senza il FOR UPDATE passano entrambe."""
    from datetime import UTC, datetime, timedelta

    from app.models import Reservation

    _, sessione_id, _ = dati_committati(coperti=2, quantita=1)
    header = _header_staff(sessione_id)
    with SessionLocal() as db:
        ristorante_id = db.get(TableSession, sessione_id).table.restaurant_id
        db.add_all(
            Reservation(
                restaurant_id=ristorante_id,
                people=2,
                starts_at=datetime.now(UTC) + timedelta(days=1),
                token=f"gara-{n}",
            )
            for n in range(12)
        )
        db.commit()
        ids = {r.token: r.id for r in db.query(Reservation)}

    def _colpo(i):
        token = f"gara-{i // 2}"
        with TestClient(app) as client:
            if i % 2 == 0:
                r = client.post(f"/api/reservations/{ids[token]}/confirm", headers=header)
            elif contro == "reject":
                r = client.post(f"/api/reservations/{ids[token]}/reject", json={}, headers=header)
            else:
                r = client.post(
                    "/api/public/reservation/cancel", headers={"X-Reservation-Token": token}
                )
            return token, r.status_code, r.json()

    esiti = _in_parallelo(24, _colpo)

    with SessionLocal() as db:
        for token, id_ in ids.items():
            suoi = [(codice, corpo) for t, codice, corpo in esiti if t == token]
            if contro == "reject":
                assert sorted(c for c, _ in suoi) == [200, 409]
                vincente = next(corpo for c, corpo in suoi if c == 200)
                assert db.get(Reservation, id_).status == vincente["status"]
            else:
                # Annullare una appena confermata è lecito; confermare una annullata no.
                assert db.get(Reservation, id_).status == "CANCELLED"
                assert sorted(c for c, _ in suoi) in ([200, 200], [200, 409])


def test_prenotazione_inviata_mentre_si_elimina_l_account(dati_committati, monkeypatch):
    """La prenotazione è scritta ma non ancora salvata quando parte l'eliminazione: questa deve
    aspettarla e cancellarne i dati. Senza il blocco sul cliente nome e contatti resterebbero."""
    from datetime import UTC, datetime, time, timedelta
    from threading import Event

    from app.models import Customer, Reservation, ReservationWindow
    from app.routers import reservations_public
    from app.security import create_customer_token, hash_password

    dati_committati(coperti=2, quantita=1)
    with SessionLocal() as db:
        r = db.query(Restaurant).one()
        r.slug, r.reservations_enabled = "gara", True
        db.add_all(
            ReservationWindow(
                restaurant_id=r.id, weekday=g, first_time=time(20), last_time=time(20)
            )
            for g in range(7)
        )
        cliente = Customer(
            email="gara@example.com",
            password_hash=hash_password("password-gara"),
            first_name="Anna",
            last_name="Gara",
        )
        db.add(cliente)
        db.commit()
        header = {"Authorization": f"Bearer {create_customer_token(cliente)}"}

    scritta, pausa = Event(), Event()
    vero = reservations_public.ratelimit.colpisci

    def _lento(chiave, *resto):
        if chiave.startswith("reservation-ip"):
            scritta.set()
            pausa.wait(1)  # l'eliminazione parte adesso, prima del commit
        return vero(chiave, *resto)

    monkeypatch.setattr(reservations_public.ratelimit, "colpisci", _lento)
    corpo = {
        "people": 2,
        "date": (datetime.now(UTC) + timedelta(days=3)).date().isoformat(),
        "time": "20:00",
        "name": "Anna Gara",
        "email": "gara@example.com",
        "phone": "333 1234567",
    }

    def _colpo(i):
        with TestClient(app) as client:
            if i == 0:
                return client.post(
                    "/api/public/restaurants/gara/reservations", json=corpo, headers=header
                )
            assert scritta.wait(10)
            return client.request(
                "DELETE",
                "/api/customer/me",
                json={"password": "password-gara"},
                headers=header,
            )

    creata, eliminato = _in_parallelo(2, _colpo)
    assert (creata.status_code, eliminato.status_code) == (201, 204)
    with SessionLocal() as db:
        r = db.query(Reservation).one()
        assert (r.status, r.customer_id) == ("CANCELLED", None)
        assert (r.name, r.email, r.phone, r.token) == (None, None, None, None)


def test_intervalli_sovrapposti_in_parallelo_ne_passa_uno_solo(dati_committati):
    """Tutti o nessuno, anche se due admin creano insieme numeri in comune (mai 500)."""
    _, sessione_id, _ = dati_committati(coperti=2, quantita=1)
    header = _header_staff(sessione_id, "ADMIN")

    def _colpo(i):
        with TestClient(app) as client:
            corpo = {"first": 100 + i, "last": 150 + i}
            return client.post("/api/tables/bulk", json=corpo, headers=header)

    risposte = _in_parallelo(5, _colpo)

    assert sorted(r.status_code for r in risposte) == [201, 409, 409, 409, 409]
    with SessionLocal() as db:
        assert db.query(RestaurantTable).count() == 1 + 51


def test_sala_eliminata_mentre_ci_si_spostano_i_tavoli(dati_committati):
    """O lo spostamento arriva prima (poi il tavolo resta senza sala) o trova 404: mai 500."""
    from app.models import Room

    tavolo_id, sessione_id, _ = dati_committati(coperti=2, quantita=1)
    header = _header_staff(sessione_id, "ADMIN")
    for giro in range(5):
        with SessionLocal() as db:
            tavolo = db.get(RestaurantTable, tavolo_id)
            sala = Room(restaurant_id=tavolo.restaurant_id, name=f"Sala {giro}")
            db.add(sala)
            db.commit()
            sala_id = sala.id

        def _colpo(i, sala_id=sala_id):
            with TestClient(app) as client:
                if i == 0:
                    return client.delete(f"/api/rooms/{sala_id}", headers=header).status_code
                corpo = {"table_ids": [tavolo_id], "room_id": sala_id}
                return client.put("/api/tables/room", json=corpo, headers=header).status_code

        esiti = _in_parallelo(4, _colpo)
        assert esiti[0] == 204
        assert set(esiti[1:]) <= {204, 404}
        with SessionLocal() as db:
            assert db.get(RestaurantTable, tavolo_id).room_id is None


@pytest.mark.parametrize(
    ("operazione", "errore"),
    [
        ("sposta", "NotFound"),
        ("rinomina", "NotFound"),
        ("elimina", "NotFound"),
        ("riordina", "Invalid"),
    ],
)
def test_chi_trova_la_sala_in_eliminazione_aspetta_e_ha_un_errore_chiaro(
    dati_committati, operazione, errore
):
    """Gara resa certa: la sala è già eliminata ma non committata quando parte l'altra richiesta."""
    from app import errors, rooms
    from app.models import Room

    tavolo_id, _, _ = dati_committati(coperti=2, quantita=1)
    with SessionLocal() as elimina, ThreadPoolExecutor(max_workers=1) as pool:
        ristorante_id = elimina.get(RestaurantTable, tavolo_id).restaurant_id
        sala = Room(restaurant_id=ristorante_id, name="Terrazza")
        elimina.add(sala)
        elimina.commit()
        sala_id = sala.id
        rooms.elimina(elimina, ristorante_id, sala_id)

        def _altra():
            with SessionLocal() as db:
                if operazione == "sposta":
                    rooms.sposta_tavoli(db, ristorante_id, [tavolo_id], sala_id)
                elif operazione == "rinomina":
                    rooms.rinomina(db, ristorante_id, sala_id, "Giardino")
                elif operazione == "elimina":
                    rooms.elimina(db, ristorante_id, sala_id)
                else:
                    rooms.riordina(db, ristorante_id, [sala_id])
                db.commit()

        futuro = pool.submit(_altra)
        try:
            time.sleep(0.3)
            aspettava = not futuro.done()
        finally:
            elimina.commit()  # sempre, altrimenti l'altra resterebbe in attesa del lock
        assert aspettava
        with pytest.raises(getattr(errors, errore)):
            futuro.result(timeout=10)


@pytest.mark.parametrize("operazione", ["sposta", "elimina"])
def test_i_tavoli_si_bloccano_in_ordine_di_id_e_non_si_incrociano(dati_committati, operazione):
    """Chi aspetta il primo tavolo non deve già tenere il secondo: sarebbe un deadlock."""
    from sqlalchemy import select

    from app import rooms
    from app.models import Room

    primo, _, _ = dati_committati(coperti=2, quantita=1)
    with SessionLocal() as db:
        ristorante_id = db.get(RestaurantTable, primo).restaurant_id
        sala = Room(restaurant_id=ristorante_id, name="Terrazza")
        db.add(sala)
        db.flush()
        altro = RestaurantTable(
            restaurant_id=ristorante_id, number=999, qr_token="altro-token", room_id=sala.id
        )
        db.add(altro)
        db.commit()
        sala_id, secondo = sala.id, altro.id
        # Riscritto dopo il secondo: senza un ordine esplicito Postgres lo troverebbe per ultimo.
        db.get(RestaurantTable, primo).room_id = sala_id
        db.commit()

    def _blocca(db, tavolo_id):
        db.execute(
            select(RestaurantTable.id)
            .where(RestaurantTable.id == tavolo_id)
            .with_for_update(nowait=True)
        )

    def _altra():
        with SessionLocal() as db:
            if operazione == "sposta":
                rooms.sposta_tavoli(db, ristorante_id, [secondo, primo], None)
            else:
                rooms.elimina(db, ristorante_id, sala_id)
            db.commit()

    with SessionLocal() as tiene, ThreadPoolExecutor(max_workers=1) as pool:
        _blocca(tiene, primo)
        futuro = pool.submit(_altra)
        try:
            time.sleep(0.5)
            assert not futuro.done()
            _blocca(tiene, secondo)  # errore se l'altra lo tiene già
        finally:
            tiene.rollback()
        futuro.result(timeout=10)
