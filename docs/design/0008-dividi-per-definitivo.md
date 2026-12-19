# 0008 — «Dividi per» definitivo, con tetto ai coperti e avviso più chiaro (design)

- **Intent:** [docs/intents/0008-dividi-per-definitivo.md](../intents/0008-dividi-per-definitivo.md)
- **Stato:** realizzato
- **ADR collegati:** nessuno nuovo (resta valido l'[ADR 0004](../adr/0004-romana-vincolante.md); il tetto è una regola di validazione, non una decisione architetturale)

## Contesto
- **Server** (`backend/app/payments.py`): `_parti_per_split(pagamenti, split_count)` valida X: almeno 1, al massimo `MAX_PARTI = 100`, più delle persone che hanno già pagato. È usata da `anteprima_quota` (`GET /api/public/tables/{id}/quote`) e da `crea_pagamento` (`POST …/payments`), che riceve già la sessione. Dopo la romana, `crea_pagamento` rifiuta (409) uno `SPLIT` con parti diverse da `parti_effettive(session)`.
- **Vista pubblica** (`routers/public.py`): `PublicSessionOut` ha già `coperti`, `parts`, `people_paid`, `people_left`, `romana_locked`. Nessuno schema da cambiare.
- **Frontend** (`frontend/src/customer/screens.tsx`): `RomanaWarning` (titolo «Da qui in poi si paga alla romana», due frasi, casella «Ho capito, pago alla romana») è usato da `RomanaSelect` (solo se il tavolo non è vincolato) e da `SplitSelect` (sempre: «dividi per» compare solo a tavolo non vincolato). `SplitSelect` ha lo `Stepper` delle parti con `max={100}` e sotto la scheda la frase «Chi paga dopo di te alla romana userà le stesse parti.». `CustomerApp.tsx` passa `peoplePaid` e `initialParts = max(parts, people_paid + 1)`. `QuotaAction` mostra «Dividi per un altro numero» se il tavolo non è vincolato.
- **Test che toccano il limite**: `test_payments.py::test_dividi_per_x_non_valido` (101 → «al massimo in 100 parti»), `test_public.py::test_quote_romana_e_split` (SPLIT 4 con **2 coperti**: diventa non valido), `test_public.py::test_quote_non_valide` (500), test del frontend che cercano «Da qui in poi si paga alla romana» e la casella `/Ho capito/`.

## Approccio

### Server
1. `_parti_per_split(session, pagamenti, split_count)` riceve anche la sessione. Ordine dei controlli: X < 1 → 422 «Il conto si divide in almeno 1 parte»; X > coperti → 422 **«Al tavolo siete in N: dividi al massimo in N parti»**; X ≤ persone già pagate → 422 (come oggi). `MAX_PARTI` sparisce: i coperti sono già limitati a 100 dallo schema di apertura (`coperti ≤ 100`).
2. **Eccezione per i tavoli già divisi prima del deploy**: se `session.parts` è già impostato ed è maggiore dei coperti (sessione aperta con la regola vecchia), `split_count == session.parts` resta accettato, così chi è al tavolo può finire di pagare con le parti in vigore. Un solo `if`, con il suo test.
3. Nessuna migration, nessun campo nuovo, nessun cambio a OpenAPI (cambiano solo i messaggi di errore).

### Frontend
1. **`RomanaWarning`** prende `parts?: number`. Testo unico, senza ripetizioni:
   - titolo **«Scelta definitiva»**;
   - senza `parts` (quota): «Da ora tutto il tavolo paga in parti uguali. Chi vuole pagare solo i suoi piatti lo faccia prima di te.»;
   - con `parts` (dividi per): «Da ora tutto il tavolo paga in **X parti** uguali e il numero non si cambia più. Chi vuole pagare solo i suoi piatti lo faccia prima di te.» (X segue lo stepper);
   - casella «Ho capito». Resta un `<label>` con `<input type="checkbox">` alto almeno 44 px, nella tinta `warn` del tema.
2. **`SplitSelect`** prende `maxParts` (= `session.coperti`): lo stepper va da `peoplePaid + 1` a `maxParts`. Passa `parts` a `RomanaWarning`. Si toglie la frase «Chi paga dopo di te alla romana userà le stesse parti.» (ora la dice l'avviso).
3. **`CustomerApp`**: `initialParts = clamp(max(parts, people_paid + 1), …, coperti)`, `maxParts = coperti`.
4. **`QuotaAction`**: «Dividi per un altro numero» si nasconde anche quando `people_paid + 1 > coperti` (nessun X valido: può succedere dopo pagamenti alla cassa per più persone). Serve passargli `canSplit` calcolato dal `Hub`, oppure una funzione pura in `logic.ts` (`canSplit(session)`) con il suo test.

## Alternative scartate
- **Tetto solo nel frontend**: il server è l'unica fonte delle regole e un client vecchio potrebbe comunque dividere per 10 un tavolo da 4.
- **Lasciare 100 e avvisare se X supera i coperti**: aggiunge testo all'avviso che si vuole accorciare, e il caso "più parti che persone" non ha un uso reale (chi paga per altri usa le quote multiple dell'intent 0007).
- **Finestra modale di conferma al posto della casella**: un passo in più per tutti; la casella dentro la schermata è già obbligatoria e si legge prima del pulsante.

## Impatto
- **API / schema DB:** nessun campo nuovo; nuovo 422 per X > coperti su `POST …/payments` e `GET …/quote` (pubblici). OpenAPI invariato.
- **UI:** testo dell'avviso (quota e dividi per), stepper delle parti fermo ai coperti, frase sotto la scheda tolta, pulsante «Dividi per» nascosto se non c'è un X valido.
- **Migration / deploy / variabili d'ambiente:** nessuna.
- **Rischi:** tavoli aperti al momento del deploy con `parts` > coperti (coperti dalla regola 2 del server); client vecchi aperti che chiedono X > coperti ricevono il 422 col messaggio, mostrato da `ErrorNote` nella schermata del dividi per.

## Piano a task
- [x] 1. **Test backend (rossi)**: in `test_payments.py` X = coperti accettato, X = coperti + 1 → 422 col messaggio nuovo (aggiorna `test_dividi_per_x_non_valido`), sessione con `parts` > coperti già impostato accetta `split_count == parts`; in `test_public.py` anteprima con X > coperti → 422 e `test_quote_romana_e_split` portato a un X valido (2 coperti → X = 2, o sessione da 4 coperti). — verifica: `uv run pytest` fallisce solo sui test nuovi.
- [x] 2. **Server**: `_parti_per_split` con la sessione, tetto ai coperti, eccezione per `parts` già in vigore, via `MAX_PARTI`. — verifica: `uv run pytest`, `ruff check`, `ruff format --check` verdi; `test_openapi_sync` verde senza rigenerare.
- [x] 3. **Test frontend (rossi)**: `logic.test.ts` per `canSplit`; in `CustomerApp.test.tsx` testo nuovo dell'avviso («Scelta definitiva», «X parti» che cambia con lo stepper), stepper delle parti con «+» disabilitato ai coperti, «Dividi per» assente se `people_paid + 1 > coperti`; aggiorna i test che cercano il titolo vecchio. — verifica: `npm run test` fallisce solo sui nuovi.
- [x] 4. **Frontend**: `RomanaWarning`, `SplitSelect`, `CustomerApp`, `QuotaAction` come sopra. — verifica: `npm run lint && npm run test && npm run build` verdi.
- [x] 5. **Documenti**: `docs/domain.md` e `CLAUDE.md` passano da «persone_pagate < X ≤ 100» a «persone_pagate < X ≤ coperti»; intent 0008 a `completato` con le caselle spuntate. — verifica: rilettura.
- [x] 6. **Prova nel browser** (telefono, 375 px): tavolo da 4 coperti, avviso della quota, avviso del dividi per con X che cambia, «+» fermo a 4, pagamento con X = 4. — verifica: screenshot.

## Test e verifica
- Criteri A: test backend dei passi 1-2 (pagamento e anteprima, X = coperti, X = coperti + 1, eccezione per le parti già in vigore, regole vecchie invariate).
- Criteri B e C: test del frontend del passo 3 e prova nel browser del passo 6.
- Trasversali: CI verde (ruff, pytest, lint, test, build) e documenti aggiornati al passo 5.
