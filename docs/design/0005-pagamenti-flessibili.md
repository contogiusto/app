# 0005 — Pagamenti flessibili: dividi per X, modalità mista, cassa (design)

- **Intent:** [docs/intents/0005-pagamenti-flessibili.md](../intents/0005-pagamenti-flessibili.md)
- **Stato:** realizzato
- **ADR collegati:** [0003 — Il modo di pagare è del pagamento, non del tavolo](../adr/0003-modo-di-pagamento-per-pagamento.md)

## Contesto
- La modalità è un dato **del tavolo**: `table_session.payment_mode` (`ROMANA` | `OWN`) è scelta dalla prima persona (`imposta_modalita`, `PUT /mode`) e `crea_pagamento` rifiuta di pagare finché è nulla (`backend/app/payments.py`).
- ROMANA: quota = `totale / coperti` (floor), conta i pagamenti (`len(precedenti)`), l'ultimo copre il resto; chiusura a `pagamenti ≥ coperti`. OWN: voci con quantità (`PaymentItem`), chiusura quando ogni `OrderItem` è pagato (`_tutto_coperto`).
- `Payment.mode` e `Payment.method` sono stringhe con CHECK (`_enum`, `native_enum=False`, `length=16`). `method=CASH` → `status=CASH` finché il cameriere conferma (`conferma_contanti`).
- Il frontend cliente ha un passo `mode` e decide la schermata da `session.payment_mode` (`CustomerApp.tsx`, `logic.ts: tableProgress`); mostra `next_share` calcolato dal server. Il cameriere vede pagamenti e conferma contanti in `waiter/SessionPanel.tsx`.
- Lo storico del cliente (`routers/customer.py`) distingue `mode == OWN` (piatti pagati) dal resto (tutti i piatti del tavolo).

## Approccio

### Principio
La modalità diventa una proprietà **del singolo pagamento**. L'unica fonte di verità per "il conto è chiuso" è il **residuo**: `residuo = totale − somma dei pagamenti`, chiusura quando è zero (stessa regola per ogni combinazione). Il server calcola sempre la quota; il frontend la mostra.

### Grandezze (tutte in `app/payments.py`)
- `persone_pagate` = somma di `Payment.people` (default 1; vedi cassa).
- `parti` = `table_session.parts` se impostato, altrimenti `coperti`. Sono "in quante parti si divide il conto".
- `persone_mancanti` = `max(1, parti − persone_pagate)`.
- `residuo` = totale − pagato (come `riepilogo`).

### Le modalità
- **ROMANA** (`mode=ROMANA`): `quota = floor(residuo ÷ persone_mancanti)` al centesimo; se `persone_mancanti == 1` o la quota floor è 0 si paga l'**intero residuo** (l'ultimo copre il resto, e nessuno resta bloccato da quote sotto il centesimo). Lo scenario dell'intent torna: 4 coperti, 100 €, A paga 25, B paga 30 di piatti → residuo 45, mancanti 2 → 22,50.
- **DIVIDI PER X** (`mode=SPLIT`, campo `split_count` = X): imposta `parts = X` sul tavolo (stessa transazione, sotto il lock) e poi paga come ROMANA con le nuove `parti`. X è intero, `persone_pagate < X ≤ 100`; altrimenti 422/409 con messaggio chiaro. Quindi "10 coperti, smezziamo in 2" = X=2: il primo paga metà, il secondo `persone_mancanti = 1` paga il resto. Chiunque può cambiare X in un qualunque momento (ultima scelta vince) purché superi le persone già pagate; la quota si ricalcola sul residuo. Chi paga alla ROMANA dopo usa le `parti` correnti (il conto resta "diviso in X").
- **PROPRI PIATTI** (`mode=OWN`): come oggi (voci e quantità, `PaymentItem`), ma l'importo non può superare il residuo (409 «Il residuo è X: scegli meno piatti»), perché ora le quote alla romana pagate prima non sono legate alle voci.
- **IMPORTO LIBERO** (`mode=AMOUNT`): solo dal cameriere (vedi sotto).

