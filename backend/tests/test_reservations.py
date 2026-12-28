"""Prenotazioni (intent 0011): orari, stati, ruoli, link dell'ospite, email, dati personali."""

import re
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app import reservations as logica
from app.config import settings
from app.db import SessionLocal
from app.models import (
    Reservation,
    ReservationStatus,
    ReservationWindow,
    Restaurant,
    UserRole,
)
from app.reservations import ROMA, Regole
from app.security import create_access_token

LUNEDI = date(2027, 1, 4)
MARTEDI = LUNEDI + timedelta(days=1)


def _roma(giorno: date, ora: str) -> datetime:
    return datetime.combine(giorno, time.fromisoformat(ora), tzinfo=ROMA).astimezone(UTC)


@pytest.fixture
def ora(monkeypatch):
    """Orologio delle prenotazioni: `ora.t` è l'istante corrente (lunedì alle 10 italiane)."""

    class Ora:
        t = _roma(LUNEDI, "10:00")

    monkeypatch.setattr(logica, "adesso", lambda: Ora.t)
    return Ora


@pytest.fixture
def posta(monkeypatch):
    inviate: list[dict] = []
    monkeypatch.setattr(
        "app.reservation_emails.send_email",
        lambda to, subject, text: inviate.append({"to": to, "subject": subject, "text": text}),
    )
    return inviate


@pytest.fixture
def locale(db, ora, posta):
    """Ristorante col modulo acceso, aperto a cena (19:00-22:00) tutti i giorni."""
    r = Restaurant(name="Da Gino", slug="da-gino", reservations_enabled=True)
    db.add(r)
    db.flush()
    db.add_all(
        ReservationWindow(restaurant_id=r.id, weekday=g, first_time=time(19), last_time=time(22))
        for g in range(7)
    )
    db.flush()
    return r


def _corpo(**kw):
    return {
        "people": 4,
        "date": MARTEDI.isoformat(),
        "time": "20:30",
        "name": "Anna Russo",
        "email": "Anna@Example.com",
        "phone": "+39 333 1234567",
    } | kw


def _prenota(client, headers=None, slug="da-gino", **kw):
    return client.post(
        f"/api/public/restaurants/{slug}/reservations", json=_corpo(**kw), headers=headers
    )


@pytest.fixture
def staff(make_user, locale):
    def _header(ruolo=UserRole.WAITER):
        utente = make_user(f"u-{ruolo.value.lower()}", ruolo, restaurant=locale)
        return {"Authorization": f"Bearer {create_access_token(utente)}"}

    return _header


def _link(token):
    return {"X-Reservation-Token": token}


# ---------- giorni e orari (funzioni pure) ----------


def _regole(fasce, preavviso=0, anticipo=60, persone=20):
    return Regole(
        persone,
        preavviso,
        anticipo,
        tuple((g, time.fromisoformat(a), time.fromisoformat(b)) for g, a, b in fasce),
    )


def _orari(regole, giorno, adesso):
    return [t.strftime("%H:%M") for t in logica.orari_prenotabili(regole, giorno, adesso)]


def test_orari_ogni_quarto_d_ora_estremi_compresi_e_piu_fasce():
    regole = _regole([(0, "19:30", "20:00"), (0, "12:00", "12:15"), (1, "13:00", "13:00")])
    adesso = _roma(LUNEDI, "08:00")
    assert _orari(regole, LUNEDI, adesso) == ["12:00", "12:15", "19:30", "19:45", "20:00"]
    assert _orari(regole, MARTEDI, adesso) == ["13:00"]
    assert _orari(regole, MARTEDI + timedelta(days=1), adesso) == []


def test_preavviso_minimo_e_orari_gia_passati():
    regole = _regole([(0, "19:00", "20:00")], preavviso=2)
    assert _orari(regole, LUNEDI, _roma(LUNEDI, "17:30")) == ["19:30", "19:45", "20:00"]
    assert _orari(regole, LUNEDI, _roma(LUNEDI, "17:31")) == ["19:45", "20:00"]
    senza = _regole([(0, "19:00", "20:00")])
    assert _orari(senza, LUNEDI, _roma(LUNEDI, "19:30")) == ["19:45", "20:00"]
    assert _orari(senza, LUNEDI - timedelta(days=7), _roma(LUNEDI, "10:00")) == []


