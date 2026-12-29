from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from app.models import PaymentMethod, PaymentMode, PaymentStatus, SessionStatus, UserRole
from app.slugs import valid_slug

Prezzo = Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2)]


class LoginRequest(BaseModel):
    username: str
    password: str
    # Slug del ristorante di cui si è staff; assente per l'admin centrale.
    restaurant: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    # Password provvisoria: finché non la cambia l'utente può solo usare il cambio password.
    must_change_password: bool = False
    # Ristorante dello staff (None per l'admin centrale).
    restaurant_slug: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: UserRole
    must_change_password: bool = False
    restaurant_slug: str | None = None


class ChangePasswordIn(BaseModel):
    current_password: Annotated[str, Field(max_length=128)]
    new_password: Annotated[str, Field(min_length=12, max_length=128)]


class MenuItemIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    category: Annotated[str, Field(min_length=1, max_length=60)]
    price: Prezzo
    available: bool = True


class MenuCategoryIn(BaseModel):
    # La lunghezza si controlla dopo aver compresso gli spazi (app/menu_categories.py).
    name: Annotated[str, Field(max_length=200)]


class MenuCategoryOut(BaseModel):
    id: int
    name: str
    position: int
    item_count: int


class MenuCategoryOrderIn(BaseModel):
    ids: Annotated[list[int], Field(max_length=200)]


class MenuItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    # Stringa con due decimali ("8.50"): niente errori di arrotondamento lato client.
    price: Annotated[Decimal, Field(decimal_places=2)]
    available: bool


class RoomIn(BaseModel):
    # La lunghezza si controlla dopo aver compresso gli spazi (app/names.py).
    name: Annotated[str, Field(max_length=200)]


class RoomOut(BaseModel):
    id: int
    name: str
    position: int
    table_count: int


class RoomOrderIn(BaseModel):
    ids: Annotated[list[int], Field(max_length=200)]


class TableRoomOut(BaseModel):
    """La sala di un tavolo, dentro l'elenco dei tavoli."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int


class TableIn(BaseModel):
    number: Annotated[int, Field(ge=1, le=9999)]
    room_id: int | None = None


class TablesBulkIn(BaseModel):
    # I limiti (ordine, 1-9999, quanti per volta) stanno in app/rooms.py, con un messaggio chiaro.
    first: int
    last: int
    room_id: int | None = None


class TablesRoomIn(BaseModel):
    table_ids: Annotated[list[int], Field(min_length=1, max_length=500)]
    # Obbligatorio, anche nullo («Senza sala»): dimenticarlo non deve svuotare la sala.
    room_id: int | None


class TableOut(BaseModel):
    id: int
    number: int
    # Nullo = «Senza sala».
    room: TableRoomOut | None
    # Id della sessione aperta sul tavolo, se c'e'.
    open_session_id: int | None


class SessionIn(BaseModel):
    table_id: int
    coperti: Annotated[int, Field(ge=1, le=100)]


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int
    status: SessionStatus
    coperti: int
    payment_mode: PaymentMode | None
    total: Decimal


class OpenSessionOut(BaseModel):
    """Riepilogo di una sessione aperta, per l'elenco tavoli del cameriere."""

    id: int
    table_id: int
    coperti: int
    payment_mode: PaymentMode | None
    total: Decimal
    # Somma dei pagamenti registrati, contanti in attesa di conferma compresi.
    paid_total: Decimal
    # Pagamenti alla cassa che il cameriere deve ancora confermare.
    cash_pending: int


class OrderIn(BaseModel):
    menu_item_id: int
    quantity: Annotated[int, Field(ge=1, le=99)]


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    # Unità già coperte da pagamenti a voci (solo nell'elenco: serve alla cassa del cameriere).
    paid_quantity: int = 0
    # Ordinata dopo il primo pagamento (ADR 0005): fuori dalla romana, si paga per voce.
    extra: bool = False


