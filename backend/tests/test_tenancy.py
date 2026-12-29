"""Isolamento tra ristoranti: ciò che è di un locale non si vede né si tocca da un altro.

Se togli un filtro per `restaurant_id` da un endpoint dello staff, qui deve fallire qualcosa.
"""

from decimal import Decimal

import pytest

from app.models import (
    MenuCategory,
    MenuItem,
    OrderItem,
    Payment,
    PaymentMethod,
    PaymentMode,
    PaymentStatus,
    Restaurant,
    RestaurantTable,
    Room,
    TableSession,
    UserRole,
)
from app.security import create_access_token
from app.slugs import RESERVED_SLUGS, slugify, valid_slug


def _locale(db, slug, name):
    r = Restaurant(name=name, slug=slug)
    db.add(r)
    db.flush()
    tavolo = RestaurantTable(restaurant_id=r.id, number=1, qr_token=f"token-{slug}")
    piatto = MenuItem(
        restaurant_id=r.id, name=f"Pizza {slug}", category="Primi", price=Decimal("8")
    )
    categoria = MenuCategory(restaurant_id=r.id, name="Primi", position=0)
    sala = Room(restaurant_id=r.id, name="Terrazza", position=0)
    db.add_all([tavolo, piatto, categoria, sala])
    db.flush()
    sessione = TableSession(table_id=tavolo.id, coperti=2)
    db.add(sessione)
    db.flush()
    riga = OrderItem(
        session_id=sessione.id, menu_item_id=piatto.id, quantity=1, unit_price=Decimal("8.00")
    )
    pagamento = Payment(
        session_id=sessione.id,
        amount=Decimal("4.00"),
        mode=PaymentMode.ROMANA,
        method=PaymentMethod.CASH,
        status=PaymentStatus.CASH,
        customer_nickname="Ospite",
    )
    db.add_all([riga, pagamento])
    db.flush()
    return {
        "r": r,
        "tavolo": tavolo,
        "piatto": piatto,
        "sessione": sessione,
        "riga": riga,
        "pagamento": pagamento,
        "categoria": categoria,
        "sala": sala,
    }


@pytest.fixture
def due(db):
    return _locale(db, "da-gino", "Da Gino"), _locale(db, "da-lia", "Da Lia")


def _header(user):
    return {"Authorization": f"Bearer {create_access_token(user)}"}


@pytest.fixture
def utenti(db, make_user, due):
    a, _ = due
    return {
        "admin": _header(make_user("admin-a", UserRole.ADMIN, restaurant=a["r"])),
        "waiter": _header(make_user("waiter-a", UserRole.WAITER, restaurant=a["r"])),
    }


# ---------- lettura: solo ciò che è mio ----------


def test_menu_completo_solo_del_proprio_ristorante(client, due, utenti):
    r = client.get("/api/menu/all", headers=utenti["admin"])
    assert [p["name"] for p in r.json()] == ["Pizza da-gino"]


def test_menu_per_staff_solo_del_proprio_ristorante(client, due, utenti):
    r = client.get("/api/menu", headers=utenti["waiter"])
    assert [p["name"] for p in r.json()] == ["Pizza da-gino"]


def test_elenco_tavoli_solo_del_proprio_ristorante(client, due, utenti):
    a, _ = due
    r = client.get("/api/tables", headers=utenti["waiter"])
    assert [t["id"] for t in r.json()] == [a["tavolo"].id]


def test_sessioni_aperte_solo_del_proprio_ristorante(client, due, utenti):
    a, _ = due
    r = client.get("/api/sessions/open", headers=utenti["waiter"])
    assert [s["id"] for s in r.json()] == [a["sessione"].id]


def test_categorie_solo_del_proprio_ristorante(client, due, utenti):
    a, _ = due
    r = client.get("/api/menu/categories", headers=utenti["waiter"])
    assert [(c["id"], c["item_count"]) for c in r.json()] == [(a["categoria"].id, 1)]


def test_sale_solo_del_proprio_ristorante(client, due, utenti):
    a, _ = due
    r = client.get("/api/rooms", headers=utenti["waiter"])
    assert [(s["id"], s["table_count"]) for s in r.json()] == [(a["sala"].id, 0)]


# ---------- scrittura e accesso a risorse altrui: sempre 404 ----------