def test_anticipo_massimo():
    regole = _regole([(g, "20:00", "20:00") for g in range(7)], anticipo=3)
    giorni = logica.giorni_prenotabili(regole, _roma(LUNEDI, "10:00"))
    assert giorni == [LUNEDI + timedelta(days=n) for n in range(4)]
    # Oggi non c'è più se l'ultimo orario è passato.
    assert logica.giorni_prenotabili(regole, _roma(LUNEDI, "21:00"))[0] == MARTEDI


def test_il_giorno_e_quello_italiano():
    # Le 23:30 UTC di domenica sono già lunedì in Italia.
    regole = _regole([(0, "12:00", "12:00")], anticipo=1)
    adesso = datetime(2027, 1, 3, 23, 30, tzinfo=UTC)
    assert logica.giorni_prenotabili(regole, adesso) == [LUNEDI]


def test_cambio_d_ora():
    marzo, ottobre = date(2027, 3, 28), date(2027, 10, 31)
    regole = _regole([(6, "01:45", "03:00")], anticipo=180)
    # Alle 2:00 di marzo si passa alle 3:00: gli orari in mezzo non esistono.
    assert _orari(regole, marzo, _roma(marzo - timedelta(days=5), "10:00")) == ["01:45", "03:00"]
    assert logica.istante(marzo, time(20)) == datetime(2027, 3, 28, 18, tzinfo=UTC)
    assert logica.istante(marzo - timedelta(days=1), time(20)) == datetime(
        2027, 3, 27, 19, tzinfo=UTC
    )
    # A ottobre le 2:30 ci sono due volte: vale la prima (ora legale).
    assert logica.istante(ottobre, time(2, 30)) == datetime(2027, 10, 31, 0, 30, tzinfo=UTC)


# ---------- richiesta ----------


def test_ospite_prenota_e_la_ritrova_dal_link(client, locale):
    r = _prenota(client)
    assert r.status_code == 201
    creata = r.json()
    assert (creata["status"], creata["date"], creata["time"]) == (
        "PENDING",
        "2027-01-05",
        "20:30",
    )
    assert creata["email"] == "anna@example.com"
    letta = client.get("/api/public/reservation", headers=_link(creata["token"]))
    assert letta.status_code == 200
    assert letta.json() == {k: v for k, v in creata.items() if k != "token"}


def test_giorni_e_orari_proposti(client, locale):
    base = "/api/public/restaurants/da-gino/reservations"
    r = client.get(f"{base}/days").json()
    assert r["max_people"] == 20 and r["configured"] is True
    assert r["days"][0] == LUNEDI.isoformat() and len(r["days"]) == 61
    orari = client.get(f"{base}/times", params={"date": MARTEDI.isoformat()}).json()["times"]
    assert orari[0] == "19:00" and orari[-1] == "22:00" and len(orari) == 13


@pytest.mark.parametrize(
    "campi",
    [
        {"people": 0},
        {"people": 21},
        {"time": "18:45"},
        {"time": "20:10"},
        {"date": "2027-01-03"},
        {"date": "2027-06-01"},
        {"email": "non-una-email"},
        {"phone": "abc"},
        {"name": "  "},
        {"note": "Allergia alle noci"},
        {"note": "x" * 501, "note_consent": True},
    ],
)
def test_richieste_non_valide_422(client, db, locale, campi):
    assert _prenota(client, **campi).status_code == 422
    assert db.scalar(select(Reservation.id)) is None


def test_nota_con_consenso(client, db, locale):
    r = _prenota(client, note=" Allergia alle noci ", note_consent=True)
    assert r.json()["note"] == "Allergia alle noci"
    assert db.scalar(select(Reservation)).note_consent_at is not None
    # Una nota vuota non richiede (e non registra) nessun consenso.
    vuota = _prenota(client, note="   ")
    assert vuota.status_code == 201 and vuota.json()["note"] is None


def test_modulo_spento_non_si_prenota(client, db, locale):
    locale.reservations_enabled = False
    db.flush()
    base = "/api/public/restaurants/da-gino"
    assert client.get(base).json()["reservations_enabled"] is False
    assert client.get(f"{base}/reservations/days").status_code == 404
    assert _prenota(client).status_code == 409