class OrderListOut(BaseModel):
    items: list[OrderItemOut]
    total: Decimal
    # Conto iniziale ed extra (ADR 0005); `total` è la loro somma.
    initial_total: Decimal
    extras_total: Decimal
    extras_remaining: Decimal


class ModeIn(BaseModel):
    """Modalità del tavolo (DEPRECATA, ADR 0003): il CHECK della colonna ammette solo questi due."""

    payment_mode: Literal["ROMANA", "OWN"]


class PaymentItemIn(BaseModel):
    order_item_id: int
    quantity: Annotated[int, Field(ge=1, le=99)]


class PaymentIn(BaseModel):
    method: PaymentMethod
    customer_nickname: Annotated[str, Field(min_length=1, max_length=80)]
    # Come paga questa persona (ADR 0003). Se manca vale la modalità del tavolo (client vecchi).
    mode: PaymentMode | None = None
    # Solo per SPLIT (dividi per X): in quante parti si divide il conto.
    # Nessun limite qui: i messaggi chiari (minimo, massimo, già pagati) li dà il server.
    split_count: int | None = None
    # Solo per ROMANA e SPLIT: quante quote paga questa persona (default 1; contano come persone).
    # Anche qui i limiti (da 1 alle persone mancanti) li controlla il server, con messaggi chiari.
    shares: int | None = None
    # Solo per OWN: le voci (e quantità) che questa persona paga.
    items: list[PaymentItemIn] | None = None
    # La cifra che il cliente ha visto: se nel frattempo è cambiata il server risponde 409.
    expected_amount: Decimal | None = None


class CashierPaymentIn(BaseModel):
    """Pagamento registrato dal cameriere alla cassa: voci OPPURE importo libero."""

    items: list[PaymentItemIn] | None = None
    amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] | None = None
    # Per quante persone sta pagando (conta tra le persone già pagate). Con soli piatti extra il
    # server usa sempre 0 (ADR 0005); altrimenti almeno 1.
    people: Annotated[int, Field(ge=0, le=100)] = 1


class QuoteOut(BaseModel):
    # Importo per tutte le `shares` quote richieste.
    amount: Decimal
    parts: int
    people_left: int
    shares: int
    # Extra non pagati compresi in `amount`: solo per l'ultima quota, che chiude il tavolo.
    extras_amount: Decimal = Decimal("0.00")


class PaidItemOut(BaseModel):
    """Un piatto coperto da un pagamento, al prezzo dell'ordine."""

    name: str
    quantity: int
    unit_price: Decimal
    extra: bool = False


class PaymentOut(BaseModel):
    id: int
    session_id: int
    amount: Decimal
    mode: PaymentMode
    method: PaymentMethod
    status: PaymentStatus
    customer_nickname: str
    people: int = 1
    # Solo per lo staff: chi l'ha registrato alla cassa (vuoto per i pagamenti dei clienti).
    recorded_by_username: str | None = None
    # I piatti che il pagamento copre: vuoto per una quota o un importo libero senza extra.
    # Solo per chi paga e per lo staff: gli altri commensali vedono `PublicPaymentOut`.
    items: list[PaidItemOut] = []


class PaymentListOut(BaseModel):
    items: list[PaymentOut]
    paid_total: Decimal
    remaining: Decimal


# --- Account dei clienti -------------------------------------------------------------------


def _senza_nul(value: str) -> str:
    """Postgres non accetta il carattere NUL nei testi: meglio un 422 di un errore del DB."""
    if "\x00" in value:
        raise ValueError("Carattere non valido")
    return value


SenzaNul = AfterValidator(_senza_nul)
Nome = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), SenzaNul
]


def _citta_o_vuota(value: str | None) -> str | None:
    """Spazi tolti; una città vuota equivale a nessuna città."""
    value = (value or "").strip()
    return value or None