def test_categoria_altrui_404(client, db, due, utenti):
    a, b = due
    url = f"/api/menu/categories/{b['categoria'].id}"
    assert client.put(url, json={"name": "Mia"}, headers=utenti["admin"]).status_code == 404
    assert client.delete(url, headers=utenti["admin"]).status_code == 404
    db.refresh(b["categoria"])
    db.refresh(b["piatto"])
    assert b["categoria"].name == "Primi" and b["piatto"].category == "Primi"
    # Rinominare la propria "Primi" non tocca i piatti "Primi" dell'altro locale.
    url = f"/api/menu/categories/{a['categoria'].id}"
    assert (
        client.put(url, json={"name": "Primi piatti"}, headers=utenti["admin"]).status_code == 200
    )
    db.refresh(b["piatto"])
    assert b["piatto"].category == "Primi"
    # Il nome esiste nell'altro locale ma non nel mio: si può creare.
    r = client.post("/api/menu/categories", json={"name": "Primi"}, headers=utenti["admin"])
    assert r.status_code == 201
    # Riordinare con l'id di una categoria altrui: rifiutato.
    ids = [a["categoria"].id, r.json()["id"], b["categoria"].id]
    r = client.put("/api/menu/categories/order", json={"ids": ids}, headers=utenti["admin"])
    assert r.status_code == 422


def test_crea_piatto_e_tavolo_nel_proprio_ristorante(client, db, due, utenti):
    a, b = due
    r = client.post(
        "/api/menu",
        json={"name": "Tiramisù", "category": "Dolci", "price": "5.00"},
        headers=utenti["admin"],
    )
    assert r.status_code == 201
    assert db.get(MenuItem, r.json()["id"]).restaurant_id == a["r"].id
    # Stesso numero di tavolo in due locali diversi: ammesso.
    r = client.post("/api/tables", json={"number": 2}, headers=utenti["admin"])
    assert r.status_code == 201
    assert db.get(RestaurantTable, r.json()["id"]).restaurant_id == a["r"].id
    assert (
        client.post("/api/tables", json={"number": 1}, headers=utenti["admin"]).status_code == 409
    )


def test_sala_altrui_404(client, db, due, utenti):
    a, b = due
    h = utenti["admin"]
    url = f"/api/rooms/{b['sala'].id}"
    assert client.put(url, json={"name": "Mia"}, headers=h).status_code == 404
    assert client.delete(url, headers=h).status_code == 404
    # Riordinare con l'id di una sala altrui: rifiutato.
    ids = [a["sala"].id, b["sala"].id]
    assert client.put("/api/rooms/order", json={"ids": ids}, headers=h).status_code == 422
    # Un mio tavolo non entra in una sala altrui, né creandolo né spostandolo.
    corpo = {"number": 2, "room_id": b["sala"].id}
    assert client.post("/api/tables", json=corpo, headers=h).status_code == 404
    corpo = {"first": 2, "last": 3, "room_id": b["sala"].id}
    assert client.post("/api/tables/bulk", json=corpo, headers=h).status_code == 404
    corpo = {"table_ids": [a["tavolo"].id], "room_id": b["sala"].id}
    assert client.put("/api/tables/room", json=corpo, headers=h).status_code == 404
    db.expire_all()
    assert b["sala"].name == "Terrazza"
    assert a["tavolo"].room_id is None
    # Stesso nome in due locali diversi: ammesso.
    r = client.put(f"/api/rooms/{a['sala'].id}", json={"name": "Interno"}, headers=h)
    assert r.status_code == 200
    assert client.post("/api/rooms", json={"name": "Terrazza"}, headers=h).status_code == 201


def test_tavolo_altrui_non_si_sposta(client, db, due, utenti):
    a, b = due
    for ids in ([b["tavolo"].id], [a["tavolo"].id, b["tavolo"].id]):
        for sala in (a["sala"].id, None):
            r = client.put(
                "/api/tables/room",
                json={"table_ids": ids, "room_id": sala},
                headers=utenti["admin"],
            )
            assert r.status_code == 404
    db.expire_all()
    assert (a["tavolo"].room_id, b["tavolo"].room_id) == (None, None)


def test_intervallo_non_guarda_i_numeri_degli_altri(client, db, due, utenti):
    _, b = due
    db.add(RestaurantTable(restaurant_id=b["r"].id, number=2, qr_token="b2"))
    db.flush()
    r = client.post("/api/tables/bulk", json={"first": 2, "last": 3}, headers=utenti["admin"])
    assert r.status_code == 201


