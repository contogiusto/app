"""Statistiche del ristoratore (intent 0010): le definizioni del design, in `app/stats.py`."""

import json
from datetime import date, datetime
from decimal import Decimal

import pytest

from app import stats
from app.errors import Invalid
from app.models import (
    Customer,
    MenuItem,
    OrderItem,
    Payment,
    PaymentMethod,
    PaymentMode,
    PaymentStatus,
    Restaurant,
    RestaurantTable,
    SessionStatus,
    TableSession,
)

OGGI = date(2026, 3, 15)


def ts(valore: str) -> datetime:
    """Istante con fuso esplicito, es. '2026-03-10T23:30+01:00'."""
    return datetime.fromisoformat(valore)


class Locale:
    """Costruisce i dati di un ristorante con istanti scelti dal test."""

    def __init__(self, db, slug="trattoria"):
        self.db = db
        self.r = Restaurant(name=slug.title(), slug=slug)
        db.add(self.r)
        db.flush()
        self.tavolo = RestaurantTable(restaurant_id=self.r.id, number=1, qr_token=f"tk-{slug}")
        db.add(self.tavolo)
        db.flush()
        self._piatti: dict[str, MenuItem] = {}

    def piatto(self, nome, categoria="Primi", prezzo="10.00", available=True):
        if nome not in self._piatti:
            p = MenuItem(
                restaurant_id=self.r.id,
                name=nome,
                category=categoria,
                price=Decimal(prezzo),
                available=available,
            )
            self.db.add(p)
            self.db.flush()
            self._piatti[nome] = p
        return self._piatti[nome]

    def sessione(self, aperta, chiusa=None, coperti=2):
        s = TableSession(
            table_id=self.tavolo.id,
            coperti=coperti,
            opened_at=ts(aperta),
            closed_at=ts(chiusa) if chiusa else None,
            status=SessionStatus.CLOSED if chiusa else SessionStatus.OPEN,
        )
        self.db.add(s)
        self.db.flush()
        return s

    def ordine(self, sessione, nome, quantita=1, prezzo="10.00", **kw):
        piatto = self.piatto(nome, **kw)
        riga = OrderItem(
            session_id=sessione.id,
            menu_item_id=piatto.id,
            quantity=quantita,
            unit_price=Decimal(prezzo),
        )
        self.db.add(riga)
        self.db.flush()
        return riga

    def paga(
        self,
        sessione,
        importo,
        quando,
        mode=PaymentMode.ROMANA,
        method=PaymentMethod.ONLINE,
        status=PaymentStatus.COMPLETED,
        cliente=None,
        nickname="Ospite",
    ):
        p = Payment(
            session_id=sessione.id,
            amount=Decimal(importo),
            mode=mode,
            method=method,
            status=status,
            customer_nickname=nickname,
            customer_id=cliente.id if cliente else None,
            created_at=ts(quando),
        )
        self.db.add(p)
        self.db.flush()
        return p


def _cliente(db, n, city=None):
    c = Customer(
        email=f"cliente{n}@example.com",
        password_hash="x",
        first_name=f"Nome{n}",
        last_name=f"Cognome{n}",
        city=city,
    )
    db.add(c)
    db.flush()
    return c


def calcola(db, locale, dal, al, oggi=OGGI):
    return stats.statistiche(db, locale.r.id, dal, al, oggi)


# --- Incassato e giorni ---------------------------------------------------------------------


def test_incassato_conta_solo_i_completati_e_i_contanti_da_confermare_stanno_a_parte(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "12.50", "2026-03-10T21:00+01:00")  # online
    loc.paga(s, "7.25", "2026-03-10T21:05+01:00", method=PaymentMethod.CASH)  # contante confermato
    loc.paga(
        s, "3.10", "2026-03-10T21:10+01:00", mode=PaymentMode.AMOUNT, method=PaymentMethod.CASH
    )
    loc.paga(
        s,
        "9.99",
        "2026-03-10T21:15+01:00",
        method=PaymentMethod.CASH,
        status=PaymentStatus.CASH,
    )

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    assert out.period.revenue == Decimal("22.85")
    assert out.period.payments == 3
    assert out.period.pending_cash == Decimal("9.99")
    assert out.period.pending_cash_payments == 1


