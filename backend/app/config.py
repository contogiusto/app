import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _frontend_url_predefinito() -> str:
    """Indirizzo del frontend quando FRONTEND_URL non è impostato.

    Su Vercel frontend e API stanno sullo stesso dominio: nelle anteprime (dove FRONTEND_URL di
    solito manca e ogni deploy ha un indirizzo suo) QR e link puntano all'anteprima stessa,
    preferendo l'indirizzo stabile del branch a quello del singolo deploy.
    """
    ambiente = os.environ.get("VERCEL_ENV")
    if ambiente == "production":
        candidati = ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_URL")
    elif ambiente == "preview":
        candidati = ("VERCEL_BRANCH_URL", "VERCEL_URL")
    else:
        candidati = ()
    for nome in candidati:
        if host := os.environ.get(nome):
            return f"https://{host}"
    return "http://localhost:5173"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://contogiusto:contogiusto@localhost:5433/contogiusto"
    jwt_secret: str = "change-me"
    frontend_url: str = Field(default_factory=lambda: _frontend_url_predefinito())
    # Invio email (Resend). Senza, il link di recupero password finisce solo nel log.
    resend_api_key: str = ""
    email_from: str = ""
    # Senza Resend il testo delle email (con il link segreto) si scrive nel log solo in sviluppo:
    # su Vercel il log è condiviso e il link varrebbe come accesso all'account.
    email_log_links: bool = Field(default_factory=lambda: not os.environ.get("VERCEL"))
    # Validità del link di recupero password.
    password_reset_ttl_minutes: int = 60

    # Rate limit (vedi app/ratelimit.py). Le finestre sono in secondi.
    rate_limit_enabled: bool = True
    # Gli header dell'IP del client (x-real-ip, x-forwarded-for) si leggono solo dietro il proxy
    # di Vercel, che li riscrive: altrove chiunque potrebbe falsificarli per aggirare il limite.
    trust_proxy_headers: bool = Field(default_factory=lambda: bool(os.environ.get("VERCEL")))
    # Login: solo i tentativi falliti, per IP e per username. Finestra di 5 minuti: chi sbaglia
    # aspetta poco, un attacco resta lento (al massimo 60 tentativi l'ora per utente).
    rate_limit_login_ip_max: int = 20
    rate_limit_login_user_max: int = 5
    rate_limit_login_window: int = 300
    # Endpoint pubblici: accessi con token errato per IP...
    rate_limit_public_fail_max: int = 20
    rate_limit_public_fail_window: int = 600
    # ...tutte le richieste valide per tavolo (polling incluso)...
    rate_limit_public_table_max: int = 600
    rate_limit_public_table_window: int = 60
    # ...e le scritture (modalità, pagamenti) per tavolo.
    rate_limit_public_write_max: int = 30
    rate_limit_public_write_window: int = 600
    # Registrazione dei clienti: tentativi per IP (riusciti o no), per frenare chi crea account
    # in massa o prova a scoprire quali email sono già registrate.
    rate_limit_register_max: int = 10
    rate_limit_register_window: int = 3600
    # Richiesta del link di recupero password: ogni richiesta conta (anche per email inesistenti),
    # per IP e per email.
    rate_limit_reset_ip_max: int = 5
    rate_limit_reset_email_max: int = 3
    rate_limit_reset_window: int = 3600
    # Link con token errato (conferma) per IP.
    rate_limit_reset_fail_max: int = 10
    # Prenotazioni inviate (solo quelle valide), per IP e per email.
    rate_limit_reservation_ip_max: int = 10
    rate_limit_reservation_email_max: int = 5
    rate_limit_reservation_window: int = 3600

    @field_validator("database_url")
    @classmethod
    def _usa_driver_psycopg(cls, url: str) -> str:
        # Neon/Vercel forniscono postgres:// o postgresql://: SQLAlchemy vuole il driver esplicito.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url


settings = Settings()