Il tavolo non ha più bisogno che si scelga una modalità: `PaymentIn.mode` è un campo del pagamento.

### Cassa (cameriere)
Nuovo endpoint staff `POST /api/sessions/{id}/cashier-payments` (`SessioneDelRistorante`, ruoli ADMIN/WAITER del ristorante). Body: `items` (voci, come OWN) **oppure** `amount` (importo libero 0,01…residuo), più `people` (1–100, default 1: per quante persone sta pagando, conta in `persone_pagate`). Crea un `Payment` con `method=CASH`, **`status=COMPLETED`** (nasce confermato), `mode=OWN` (voci) o `AMOUNT`, `customer_nickname="Cliente alla cassa"`, `customer_id=NULL`, `recorded_by=<utente staff>`. Chiude la sessione se il residuo è zero. Non esiste per i clienti (il router pubblico non lo espone).

### Protezione dalle quote che cambiano
Quote e residuo cambiano mentre il cliente guarda (altri pagano, il cameriere registra). `PaymentIn.expected_amount` (opzionale, stringa decimale): se presente e diverso dall'importo calcolato → **409** «Il conto è cambiato: ora paghi X» e la schermata si aggiorna. Il cliente non paga mai una cifra diversa da quella che ha visto. Per mostrare la quota di un X scelto senza ricalcolare nel frontend: `GET /api/public/tables/{id}/quote?mode=SPLIT&parts=X` → `{amount, parts, people_left}` (sola lettura, stesso token, conta nei limiti delle richieste valide).

### Cosa cambia nell'API pubblica
`PublicSessionOut` aggiunge `parts` (effettive), `people_paid`, `people_left`; `next_share` resta (quota alla romana ora). `payment_mode` resta ma è **deprecato** (non serve più al frontend). `PUT /mode` resta accettato ma non ha più effetto sul pagamento (compatibilità con un frontend in cache); `crea_pagamento` senza `mode` usa `session.payment_mode` se c'è (compatibilità), altrimenti 409 come oggi. Si rimuovono endpoint e colonna in una release successiva (expand/contract, ADR 0002).

### Interfaccia
- **Cliente** (`src/customer/`): sparisce il passo `mode`. Dopo il nome, un solo passo **«Come vuoi pagare?»** con tre scelte: *Alla romana* (mostra quota e "il conto è diviso in N parti" con link "Cambia"), *Dividi per…* (stepper X, quota presa da `/quote`), *I miei piatti* (selezione come oggi, con tetto al residuo). Metodo (online/cassa) come ora. Barra di avanzamento = `paid_total / total` (non più per coperti). Un 409 `expected_amount` ricarica i dati e mostra la nuova cifra con un messaggio. Testi in tono `PRODUCT.md` (la cifra più leggibile, errori che dicono cosa fare); animazioni e token da `DESIGN.md`/`theme.css`.
- **Cameriere** (`src/waiter/`): nel pannello del tavolo, accanto ai pagamenti, «Registra pagamento alla cassa» → `Overlay` con due schede *Piatti* (riusa la selezione per quantità) e *Importo* (campo euro, `price.ts`-like validazione in centesimi, tetto al residuo), stepper «Per quante persone» (default 1). Nell'elenco i pagamenti mostrano l'etichetta ("Alla romana", "Diviso per N", "Piatti", "Importo", "Cassa registrata da …"). Disabilitato se la sessione è chiusa o il residuo è 0.