def test_il_giorno_va_da_mezzanotte_a_mezzanotte_ora_italiana(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "1.00", "2026-03-10T23:30+01:00")  # ieri (il 10)
    loc.paga(s, "2.00", "2026-03-11T00:30+01:00")  # in UTC è ancora il 10: conta per l'11

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 11))

    giorni = {d.date: d.revenue for d in out.daily}
    assert giorni == {date(2026, 3, 10): Decimal("1.00"), date(2026, 3, 11): Decimal("2.00")}


@pytest.mark.parametrize(
    ("quando", "giorno"),
    [
        ("2026-03-29T00:30+01:00", date(2026, 3, 29)),  # notte del passaggio all'ora legale
        ("2026-03-29T23:30+02:00", date(2026, 3, 29)),
        ("2026-10-25T00:30+02:00", date(2026, 10, 25)),  # notte del ritorno all'ora solare
        ("2026-10-25T23:30+01:00", date(2026, 10, 25)),
    ],
)
def test_i_cambi_d_ora_non_spostano_i_pagamenti_di_giorno(db, quando, giorno):
    loc = Locale(db)
    s = loc.sessione("2026-03-01T20:00+01:00")
    loc.paga(s, "5.00", quando)

    out = calcola(db, loc, giorno, giorno, oggi=giorno)

    assert out.period.revenue == Decimal("5.00")


