import pytest

from app.models import Restaurant, RestaurantTable, Room, TableSession, UserRole

URL = "/api/rooms"


@pytest.fixture
def ristorante(db):
    r = Restaurant(name="Trattoria Test")
    db.add(r)
    db.flush()
    return r


@pytest.fixture
def admin(ristorante, auth_header):
    return auth_header(UserRole.ADMIN)


def _crea(client, admin, nome):
    r = client.post(URL, json={"name": nome}, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()


def test_crea_in_fondo_anche_senza_tavoli(client, admin):
    interno = _crea(client, admin, "  Sala   interna ")
    terrazza = _crea(client, admin, "Terrazza")
    assert client.get(URL, headers=admin).json() == [
        {"id": interno["id"], "name": "Sala interna", "position": 0, "table_count": 0},
        {"id": terrazza["id"], "name": "Terrazza", "position": 1, "table_count": 0},
    ]


def test_nome_doppio_409_senza_distinguere_maiuscole_e_spazi(client, admin):
    _crea(client, admin, "Terrazza")
    altra = _crea(client, admin, "Interno")
    r = client.post(URL, json={"name": " terrazza "}, headers=admin)
    assert r.status_code == 409
    assert r.json()["detail"] == "Esiste già la sala «Terrazza»"
    r = client.put(f"{URL}/{altra['id']}", json={"name": "TERRAZZA"}, headers=admin)
    assert r.status_code == 409


@pytest.mark.parametrize("nome", ["", "   ", "x" * 61])
def test_nome_non_valido_422_con_messaggio(client, admin, nome):
    r = client.post(URL, json={"name": nome}, headers=admin)
    assert r.status_code == 422
    assert "nome della sala" in r.json()["detail"]


def test_rinomina_anche_solo_le_maiuscole(client, admin):
    sala = _crea(client, admin, "terrazza")
    r = client.put(f"{URL}/{sala['id']}", json={"name": "Terrazza"}, headers=admin)
    assert r.status_code == 200
    assert r.json()["name"] == "Terrazza"


def test_riordina(client, admin):
    a, b, c = (_crea(client, admin, n) for n in ("A", "B", "C"))
    r = client.put(f"{URL}/order", json={"ids": [c["id"], a["id"], b["id"]]}, headers=admin)
    assert r.status_code == 200
    assert [s["name"] for s in r.json()] == ["C", "A", "B"]
    for ids in ([a["id"]], [a["id"], a["id"], b["id"]]):
        r = client.put(f"{URL}/order", json={"ids": ids}, headers=admin)
        assert r.status_code == 422
        assert "ricarica" in r.json()["detail"]


def test_eliminare_una_sala_lascia_i_tavoli_con_qr_e_conto(client, db, ristorante, admin):
    sala = _crea(client, admin, "Terrazza")
    tavolo = RestaurantTable(
        restaurant_id=ristorante.id, number=1, qr_token="tk", room_id=sala["id"]
    )
    db.add(tavolo)
    db.flush()
    sessione = TableSession(table_id=tavolo.id, coperti=2)
    db.add(sessione)
    db.flush()
    assert client.get(URL, headers=admin).json()[0]["table_count"] == 1

    assert client.delete(f"{URL}/{sala['id']}", headers=admin).status_code == 204

    assert db.get(Room, sala["id"]) is None
    db.refresh(tavolo)
    assert (tavolo.room_id, tavolo.number, tavolo.qr_token) == (None, 1, "tk")
    assert client.get("/api/tables", headers=admin).json() == [
        {"id": tavolo.id, "number": 1, "room": None, "open_session_id": sessione.id}
    ]


def test_sala_inesistente_404(client, admin):
    assert client.put(f"{URL}/999999", json={"name": "X"}, headers=admin).status_code == 404
    assert client.delete(f"{URL}/999999", headers=admin).status_code == 404


def test_il_cameriere_legge_ma_non_modifica(client, admin, auth_header):
    sala = _crea(client, admin, "Terrazza")
    cameriere = auth_header(UserRole.WAITER)
    assert client.get(URL).status_code == 401
    assert [s["name"] for s in client.get(URL, headers=cameriere).json()] == ["Terrazza"]
    risposte = [
        client.post(URL, json={"name": "X"}, headers=cameriere),
        client.put(f"{URL}/order", json={"ids": [sala["id"]]}, headers=cameriere),
        client.put(f"{URL}/{sala['id']}", json={"name": "X"}, headers=cameriere),
        client.delete(f"{URL}/{sala['id']}", headers=cameriere),
        client.post("/api/tables/bulk", json={"first": 1, "last": 2}, headers=cameriere),
        client.put("/api/tables/room", json={"table_ids": [1], "room_id": None}, headers=cameriere),
    ]
    assert [r.status_code for r in risposte] == [403] * 6