class CustomerRegisterIn(BaseModel):
    email: EmailStr
    # Massimo 128: l'hash delle password lunghissime sarebbe un modo per appesantire il server.
    password: Annotated[str, Field(min_length=8, max_length=128)]
    first_name: Nome
    last_name: Nome
    city: Annotated[str | None, Field(max_length=100)] = None
    accept_privacy: bool

    @field_validator("email")
    @classmethod
    def _email_minuscola(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("city")
    @classmethod
    def _citta(cls, value: str | None) -> str | None:
        return _citta_o_vuota(value)

    @field_validator("accept_privacy")
    @classmethod
    def _privacy_accettata(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Per registrarti devi accettare l'informativa sulla privacy")
        return value


class CustomerLoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]

    @field_validator("email")
    @classmethod
    def _email_minuscola(cls, value: str) -> str:
        return value.strip().lower()


class PasswordResetRequestIn(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _email_minuscola(cls, value: str) -> str:
        return value.strip().lower()


class PasswordResetConfirmIn(BaseModel):
    token: Annotated[str, Field(min_length=20, max_length=200)]
    password: Annotated[str, Field(min_length=8, max_length=128)]


class CustomerPasswordChangeIn(BaseModel):
    current_password: Annotated[str, Field(max_length=128)]
    new_password: Annotated[str, Field(min_length=8, max_length=128)]


class VisitedRestaurantOut(BaseModel):
    slug: str
    name: str
    visits: int
    last_visit: datetime
    total_paid: Decimal


class CustomerUpdateIn(BaseModel):
    first_name: Nome
    last_name: Nome
    city: Annotated[str | None, Field(max_length=100)] = None

    @field_validator("city")
    @classmethod
    def _citta(cls, value: str | None) -> str | None:
        return _citta_o_vuota(value)


class DeleteAccountIn(BaseModel):
    password: Annotated[str, Field(max_length=128)]


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    first_name: str
    last_name: str
    city: str | None


class CustomerAuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    customer: CustomerOut


class CustomerPaymentItemOut(BaseModel):
    name: str
    category: str
    quantity: int
    unit_price: Decimal


class CustomerPaymentOut(BaseModel):
    """Una voce dello storico. Con `mode` OWN gli `items` sono i piatti che il cliente ha
    pagato; con ROMANA sono tutti i piatti del tavolo (la quota era una parte del totale)."""

    id: int
    amount: Decimal
    mode: PaymentMode
    method: PaymentMethod
    status: PaymentStatus
    created_at: datetime
    session_opened_at: datetime
    table_number: int
    restaurant_name: str
    restaurant_slug: str | None = None
    items: list[CustomerPaymentItemOut]


class PublicOrderItemOut(BaseModel):
    id: int
    name: str
    category: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    paid_quantity: int
    # Ordinata dopo il primo pagamento (ADR 0005): si paga per voce, fuori dalla quota.
    extra: bool = False


class PublicPaymentOut(BaseModel):
    """Cosa vedono gli altri commensali: nome, importo e stato, nient'altro."""

    model_config = ConfigDict(from_attributes=True)

    customer_nickname: str
    amount: Decimal
    method: PaymentMethod
    status: PaymentStatus
    # Quante persone copre: 0 = solo piatti extra (non è la quota di nessuno).
    people: int = 1


class PublicSessionOut(BaseModel):
    id: int
    status: SessionStatus
    coperti: int
    payment_mode: PaymentMode | None
    total: Decimal
    paid_total: Decimal
    remaining: Decimal
    # Alla romana: quanto pagherebbe ora la prossima persona (calcolato dal server).
    next_share: Decimal | None
    # In quante parti è diviso il conto (i coperti, o quanto scelto con "dividi per X").
    parts: int
    people_paid: int
    people_left: int
    # Qualcuno ha già pagato alla romana: da qui in poi si paga solo alla romana (ADR 0004).
    romana_locked: bool
    # Conto iniziale ed extra (ADR 0005): `total` è la loro somma, la quota vale sul primo.
    initial_total: Decimal = Decimal("0.00")
    extras_total: Decimal = Decimal("0.00")
    extras_remaining: Decimal = Decimal("0.00")
    items: list[PublicOrderItemOut]
    payments: list[PublicPaymentOut]


class PublicRestaurantOut(BaseModel):
    slug: str
    name: str
    reservations_enabled: bool = False


class PublicTableOut(BaseModel):
    restaurant_name: str
    # Indirizzo del ristorante: la pagina del tavolo lo usa per portare al locale giusto.
    restaurant_slug: str | None = None
    table_number: int
    session: PublicSessionOut | None


# ---------- admin centrale e gestione utenti ----------

Nome = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), SenzaNul
]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$"
    ),
]
PasswordProvvisoria = Annotated[str, Field(min_length=12, max_length=128)]
RuoloRistorante = Literal["ADMIN", "WAITER"]