def test_andamento_con_tutti_i_giorni_e_periodo_precedente(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-01T20:00+01:00")
    loc.paga(s, "4.00", "2026-03-02T13:00+01:00")  # periodo precedente, 2° giorno
    loc.paga(s, "10.00", "2026-03-04T13:00+01:00")  # periodo, 1° giorno
    loc.paga(s, "6.00", "2026-03-06T13:00+01:00")  # periodo, 3° giorno

    out = calcola(db, loc, date(2026, 3, 4), date(2026, 3, 6))

    assert out.previous_period.from_date == date(2026, 3, 1)
    assert out.previous_period.to_date == date(2026, 3, 3)
    assert out.previous_period.revenue == Decimal("4.00")
    assert [(d.date, d.revenue, d.previous_revenue) for d in out.daily] == [
        (date(2026, 3, 4), Decimal("10.00"), Decimal("0")),
        (date(2026, 3, 5), Decimal("0"), Decimal("4.00")),
        (date(2026, 3, 6), Decimal("6.00"), Decimal("0")),
    ]


def test_oggi_e_mese_in_corso_ci_sono_sempre(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-01T20:00+01:00")
    loc.paga(s, "3.00", "2026-02-28T13:00+01:00")  # mese scorso
    loc.paga(s, "5.00", "2026-03-01T13:00+01:00")
    loc.paga(s, "7.00", "2026-03-15T13:00+01:00")  # oggi

    out = calcola(db, loc, date(2026, 1, 1), date(2026, 1, 31))

    assert out.period.revenue == Decimal("0")
    assert out.today.from_date == out.today.to_date == OGGI
    assert out.today.revenue == Decimal("7.00")
    assert out.month_to_date.from_date == date(2026, 3, 1)
    assert out.month_to_date.revenue == Decimal("12.00")


def test_orari_per_ora_italiana(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "5.00", "2026-03-10T13:10+01:00")
    loc.paga(s, "6.00", "2026-03-10T13:50+01:00")
    loc.paga(s, "9.00", "2026-03-10T21:00+01:00")

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    ore = {h.hour: (h.revenue, h.payments) for h in out.hourly}
    assert len(out.hourly) == 24
    assert ore[13] == (Decimal("11.00"), 2)
    assert ore[21] == (Decimal("9.00"), 1)
    assert ore[12] == (Decimal("0"), 0)


def test_modi_e_metodi_di_pagamento(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "10.00", "2026-03-10T21:00+01:00", mode=PaymentMode.ROMANA)
    loc.paga(s, "10.00", "2026-03-10T21:01+01:00", mode=PaymentMode.SPLIT)
    loc.paga(s, "4.00", "2026-03-10T21:02+01:00", mode=PaymentMode.OWN)
    loc.paga(
        s, "6.00", "2026-03-10T21:03+01:00", mode=PaymentMode.AMOUNT, method=PaymentMethod.CASH
    )
    loc.paga(  # contante non confermato: fuori dalle ripartizioni dell'incassato
        s,
        "50.00",
        "2026-03-10T21:04+01:00",
        method=PaymentMethod.CASH,
        status=PaymentStatus.CASH,
    )

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    modi = {m.mode: (m.revenue, m.payments) for m in out.modes}
    assert modi == {
        PaymentMode.ROMANA: (Decimal("10.00"), 1),
        PaymentMode.SPLIT: (Decimal("10.00"), 1),
        PaymentMode.OWN: (Decimal("4.00"), 1),
        PaymentMode.AMOUNT: (Decimal("6.00"), 1),
    }
    metodi = {m.method: (m.revenue, m.payments) for m in out.methods}
    assert metodi == {
        PaymentMethod.ONLINE: (Decimal("24.00"), 3),
        PaymentMethod.CASH: (Decimal("6.00"), 1),
    }


# --- Tavoli, coperti, piatti -----------------------------------------------------------------


def test_tavoli_serviti_coperti_e_scontrino_medio(db):
    loc = Locale(db)
    a = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00", coperti=2)
    b = loc.sessione("2026-03-10T20:30+01:00", "2026-03-11T00:15+01:00", coperti=4)  # chiude l'11
    aperta = loc.sessione("2026-03-10T21:00+01:00", coperti=3)  # ancora aperta: non servita
    loc.paga(a, "30.00", "2026-03-10T21:50+01:00")
    loc.paga(b, "50.00", "2026-03-11T00:10+01:00")
    loc.paga(aperta, "10.00", "2026-03-10T21:30+01:00")

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    assert out.tables.served == 1
    assert out.tables.coperti == 2
    assert out.tables.avg_per_table == Decimal("30.00")
    assert out.tables.avg_per_coperto == Decimal("15.00")

    due_giorni = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 11))
    assert due_giorni.tables.served == 2
    assert due_giorni.tables.coperti == 6
    assert due_giorni.tables.avg_per_table == Decimal("40.00")
    assert due_giorni.tables.avg_per_coperto == Decimal("13.33")


def test_senza_tavoli_le_medie_sono_assenti(db):
    loc = Locale(db)
    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))
    assert out.tables.served == 0
    assert out.tables.avg_per_table is None
    assert out.tables.avg_per_coperto is None


def test_piatti_e_categorie_con_i_prezzi_dell_ordine(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
    loc.ordine(s, "Carbonara", 2, "11.00", categoria="Primi")
    loc.ordine(s, "Tiramisù", 3, "5.00", categoria="Dolci", available=False)
    # Il prezzo nel menu cambia dopo l'ordine: conta quello congelato nell'ordine.
    loc.piatto("Carbonara").price = Decimal("99.00")
    altra = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T23:00+01:00")
    loc.ordine(altra, "Carbonara", 1, "12.00")
    fuori = loc.sessione("2026-03-09T20:00+01:00", "2026-03-09T22:00+01:00")
    loc.ordine(fuori, "Carbonara", 10, "11.00")  # tavolo di un altro giorno
    db.flush()

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    piatti = {d.name: (d.category, d.quantity, d.value) for d in out.dishes}
    assert piatti == {
        "Carbonara": ("Primi", 3, Decimal("34.00")),
        "Tiramisù": ("Dolci", 3, Decimal("15.00")),
    }
    categorie = {c.name: (c.quantity, c.value) for c in out.categories}
    assert categorie == {"Primi": (3, Decimal("34.00")), "Dolci": (3, Decimal("15.00"))}


def test_piatto_rinominato_compare_col_nome_attuale(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
    loc.ordine(s, "Pasta", 1, "9.00")
    loc.piatto("Pasta").name = "Pasta al pomodoro"
    db.flush()

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))
    assert [d.name for d in out.dishes] == ["Pasta al pomodoro"]


