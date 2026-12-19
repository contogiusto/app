"""Test di scripts/neon_preview_db.py. Si lanciano da backend/:  uv run pytest ../scripts"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import neon_preview_db as npd  # noqa: E402

URI = "postgresql://proprietario:segreta@ep-x.eu-central-1.aws.neon.tech/neondb?sslmode=require"


class FakeNeon(BaseHTTPRequestHandler):
    """Finto server Neon: branch, database e stringa di connessione."""

    branches: list[dict] = []
    richieste: list[str] = []

    def log_message(self, *args):  # silenzioso
        pass

    def _send(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        FakeNeon.richieste.append(self.path)
        url = urlparse(self.path)
        if url.path == "/projects/prj-1/branches":
            self._send({"branches": FakeNeon.branches})
        elif url.path.endswith("/databases"):
            self._send({"databases": [{"name": "neondb", "owner_name": "proprietario"}]})
        elif url.path == "/projects/prj-1/connection_uri":
            self._send({"uri": URI})
        else:
            raise AssertionError(self.path)


@pytest.fixture
def neon():
    FakeNeon.branches, FakeNeon.richieste = [], []
    server = HTTPServer(("127.0.0.1", 0), FakeNeon)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def esegui(neon, env_file, **kw):
    kw.setdefault("attesa", 0)
    kw.setdefault("dormi", lambda _s: None)
    return npd.run(neon, "chiave-finta", "prj-1", "feat/x", str(env_file), **kw)


def test_scrive_la_stringa_diretta_del_branch_di_anteprima(neon, tmp_path, capsys):
    FakeNeon.branches = [
        {"id": "br-main", "name": "main"},
        {"id": "br-altro", "name": "preview/feat/x-2"},
        {"id": "br-x", "name": "preview/feat/x"},
    ]
    env = tmp_path / "env"
    assert esegui(neon, env) is True
    assert env.read_text() == f"DATABASE_URL={URI}\n"
    query = parse_qs(urlparse(FakeNeon.richieste[-1]).query)
    assert query == {
        "branch_id": ["br-x"],
        "database_name": ["neondb"],
        "role_name": ["proprietario"],
        "pooled": ["false"],
    }
    assert "segreta" not in capsys.readouterr().out


def test_in_actions_maschera_la_stringa(neon, tmp_path, capsys):
    FakeNeon.branches = [{"id": "br-x", "name": "preview/feat/x"}]
    esegui(neon, tmp_path / "env", in_actions=True)
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"::add-mask::{URI}"
    assert all("segreta" not in riga for riga in out[1:])


def test_senza_branch_non_scrive_nulla(neon, tmp_path):
    FakeNeon.branches = [{"id": "br-main", "name": "main"}]
    env = tmp_path / "env"
    assert esegui(neon, env) is False
    assert not env.exists()


def test_aspetta_che_il_branch_compaia(neon, tmp_path):
    attese = []

    def dormi(secondi):
        attese.append(secondi)
        FakeNeon.branches = [{"id": "br-x", "name": "preview/feat/x"}]

    assert esegui(neon, tmp_path / "env", attesa=60, intervallo=5, dormi=dormi) is True
    assert attese == [5]
