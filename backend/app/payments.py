"""Regole dei pagamenti: modo di ogni pagamento, quote sul residuo, chiusura della sessione.

Le funzioni non fanno commit: lo fa chi le chiama (l'endpoint). La sessione viene bloccata
con SELECT ... FOR UPDATE, così due pagamenti simultanei sullo stesso tavolo si accodano e
non possono superare il residuo né pagare due volte la stessa voce.

Il conto ha due parti (ADR 0005): il conto iniziale (voci ordinate prima del primo pagamento),
diviso alla romana, e gli extra (ordinati dopo), pagati per voce; l'ultima quota paga anche gli
extra rimasti.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import Conflict, Invalid, NotFound
from app.models import (
    MenuItem,
    OrderItem,
    Payment,
    PaymentItem,
    PaymentMethod,
    PaymentMode,
    PaymentStatus,
    SessionStatus,
    TableSession,
)
from app.routers.orders import totale_sessione

CENT = Decimal("0.01")
NOME_CASSA = "Cliente alla cassa"


def _blocca_sessione(db: Session, session_id: int) -> TableSession:
    session = db.get(TableSession, session_id, with_for_update=True)
    if session is None:
        raise NotFound("Sessione non trovata")
    return session


def _sessione_aperta(db: Session, session_id: int) -> TableSession:
    session = _blocca_sessione(db, session_id)
    if session.status != SessionStatus.OPEN:
        raise Conflict("La sessione è chiusa")
    return session


def _chiudi(session: TableSession) -> None:
    session.status = SessionStatus.CLOSED
    session.closed_at = datetime.now(UTC)


def imposta_modalita(db: Session, session_id: int, mode: PaymentMode) -> TableSession:
    """Idempotente: la prima scelta vale per tutto il tavolo, le successive non cambiano nulla."""
    session = _sessione_aperta(db, session_id)
    if session.payment_mode is None:
        session.payment_mode = mode
    return session


def quantita_pagate(db: Session, session_id: int) -> dict[int, int]:
    rows = db.execute(
        select(PaymentItem.order_item_id, func.sum(PaymentItem.quantity))
        .join(Payment, Payment.id == PaymentItem.payment_id)
        .where(Payment.session_id == session_id)
        .group_by(PaymentItem.order_item_id)
    ).all()
    return {order_item_id: int(qty) for order_item_id, qty in rows}


@dataclass(frozen=True)
class VocePagata:
    nome: str
    quantita: int
    prezzo: Decimal
    extra: bool


def voci_pagate(db: Session, payment_ids: list[int]) -> dict[int, list[VocePagata]]:
    """I piatti coperti da ogni pagamento (una sola query), al prezzo dell'ordine. Un pagamento
    senza voci (quota o importo libero) non compare."""
    voci: dict[int, list[VocePagata]] = {}
    if not payment_ids:
        return voci
    for payment_id, nome, quantita, prezzo, extra in db.execute(
        select(
            PaymentItem.payment_id,
            MenuItem.name,
            PaymentItem.quantity,
            OrderItem.unit_price,
            OrderItem.extra,
        )
        .join(OrderItem, OrderItem.id == PaymentItem.order_item_id)
        .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .where(PaymentItem.payment_id.in_(payment_ids))
        .order_by(PaymentItem.id)
    ):
        voci.setdefault(payment_id, []).append(VocePagata(nome, quantita, prezzo, extra))
    return voci


@dataclass(frozen=True)
class Conti:
    totale_iniziale: Decimal
    totale_extra: Decimal
    pagato: Decimal
    extra_pagati: Decimal

    @property
    def totale(self) -> Decimal:
        return self.totale_iniziale + self.totale_extra

    @property
    def residuo_iniziale(self) -> Decimal:
        """Quanto resta del conto iniziale: tutto ciò che non è andato agli extra vale per lui."""
        return self.totale_iniziale - (self.pagato - self.extra_pagati)

    @property
    def residuo_extra(self) -> Decimal:
        return self.totale_extra - self.extra_pagati

    @property
    def residuo(self) -> Decimal:
        return self.totale - self.pagato


def conti(db: Session, session: TableSession, pagamenti: list[Payment] | None = None) -> Conti:
    """Totali e pagato del conto iniziale e degli extra (gli extra pagati si contano per voce)."""
    if pagamenti is None:
        pagamenti = _pagamenti(db, session.id)
    voci = db.scalars(select(OrderItem).where(OrderItem.session_id == session.id)).all()
    pagate = quantita_pagate(db, session.id)
    zero = Decimal("0.00")
    return Conti(
        totale_iniziale=sum((i.unit_price * i.quantity for i in voci if not i.extra), zero),
        totale_extra=sum((i.unit_price * i.quantity for i in voci if i.extra), zero),
        pagato=sum((p.amount for p in pagamenti), zero),
        extra_pagati=sum((i.unit_price * pagate.get(i.id, 0) for i in voci if i.extra), zero),
    )


def _pagamenti(db: Session, session_id: int) -> list[Payment]:
    return list(
        db.scalars(select(Payment).where(Payment.session_id == session_id).order_by(Payment.id))
    )


def persone_pagate(pagamenti: list[Payment]) -> int:
    return sum(p.people for p in pagamenti)


def parti_effettive(session: TableSession) -> int:
    """In quante parti si divide il conto: "dividi per X" se scelto, altrimenti i coperti."""
    return session.parts or session.coperti


def persone_mancanti(
    session: TableSession, pagamenti: list[Payment], parti: int | None = None
) -> int:
    return max(1, (parti or parti_effettive(session)) - persone_pagate(pagamenti))


def quota_romana(residuo: Decimal, mancanti: int) -> Decimal:
    """Residuo ÷ persone che mancano, per difetto al centesimo. L'ultimo (o una quota sotto il
    centesimo) paga l'intero residuo: la somma torna sempre al totale e nessuno resta bloccato."""
    if mancanti <= 1:
        return residuo
    quota = (residuo / mancanti).quantize(CENT, rounding=ROUND_DOWN)
    return quota if quota > 0 else residuo