# --- Isolamento -------------------------------------------------------------------------------


def test_i_dati_di_un_altro_ristorante_non_entrano(db):
    mio = Locale(db, "mio")
    altro = Locale(db, "altro")
    for loc, importo in ((mio, "10.00"), (altro, "99.00")):
        s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
        loc.ordine(s, f"Piatto {loc.r.slug}", 1, importo)
        loc.paga(s, importo, "2026-03-10T21:00+01:00", cliente=_cliente(db, loc.r.slug))

    out = calcola(db, mio, date(2026, 3, 10), date(2026, 3, 10))

    assert out.period.revenue == Decimal("10.00")
    assert out.tables.served == 1
    assert [d.name for d in out.dishes] == ["Piatto mio"]
    assert out.customers.account_payments == 1


# --- Clienti (solo aggregati) -----------------------------------------------------------------


def _clienti_al_tavolo(db, loc, citta, quando="2026-03-10T21:00+01:00", importo="20.00"):
    clienti = []
    for i, c in enumerate(citta):
        cliente = _cliente(db, f"{loc.r.slug}-{len(clienti)}-{i}-{quando[:10]}", city=c)
        s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
        loc.paga(s, importo, quando, cliente=cliente, nickname=f"Nick {cliente.first_name}")
        clienti.append(cliente)
    return clienti


def test_pagamenti_da_account_e_da_ospite(db):
    loc = Locale(db)
    _clienti_al_tavolo(db, loc, ["Milano"] * stats.K_ANONIMATO, importo="10.00")
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "4.00", "2026-03-10T21:01+01:00")
    loc.paga(
        s, "6.00", "2026-03-10T21:02+01:00", mode=PaymentMode.AMOUNT, method=PaymentMethod.CASH
    )

    c = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)).customers

    assert c.sufficient is True
    assert (c.account_payments, c.account_revenue) == (5, Decimal("50.00"))
    assert (c.guest_payments, c.guest_revenue) == (2, Decimal("10.00"))


def test_sotto_la_soglia_solo_i_conteggi(db):
    """ADR 0005: con meno di K clienti nessun importo, nemmeno da account o da ospite (con un
    cliente solo l'incassato da account sarebbe la sua spesa; quello da ospite, sottratto dal
    totale, darebbe lo stesso numero)."""
    loc = Locale(db)
    _clienti_al_tavolo(db, loc, ["Milano"])
    s = loc.sessione("2026-03-10T20:00+01:00")
    loc.paga(s, "4.00", "2026-03-10T21:01+01:00")

    c = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)).customers

    assert c.sufficient is False
    assert (c.account_payments, c.guest_payments) == (1, 1)
    assert c.account_revenue is None
    assert c.guest_revenue is None
    assert c.customers is None
    assert c.avg_spend is None
    assert c.avg_visits is None
    assert c.new_customers is None
    assert c.returning_customers is None
    assert c.cities == []


def _abituali(db, loc, n):
    """`n` clienti venuti a febbraio e tornati due volte a marzo (15 € a visita)."""
    clienti = _clienti_al_tavolo(db, loc, ["Milano"] * n, quando="2026-02-10T21:00+01:00")
    for cliente in clienti:
        for giorno in ("10", "12"):
            s = loc.sessione(f"2026-03-{giorno}T20:00+01:00", f"2026-03-{giorno}T22:00+01:00")
            loc.paga(s, "15.00", f"2026-03-{giorno}T21:00+01:00", cliente=cliente)
    return clienti