## Alternative scartate
- **Tenere la modalità del tavolo e aggiungere una terza (`SPLIT`)**: non consente di mescolare (punto 2 dell'intent) e lascia la regola "prima persona decide per tutti".
- **«Dividi per X» = residuo ÷ X ricalcolato a ogni pagamento**: non converge mai a zero (100 → 50 → 25 → …). `parts` come "numero totale di parti" è più semplice da spiegare e chiude sempre.
- **Contare le persone pagate dai soli pagamenti ROMANA/SPLIT**: lo scenario dell'intent (A romana, B piatti → 2 mancanti) richiede che ogni persona conti, qualunque modo usi.
- **Il cameriere inserisce il nome**: l'intent chiede un nome generico; evita dati personali inseriti a mano. Nessun campo nome.
- **Cassa come pagamento `CASH` da confermare**: sarebbe un passo inutile; il cameriere è già la conferma.
- **Calcolare la quota di X nel frontend**: va contro la regola "il server decide quote e chiusura".

## Impatto
- **API / schema DB:**
  - `payment.mode`: nuovi valori `SPLIT`, `AMOUNT` (si ricrea il CHECK `payment_mode` sulla tabella `payment`; `table_session.payment_mode` resta com'è e non si scrive più dal nuovo codice).
  - Colonne nuove, tutte nullable o con default: `table_session.parts` (int, CHECK `parts > 0`), `payment.people` (int, default 1, CHECK `people > 0`), `payment.recorded_by` (FK `app_user.id`, `ON DELETE SET NULL`, nullable).
  - Endpoint: `POST /api/sessions/{id}/cashier-payments` (staff); `GET /api/public/tables/{id}/quote`; `PaymentIn` guadagna `mode`, `split_count`, `expected_amount`; `PaymentOut` guadagna `people` e `recorded_by_username`; `PublicSessionOut` guadagna `parts`, `people_paid`, `people_left`. Aggiornare `openapi.json` e `schema.d.ts`.
  - `customer.py` (storico): la condizione `mode == OWN` per i piatti pagati resta; ogni altro modo mostra i piatti del tavolo (include SPLIT e AMOUNT). I pagamenti registrati alla cassa non hanno `customer_id`: non compaiono mai nello storico.
  - Isolamento: l'endpoint della cassa usa `SessioneDelRistorante`; caso aggiunto a `tests/test_tenancy.py`.
- **UI:** schermate cliente e pannello del tavolo del cameriere come sopra; `tableProgress` in `customer/logic.ts` passa agli importi.
- **Migration / deploy / variabili d'ambiente:** una migration Alembic, compatibile col codice precedente (colonne aggiuntive nullable/default). Il CHECK nuovo ammette più valori: il vecchio codice funziona finché non legge un `Payment` con `SPLIT`/`AMOUNT` (può succedere solo nei secondi di convivenza al deploy; accettato e annotato nella PR). Nessuna variabile nuova, nessun costo.
- **Rischi:**
  - Le quote alla romana ora si calcolano sul residuo: in rari casi l'importo differisce di un centesimo dal vecchio calcolo (es. 100,01 ÷ 3). La somma torna sempre al totale; i test che fissano importi di ROMANA vanno ricontrollati.
  - Equità non garantita in modalità mista (accettato nell'intent): chi paga piatti molto cari lascia meno ai restanti; la UI lo dice in una riga.
  - Concorrenza: tutto resta sotto `FOR UPDATE`; due pagamenti simultanei non superano il residuo (controllo `importo ≤ residuo` dentro il lock). Il test di concorrenza va esteso al caso misto e alla cassa.
  - Cambio di `parts` ad ogni SPLIT: ultima scelta vince; è nello stesso lock, quindi coerente.

## Piano a task
Test-first per la logica (`tdd`); un commit per task, file aggiunti per nome.
- [x] 1. **Docs prima del codice**: ADR 0003 e aggiornamento di `docs/domain.md` (modalità del pagamento, residuo, `parts`, cassa) — verifica: rilettura; `domain.md` e design coerenti.
- [x] 2. **Modelli e migration**: enum `SPLIT`/`AMOUNT`, colonne `parts`, `people`, `recorded_by`; migration rivista a mano (CHECK duplicati, vedi CLAUDE.md) — verifica: `alembic upgrade head` e `downgrade -1` su Postgres locale; `pytest` ancora verde sui test esistenti.
- [x] 3. **Nucleo in `payments.py`** (rosso→verde): `persone_pagate`, `parti`, `persone_mancanti`, quota ROMANA sul residuo, SPLIT con `parts`, tetto OWN al residuo, chiusura a residuo zero, `expected_amount` — verifica: test con lo scenario 4 coperti/100 €, 10 coperti con X=2, X ≤ persone pagate rifiutato, quote sub-centesimo, somma sempre = totale su una griglia di totali/coperti, vecchi test ROMANA/OWN adattati.
- [x] 4. **API pubblica**: `PaymentIn` (`mode`, `split_count`, `expected_amount`, compat `session.payment_mode`), `GET …/quote`, campi nuovi in `PublicSessionOut`, `PUT /mode` deprecato — verifica: test API con token QR; `/quote` rispetta rate limit e 404 uniforme; 409 su `expected_amount` diverso.
- [x] 5. **Cassa**: `POST …/cashier-payments`, `recorded_by`, `people`, `PaymentOut` — verifica: test (voci e importo, residuo superato → 409, sessione chiusa, chiusura automatica); caso in `tests/test_tenancy.py` che fallisce se si toglie il filtro; cliente → 401/403; non compare nello storico.
- [x] 6. **Concorrenza**: estendere `tests/test_concurrency.py` (mix romana/piatti/cassa in parallelo) — verifica: il test fallisce se si toglie il `FOR UPDATE`.
- [x] 7. **OpenAPI e tipi**: `export_openapi` e `npm run api:types` — verifica: `test_openapi_sync` verde.
- [x] 8. **Cliente (frontend)**: passo «Come vuoi pagare?», schermata dividi per X (con `/quote`), tetto al residuo per i piatti, gestione 409, `tableProgress` su importi; test Vitest in `CustomerApp.test.tsx`/`logic.test.ts` — verifica: test verdi; prova nel browser su telefono (stati vuoto/errore/caricamento, tastiera, bersagli ≥ 44 px) con skill `run`, `impeccable`/`emil-design-eng` per i dettagli.
- [x] 9. **Cameriere (frontend)**: dialogo «Registra pagamento alla cassa» (piatti/importo/persone), etichette nell'elenco; test in `WaiterApp.test.tsx` — verifica: test verdi; prova su tablet; il cliente vede il residuo aggiornato entro 3 s.
- [x] 10. **Allineamento finale**: `CLAUDE.md` (regole pagamenti, frontend, cassa), `PRODUCT.md` se cambia il posizionamento, storico cliente con le nuove etichette — verifica: Definition of Done di `sdlc.md`.

## Scostamenti dal piano
- `GET /api/sessions/{id}/orders` ora dà `paid_quantity` per voce (serve alla cassa a piatti; non era nel design).
- La modalità del pagamento nello storico cliente: ogni modo diverso da OWN mostra i piatti del tavolo.
- Il branch parte da `feat/tema-segnaletica` (non da `main`) perché il tema non è ancora in `main`.

## Test e verifica
| Criterio dell'intent | Evidenza |
|---|---|
| A. X valido/non valido; quota `residuo ÷ (X − già pagati)`; cambiabile dopo pagamenti; chiusura al centesimo | task 3-4: test su 10 coperti/X=2, X ≤ già pagati, griglia di totali |
| B. Modalità mista, scenario 100 € → 22,50 €, voci pagate non riselezionabili, chiusura a residuo zero, nessun sovrapagamento, concorrenza | task 3 e 6 |
| C. Cassa: voci o importo, già confermato, etichetta, polling, tenancy, nessun account | task 5 e 9 |
| Trasversali: docs, controlli CI, UI su telefono/tablet | task 1, 7-10 |

Comandi: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest` e `cd frontend && npm run lint && npm run test && npm run build`.