def importo_quote(residuo: Decimal, mancanti: int, quote: int) -> Decimal:
    """Chi paga `quote` quote alla romana: quote × quota; con tutte le quote mancanti (o una quota
    sotto il centesimo) l'intero residuo, così l'ultima quota copre sempre il resto."""
    if quote >= mancanti:
        return residuo
    quota = quota_romana(residuo, mancanti)
    return residuo if quota == residuo else quota * quote


def romana_vincolante(pagamenti: list[Payment]) -> bool:
    """Dal primo pagamento alla romana (o dividi per X) tutto il tavolo paga alla romana
    (ADR 0004). Conta anche un contante non ancora confermato: la scelta è già fatta."""
    return any(p.mode in (PaymentMode.ROMANA, PaymentMode.SPLIT) for p in pagamenti)


def _quote_valide(quote: int | None, mancanti: int) -> int:
    quote = 1 if quote is None else quote
    if not 1 <= quote <= mancanti:
        raise Invalid(f"Puoi pagare da 1 a {mancanti} quote")
    return quote


def _da_pagare(c: Conti) -> Conti:
    if c.totale <= 0:
        raise Conflict("Nessun ordine da pagare")
    if c.residuo <= 0:
        raise Conflict("Il conto è già coperto")
    return c


def _quota_iniziale(c: Conti, mancanti: int, quote: int) -> tuple[Decimal, bool]:
    """Quanto pagano `quote` quote del conto iniziale, e se è l'ultima (che paga anche gli extra
    rimasti, ADR 0005)."""
    if c.residuo_iniziale <= 0:
        raise Conflict(
            "Il conto iniziale è già pagato: restano solo gli extra, da pagare per piatto"
        )
    importo = importo_quote(c.residuo_iniziale, mancanti, quote)
    return importo, importo == c.residuo_iniziale