def _slug_valido(value: str) -> str:
    value = value.strip().lower()
    if not valid_slug(value):
        raise ValueError(
            "Indirizzo non valido: 3-40 caratteri tra lettere minuscole, numeri e trattini "
            "(non agli estremi, non doppi) e non riservato"
        )
    return value


class RestaurantIn(BaseModel):
    name: Nome
    slug: str

    _slug = field_validator("slug")(_slug_valido)


class RestaurantPatch(BaseModel):
    name: Nome | None = None
    slug: str | None = None
    active: bool | None = None
    reservations_enabled: bool | None = None

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str | None) -> str | None:
        return None if value is None else _slug_valido(value)


class RestaurantOut(BaseModel):
    id: int
    name: str
    slug: str
    active: bool
    reservations_enabled: bool
    created_at: datetime
    users: int


class StaffUserIn(BaseModel):
    username: Username
    role: RuoloRistorante
    password: PasswordProvvisoria


class StaffUserPatch(BaseModel):
    active: bool | None = None
    role: RuoloRistorante | None = None


class StaffUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: UserRole
    active: bool
    must_change_password: bool


class PasswordIn(BaseModel):
    password: PasswordProvvisoria


# --- Statistiche del ristoratore (intent 0010, ADR 0006) ---------------------------------------


class StatsPeriodOut(BaseModel):
    """Incassato (pagamenti COMPLETED) e contanti da confermare di un intervallo di giorni."""

    from_date: date
    to_date: date
    revenue: Decimal
    payments: int
    pending_cash: Decimal
    pending_cash_payments: int


class StatsDayOut(BaseModel):
    date: date
    revenue: Decimal
    payments: int
    # Incassato del giorno corrispondente del periodo precedente (stessa posizione).
    previous_revenue: Decimal


class StatsHourOut(BaseModel):
    hour: int
    revenue: Decimal
    payments: int


class StatsTablesOut(BaseModel):
    """Tavoli chiusi nel periodo; le medie usano l'incassato di quei tavoli (assenti se zero)."""

    served: int
    coperti: int
    revenue: Decimal
    avg_per_table: Decimal | None
    avg_per_coperto: Decimal | None


class StatsItemOut(BaseModel):
    """Piatto o categoria: quantità e valore ordinato (quantità × prezzo all'ordine)."""

    name: str
    category: str | None = None
    quantity: int
    value: Decimal


class StatsModeOut(BaseModel):
    mode: PaymentMode
    revenue: Decimal
    payments: int


class StatsMethodOut(BaseModel):
    method: PaymentMethod
    revenue: Decimal
    payments: int


class StatsCityOut(BaseModel):
    name: str
    customers: int