def test_piatto_altrui_404(client, due, utenti):
    _, b = due
    piatto = {"name": "X", "category": "Y", "price": "1.00"}
    url = f"/api/menu/{b['piatto'].id}"
    assert client.put(url, json=piatto, headers=utenti["admin"]).status_code == 404
    assert client.delete(url, headers=utenti["admin"]).status_code == 404


def test_tavolo_altrui_404(client, due, utenti):
    _, b = due
    t = b["tavolo"].id
    assert client.post(f"/api/tables/{t}/qr/regenerate", headers=utenti["admin"]).status_code == 404
    assert client.get(f"/api/tables/{t}/qr.svg", headers=utenti["admin"]).status_code == 404
    r = client.post("/api/sessions", json={"table_id": t, "coperti": 2}, headers=utenti["waiter"])
    assert r.status_code == 404


def test_sessione_altrui_404(client, due, utenti):
    _, b = due
    s = b["sessione"].id
    h = utenti["waiter"]
    assert client.get(f"/api/sessions/{s}", headers=h).status_code == 404
    assert (
        client.put(
            f"/api/sessions/{s}/mode", json={"payment_mode": "ROMANA"}, headers=h
        ).status_code
        == 404
    )
    assert client.get(f"/api/sessions/{s}/payments", headers=h).status_code == 404
    assert client.post(f"/api/sessions/{s}/close", headers=h).status_code == 404
    assert (
        client.post(
            f"/api/sessions/{s}/cashier-payments", json={"amount": "1.00"}, headers=h
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/sessions/{s}/payments",
            json={"method": "CASH", "customer_nickname": "X"},
            headers=h,
        ).status_code
        == 404
    )


def test_ordini_di_sessione_altrui_404(client, due, utenti):
    _, b = due
    s = b["sessione"].id
    h = utenti["waiter"]
    assert client.get(f"/api/sessions/{s}/orders", headers=h).status_code == 404
    r = client.post(
        f"/api/sessions/{s}/orders", json={"menu_item_id": b["piatto"].id, "quantity": 1}, headers=h
    )
    assert r.status_code == 404
    assert client.delete(f"/api/sessions/{s}/orders/{b['riga'].id}", headers=h).status_code == 404


def test_piatto_altrui_non_ordinabile_nella_propria_sessione(client, db, due, utenti):
    a, b = due
    db.delete(a["pagamento"])  # con un pagamento la sessione non accetta più ordini (409)
    db.flush()
    r = client.post(
        f"/api/sessions/{a['sessione'].id}/orders",
        json={"menu_item_id": b["piatto"].id, "quantity": 1},
        headers=utenti["waiter"],
    )
    assert r.status_code == 404


def test_conferma_pagamento_altrui_404(client, db, due, utenti):
    _, b = due
    r = client.put(f"/api/payments/{b['pagamento'].id}/confirm", headers=utenti["waiter"])
    assert r.status_code == 404
    db.refresh(b["pagamento"])
    assert b["pagamento"].status == PaymentStatus.CASH


def test_conferma_pagamento_proprio_ok(client, due, utenti):
    a, _ = due
    r = client.put(f"/api/payments/{a['pagamento'].id}/confirm", headers=utenti["waiter"])
    assert r.status_code == 200


# ---------- ruoli, utenti e ristoranti disattivati ----------


def test_superadmin_non_opera_sui_dati_dei_locali(client, make_user):
    h = _header(make_user("capo", UserRole.SUPERADMIN, restaurant=None))
    assert client.get("/api/tables", headers=h).status_code == 403
    assert client.get("/api/menu/all", headers=h).status_code == 403
    assert client.get("/api/sessions/open", headers=h).status_code == 403


def test_ristorante_disattivato_blocca_lo_staff(client, db, due, utenti):
    a, _ = due
    a["r"].active = False
    db.flush()
    assert client.get("/api/tables", headers=utenti["waiter"]).status_code == 401


def test_utente_disattivato_blocca_il_token(client, db, make_user, due):
    a, _ = due
    user = make_user("ex", UserRole.WAITER, restaurant=a["r"])
    h = _header(user)
    assert client.get("/api/tables", headers=h).status_code == 200
    user.active = False
    db.flush()
    assert client.get("/api/tables", headers=h).status_code == 401


