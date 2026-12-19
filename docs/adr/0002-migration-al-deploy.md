# ADR 0002 — Migration del database al deploy

**Stato:** accettata (2026-11-18): produzione con `migrate.yml`; anteprime con `migrate-preview.yml` dal 2026-12-19 (punto 3)

## Contesto
Vercel non ha un passo "release" dedicato e il backend è serverless. Neon crea un branch del database per ogni preview: nasce come copia dello schema del parent al momento della creazione, quindi **non** contiene le migration nuove della PR.

## Decisione
1. **Regola di compatibilità (expand/contract):** ogni migration deve funzionare sia con il codice precedente sia con quello nuovo, perché per un attimo i due convivono. Aggiungere colonne/tabelle nullable o con default; rimuovere o rinominare solo in due release distinte.
2. **Produzione (fatto):** workflow GitHub `.github/workflows/migrate.yml` su push a `main` (quando cambiano `backend/migrations/**`) e su avvio manuale (di default solo "dry run": mostra revisione attuale e ultima, senza applicare) che esegue `alembic upgrade head` con il secret `DATABASE_URL_UNPOOLED` (connessione diretta Neon, non il pooler). Le migration partono in parallelo al deploy Vercel: per questo vale la regola 1.
3. **Preview (fatto, 2026-12-19):** workflow `.github/workflows/migrate-preview.yml` a ogni push di un branch diverso da `main`: `scripts/neon_preview_db.py` aspetta (fino a 10 minuti) che esista il branch Neon `preview/<branch git>`, ne ricava con `NEON_API_KEY` la stringa di connessione diretta (mascherata nei log, mai stampata) e il workflow lancia `alembic upgrade head`. La migration può arrivare prima o dopo il deploy Vercel: vale la regola 1. Si è scartato il `buildCommand` del servizio `api` perché non si riesce a provarlo senza toccare il build di produzione. Se l'anteprima non esiste (es. limite di branch raggiunto) il job lo dice e finisce senza errore; si rilancia a mano con "Run workflow" sul branch.
4. **Fino ad allora:** la prima migration (`schema iniziale`) si applica a mano: `DATABASE_URL=<url diretta Neon> uv run alembic upgrade head` da `backend/`.

## Conseguenze
- Serve il secret `DATABASE_URL_UNPOOLED` su GitHub (stringa di connessione con password: la inserisce chi gestisce l'account, mai in chat).
- Niente migration automatiche all'avvio dell'app: evita corse tra cold start concorrenti.
- Rollback: `alembic downgrade -1` a mano; le migration distruttive vanno evitate (regola 1).