def test_ristorante_disattivato_404(client, db, locale):
    locale.active = False
    db.flush()
    assert _prenota(client).status_code == 404


def test_modulo_acceso_senza_orari(client, db, locale):
    db.query(ReservationWindow).delete()
    r = client.get("/api/public/restaurants/da-gino/reservations/days").json()
    assert r["configured"] is False and r["days"] == []
    assert _prenota(client).status_code == 409


def test_token_sbagliato_o_assente_stesso_404(client, locale):
    _prenota(client)
    senza = client.get("/api/public/reservation")
    sbagliato = client.get("/api/public/reservation", headers=_link("x" * 43))
    assert senza.status_code == sbagliato.status_code == 404
    assert senza.json() == sbagliato.json()


def test_link_sbagliati_limitati(orologio, client, locale, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_public_fail_max", 3)
    token = _prenota(client).json()["token"]
    for _ in range(3):
        assert client.get("/api/public/reservation", headers=_link("no")).status_code == 404
    assert client.get("/api/public/reservation", headers=_link(token)).status_code == 429


def test_invio_limitato_per_email_e_per_ip(orologio, client, locale, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_reservation_email_max", 2)
    monkeypatch.setattr(settings, "rate_limit_reservation_ip_max", 4)
    assert _prenota(client, people=99).status_code == 422  # non consuma tentativi
    assert [_prenota(client).status_code for _ in range(3)] == [201, 201, 429]
    assert _prenota(client, email="b@example.com").status_code == 201
    r = _prenota(client, email="c@example.com")
    assert r.status_code == 429 and r.json()["detail"].startswith("Troppi tentativi")


# ---------- cliente registrato ----------


def test_area_cliente_solo_le_proprie(client, locale, customer_header, make_customer):
    from app.security import create_customer_token

    anna, _ = customer_header()
    altro = {
        "Authorization": f"Bearer {create_customer_token(make_customer(email='b@example.com'))}"
    }
    mia = _prenota(client, headers=anna).json()
    assert [p["id"] for p in client.get("/api/customer/reservations", headers=anna).json()] == [
        mia["id"]
    ]
    assert client.get("/api/customer/reservations", headers=altro).json() == []
    url = f"/api/customer/reservations/{mia['id']}"
    assert client.post(f"{url}/cancel", headers=altro).status_code == 404
    assert client.delete(f"{url}/note", headers=altro).status_code == 404
    assert client.post(f"{url}/cancel", headers=anna).json()["status"] == "CANCELLED"
    assert client.get("/api/customer/reservations").status_code == 401


def test_ospite_mai_collegato_a_un_account_con_la_stessa_email(client, locale, customer_header):
    anna, _ = customer_header(email="anna@example.com")
    assert _prenota(client).status_code == 201  # da ospite, con l'email di Anna
    assert client.get("/api/customer/reservations", headers=anna).json() == []


# ---------- passaggi di stato ----------


def _azione(client, staff_h, r, nome, motivo=None):
    corpo = None if nome == "confirm" else {"reason": motivo}
    return client.post(f"/api/reservations/{r['id']}/{nome}", json=corpo, headers=staff_h)


def _annulla(client, r):
    return client.post("/api/public/reservation/cancel", headers=_link(r["token"]))


@pytest.mark.parametrize("ruolo", [UserRole.ADMIN, UserRole.WAITER])
def test_conferma_e_rifiuto_di_admin_e_camerieri(client, staff, ruolo):
    h = staff(ruolo)
    a, b = _prenota(client).json(), _prenota(client).json()
    assert _azione(client, h, a, "confirm").json()["status"] == "CONFIRMED"
    r = _azione(client, h, b, "reject", " Siamo al completo ")
    assert (r.json()["status"], r.json()["reason"]) == ("REJECTED", "Siamo al completo")
    vista = client.get("/api/public/reservation", headers=_link(b["token"])).json()
    assert vista["status"] == "REJECTED" and vista["reason"] == "Siamo al completo"
    assert vista["can_cancel"] is False


# stato di partenza -> azioni permesse
PERMESSE = {
    "PENDING": {"confirm", "reject", "cancel"},
    "CONFIRMED": {"revoke", "cancel"},
    "REJECTED": set(),
    "CANCELLED": set(),
    "REVOKED": set(),
}


@pytest.mark.parametrize("partenza", PERMESSE)
@pytest.mark.parametrize("azione", ["confirm", "reject", "revoke", "cancel"])
def test_tabella_degli_stati(client, db, staff, partenza, azione):
    h = staff()
    r = _prenota(client).json()
    riga = db.get(Reservation, r["id"])
    riga.status = ReservationStatus(partenza)
    db.flush()
    esito = _annulla(client, r) if azione == "cancel" else _azione(client, h, r, azione)
    assert esito.status_code == (200 if azione in PERMESSE[partenza] else 409)
    if esito.status_code == 409:
        db.refresh(riga)
        assert riga.status == partenza


@pytest.mark.parametrize("azione", ["confirm", "reject", "cancel"])
def test_scaduta_all_orario_prenotato(client, ora, staff, azione):
    h = staff()
    r = _prenota(client).json()
    ora.t = _roma(MARTEDI, "20:30")
    vista = client.get("/api/public/reservation", headers=_link(r["token"])).json()
    assert vista["status"] == "EXPIRED" and vista["can_cancel"] is False
    assert client.get("/api/reservations", headers=h).json()[0]["status"] == "EXPIRED"
    assert client.get("/api/reservations/summary", headers=h).json()["pending"] == 0
    esito = _annulla(client, r) if azione == "cancel" else _azione(client, h, r, azione)
    assert esito.status_code == 409


def test_confermata_non_si_disdice_dopo_l_orario(client, ora, staff):
    h = staff()
    r = _prenota(client).json()
    _azione(client, h, r, "confirm")
    ora.t = _roma(MARTEDI, "20:30")
    assert _azione(client, h, r, "revoke").status_code == 409
    assert _annulla(client, r).status_code == 409


def test_togliere_la_nota_senza_annullare(client, staff):
    h = staff()
    r = _prenota(client, note="Celiachia", note_consent=True).json()
    assert client.get("/api/reservations", headers=h).json()[0]["note"] == "Celiachia"
    tolta = client.delete("/api/public/reservation/note", headers=_link(r["token"]))
    assert tolta.json()["note"] is None and tolta.json()["status"] == "PENDING"
    vista = client.get("/api/reservations", headers=h).json()[0]
    assert vista["note"] is None and vista["note_removed"] is True


# ---------- elenco, riepilogo e regole del locale ----------


def test_elenco_da_oggi_e_passate(client, ora, staff):
    h = staff()
    oggi = _prenota(client, date=LUNEDI.isoformat()).json()["id"]
    domani = _prenota(client).json()["id"]

    def ids(scope):
        r = client.get("/api/reservations", params={"scope": scope}, headers=h)
        return [x["id"] for x in r.json()]

    ora.t = _roma(LUNEDI, "23:00")  # quelle di oggi restano visibili fino a mezzanotte
    assert ids("upcoming") == [oggi, domani] and ids("past") == []
    ora.t = _roma(MARTEDI, "00:01")
    assert ids("upcoming") == [domani] and ids("past") == [oggi]


def test_modulo_spento_restano_gestibili_le_future(client, db, ora, locale, staff):
    h = staff()

    def riepilogo():
        return client.get("/api/reservations/summary", headers=h).json()

    r = _prenota(client).json()
    locale.reservations_enabled = False
    db.flush()
    assert riepilogo() == {"enabled": False, "visible": True, "pending": 1}
    assert _azione(client, h, r, "confirm").status_code == 200
    assert _annulla(client, r).status_code == 200
    assert riepilogo() == {"enabled": False, "visible": False, "pending": 0}


IMPOSTAZIONI = {
    "max_people": 8,
    "min_notice_hours": 24,
    "max_advance_days": 10,
    "windows": [
        {"weekday": 1, "first_time": "19:00", "last_time": "21:30"},
        {"weekday": 1, "first_time": "12:00", "last_time": "13:30"},
    ],
}


def test_admin_cambia_le_regole_senza_toccare_le_prenotazioni(client, staff):
    h = staff(UserRole.ADMIN)
    r = _prenota(client, people=12).json()
    esito = client.put("/api/reservations/settings", json=IMPOSTAZIONI, headers=h)
    assert esito.status_code == 200
    assert [w["first_time"] for w in esito.json()["windows"]] == ["12:00", "19:00"]
    assert client.get("/api/reservations/settings", headers=h).json() == esito.json()
    assert _prenota(client, people=9).status_code == 422
    vista = client.get("/api/public/reservation", headers=_link(r["token"])).json()
    assert vista["people"] == 12 and vista["status"] == "PENDING"


def test_cameriere_legge_ma_non_cambia_le_regole(client, staff):
    h = staff(UserRole.WAITER)
    letta = client.get("/api/reservations/settings", headers=h).json()
    assert (letta["max_people"], letta["min_notice_hours"], letta["max_advance_days"]) == (
        20,
        2,
        60,
    )
    assert client.put("/api/reservations/settings", json=IMPOSTAZIONI, headers=h).status_code == 403


@pytest.mark.parametrize(
    "fasce",
    [
        [("20:00", "19:00")],
        [("19:00", "21:00"), ("21:00", "22:00")],
        [("19:10", "21:00")],
    ],
)
def test_fasce_non_valide_422(client, staff, fasce):
    windows = [{"weekday": 0, "first_time": a, "last_time": b} for a, b in fasce]
    r = client.put(
        "/api/reservations/settings",
        json=IMPOSTAZIONI | {"windows": windows},
        headers=staff(UserRole.ADMIN),
    )
    assert r.status_code == 422


def test_regole_a_modulo_spento_409(client, db, locale, staff):
    h = staff(UserRole.ADMIN)
    locale.reservations_enabled = False
    db.flush()
    assert client.put("/api/reservations/settings", json=IMPOSTAZIONI, headers=h).status_code == 409


def test_modulo_lo_accende_solo_l_admin_centrale(client, db, make_user, staff):
    capo = {
        "Authorization": f"Bearer {create_access_token(make_user('capo', UserRole.SUPERADMIN))}"
    }
    nuovo = client.post(
        "/api/platform/restaurants", json={"name": "Da Lia", "slug": "da-lia"}, headers=capo
    ).json()
    assert nuovo["reservations_enabled"] is False
    url = f"/api/platform/restaurants/{nuovo['id']}"
    corpo = {"reservations_enabled": True}
    assert client.patch(url, json=corpo, headers=staff(UserRole.ADMIN)).status_code == 403
    assert client.patch(url, json=corpo, headers=capo).json()["reservations_enabled"] is True
    # L'admin centrale non vede le prenotazioni.
    for percorso in ("", "/summary", "/settings"):
        assert client.get(f"/api/reservations{percorso}", headers=capo).status_code == 403


# ---------- email ----------


def test_email_a_ogni_passaggio_senza_nome_ne_nota(client, posta, staff):
    h = staff()
    a = _prenota(client, note="Allergia alle noci", note_consent=True).json()
    b = _prenota(client).json()
    _azione(client, h, a, "confirm")
    _azione(client, h, a, "revoke", "Guasto in cucina")
    _azione(client, h, b, "reject", "Siamo al completo")

    oggetti = [m["subject"] for m in posta]
    assert oggetti == [
        "Richiesta di prenotazione ricevuta · Da Gino",
        "Richiesta di prenotazione ricevuta · Da Gino",
        "Prenotazione confermata · Da Gino",
        "Prenotazione disdetta dal ristorante · Da Gino",
        "Prenotazione non accettata · Da Gino",
    ]
    assert all(m["to"] == "anna@example.com" for m in posta)
    for m in posta:
        assert "martedì 5 gennaio 2027, ore 20:30" in m["text"] and "4 persone" in m["text"]
        assert "Anna" not in m["text"] and "noci" not in m["text"]
        assert re.search(r"/prenotazione#token=[\w-]{43}", m["text"])
    assert "Guasto in cucina" in posta[3]["text"] and "Siamo al completo" in posta[4]["text"]


def test_un_errore_di_invio_non_cambia_la_risposta(client, db, locale, monkeypatch, caplog):
    import httpx

    from app import email as email_module

    monkeypatch.setattr("app.reservation_emails.send_email", email_module.send_email)
    monkeypatch.setattr(settings, "resend_api_key", "chiave-finta")
    monkeypatch.setattr(settings, "email_from", "noreply@example.com")

    def _cade(*_a, **_kw):
        raise httpx.ConnectError("giù")

    monkeypatch.setattr(email_module.httpx, "post", _cade)
    r = _prenota(client, note="Allergia alle noci", note_consent=True)
    assert r.status_code == 201 and db.get(Reservation, r.json()["id"]) is not None
    assert "noci" not in caplog.text


# ---------- dati personali (ADR 0007) ----------

PERSONALI = (
    "name",
    "email",
    "phone",
    "note",
    "note_consent_at",
    "reason",
    "token",
    "customer_id",
    "decided_by",
)


def test_dopo_30_giorni_i_dati_si_cancellano(client, db, ora, staff, customer_header):
    h = staff()
    anna, _ = customer_header()
    r = _prenota(client, headers=anna, note="Celiachia", note_consent=True).json()
    _azione(client, h, r, "reject", "Pieno")
    riga = db.get(Reservation, r["id"])

    confine = riga.starts_at + timedelta(days=30)
    ora.t = confine - timedelta(seconds=1)
    assert logica.anonimizza_scadute(db, ora.t) == 0
    assert client.get("/api/public/reservation", headers=_link(r["token"])).status_code == 200

    ora.t = confine
    # Anche se la pulizia non è ancora passata nessuno legge più nulla.
    assert client.get("/api/public/reservation", headers=_link(r["token"])).status_code == 404
    assert client.get("/api/customer/reservations", headers=anna).json() == []
    assert client.get("/api/reservations", params={"scope": "past"}, headers=h).json() == []

    assert logica.anonimizza_scadute(db, ora.t) == 1
    db.refresh(riga)
    assert all(getattr(riga, c) is None for c in PERSONALI)
    assert (riga.people, riga.status) == (4, ReservationStatus.REJECTED)
    assert logica.anonimizza_scadute(db, ora.t) == 0


def test_una_nuova_prenotazione_fa_la_pulizia(client, db, ora, locale):
    vecchia = db.get(Reservation, _prenota(client).json()["id"])
    ora.t = _roma(MARTEDI + timedelta(days=31), "10:00")
    assert _prenota(client, date=(MARTEDI + timedelta(days=32)).isoformat()).status_code == 201
    db.refresh(vecchia)
    assert vecchia.name is None and vecchia.anonymized_at is not None


def test_eliminare_l_account_annulla_e_cancella_i_dati(client, db, ora, staff, customer_header):
    h = staff()
    anna, _ = customer_header(password="una-password-buona")
    passata = _prenota(client, headers=anna, date=LUNEDI.isoformat()).json()
    _azione(client, h, passata, "confirm")
    ora.t = _roma(LUNEDI, "23:00")
    futura = _prenota(client, headers=anna).json()
    ospite = _prenota(client).json()

    r = client.request(
        "DELETE", "/api/customer/me", json={"password": "una-password-buona"}, headers=anna
    )
    assert r.status_code == 204
    righe = {x["id"]: x for x in client.get("/api/reservations", headers=h).json()}
    assert righe[futura["id"]]["status"] == "CANCELLED"
    assert righe[passata["id"]]["status"] == "CONFIRMED"
    assert righe[futura["id"]]["name"] is righe[passata["id"]]["phone"] is None
    assert righe[ospite["id"]]["name"] == "Anna Russo"  # l'ospite non è toccato
    assert client.get("/api/public/reservation", headers=_link(futura["token"])).status_code == 404


# ---------- niente dati personali negli errori ----------


@pytest.mark.parametrize("campo", ["name", "note"])
def test_carattere_nul_rifiutato_prima_del_db(client, locale, campo):
    corpo = {campo: "Noci\x00", "note_consent": True}
    assert _prenota(client, **corpo).status_code == 422


def test_un_errore_del_db_non_riporta_i_valori(engine):
    # Il messaggio dell'eccezione finisce nel log del server.
    with SessionLocal() as db, pytest.raises(SQLAlchemyError) as errore:
        db.execute(text("SELECT 1 FROM tabella_inesistente WHERE nota = :n"), {"n": "celiachia"})
    assert "celiachia" not in str(errore.value)