def test_clienti_nuovi_di_ritorno_e_medie(db):
    loc = Locale(db)
    _abituali(db, loc, 5)
    _clienti_al_tavolo(db, loc, ["Milano", None, "", "Lodi", "Pavia"], importo="10.00")

    c = calcola(db, loc, date(2026, 3, 1), date(2026, 3, 31)).customers

    assert c.sufficient is True
    assert c.customers == 10
    assert c.new_customers == 5
    assert c.returning_customers == 5
    assert c.avg_visits == Decimal("1.5")  # (5 × 2 + 5 × 1) / 10
    assert c.avg_spend == Decimal("20.00")  # (5 × 30 + 5 × 10) / 10


def test_nuovi_o_di_ritorno_sotto_la_soglia_non_si_mostrano(db):
    """Se uno dei due gruppi ha meno di K clienti non si mostrano né l'uno né l'altro
    (l'altro si ricaverebbe dal totale)."""
    loc = Locale(db)
    _abituali(db, loc, 2)
    _clienti_al_tavolo(db, loc, ["Milano"] * 4, importo="10.00")

    c = calcola(db, loc, date(2026, 3, 1), date(2026, 3, 31)).customers

    assert c.sufficient is True
    assert c.customers == 6
    assert c.new_customers is None
    assert c.returning_customers is None


def test_citta_normalizzate_e_gruppi_piccoli_accorpati(db):
    loc = Locale(db)
    _clienti_al_tavolo(
        db,
        loc,
        ["Milano", " milano ", "MILANO", "Milano", "milano"]
        + ["Lodi", "Pavia", "Pavia", None, "Como"],
    )

    c = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)).customers

    assert [(g.name, g.customers) for g in c.cities] == [
        ("Milano", 5),
        (stats.ALTRE_CITTA, 5),
    ]


def test_altre_citta_sotto_la_soglia_non_si_mostrano(db):
    loc = Locale(db)
    _clienti_al_tavolo(db, loc, ["Milano"] * 5 + ["Lodi"])

    c = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)).customers

    assert [(g.name, g.customers) for g in c.cities] == [("Milano", 5)]


def test_nessun_dato_personale_nella_risposta_ne_nel_csv(db):
    loc = Locale(db)
    clienti = _clienti_al_tavolo(db, loc, ["Milano"] * 6)
    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10))

    testi = [out.model_dump_json(), stats.csv_statistiche(out, "trattoria")]
    for testo in testi:
        for c in clienti:
            for dato in (c.email, c.first_name, c.last_name, f"Nick {c.first_name}"):
                assert dato not in testo
    sezione = json.loads(out.customers.model_dump_json())
    assert not [k for k in sezione if "id" in k.split("_")]
    for c in clienti:
        assert f'"id": {c.id},' not in out.model_dump_json(indent=1)


# --- Periodo ----------------------------------------------------------------------------------


def test_periodo_rovesciato_o_troppo_lungo(db):
    loc = Locale(db)
    with pytest.raises(Invalid):
        calcola(db, loc, date(2026, 3, 10), date(2026, 3, 9))
    with pytest.raises(Invalid):
        calcola(db, loc, date(2025, 1, 1), date(2026, 1, 2))
    calcola(db, loc, date(2025, 1, 2), date(2026, 1, 2))  # 366 giorni: va bene


# --- CSV --------------------------------------------------------------------------------------


def test_csv_in_formato_italiano_con_gli_stessi_numeri(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00", coperti=3)
    loc.ordine(s, "Carbonara", 2, "1234.50")
    loc.paga(s, "1234.50", "2026-03-10T21:00+01:00")

    out = calcola(db, loc, date(2026, 3, 10), date(2026, 3, 11))
    testo = stats.csv_statistiche(out, "trattoria")

    assert testo.startswith("\ufeff")
    righe = testo.lstrip("\ufeff").splitlines()
    assert "Statistiche;trattoria;10/03/2026;11/03/2026" in righe
    assert "Incassato;1234,50" in righe
    assert "10/03/2026;1234,50;1;0,00" in righe
    assert "11/03/2026;0,00;0;0,00" in righe
    assert "Carbonara;Primi;2;2469,00" in righe
    assert "" in righe  # le sezioni sono separate da righe vuote


@pytest.mark.parametrize("nome", ["=SOMMA(A1)", "+39 pizza", "-sconto", "@cmd", "\tvuoto"])
def test_csv_neutralizza_le_formule(db, nome):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
    loc.ordine(s, nome, 1, "5.00")

    testo = stats.csv_statistiche(calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)), "x")

    assert f"'{nome};Primi;1;5,00" in testo