def test_staff_senza_ristorante_non_opera(client, make_user):
    h = _header(make_user("orfano", UserRole.ADMIN, restaurant=None))
    assert client.get("/api/tables", headers=h).status_code == 403


# ---------- clienti: tavolo di un ristorante disattivato e menu pubblico per slug ----------


def test_tavolo_di_ristorante_disattivato_non_accessibile_ai_clienti(client, db, due):
    a, _ = due
    ok = client.get(
        f"/api/public/tables/{a['tavolo'].id}", headers={"X-Table-Token": "token-da-gino"}
    )
    assert ok.status_code == 200
    a["r"].active = False
    db.flush()
    r = client.get(
        f"/api/public/tables/{a['tavolo'].id}", headers={"X-Table-Token": "token-da-gino"}
    )
    assert r.status_code == 404


def test_menu_pubblico_per_slug_solo_disponibili(client, db, due):
    a, _ = due
    db.add(
        MenuItem(
            restaurant_id=a["r"].id,
            name="Nascosto",
            category="X",
            price=Decimal("1"),
            available=False,
        )
    )
    db.flush()
    r = client.get("/api/public/restaurants/da-gino/menu")
    assert r.status_code == 200
    assert [p["name"] for p in r.json()] == ["Pizza da-gino"]


def test_ristorante_pubblico_per_slug(client, db, due):
    r = client.get("/api/public/restaurants/da-lia")
    assert r.status_code == 200
    assert r.json() == {"slug": "da-lia", "name": "Da Lia", "reservations_enabled": False}
    assert client.get("/api/public/restaurants/non-esiste").status_code == 404
    due[1]["r"].active = False
    db.flush()
    assert client.get("/api/public/restaurants/da-lia").status_code == 404
    assert client.get("/api/public/restaurants/da-lia/menu").status_code == 404


# ---------- login con lo slug ----------


def test_login_staff_con_slug(client, make_user, due):
    a, b = due
    make_user("mario", UserRole.WAITER, "segreta-lunga-1", restaurant=a["r"])
    body = {"username": "mario", "password": "segreta-lunga-1"}
    ok = client.post("/api/auth/login", json={**body, "restaurant": "da-gino"})
    assert ok.status_code == 200
    # Stesso utente, altro locale: non entra.
    assert client.post("/api/auth/login", json={**body, "restaurant": "da-lia"}).status_code == 401


def test_stesso_username_in_due_ristoranti(client, make_user, due):
    a, b = due
    make_user("mario", UserRole.WAITER, "password-gino-1", restaurant=a["r"])
    make_user("mario", UserRole.WAITER, "password-lia-12", restaurant=b["r"])
    r = client.post(
        "/api/auth/login",
        json={"username": "mario", "password": "password-lia-12", "restaurant": "da-lia"},
    )
    assert r.status_code == 200


def test_login_superadmin_senza_slug_e_staff_non_entra_con_slug_altrui(client, make_user, due):
    make_user("capo", UserRole.SUPERADMIN, "password-capo-12", restaurant=None)
    r = client.post("/api/auth/login", json={"username": "capo", "password": "password-capo-12"})
    assert r.status_code == 200 and r.json()["role"] == "SUPERADMIN"
    # Il superadmin non è staff di un locale: con uno slug non entra.
    r = client.post(
        "/api/auth/login",
        json={"username": "capo", "password": "password-capo-12", "restaurant": "da-gino"},
    )
    assert r.status_code == 401


def test_lo_staff_senza_slug_non_entra(client, make_user, due):
    """L'accesso senza ristorante è solo dell'admin centrale: lo staff indica il suo locale."""
    a, _ = due
    make_user("solo", UserRole.ADMIN, "password-solo-12", restaurant=a["r"])
    r = client.post("/api/auth/login", json={"username": "solo", "password": "password-solo-12"})
    assert r.status_code == 401
    r = client.post(
        "/api/auth/login",
        json={"username": "solo", "password": "password-solo-12", "restaurant": "da-gino"},
    )
    assert r.status_code == 200


def test_il_ristorante_senza_slug_riceve_un_indirizzo_valido(db):
    from app.slugs import valid_slug

    r = Restaurant(name="Caffè dell'Angolo!")
    db.add(r)
    db.flush()
    assert valid_slug(r.slug) and r.slug.startswith("caffe-dell-angolo-")
    altro = Restaurant(name="Caffè dell'Angolo!")
    db.add(altro)
    db.flush()
    assert altro.slug != r.slug