def _extra_rimasti(db: Session, session: TableSession) -> list[tuple[OrderItem, int]]:
    pagate = quantita_pagate(db, session.id)
    voci = db.scalars(
        select(OrderItem)
        .where(OrderItem.session_id == session.id, OrderItem.extra.is_(True))
        .order_by(OrderItem.id)
    )
    return [(i, i.quantity - pagate.get(i.id, 0)) for i in voci if i.quantity > pagate.get(i.id, 0)]


def _parti_per_split(
    session: TableSession, pagamenti: list[Payment], split_count: int | None
) -> int:
    """X di "dividi per X": più delle persone che hanno già pagato e al massimo i coperti.
    Un tavolo diviso in più parti dei coperti prima di questa regola (0008) può finire di
    pagare con le parti in vigore."""
    if split_count is None:
        raise Invalid("Indica in quante parti dividere il conto")
    gia = persone_pagate(pagamenti)
    if split_count < 1:
        raise Invalid("Il conto si divide in almeno 1 parte")
    if split_count > session.coperti and split_count != session.parts:
        n = session.coperti
        raise Invalid(f"Al tavolo siete in {n}: dividi al massimo in {n} parti")
    if split_count <= gia:
        raise Invalid(f"Hanno già pagato {gia} persone: scegli più di {gia} parti")
    return split_count


def anteprima_quota(
    db: Session,
    session: TableSession,
    mode: PaymentMode,
    split_count: int | None,
    quote: int | None = None,
) -> tuple[Decimal, int, int, int, Decimal]:
    """Quanto paga ora chi sceglie ROMANA o SPLIT per `quote` quote: (importo, parti, persone
    che mancano, quote, extra rimasti compresi nell'importo — solo per l'ultima quota)."""
    pagamenti = _pagamenti(db, session.id)
    if mode == PaymentMode.ROMANA:
        parti = parti_effettive(session)
    elif mode == PaymentMode.SPLIT:
        parti = _parti_per_split(session, pagamenti, split_count)
    else:
        raise Invalid("L'anteprima vale solo per alla romana e dividi per")
    mancanti = persone_mancanti(session, pagamenti, parti)
    quote = _quote_valide(quote, mancanti)
    c = _da_pagare(conti(db, session, pagamenti))
    importo, ultima = _quota_iniziale(c, mancanti, quote)
    extra = c.residuo_extra if ultima else Decimal("0.00")
    return importo + extra, parti, mancanti, quote, extra


def _voci_own(
    db: Session, session: TableSession, selezione: list[tuple[int, int]]
) -> list[tuple[OrderItem, int]]:
    if not selezione:
        raise Invalid("Seleziona almeno una voce da pagare")
    richieste: dict[int, int] = {}
    for order_item_id, quantity in selezione:
        richieste[order_item_id] = richieste.get(order_item_id, 0) + quantity

    pagate = quantita_pagate(db, session.id)
    voci = []
    for order_item_id, quantity in richieste.items():
        item = db.get(OrderItem, order_item_id)
        if item is None or item.session_id != session.id:
            raise NotFound("Ordine non trovato")
        if quantity > item.quantity - pagate.get(order_item_id, 0):
            raise Conflict("Quantità oltre il residuo da pagare")
        voci.append((item, quantity))
    return voci


def _registra(
    db: Session,
    session: TableSession,
    *,
    mode: PaymentMode,
    importo: Decimal,
    voci: list[tuple[OrderItem, int]],
    method: PaymentMethod,
    status: PaymentStatus,
    nickname: str,
    customer_id: int | None = None,
    people: int = 1,
    recorded_by: int | None = None,
) -> Payment:
    payment = Payment(
        session_id=session.id,
        amount=importo,
        mode=mode,
        method=method,
        status=status,
        people=people,
        customer_nickname=nickname,
        customer_id=customer_id,
        recorded_by=recorded_by,
    )
    db.add(payment)
    db.flush()
    for item, qty in voci:
        db.add(PaymentItem(payment_id=payment.id, order_item_id=item.id, quantity=qty))
    db.flush()
    _, _, residuo = riepilogo(db, session.id)
    if residuo <= 0:
        _chiudi(session)
    return payment