class StatsCustomersOut(BaseModel):
    """Solo aggregati (ADR 0006): con meno di K clienti registrati `sufficient` è falso e restano
    solo i conteggi dei pagamenti da account e da ospite, senza importi."""

    sufficient: bool
    account_payments: int
    guest_payments: int
    # Importi, numeri e città solo con `sufficient`; nuovi e di ritorno solo se entrambi ≥ K.
    account_revenue: Decimal | None = None
    guest_revenue: Decimal | None = None
    customers: int | None = None
    new_customers: int | None = None
    returning_customers: int | None = None
    avg_visits: Decimal | None = None
    avg_spend: Decimal | None = None
    cities: list[StatsCityOut] = []


class StatsOut(BaseModel):
    period: StatsPeriodOut
    previous_period: StatsPeriodOut
    today: StatsPeriodOut
    month_to_date: StatsPeriodOut
    daily: list[StatsDayOut]
    hourly: list[StatsHourOut]
    tables: StatsTablesOut
    dishes: list[StatsItemOut]
    categories: list[StatsItemOut]
    modes: list[StatsModeOut]
    methods: list[StatsMethodOut]
    customers: StatsCustomersOut


# --- Prenotazioni (intent 0011, ADR 0007) -------------------------------------------------------
# Date e orari sono in ora italiana, senza fuso: il browser non deve convertire nulla.

StatoPrenotazione = Literal["PENDING", "CONFIRMED", "REJECTED", "CANCELLED", "REVOKED", "EXPIRED"]
OrarioQuarto = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):(00|15|30|45)$")]
Telefono = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=6, max_length=30, pattern=r"^\+?[0-9][0-9 ./()\-]+$"
    ),
]


class ReservationDaysOut(BaseModel):
    max_people: int
    # Falso finché il locale non ha impostato nessuna fascia oraria.
    configured: bool
    days: list[date]


class ReservationTimesOut(BaseModel):
    times: list[str]


class ReservationIn(BaseModel):
    people: Annotated[int, Field(ge=1, le=100)]
    date: date
    time: OrarioQuarto
    name: Nome
    email: EmailStr
    phone: Telefono
    note: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500), SenzaNul] | None
    ) = None
    # Consenso a trattare i dati della nota (possono riguardare la salute): serve solo con la nota.
    note_consent: bool = False

    @field_validator("email")
    @classmethod
    def _email_minuscola(cls, value: str) -> str:
        return value.strip().lower()


class ReservationOut(BaseModel):
    """La prenotazione vista da chi l'ha fatta."""

    id: int
    restaurant_name: str
    restaurant_slug: str
    people: int
    date: date
    time: str
    status: StatoPrenotazione
    name: str | None
    email: str | None
    phone: str | None
    note: str | None
    reason: str | None
    can_cancel: bool


class ReservationCreatedOut(ReservationOut):
    token: str


class StaffReservationOut(BaseModel):
    """La prenotazione vista dal locale."""

    id: int
    people: int
    date: date
    time: str
    status: StatoPrenotazione
    # Nulli se il cliente ha eliminato l'account.
    name: str | None
    email: str | None
    phone: str | None
    note: str | None
    # La nota c'era e il cliente l'ha tolta.
    note_removed: bool
    reason: str | None
    created_at: datetime
    # L'orario non è ancora passato: si può confermare, rifiutare o disdire secondo lo stato.
    open: bool


class ReservationSummaryOut(BaseModel):
    enabled: bool
    # La sezione si mostra: modulo acceso, oppure spento ma con prenotazioni ancora da gestire.
    visible: bool
    pending: int


class ReservationReasonIn(BaseModel):
    reason: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300), SenzaNul] | None
    ) = None


class ReservationWindowSchema(BaseModel):
    weekday: Annotated[int, Field(ge=0, le=6, description="0 = lunedì")]
    first_time: OrarioQuarto
    last_time: OrarioQuarto


class ReservationSettingsSchema(BaseModel):
    max_people: Annotated[int, Field(ge=1, le=100)]
    min_notice_hours: Annotated[int, Field(ge=0, le=168)]
    max_advance_days: Annotated[int, Field(ge=1, le=180)]
    windows: Annotated[list[ReservationWindowSchema], Field(max_length=42)]