def test_login_ristorante_disattivato_rifiutato(client, db, make_user, due):
    a, _ = due
    make_user("mario", UserRole.WAITER, "segreta-lunga-1", restaurant=a["r"])
    a["r"].active = False
    db.flush()
    r = client.post(
        "/api/auth/login",
        json={"username": "mario", "password": "segreta-lunga-1", "restaurant": "da-gino"},
    )
    assert r.status_code == 401


# ---------- slug ----------


@pytest.mark.parametrize("slug", ["da-gino", "trattoria-2", "abc"])
def test_slug_validi(slug):
    assert valid_slug(slug)


@pytest.mark.parametrize(
    "slug", ["", "ab", "Da-Gino", "da gino", "-gino", "gino-", "da--gino", "x" * 41, "è-bello"]
)
def test_slug_non_validi(slug):
    assert not valid_slug(slug)


def test_slug_riservati_non_validi():
    assert RESERVED_SLUGS
    for slug in RESERVED_SLUGS:
        assert not valid_slug(slug)


def test_slugify():
    assert slugify("Trattoria Da Gino!") == "trattoria-da-gino"
    assert slugify("Caffè  dell'Angolo") == "caffe-dell-angolo"
    assert slugify("!!") == "ristorante"


# ---------- casi aggiunti dopo la revisione di sicurezza ----------


def test_voce_di_altra_sessione_non_pagabile_in_own(client, db, due, utenti):
    a, b = due
    a["sessione"].payment_mode = PaymentMode.OWN
    db.delete(a["pagamento"])
    db.flush()
    r = client.post(
        f"/api/sessions/{a['sessione'].id}/payments",
        json={
            "method": "CASH",
            "customer_nickname": "X",
            "items": [{"order_item_id": b["riga"].id, "quantity": 1}],
        },
        headers=utenti["waiter"],
    )
    assert r.status_code == 404
    db.refresh(b["riga"])
    assert db.query(Payment).filter(Payment.session_id == b["sessione"].id).count() == 1


def test_cameriere_non_usa_le_rotte_da_admin(client, due, utenti):
    _, b = due
    h = utenti["waiter"]
    assert client.get("/api/menu/all", headers=h).status_code == 403
    assert client.post("/api/tables", json={"number": 9}, headers=h).status_code == 403
    assert client.get(f"/api/tables/{b['tavolo'].id}/qr.svg", headers=h).status_code == 403


def test_login_utente_disattivato_con_password_giusta_rifiutato(client, db, make_user, due):
    a, _ = due
    user = make_user("mario", UserRole.WAITER, "segreta-lunga-1", restaurant=a["r"])
    user.active = False
    db.flush()
    r = client.post(
        "/api/auth/login",
        json={"username": "mario", "password": "segreta-lunga-1", "restaurant": "da-gino"},
    )
    assert r.status_code == 401


def test_cassa_solo_nella_propria_sessione(client, db, due, utenti):
    a, b = due
    h = utenti["waiter"]
    # propria sessione: il residuo è 4,00 → 201 e il pagamento è registrato lì
    r = client.post(
        f"/api/sessions/{a['sessione'].id}/cashier-payments", json={"amount": "1.00"}, headers=h
    )
    assert r.status_code == 201
    assert r.json()["session_id"] == a["sessione"].id
    # sessione dell'altro locale: 404 e nessun pagamento in più (fallisce se si toglie il filtro)
    prima = db.query(Payment).filter(Payment.session_id == b["sessione"].id).count()
    r = client.post(
        f"/api/sessions/{b['sessione'].id}/cashier-payments", json={"amount": "1.00"}, headers=h
    )
    assert r.status_code == 404
    assert db.query(Payment).filter(Payment.session_id == b["sessione"].id).count() == prima
    # senza credenziali: 401
    assert (
        client.post(
            f"/api/sessions/{a['sessione'].id}/cashier-payments", json={"amount": "1.00"}
        ).status_code
        == 401
    )


# ---------- statistiche (intent 0010) ----------


