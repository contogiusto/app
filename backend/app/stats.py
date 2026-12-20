"""Statistiche del ristoratore (intent 0010): numeri calcolati a richiesta dai dati esistenti.

Definizioni (design 0010):
- il giorno di un fatto è la data in ora italiana del suo istante, calcolata in SQL;
- **incassato** = pagamenti `COMPLETED` (online, contanti confermati, cassa); i contanti `CASH`
  ancora da confermare si contano a parte;
- tavoli serviti = sessioni chiuse nel periodo; piatti = voci d'ordine di quei tavoli, al prezzo
  congelato nell'ordine, con nome e categoria attuali del piatto;
- clienti: **solo aggregati** con soglia `K_ANONIMATO` (ADR 0006). Nessun dato di un singolo
  cliente esce da questo modulo.

Non fa commit e filtra sempre per ristorante.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Date, Select, cast, distinct, extract, func, select
from sqlalchemy.orm import Session

from app.errors import Invalid
from app.models import (
    Customer,
    MenuItem,
    OrderItem,
    Payment,
    PaymentMethod,
    PaymentMode,
    PaymentStatus,
    RestaurantTable,
    TableSession,
)
from app.schemas import (
    StatsCityOut,
    StatsCustomersOut,
    StatsDayOut,
    StatsHourOut,
    StatsItemOut,
    StatsMethodOut,
    StatsModeOut,
    StatsOut,
    StatsPeriodOut,
    StatsTablesOut,
)

FUSO = "Europe/Rome"
MAX_GIORNI = 366
# Un gruppo di clienti più piccolo di così non si mostra da solo (ADR 0006).
K_ANONIMATO = 5
ALTRE_CITTA = "Altre o non indicate"

ZERO = Decimal("0")
CENTESIMO = Decimal("0.01")


def _giorno(colonna):
    return cast(func.timezone(FUSO, colonna), Date)


def oggi_in_italia(db: Session) -> date:
    """La data di oggi in ora italiana, letta dal database (stesso calcolo delle query)."""
    return db.scalar(select(_giorno(func.now())))


def _media(totale: Decimal, n: int, passo: Decimal = CENTESIMO) -> Decimal | None:
    if n == 0:
        return None
    return (Decimal(totale) / n).quantize(passo, rounding=ROUND_HALF_UP)


def _del_ristorante(stmt: Select, restaurant_id: int) -> Select:
    """Aggiunge i join fino al tavolo e il filtro per ristorante (su `Payment` o `TableSession`)."""
    return stmt.join(RestaurantTable, TableSession.table_id == RestaurantTable.id).where(
        RestaurantTable.restaurant_id == restaurant_id
    )


def _pagamenti(restaurant_id: int, dal: date, al: date, *colonne) -> Select:
    stmt = select(*colonne).select_from(Payment).join(TableSession)
    return _del_ristorante(stmt, restaurant_id).where(_giorno(Payment.created_at).between(dal, al))


def _completati(restaurant_id: int, dal: date, al: date, *colonne) -> Select:
    return _pagamenti(restaurant_id, dal, al, *colonne).where(
        Payment.status == PaymentStatus.COMPLETED
    )


def _somma():
    return func.coalesce(func.sum(Payment.amount), 0)


def _riepilogo(db: Session, restaurant_id: int, dal: date, al: date) -> StatsPeriodOut:
    righe = db.execute(
        _pagamenti(restaurant_id, dal, al, Payment.status, _somma(), func.count()).group_by(
            Payment.status
        )
    ).all()
    per_stato = {stato: (Decimal(totale), n) for stato, totale, n in righe}
    incassato, pagamenti = per_stato.get(PaymentStatus.COMPLETED, (ZERO, 0))
    contanti, n_contanti = per_stato.get(PaymentStatus.CASH, (ZERO, 0))
    return StatsPeriodOut(
        from_date=dal,
        to_date=al,
        revenue=incassato,
        payments=pagamenti,
        pending_cash=contanti,
        pending_cash_payments=n_contanti,
    )


def _per_giorno(
    db: Session, restaurant_id: int, dal: date, al: date
) -> dict[date, tuple[Decimal, int]]:
    giorno = _giorno(Payment.created_at)
    righe = db.execute(
        _completati(restaurant_id, dal, al, giorno, _somma(), func.count()).group_by(giorno)
    )
    return {g: (Decimal(totale), n) for g, totale, n in righe}


def _andamento(
    db: Session, restaurant_id: int, dal: date, al: date, prima_dal: date
) -> list[StatsDayOut]:
    incassi = _per_giorno(db, restaurant_id, prima_dal, al)
    giorni = (al - dal).days + 1
    vuoto = (ZERO, 0)
    giorni_out = []
    for i in range(giorni):
        incasso, pagamenti = incassi.get(dal + timedelta(days=i), vuoto)
        giorni_out.append(
            StatsDayOut(
                date=dal + timedelta(days=i),
                revenue=incasso,
                payments=pagamenti,
                previous_revenue=incassi.get(prima_dal + timedelta(days=i), vuoto)[0],
            )
        )
    return giorni_out


def _per_ora(db: Session, restaurant_id: int, dal: date, al: date) -> list[StatsHourOut]:
    ora = extract("hour", func.timezone(FUSO, Payment.created_at))
    righe = db.execute(
        _completati(restaurant_id, dal, al, ora, _somma(), func.count()).group_by(ora)
    )
    per_ora = {int(h): (Decimal(totale), n) for h, totale, n in righe}
    vuoto = (ZERO, 0)
    return [
        StatsHourOut(hour=h, revenue=per_ora.get(h, vuoto)[0], payments=per_ora.get(h, vuoto)[1])
        for h in range(24)
    ]


def _per_modo(db: Session, restaurant_id: int, dal: date, al: date):
    modi = db.execute(
        _completati(restaurant_id, dal, al, Payment.mode, _somma(), func.count()).group_by(
            Payment.mode
        )
    ).all()
    metodi = db.execute(
        _completati(restaurant_id, dal, al, Payment.method, _somma(), func.count()).group_by(
            Payment.method
        )
    ).all()
    per_modo = {m: (Decimal(t), n) for m, t, n in modi}
    per_metodo = {m: (Decimal(t), n) for m, t, n in metodi}
    return (
        [
            StatsModeOut(mode=m, revenue=per_modo[m][0], payments=per_modo[m][1])
            for m in PaymentMode
            if m in per_modo
        ],
        [
            StatsMethodOut(method=m, revenue=per_metodo[m][0], payments=per_metodo[m][1])
            for m in PaymentMethod
            if m in per_metodo
        ],
    )


def _sessioni_servite(restaurant_id: int, dal: date, al: date) -> Select:
    stmt = select(TableSession.id).select_from(TableSession)
    return _del_ristorante(stmt, restaurant_id).where(
        TableSession.closed_at.is_not(None),
        _giorno(TableSession.closed_at).between(dal, al),
    )


def _tavoli(db: Session, restaurant_id: int, dal: date, al: date) -> StatsTablesOut:
    servite = _sessioni_servite(restaurant_id, dal, al).subquery()
    serviti, coperti = db.execute(
        select(func.count(), func.coalesce(func.sum(TableSession.coperti), 0)).where(
            TableSession.id.in_(select(servite.c.id))
        )
    ).one()
    incassato = Decimal(
        db.scalar(
            select(_somma()).where(
                Payment.session_id.in_(select(servite.c.id)),
                Payment.status == PaymentStatus.COMPLETED,
            )
        )
    )
    return StatsTablesOut(
        served=serviti,
        coperti=coperti,
        revenue=incassato,
        avg_per_table=_media(incassato, serviti),
        avg_per_coperto=_media(incassato, coperti),
    )


def _piatti(db: Session, restaurant_id: int, dal: date, al: date):
    servite = _sessioni_servite(restaurant_id, dal, al).subquery()
    valore = func.sum(OrderItem.quantity * OrderItem.unit_price)
    righe = db.execute(
        select(MenuItem.name, MenuItem.category, func.sum(OrderItem.quantity), valore)
        .select_from(OrderItem)
        .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
        .where(OrderItem.session_id.in_(select(servite.c.id)))
        .group_by(MenuItem.id, MenuItem.name, MenuItem.category)
        .order_by(valore.desc(), MenuItem.name)
    ).all()
    piatti = [
        StatsItemOut(name=n, category=c, quantity=int(q), value=Decimal(v)) for n, c, q, v in righe
    ]
    per_categoria: dict[str, list] = defaultdict(lambda: [0, ZERO])
    for p in piatti:
        per_categoria[p.category][0] += p.quantity
        per_categoria[p.category][1] += p.value
    categorie = sorted(
        (StatsItemOut(name=n, quantity=q, value=v) for n, (q, v) in per_categoria.items()),
        key=lambda c: (-c.value, c.name),
    )
    return piatti, categorie


def _nome_citta(normalizzata: str) -> str:
    return " ".join(parola.capitalize() for parola in normalizzata.split())


def _clienti(db: Session, restaurant_id: int, dal: date, al: date) -> StatsCustomersOut:
    conteggi = db.execute(
        _completati(
            restaurant_id,
            dal,
            al,
            Payment.customer_id.is_not(None),
            _somma(),
            func.count(),
        ).group_by(Payment.customer_id.is_not(None))
    ).all()
    per_tipo = {da_account: (Decimal(t), n) for da_account, t, n in conteggi}
    account_rev, account_n = per_tipo.get(True, (ZERO, 0))
    guest_rev, guest_n = per_tipo.get(False, (ZERO, 0))
    # Sotto la soglia solo i conteggi: gli importi da account (o, per differenza dal totale,
    # quelli da ospite) darebbero la spesa di pochi clienti riconoscibili.
    base = StatsCustomersOut(sufficient=False, account_payments=account_n, guest_payments=guest_n)

    # Per cliente: visite (sessioni) e spesa nel periodo. Gli id restano qui dentro.
    per_cliente = db.execute(
        _completati(
            restaurant_id,
            dal,
            al,
            Payment.customer_id,
            func.count(distinct(Payment.session_id)),
            _somma(),
        )
        .where(Payment.customer_id.is_not(None))
        .group_by(Payment.customer_id)
    ).all()
    n = len(per_cliente)
    if n < K_ANONIMATO:
        return base

    ids = [cid for cid, _, _ in per_cliente]
    # Clienti del periodo già venuti prima: stessi filtri (ristorante, completati), da sempre.
    giorno_zero = date.min
    venuti_prima = set(
        db.scalars(
            _completati(restaurant_id, giorno_zero, dal - timedelta(days=1), Payment.customer_id)
            .where(Payment.customer_id.in_(ids))
            .distinct()
        )
    )
    di_ritorno = len(venuti_prima)
    nuovi = n - di_ritorno
    # Se uno dei due gruppi è piccolo non si mostra nessuno dei due (l'altro è il complemento).
    gruppi_ok = min(nuovi, di_ritorno) >= K_ANONIMATO

    citta_norm = func.nullif(func.lower(func.trim(Customer.city)), "")
    per_citta = db.execute(
        select(citta_norm, func.count()).where(Customer.id.in_(ids)).group_by(citta_norm)
    ).all()
    citta, altre = [], 0
    for nome, quanti in per_citta:
        if nome is not None and quanti >= K_ANONIMATO:
            citta.append(StatsCityOut(name=_nome_citta(nome), customers=quanti))
        else:
            altre += quanti
    citta.sort(key=lambda c: (-c.customers, c.name))
    if altre >= K_ANONIMATO:
        citta.append(StatsCityOut(name=ALTRE_CITTA, customers=altre))

    visite = sum(v for _, v, _ in per_cliente)
    spesa = sum((Decimal(s) for _, _, s in per_cliente), ZERO)
    return base.model_copy(
        update={
            "sufficient": True,
            "account_revenue": account_rev,
            "guest_revenue": guest_rev,
            "customers": n,
            "new_customers": nuovi if gruppi_ok else None,
            "returning_customers": di_ritorno if gruppi_ok else None,
            "avg_visits": _media(Decimal(visite), n, Decimal("0.1")),
            "avg_spend": _media(spesa, n),
            "cities": citta,
        }
    )


def statistiche(db: Session, restaurant_id: int, dal: date, al: date, oggi: date) -> StatsOut:
    if al < dal:
        raise Invalid("La data finale viene prima di quella iniziale")
    giorni = (al - dal).days + 1
    if giorni > MAX_GIORNI:
        raise Invalid(f"Il periodo può durare al massimo {MAX_GIORNI} giorni")
    prima_al = dal - timedelta(days=1)
    prima_dal = prima_al - timedelta(days=giorni - 1)
    modi, metodi = _per_modo(db, restaurant_id, dal, al)
    piatti, categorie = _piatti(db, restaurant_id, dal, al)
    return StatsOut(
        period=_riepilogo(db, restaurant_id, dal, al),
        previous_period=_riepilogo(db, restaurant_id, prima_dal, prima_al),
        today=_riepilogo(db, restaurant_id, oggi, oggi),
        month_to_date=_riepilogo(db, restaurant_id, oggi.replace(day=1), oggi),
        daily=_andamento(db, restaurant_id, dal, al, prima_dal),
        hourly=_per_ora(db, restaurant_id, dal, al),
        tables=_tavoli(db, restaurant_id, dal, al),
        dishes=piatti,
        categories=categorie,
        modes=modi,
        methods=metodi,
        customers=_clienti(db, restaurant_id, dal, al),
    )


# --- CSV ----------------------------------------------------------------------------------------

# Stesse etichette del frontend (`src/lib/paymentMode.ts`).
_NOMI_MODI = {
    PaymentMode.ROMANA: "Alla romana",
    PaymentMode.SPLIT: "Diviso per parti",
    PaymentMode.OWN: "Propri piatti",
    PaymentMode.AMOUNT: "Importo",
}
_NOMI_METODI = {PaymentMethod.ONLINE: "Online", PaymentMethod.CASH: "Contanti"}


def _euro(valore: Decimal | None) -> str:
    if valore is None:
        return ""
    return f"{Decimal(valore).quantize(CENTESIMO):f}".replace(".", ",")


def _data(giorno: date) -> str:
    return giorno.strftime("%d/%m/%Y")


def _testo(valore: str) -> str:
    """Una cella che Excel leggerebbe come formula diventa testo (CSV injection)."""
    if valore and valore[0] in "=+-@\t\r":
        return "'" + valore
    return valore


def csv_statistiche(s: StatsOut, slug: str) -> str:
    """Le stesse cifre di `s` in un CSV per un foglio di calcolo italiano (`;`, virgola, BOM)."""
    buffer = io.StringIO()
    w = csv.writer(buffer, delimiter=";", lineterminator="\n")

    def sezione(titolo: str, intestazione: Iterable[str], righe: Iterable[Iterable[str]]):
        w.writerow([])
        w.writerow([titolo])
        w.writerow(intestazione)
        w.writerows(righe)

    w.writerow(["Statistiche", _testo(slug), _data(s.period.from_date), _data(s.period.to_date)])
    w.writerow(["Importi in euro; incassato = pagamenti completati"])
    sezione(
        "Riepilogo",
        ["Voce", "Valore"],
        [
            ["Incassato", _euro(s.period.revenue)],
            ["Pagamenti", str(s.period.payments)],
            ["Contanti da confermare", _euro(s.period.pending_cash)],
            ["Incassato periodo precedente", _euro(s.previous_period.revenue)],
            ["Tavoli serviti", str(s.tables.served)],
            ["Coperti", str(s.tables.coperti)],
            ["Scontrino medio per tavolo", _euro(s.tables.avg_per_table)],
            ["Scontrino medio per coperto", _euro(s.tables.avg_per_coperto)],
        ],
    )
    sezione(
        "Per giorno",
        ["Data", "Incassato", "Pagamenti", "Periodo precedente"],
        [
            [_data(d.date), _euro(d.revenue), str(d.payments), _euro(d.previous_revenue)]
            for d in s.daily
        ],
    )
    sezione(
        "Piatti (valore ordinato)",
        ["Piatto", "Categoria", "Quantità", "Valore"],
        [
            [_testo(p.name), _testo(p.category or ""), str(p.quantity), _euro(p.value)]
            for p in s.dishes
        ],
    )
    sezione(
        "Categorie (valore ordinato)",
        ["Categoria", "Quantità", "Valore"],
        [[_testo(c.name), str(c.quantity), _euro(c.value)] for c in s.categories],
    )
    sezione(
        "Modi di pagamento",
        ["Modo", "Incassato", "Pagamenti"],
        [[_NOMI_MODI[m.mode], _euro(m.revenue), str(m.payments)] for m in s.modes]
        + [[_NOMI_METODI[m.method], _euro(m.revenue), str(m.payments)] for m in s.methods],
    )
    c = s.customers
    righe_clienti = [
        ["Pagamenti da account", str(c.account_payments), _euro(c.account_revenue)],
        ["Pagamenti da ospite", str(c.guest_payments), _euro(c.guest_revenue)],
    ]
    if c.sufficient:
        righe_clienti += [
            ["Clienti registrati", str(c.customers), ""],
        ]
        if c.new_customers is not None:
            righe_clienti += [
                ["Nuovi", str(c.new_customers), ""],
                ["Di ritorno", str(c.returning_customers), ""],
            ]
        righe_clienti += [
            ["Visite medie per cliente", f"{c.avg_visits}".replace(".", ","), ""],
            ["Spesa media per cliente", "", _euro(c.avg_spend)],
        ] + [[f"Città: {_testo(g.name)}", str(g.customers), ""] for g in c.cities]
    else:
        righe_clienti.append(["Troppo pochi clienti registrati per altri dati anonimi", "", ""])
    sezione("Clienti (aggregati)", ["Voce", "Numero", "Importo"], righe_clienti)
    return "\ufeff" + buffer.getvalue()