def test_csv_mette_tra_virgolette_i_testi_con_separatori(db):
    loc = Locale(db)
    s = loc.sessione("2026-03-10T20:00+01:00", "2026-03-10T22:00+01:00")
    loc.ordine(s, 'Pasta; "speciale"', 1, "5.00")

    testo = stats.csv_statistiche(calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)), "x")

    assert '"Pasta; ""speciale""";Primi;1;5,00' in testo


# --- API ----------------------------------------------------------------------------------------

PERIODO = {"from": "2026-03-01", "to": "2026-03-31"}


def test_api_solo_admin(client, auth_header, make_user):
    from app.models import UserRole

    assert client.get("/api/stats", params=PERIODO).status_code == 401
    waiter = auth_header(UserRole.WAITER)
    assert client.get("/api/stats", params=PERIODO, headers=waiter).status_code == 403
    assert client.get("/api/stats/export.csv", params=PERIODO, headers=waiter).status_code == 403
    capo = auth_header(UserRole.SUPERADMIN)
    assert client.get("/api/stats", params=PERIODO, headers=capo).status_code == 403
    assert client.get("/api/stats/export.csv", params=PERIODO, headers=capo).status_code == 403


def test_api_password_provvisoria_403(client, db, make_user):
    from app.models import UserRole
    from app.security import create_access_token

    admin = make_user("nuovo-admin", UserRole.ADMIN)
    admin.must_change_password = True
    db.flush()
    h = {"Authorization": f"Bearer {create_access_token(admin)}"}
    assert client.get("/api/stats", params=PERIODO, headers=h).status_code == 403


def test_api_restituisce_le_statistiche(client, auth_header):
    from app.models import UserRole

    r = client.get("/api/stats", params=PERIODO, headers=auth_header(UserRole.ADMIN))

    assert r.status_code == 200
    corpo = r.json()
    assert corpo["period"] == {
        "from_date": "2026-03-01",
        "to_date": "2026-03-31",
        "revenue": "0",
        "payments": 0,
        "pending_cash": "0",
        "pending_cash_payments": 0,
    }
    assert len(corpo["daily"]) == 31
    assert corpo["previous_period"]["from_date"] == "2026-01-29"
    assert corpo["customers"]["sufficient"] is False


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-03-10", "to": "2026-03-09"},
        {"from": "2025-01-01", "to": "2026-01-02"},
        {"from": "ieri", "to": "2026-01-02"},
        {"from": "2026-03-10"},
    ],
)
def test_api_periodo_non_valido_422(client, auth_header, params):
    from app.models import UserRole

    r = client.get("/api/stats", params=params, headers=auth_header(UserRole.ADMIN))
    assert r.status_code == 422


def test_api_csv_scaricabile(client, auth_header):
    from app.models import UserRole

    r = client.get("/api/stats/export.csv", params=PERIODO, headers=auth_header(UserRole.ADMIN))

    assert r.status_code == 200
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert r.headers["content-disposition"] == (
        'attachment; filename="statistiche-ristorante-di-test-2026-03-01-2026-03-31.csv"'
    )
    assert r.content.startswith("\ufeff".encode())
    assert "Statistiche;ristorante-di-test;01/03/2026;31/03/2026" in r.text


def test_csv_sotto_la_soglia_senza_importi_dei_clienti(db):
    loc = Locale(db)
    _clienti_al_tavolo(db, loc, ["Milano"], importo="37.40")

    testo = stats.csv_statistiche(calcola(db, loc, date(2026, 3, 10), date(2026, 3, 10)), "x")
    sezione = testo.split("Clienti (aggregati)")[1]

    assert "Pagamenti da account;1;\n" in sezione
    assert "37,40" not in sezione