def test_statistiche_solo_del_proprio_ristorante(client, db, due, utenti):
    from datetime import UTC, datetime

    from app.models import SessionStatus
    from app.stats import oggi_in_italia

    _, b = due
    for locale in due:
        locale["sessione"].status = SessionStatus.CLOSED
        locale["sessione"].closed_at = datetime.now(UTC)
    b["pagamento"].status = PaymentStatus.COMPLETED
    b["pagamento"].amount = Decimal("99.00")
    db.flush()
    oggi = oggi_in_italia(db).isoformat()
    periodo = {"from": oggi, "to": oggi}

    corpo = client.get("/api/stats", params=periodo, headers=utenti["admin"]).json()
    assert corpo["period"]["revenue"] == "0"  # il 99 è di Da Lia
    assert corpo["period"]["pending_cash"] == "4.00"  # solo il contante di Da Gino
    assert corpo["tables"]["served"] == 1
    assert [p["name"] for p in corpo["dishes"]] == ["Pizza da-gino"]

    testo = client.get("/api/stats/export.csv", params=periodo, headers=utenti["admin"]).text
    assert "Pizza da-gino" in testo
    assert "Pizza da-lia" not in testo
    assert "99,00" not in testo


# ---------- prenotazioni ----------


@pytest.fixture
def prenotazioni(db, due):
    from datetime import UTC, datetime, time, timedelta

    from app.models import Reservation, ReservationSettings, ReservationWindow

    create = []
    for n, locale in enumerate(due):
        r = locale["r"]
        r.reservations_enabled = True
        p = Reservation(
            restaurant_id=r.id,
            people=2 + n,
            starts_at=datetime.now(UTC) + timedelta(days=2),
            name=f"Cliente {r.slug}",
            email="c@example.com",
            phone="333 1234567",
            token=f"token-{r.slug}",
        )
        db.add_all(
            [
                p,
                ReservationSettings(restaurant_id=r.id, max_people=10 + n),
                ReservationWindow(
                    restaurant_id=r.id, weekday=n, first_time=time(19), last_time=time(21)
                ),
            ]
        )
        create.append(p)
    db.flush()
    return create


def test_prenotazioni_solo_del_proprio_ristorante(client, prenotazioni, utenti):
    h = utenti["waiter"]
    assert [p["name"] for p in client.get("/api/reservations", headers=h).json()] == [
        "Cliente da-gino"
    ]
    assert client.get("/api/reservations/summary", headers=h).json()["pending"] == 1
    regole = client.get("/api/reservations/settings", headers=h).json()
    assert regole["max_people"] == 10 and [w["weekday"] for w in regole["windows"]] == [0]


@pytest.mark.parametrize("azione", ["confirm", "reject", "revoke"])
def test_prenotazione_altrui_404(client, db, prenotazioni, utenti, azione):
    _, altrui = prenotazioni
    r = client.post(f"/api/reservations/{altrui.id}/{azione}", json={}, headers=utenti["admin"])
    assert r.status_code == 404
    db.refresh(altrui)
    assert altrui.status == "PENDING"


def test_passate_solo_del_proprio_ristorante(client, db, prenotazioni, utenti):
    from datetime import UTC, datetime, timedelta

    for p in prenotazioni:
        p.starts_at = datetime.now(UTC) - timedelta(days=3)
    db.flush()
    r = client.get("/api/reservations?scope=past", headers=utenti["admin"])
    assert [p["name"] for p in r.json()] == ["Cliente da-gino"]


def test_regole_salvate_solo_nel_proprio_ristorante(client, db, due, prenotazioni, utenti):
    from app.reservations import leggi_regole

    prima = leggi_regole(db, due[1]["r"].id)
    corpo = {"max_people": 5, "min_notice_hours": 1, "max_advance_days": 7, "windows": []}
    r = client.put("/api/reservations/settings", json=corpo, headers=utenti["admin"])
    assert r.status_code == 200
    db.expire_all()
    assert leggi_regole(db, due[1]["r"].id) == prima


def test_modulo_spento_da_me_acceso_altrove(client, db, due, prenotazioni, utenti):
    """`visible` guarda solo le prenotazioni aperte del proprio locale."""
    due[0]["r"].reservations_enabled = False
    prenotazioni[0].status = "REJECTED"
    db.flush()
    r = client.get("/api/reservations/summary", headers=utenti["waiter"]).json()
    assert r == {"enabled": False, "visible": False, "pending": 0}
