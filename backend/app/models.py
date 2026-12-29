"""Modello dati del dominio (vedi docs/domain.md)."""

import enum
import secrets
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Time,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.slugs import slugify


class UserRole(enum.StrEnum):
    SUPERADMIN = "SUPERADMIN"  # admin centrale: gestisce ristoranti e utenti, non i loro dati
    ADMIN = "ADMIN"  # admin di un ristorante
    WAITER = "WAITER"


class SessionStatus(enum.StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class PaymentMode(enum.StrEnum):
    """Come paga un singolo pagamento (ADR 0003): ROMANA = quota del conto, SPLIT = dividi per X
    (imposta le parti del tavolo), OWN = propri piatti, AMOUNT = importo libero (solo cassa)."""

    ROMANA = "ROMANA"
    OWN = "OWN"
    SPLIT = "SPLIT"
    AMOUNT = "AMOUNT"


class PaymentMethod(enum.StrEnum):
    """Scelta del singolo pagamento: ONLINE (simulato) o CASH (alla cassa)."""

    ONLINE = "ONLINE"
    CASH = "CASH"


class PaymentStatus(enum.StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CASH = "CASH"  # dichiarato alla cassa, in attesa di conferma del cameriere


class ReservationStatus(enum.StrEnum):
    """Stati salvati di una prenotazione. «Scaduta» non c'è: è una PENDING con l'orario passato
    (vedi app/reservations.py)."""

    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"  # il locale non ha accettato la richiesta
    CANCELLED = "CANCELLED"  # annullata dal cliente
    REVOKED = "REVOKED"  # il locale disdice una prenotazione già confermata


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    # Stringa + CHECK invece di ENUM nativo Postgres: le migration restano semplici.
    return Enum(cls, name=name, native_enum=False, create_constraint=True, length=16)


class AppUser(Base):
    """Utente dello staff. `restaurant_id` è nullo solo per l'admin centrale (SUPERADMIN)."""

    __tablename__ = "app_user"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "username", name="uq_app_user_restaurant_username"),
        # Con restaurant_id nullo l'UNIQUE sopra non confronta nulla: serve un indice parziale.
        Index(
            "uq_app_user_platform_username",
            "username",
            unique=True,
            postgresql_where=text("restaurant_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int | None] = mapped_column(ForeignKey("restaurant.id"), index=True)
    username: Mapped[str] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(_enum(UserRole, "user_role"))
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    # La password provvisoria la imposta chi crea l'utenza: al primo accesso va cambiata.
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=false())
    # I token emessi prima di questo istante non valgono più (cambio o reimpostazione password).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Customer(Base):
    """Cliente registrato. Tabella separata dallo staff: i due tipi di account non si mescolano."""

    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Sempre in minuscolo e senza spazi: l'unicità non dipende dalle maiuscole.
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    # Quando ha accettato l'informativa sulla privacy (obbligatoria per registrarsi).
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # I token emessi prima di questo istante non valgono più (cambio o recupero password).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def _slug_iniziale(context) -> str:
    nome = context.get_current_parameters()["name"]
    return f"{slugify(nome)[:32].strip('-')}-{secrets.token_hex(3)}"


class Restaurant(Base):
    __tablename__ = "restaurant"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # Indirizzo del locale (/ristorante/<slug>). Si sceglie alla creazione; se il codice ne crea
    # uno senza, si deriva dal nome con un suffisso casuale (mai vuoto).
    slug: Mapped[str] = mapped_column(String(40), unique=True, default=_slug_iniziale)
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Modulo prenotazioni (intent 0011): lo accende l'admin centrale, locale per locale.
    reservations_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MenuCategory(Base):
    """Categoria del menù di un ristorante. I piatti la citano per nome (`MenuItem.category`)."""

    __tablename__ = "menu_category"
    __table_args__ = (
        Index("uq_menu_category_name", "restaurant_id", func.lower(text("name")), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(default=0, server_default=text("0"))


class MenuItem(Base):
    __tablename__ = "menu_item"
    __table_args__ = (CheckConstraint("price >= 0", name="menu_item_price_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    available: Mapped[bool] = mapped_column(default=True, server_default=true())


class Room(Base):
    """Sala di un ristorante (intent 0013): raggruppa i tavoli. È facoltativa."""

    __tablename__ = "room"
    __table_args__ = (
        Index("uq_room_name", "restaurant_id", func.lower(text("name")), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(default=0, server_default=text("0"))


class RestaurantTable(Base):
    __tablename__ = "restaurant_table"
    __table_args__ = (UniqueConstraint("restaurant_id", "number", name="uq_table_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), index=True)
    number: Mapped[int]
    qr_token: Mapped[str] = mapped_column(String(64), unique=True)
    # Nullo = «Senza sala». Eliminando la sala il DB lo svuota: il tavolo non si perde mai.
    room_id: Mapped[int | None] = mapped_column(
        ForeignKey("room.id", ondelete="SET NULL"), index=True
    )


class TableSession(Base):
    """Sessione di un tavolo (apertura → pagamenti → chiusura). Entità centrale."""

    __tablename__ = "table_session"
    __table_args__ = (
        CheckConstraint("coperti > 0", name="table_session_coperti_positive"),
        CheckConstraint("parts > 0", name="table_session_parts_positive"),
        # Max una sessione aperta per tavolo, garantito dal DB anche con richieste concorrenti.
        Index(
            "uq_table_session_one_open",
            "table_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("restaurant_table.id"), index=True)
    status: Mapped[SessionStatus] = mapped_column(
        _enum(SessionStatus, "session_status"), default=SessionStatus.OPEN
    )
    coperti: Mapped[int]
    # In quante parti si divide il conto ("dividi per X"); vuoto = i coperti.
    parts: Mapped[int | None]
    # DEPRECATO (ADR 0003): il modo di pagare è di ogni pagamento; il nuovo codice non lo scrive.
    payment_mode: Mapped[PaymentMode | None] = mapped_column(_enum(PaymentMode, "payment_mode"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Lock ottimistico: un aggiornamento su dati obsoleti fallisce (→ HTTP 409).
    version: Mapped[int] = mapped_column(default=1)

    __mapper_args__ = {"version_id_col": version}

    table: Mapped[RestaurantTable] = relationship()
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="session")
    payments: Mapped[list["Payment"]] = relationship(back_populates="session")


class OrderItem(Base):
    __tablename__ = "order_item"
    __table_args__ = (CheckConstraint("quantity > 0", name="order_item_quantity_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("table_session.id"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_item.id"))
    quantity: Mapped[int]
    # Prezzo congelato all'ordine: cambiare il menu non altera i conti già aperti.
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    added_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    # Inserita quando la sessione aveva già un pagamento (ADR 0005): fuori dalla romana, si paga
    # per voce. Decisa all'inserimento, non cambia più.
    extra: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped[TableSession] = relationship(back_populates="order_items")
    menu_item: Mapped[MenuItem] = relationship()


class Payment(Base):
    __tablename__ = "payment"
    __table_args__ = (
        CheckConstraint("amount > 0", name="payment_amount_positive"),
        # 0 = pagamento di soli extra (ADR 0005): non conta come persona.
        CheckConstraint("people >= 0", name="payment_people_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("table_session.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    mode: Mapped[PaymentMode] = mapped_column(_enum(PaymentMode, "payment_mode"))
    method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod, "payment_method"))
    status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus, "payment_status"), default=PaymentStatus.PENDING
    )
    customer_nickname: Mapped[str] = mapped_column(String(80))
    # Per quante persone paga ("persone pagate"): 1, salvo la cassa che può indicarne di più.
    people: Mapped[int] = mapped_column(default=1, server_default="1")
    # Utente staff che l'ha registrato alla cassa; vuoto per i pagamenti fatti dai clienti.
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"))
    # Chi ha pagato da loggato; vuoto per gli ospiti. Se l'account viene eliminato il
    # pagamento resta (serve al ristorante) ma non è più legato a nessuna persona.
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped[TableSession] = relationship(back_populates="payments")
    items: Mapped[list["PaymentItem"]] = relationship(back_populates="payment")


class PaymentItem(Base):
    """Voce pagata: usata solo in modalità OWN."""

    __tablename__ = "payment_item"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="payment_item_quantity_positive"),
        UniqueConstraint("payment_id", "order_item_id", name="uq_payment_order_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payment.id"), index=True)
    order_item_id: Mapped[int] = mapped_column(ForeignKey("order_item.id"), index=True)
    quantity: Mapped[int]

    payment: Mapped[Payment] = relationship(back_populates="items")


class RateLimitCounter(Base):
    """Contatore del rate limit: una riga per (chiave, finestra). Vedi app/ratelimit.py."""

    __tablename__ = "rate_limit_counter"
    __table_args__ = (Index("ix_rate_limit_counter_expires_at", "expires_at"),)

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    count: Mapped[int]


class PasswordResetToken(Base):
    """Link di recupero password. Del token si conserva solo l'hash (SHA-256): quello in chiaro
    esiste solo nell'email. Vale per un tempo limitato e una volta sola."""

    __tablename__ = "password_reset_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customer.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReservationSettings(Base):
    """Limiti delle prenotazioni di un ristorante. Senza riga valgono i valori predefiniti."""

    __tablename__ = "reservation_settings"
    __table_args__ = (
        CheckConstraint("max_people BETWEEN 1 AND 100", name="reservation_settings_max_people"),
        CheckConstraint("min_notice_hours BETWEEN 0 AND 168", name="reservation_settings_notice"),
        CheckConstraint("max_advance_days BETWEEN 1 AND 180", name="reservation_settings_advance"),
    )

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), primary_key=True)
    max_people: Mapped[int] = mapped_column(default=20, server_default="20")
    min_notice_hours: Mapped[int] = mapped_column(default=2, server_default="2")
    max_advance_days: Mapped[int] = mapped_column(default=60, server_default="60")


class ReservationWindow(Base):
    """Fascia prenotabile di un giorno della settimana, in ora italiana: ogni 15 minuti da
    `first_time` a `last_time` compresi."""

    __tablename__ = "reservation_window"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="reservation_window_weekday"),
        CheckConstraint("first_time <= last_time", name="reservation_window_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"), index=True)
    weekday: Mapped[int]  # 0 = lunedì, come date.weekday()
    first_time: Mapped[time] = mapped_column(Time)
    last_time: Mapped[time] = mapped_column(Time)


class Reservation(Base):
    """Prenotazione. I dati personali sono nulli dopo l'anonimizzazione (ADR 0007)."""

    __tablename__ = "reservation"
    __table_args__ = (
        CheckConstraint("people > 0", name="reservation_people_positive"),
        Index("ix_reservation_restaurant_starts", "restaurant_id", "starts_at"),
        Index(
            "ix_reservation_da_anonimizzare",
            "starts_at",
            postgresql_where=text("anonymized_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurant.id"))
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer.id", ondelete="SET NULL"), index=True
    )
    people: Mapped[int]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    # Può contenere dati sulla salute (allergie): solo con consenso, mai in email o log.
    note: Mapped[str | None] = mapped_column(String(500))
    note_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[ReservationStatus] = mapped_column(
        _enum(ReservationStatus, "reservation_status"),
        default=ReservationStatus.PENDING,
        server_default=ReservationStatus.PENDING.value,
    )
    reason: Mapped[str | None] = mapped_column(String(300))
    # Link personale. In chiaro perché va ripetuto nelle email successive (ADR 0007).
    token: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"))
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    restaurant: Mapped[Restaurant] = relationship()