def crea_pagamento(
    db: Session,
    session_id: int,
    method: PaymentMethod,
    nickname: str,
    selezione: list[tuple[int, int]] | None,
    customer_id: int | None = None,
    *,
    mode: PaymentMode | None = None,
    split_count: int | None = None,
    shares: int | None = None,
    expected_amount: Decimal | None = None,
) -> Payment:
    """`customer_id`: l'account di chi paga, se è loggato (altrimenti è un ospite).

    Il modo è del pagamento (ADR 0003); senza `mode` vale quello del tavolo, se c'è (frontend
    vecchio). `expected_amount`: la cifra che il cliente ha visto; se è cambiata → 409.
    Dal primo pagamento alla romana il tavolo paga solo alla romana (ADR 0004); `shares`: quante
    quote paga questa persona (contano come altrettante persone).
    """
    session = _sessione_aperta(db, session_id)
    mode = mode or session.payment_mode
    if mode is None:
        raise Conflict("Scegli prima come pagare")
    if mode == PaymentMode.AMOUNT:
        raise Invalid("L'importo libero lo registra solo il cameriere")

    pagamenti = _pagamenti(db, session_id)
    c = _da_pagare(conti(db, session, pagamenti))
    vincolato = romana_vincolante(pagamenti)
    voci: list[tuple[OrderItem, int]] = []
    parti: int | None = None
    persone = 1
    if mode == PaymentMode.OWN:
        if shares not in (None, 1):
            raise Invalid("Le quote valgono solo alla romana")
        voci = _voci_own(db, session, selezione or [])
        solo_extra = all(item.extra for item, _ in voci)
        # Gli extra si pagano per voce anche a tavolo alla romana (ADR 0005).
        if vincolato and not solo_extra:
            raise Conflict(
                "Al tavolo si paga alla romana: non si possono più pagare solo i propri piatti"
            )
        importo = _somma(voci)
        _entro_il_conto_iniziale(c, voci)
        if importo > c.residuo:
            raise Conflict(f"Il residuo è {c.residuo}: scegli meno piatti")
        # Un pagamento di soli extra non conta come persona: la quota resta da pagare.
        persone = 0 if solo_extra else 1
    else:
        if mode == PaymentMode.SPLIT:
            # Il vincolo viene prima: a tavolo alla romana l'unico numero valido è quello in vigore.
            if vincolato and split_count != parti_effettive(session):
                raise Conflict(f"Al tavolo si paga alla romana in {parti_effettive(session)} parti")
            parti = _parti_per_split(session, pagamenti, split_count)
        else:
            parti = parti_effettive(session)
        mancanti = persone_mancanti(session, pagamenti, parti)
        persone = _quote_valide(shares, mancanti)
        quota, ultima = _quota_iniziale(c, mancanti, persone)
        if ultima:
            # L'ultima quota chiude il tavolo: paga anche gli extra rimasti, voce per voce.
            voci = _extra_rimasti(db, session)
        elif selezione:
            voci = _voci_own(db, session, selezione)
            if not all(item.extra for item, _ in voci):
                raise Invalid("Con la quota si aggiungono solo i piatti extra")
        importo = quota + _somma(voci)

    if expected_amount is not None and expected_amount != importo:
        raise Conflict(f"Il conto è cambiato: ora paghi {importo}")
    if mode == PaymentMode.SPLIT:
        session.parts = parti

    return _registra(
        db,
        session,
        mode=mode,
        importo=importo,
        voci=voci,
        method=method,
        # Online è simulato (subito completato); alla cassa attende la conferma del cameriere.
        status=PaymentStatus.COMPLETED if method == PaymentMethod.ONLINE else PaymentStatus.CASH,
        nickname=nickname,
        customer_id=customer_id,
        people=persone,
    )


