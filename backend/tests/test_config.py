import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@host/db?sslmode=require",
        "postgresql://u:p@host/db?sslmode=require",
        "postgresql+psycopg://u:p@host/db?sslmode=require",
    ],
)
def test_database_url_usa_driver_psycopg(raw):
    assert Settings(database_url=raw).database_url == (
        "postgresql+psycopg://u:p@host/db?sslmode=require"
    )


_VARIABILI_VERCEL = (
    "FRONTEND_URL",
    "VERCEL_ENV",
    "VERCEL_URL",
    "VERCEL_BRANCH_URL",
    "VERCEL_PROJECT_PRODUCTION_URL",
)


@pytest.fixture
def ambiente(monkeypatch):
    for nome in _VARIABILI_VERCEL:
        monkeypatch.delenv(nome, raising=False)
    return monkeypatch


def test_frontend_url_in_locale_resta_localhost(ambiente):
    assert Settings(_env_file=None).frontend_url == "http://localhost:5173"


def test_frontend_url_in_anteprima_usa_l_indirizzo_del_branch(ambiente):
    # Senza FRONTEND_URL i QR delle anteprime puntavano a localhost.
    ambiente.setenv("VERCEL_ENV", "preview")
    ambiente.setenv("VERCEL_URL", "conto-abc123.vercel.app")
    ambiente.setenv("VERCEL_BRANCH_URL", "conto-git-feat-x.vercel.app")
    assert Settings(_env_file=None).frontend_url == "https://conto-git-feat-x.vercel.app"


def test_frontend_url_in_anteprima_senza_branch_usa_il_deploy(ambiente):
    ambiente.setenv("VERCEL_ENV", "preview")
    ambiente.setenv("VERCEL_URL", "conto-abc123.vercel.app")
    assert Settings(_env_file=None).frontend_url == "https://conto-abc123.vercel.app"


def test_frontend_url_in_produzione_usa_il_dominio_di_produzione(ambiente):
    ambiente.setenv("VERCEL_ENV", "production")
    ambiente.setenv("VERCEL_URL", "conto-abc123.vercel.app")
    ambiente.setenv("VERCEL_PROJECT_PRODUCTION_URL", "conto.example.it")
    assert Settings(_env_file=None).frontend_url == "https://conto.example.it"


def test_frontend_url_esplicito_vince_sempre(ambiente):
    ambiente.setenv("VERCEL_ENV", "preview")
    ambiente.setenv("VERCEL_BRANCH_URL", "conto-git-feat-x.vercel.app")
    ambiente.setenv("FRONTEND_URL", "https://conto.example.it")
    assert Settings(_env_file=None).frontend_url == "https://conto.example.it"
