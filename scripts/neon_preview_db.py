#!/usr/bin/env python3
"""Trova il database Neon dell'anteprima di un branch git e ne prepara la stringa di connessione.

L'integrazione Neon-Vercel crea, al primo deploy di anteprima di un branch git, il branch Neon
`preview/<branch git>` come copia dello schema di partenza: le migration nuove della PR non ci
sono. Il workflow `migrate-preview.yml` usa questo script per trovarlo (aspettando che esista)
e poi lancia `alembic upgrade head` su di esso.

Uso:
    NEON_API_KEY=... python scripts/neon_preview_db.py --project-id <id> --git-branch feat/x

La stringa di connessione (diretta, non il pooler: alembic usa le transazioni DDL) contiene la
password: non viene mai stampata. In GitHub Actions si maschera e si scrive in `$GITHUB_ENV`
come `DATABASE_URL`; senza `GITHUB_ENV` si scrive solo dove la si chiede con `--env-file`.
Se il branch non compare entro l'attesa, esce con codice 0 senza scrivere nulla (il workflow
lo dice e si ferma): succede se l'anteprima non è stata creata, per esempio a limite raggiunto.
Usa solo la libreria standard.
"""

import argparse
import os
import sys
import time
import urllib.parse

from neon_cleanup import API_BASE, PREFIX, _richiesta

ATTESA = 600  # secondi: il branch nasce quando Vercel avvia il deploy, di solito entro un minuto
INTERVALLO = 15


def nome_anteprima(ramo_git: str) -> str:
    return f"{PREFIX}{ramo_git}"


def trova_branch(base: str, chiave: str, progetto: str, nome: str) -> dict | None:
    branches = _richiesta(base, chiave, "GET", f"/projects/{progetto}/branches")["branches"]
    trovati = [b for b in branches if b["name"] == nome]
    return trovati[0] if trovati else None


def aspetta_branch(
    base: str,
    chiave: str,
    progetto: str,
    nome: str,
    *,
    attesa: float = ATTESA,
    intervallo: float = INTERVALLO,
    dormi=time.sleep,
) -> dict | None:
    fine = time.monotonic() + attesa
    while True:
        branch = trova_branch(base, chiave, progetto, nome)
        if branch is not None or time.monotonic() >= fine:
            return branch
        print(f"Il branch Neon {nome} non c'è ancora: riprovo tra {intervallo:.0f} s")
        dormi(intervallo)


def stringa_connessione(base: str, chiave: str, progetto: str, branch: dict) -> str:
    """URI diretto (non pooled) del primo database del branch, con il suo proprietario."""
    percorso = f"/projects/{progetto}/branches/{branch['id']}/databases"
    databases = _richiesta(base, chiave, "GET", percorso)["databases"]
    if not databases:
        sys.exit(f"Il branch {branch['name']} non ha database.")
    db = databases[0]
    query = urllib.parse.urlencode(
        {
            "branch_id": branch["id"],
            "database_name": db["name"],
            "role_name": db["owner_name"],
            "pooled": "false",
        }
    )
    return _richiesta(base, chiave, "GET", f"/projects/{progetto}/connection_uri?{query}")["uri"]


def scrivi_env(percorso: str, uri: str) -> None:
    if "\n" in uri:
        sys.exit("Stringa di connessione non valida.")
    with open(percorso, "a", encoding="utf-8") as f:
        f.write(f"DATABASE_URL={uri}\n")


def run(
    base: str,
    chiave: str,
    progetto: str,
    ramo_git: str,
    env_file: str,
    *,
    attesa: float = ATTESA,
    intervallo: float = INTERVALLO,
    dormi=time.sleep,
    in_actions: bool = False,
) -> bool:
    nome = nome_anteprima(ramo_git)
    branch = aspetta_branch(
        base, chiave, progetto, nome, attesa=attesa, intervallo=intervallo, dormi=dormi
    )
    if branch is None:
        print(f"Nessun branch Neon {nome}: niente da migrare.")
        return False
    uri = stringa_connessione(base, chiave, progetto, branch)
    if in_actions:
        print(f"::add-mask::{uri}")
    scrivi_env(env_file, uri)
    print(f"Database dell'anteprima trovato: {nome} ({branch['id']})")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--git-branch", required=True)
    parser.add_argument("--env-file", help="dove scrivere DATABASE_URL (default: $GITHUB_ENV)")
    parser.add_argument("--wait", type=float, default=ATTESA, help="attesa massima in secondi")
    args = parser.parse_args()

    chiave = os.environ.get("NEON_API_KEY")
    if not chiave:
        sys.exit("Manca la variabile NEON_API_KEY.")
    if args.git_branch in ("", "main"):
        sys.exit("Il branch main non ha un database di anteprima.")
    env_file = args.env_file or os.environ.get("GITHUB_ENV")
    if not env_file:
        sys.exit("Indica --env-file (fuori da GitHub Actions).")
    run(
        os.environ.get("NEON_API_BASE", API_BASE),
        chiave,
        args.project_id,
        args.git_branch,
        env_file,
        attesa=args.wait,
        in_actions=os.environ.get("GITHUB_ACTIONS") == "true",
    )


if __name__ == "__main__":
    main()