def registra_alla_cassa(
    db: Session,
    session_id: int,
    staff_id: int,
    selezione: list[tuple[int, int]] | None,
    importo: Decimal | None,
    people: int = 1,
) -> Payment:
    """Il cameriere registra chi ha pagato direttamente alla cassa: voci oppure importo libero.
    Nasce già confermato e intestato a un cliente generico (nessun account)."""
    session = _sessione_aperta(db, session_id)
    if (selezione is None) == (importo is None):
        raise Invalid("Indica i piatti oppure un importo")
    pagamenti = _pagamenti(db, session_id)
    c = _da_pagare(conti(db, session, pagamenti))
    voci: list[tuple[OrderItem, int]] = []
    if selezione is not None:
        voci = _voci_own(db, session, selezione)
        importo = _somma(voci)
    solo_extra = bool(voci) and all(item.extra for item, _ in voci)
    if solo_extra:
        # Soli extra: non contano come persone (ADR 0005), qualunque numero sia stato indicato.
        people = 0
    elif people == 0:
        raise Invalid("Indica per quante persone si paga")
    mancanti = persone_mancanti(session, pagamenti)
    if people > mancanti:
        raise Invalid(
            f"{'Manca 1 persona' if mancanti == 1 else f'Mancano {mancanti} persone'} al conto: "
            f"non si può registrare un pagamento per {people}"
        )
    if importo is None or importo <= 0:
        raise Invalid("L'importo deve essere maggiore di zero")
    _entro_il_conto_iniziale(c, voci)
    if importo > c.residuo:
        raise Conflict(f"Il residuo è {c.residuo}: l'importo è troppo alto")
    if not voci and importo > c.residuo_iniziale:
        raise Conflict(
            f"L'importo libero copre il conto iniziale ({c.residuo_iniziale}): "
            "gli extra si registrano per piatto"
        )
    return _registra(
        db,
        session,
        mode=PaymentMode.OWN if voci else PaymentMode.AMOUNT,
        importo=importo,
        voci=voci,
        method=PaymentMethod.CASH,
        status=PaymentStatus.COMPLETED,
        nickname=NOME_CASSA,
        people=people,
        recorded_by=staff_id,
    )


def _somma(voci: list[tuple[OrderItem, int]]) -> Decimal:
    return sum((item.unit_price * qty for item, qty in voci), Decimal("0.00"))


def _entro_il_conto_iniziale(c: Conti, voci: list[tuple[OrderItem, int]]) -> None:
    """I piatti della comanda iniziale non superano il suo residuo. Le quote alla romana non
    registrano piatti, quindi le quantità "libere" non bastano: senza questo limite si pagherebbe
    due volte il conto iniziale e gli extra resterebbero senza residuo (ADR 0005)."""
    if c.totale_extra == 0:
        return  # un conto solo: basta il controllo sul residuo, con il suo messaggio
    iniziale = _somma([(item, qty) for item, qty in voci if not item.extra])
    if iniziale > c.residuo_iniziale:
        raise Conflict(
            f"Il conto iniziale ha ancora {c.residuo_iniziale} da pagare: scegli meno piatti"
        )


def prossima_quota(db: Session, session: TableSession) -> Decimal | None:
    """Quanto pagherebbe ora la prossima persona alla romana (None se non c'è più nulla)."""
    try:
        return anteprima_quota(db, session, PaymentMode.ROMANA, None)[0]
    except (Conflict, Invalid):
        return None


def conferma_contanti(db: Session, payment_id: int) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise NotFound("Pagamento non trovato")
    if payment.status != PaymentStatus.CASH:
        raise Conflict("Il pagamento non è in attesa alla cassa")
    payment.status = PaymentStatus.COMPLETED
    return payment


def chiudi_forzatamente(db: Session, session_id: int) -> TableSession:
    session = _blocca_sessione(db, session_id)
    if session.status != SessionStatus.OPEN:
        raise Conflict("La sessione è già chiusa")
    _chiudi(session)
    return session


def riepilogo(db: Session, session_id: int) -> tuple[list[Payment], Decimal, Decimal]:
    """Pagamenti, totale incassato/impegnato e residuo da pagare."""
    pagamenti = _pagamenti(db, session_id)
    pagato = sum((p.amount for p in pagamenti), Decimal("0.00"))
    return pagamenti, pagato, totale_sessione(db, session_id) - pagato
