# 0009 — Ordini extra dopo il primo pagamento (design)

- **Intent:** [docs/intents/0009-ordini-extra.md](../intents/0009-ordini-extra.md)
- **Stato:** realizzato
- **ADR collegati:** [0005 — Ordini extra](../adr/0005-ordini-extra.md) (proposta, da accettare con questo design); aggiorna [0003](../adr/0003-modo-di-pagamento-per-pagamento.md) e [0004](../adr/0004-romana-vincolante.md)

Si costruisce sopra l'intent 0008 (PR #40): stessi file del percorso cliente (`screens.tsx`, `CustomerApp.tsx`, `logic.ts`). Il branch parte da `feat/0008-dividi-per-definitivo` o da `main` dopo il merge della #40.

## Contesto
- **Ordini** (`app/routers/orders.py`): `_sessione_modificabile` rifiuta (409) aggiunta e rimozione se la sessione non è `OPEN` o se esiste un pagamento. **Non prende il lock** della sessione: oggi non serve, perché dopo il primo pagamento non si ordina più. Ogni `POST` crea una riga nuova (le righe non si fondono). `elenco_ordini` dà `paid_quantity` per voce. `totale_sessione` somma tutte le voci.
- **Pagamenti** (`app/payments.py`): `_residuo` = totale − somma dei pagamenti; `anteprima_quota` / `importo_quote` calcolano la romana su quel residuo; `crea_pagamento` rifiuta `OWN` a tavolo vincolato; `_voci_own` controlla le quantità pagabili sotto lock; `_registra` chiude la sessione a residuo zero; `registra_alla_cassa` accetta voci oppure importo libero, con `people` ≥ 1; `prossima_quota` alimenta `next_share`.
- **DB** (`app/models.py`): `order_item` senza nessun segno di "extra"; `payment` ha `CHECK (people > 0)`.
- **Schemi**: `OrderItemOut`, `OrderListOut`, `PublicOrderItemOut`, `PublicPaymentOut` (nome, importo, metodo, stato), `PublicSessionOut` (`total`, `paid_total`, `remaining`, `next_share`, …), `QuoteOut`, `CashierPaymentIn` (`people` ≥ 1).
- **Cameriere** (`waiter/SessionPanel.tsx`): `locked = closed || hasPayments` disabilita «Aggiungi ordine» e le rimozioni, con il testo `LOCKED_BY_PAYMENTS`; un unico elenco «Comanda». `CashierDialog.tsx`: schede «Importo» e «Piatti» (voci con `quantity − paid_quantity`), stepper «persone» da 1.
- **Cliente** (`customer/`): `Hub` (avanzamento, quota o «Quota saldata», «Ordini al tavolo»); `QuotaAction`; `RomanaSelect` e `SplitSelect` (quota dal server); `OwnSelect` (piatti con residuo, tetto al residuo); `Method`. Il «mio pagamento» è uno solo: `storage.ts` (`MyPayment`) o, in mancanza, il primo pagamento della sessione con il mio nome.
- **Storico del cliente** (`routers/customer.py`, `account/payments.tsx`): con `ROMANA` mostra tutti i piatti del tavolo; con `OWN` quelli pagati.

## Approccio

### 1. Dati e migration
- `order_item.extra: bool`, `NOT NULL`, `server_default false`. Si decide all'inserimento: `extra = esiste un pagamento della sessione`. Non cambia più.
- `payment`: il CHECK `payment_people_positive` passa da `people > 0` a `people >= 0`.
- Migration unica, scritta a mano (niente autogenerate sui CHECK degli enum): `add_column` + `drop_constraint`/`create_check_constraint`. Compatibile col codice vecchio (ADR 0002): ignora la colonna, che ha un default, e scrive sempre `people` ≥ 1.

### 2. Grandezze (in `app/payments.py`, una funzione `conti(db, session, pagamenti)`)
- `totale_iniziale` = Σ voci non extra; `totale_extra` = Σ voci extra.
- `extra_pagati` = Σ `payment_item.quantity × unit_price` sulle voci extra (di tutti i pagamenti, qualunque stato, come oggi per il residuo).
- `pagato_iniziale` = Σ pagamenti − `extra_pagati`.
- `residuo_iniziale` = `totale_iniziale` − `pagato_iniziale`; `residuo_extra` = `totale_extra` − `extra_pagati`; `residuo` = la somma (identico a oggi senza extra).
- Senza extra tutto torna ai numeri di oggi: i test di 0005, 0007 e 0008 restano verdi così come sono.

### 3. Regole dei pagamenti
- **Romana / dividi per**: quota = `importo_quote(residuo_iniziale, mancanti, quote)`. Se `residuo_iniziale` è zero → 409 «Il conto iniziale è già pagato: restano solo gli extra, da pagare per piatto».
  - Pagamento **non ultimo** (`quote < mancanti`): può portare `items` solo di voci extra (422 se una voce non è extra), quantità ≤ residuo della voce (409). Importo = quota + Σ extra scelti.
  - **Ultimo** (`quote ≥ mancanti`): importo = `residuo_iniziale + residuo_extra`; `items` del cliente ignorati; il server registra un `payment_item` per ogni quantità extra ancora da pagare. La sessione si chiude.
- **OWN** (propri piatti): a tavolo **non** vincolato come oggi, con voci di entrambi i tipi. A tavolo vincolato è permesso solo se **tutte** le voci sono extra (altrimenti il 409 di oggi). `people` = 1 se c'è almeno una voce del conto iniziale, altrimenti **0**. Importo ≤ residuo (come oggi).
- **Cassa**: le voci possono essere extra; se sono tutte extra `people` = 0 (il valore ricevuto si ignora); `CashierPaymentIn.people` passa a `ge=0` (0 = "nessuna persona": solo extra). L'**importo libero** è limitato a `residuo_iniziale` (409 «L'importo libero copre il conto iniziale (X): gli extra si registrano per piatto»).
- `expected_amount` invariato: copre anche gli extra scelti e quelli dell'ultima quota.
- **Anteprima** `GET …/quote`: `QuoteOut.extras_amount` (default 0) = extra rimasti inclusi nella cifra (diverso da zero solo per l'ultima quota); `amount` resta la cifra totale per quelle quote, **senza** gli extra scelti dal cliente (li somma il frontend, e il server lo verifica con `expected_amount`).
- `prossima_quota` (→ `next_share`): stessa logica (con l'ultima persona comprende gli extra rimasti); `None` se il conto iniziale è pagato.

### 4. Ordini
- `aggiungi_ordine` e `rimuovi_ordine` prendono il lock `FOR UPDATE` della sessione (`_blocca_sessione`), come i pagamenti: un extra e l'ultima quota si mettono in fila (niente extra su un tavolo appena chiuso, niente extra rimosso mentre lo si paga).
- Aggiungere: vietato solo a sessione chiusa. Rimuovere: voce del conto iniziale → 409 se esiste un pagamento (come oggi); voce extra → 409 solo se ha `payment_item`.
- `OrderItemOut.extra`, `OrderListOut` con `initial_total`, `extras_total`, `extras_remaining` (oltre a `total`).

### 5. Vista pubblica
- `PublicOrderItemOut.extra`; `PublicSessionOut.initial_total`, `extras_total`, `extras_remaining`; `PublicPaymentOut.people` (serve al frontend per distinguere un pagamento di soli extra dalla quota).
- `total`, `paid_total`, `remaining` restano complessivi (la barra resta `paid_total / total`).

### 6. Cameriere
- `SessionPanel`: «Aggiungi ordine» attivo finché la sessione è aperta. Con pagamenti, `MenuPicker` aggiunge extra (titolo «Aggiungi extra»). La colonna si divide in **«Comanda»** (voci non extra, senza rimozione dopo il primo pagamento) e **«Extra»** (solo se ce ne sono: voci con «pagati n di m», totale e «da pagare»; la ✕ solo sulle voci con `paid_quantity` = 0). Il testo `LOCKED_BY_PAYMENTS` diventa «Dopo il primo pagamento i nuovi piatti vanno negli extra».
- `CashierDialog`: nella scheda «Piatti» gli extra sono in un gruppo a parte; se si scelgono solo extra lo stepper «persone» sparisce (si manda 0); la scheda «Importo» dice che copre il conto iniziale.

### 7. Cliente
- **`Hub`**: «Ordini al tavolo» mostra solo il conto iniziale (con il suo totale); sotto, se ci sono, la sezione **«Extra»** con le voci, cosa resta e il totale da pagare. La quota resta quella del conto iniziale.
- **Romana / dividi per** (`RomanaSelect`, `SplitSelect`): se ci sono extra da pagare e il pagamento **non** è l'ultimo, una sezione «Aggiungi i tuoi extra» con stepper per voce (riuso della lista di `OwnSelect`, estratta in un componente `ItemPicker`); il totale in fondo = quota + extra scelti. Se è l'**ultimo**, niente scelta e una nota «Comprende gli extra non pagati: X» (da `extras_amount`).
- **Chi ha già pagato**: nella scheda «Quota saldata» un pulsante «Paga i tuoi extra» se `extras_remaining > 0` → passo `extras` (`ItemPicker` sui soli extra, tetto `extras_remaining`) → `Method` → pagamento `OWN` con le voci.
- **Conto iniziale pagato ma extra aperti** (`next_share` nullo, `extras_remaining > 0`): al posto di «Il conto è già coperto», «Restano gli extra» con lo stesso pulsante.
- **Il "mio pagamento"**: `MyPayment` ricorda la quota (pagamenti con `people` > 0); un pagamento di soli extra non la sostituisce (si ricorda a parte solo per il messaggio di conferma). Il riconoscimento per nome usa `PublicPaymentOut.people > 0`.
- `logic.ts`: `baseItems`, `extraItems`, `extrasCents(selection)`, con test; nessun calcolo di quote.

### 8. Documenti
- `docs/domain.md`, `CLAUDE.md` (ordini, pagamenti, cameriere, cliente), ADR 0005 accettata; OpenAPI e `schema.d.ts` rigenerati.

## Alternative scartate
- **Nuovo modo di pagamento `EXTRA`**: più leggibile, ma aggiunge un valore all'enum Postgres e al CHECK; il codice vecchio, durante il deploy, andrebbe in errore leggendo un pagamento `EXTRA`. `OWN` con `people = 0` non rompe nulla.
- **Extra = voci create dopo il primo pagamento, ricavato da `created_at`**: niente colonna, ma una voce inserita nello stesso istante di un pagamento sarebbe ambigua, e il confronto con il pagamento cancellato o con un orologio diverso è fragile. Una colonna decisa sotto lock è esplicita.
- **Una sessione separata per gli extra**: rompe "una sola sessione aperta per tavolo" e il polling del cliente.
- **Importo libero della cassa anche sugli extra**: gli extra risulterebbero pagati in denaro ma non per voce, e il cliente vedrebbe extra "da pagare" già incassati.
- **Ultima quota senza gli extra (tavolo aperto finché qualcuno li paga)**: scartato con l'utente in fase di intent.

## Impatto
- **API / schema DB:** colonna `order_item.extra`; CHECK `people >= 0`; campi nuovi in `OrderItemOut`, `OrderListOut`, `PublicOrderItemOut`, `PublicSessionOut`, `PublicPaymentOut`, `QuoteOut` (tutti con default: i client vecchi li ignorano); `CashierPaymentIn.people` ≥ 0; `PaymentIn.items` accettato anche con ROMANA/SPLIT. Nessun endpoint nuovo, quindi nessun caso nuovo in `test_tenancy.py` (gli endpoint toccati sono già filtrati).
- **UI:** cameriere (sezione Extra, ordini dopo il pagamento, cassa); cliente (sezione Extra, extra nella quota, pagamento dei soli extra, ultima quota).
- **Migration / deploy / variabili d'ambiente:** una migration compatibile (ADR 0002). Come per ogni colonna nuova, tra il deploy del codice e la migration il codice nuovo può dare 500: `migrate.yml` parte al merge, e in anteprima `migrate-preview.yml`. Nessuna variabile nuova.
- **Rischi:**
  - Regressioni nei conti: la regola "senza extra i numeri sono quelli di oggi" è coperta dai test esistenti, che non vanno cambiati.
  - Concorrenza tra ordini e pagamenti: lock comune e test in `test_concurrency.py`.
  - Client vecchio del cliente (aperto prima del deploy): non manda `items` con la romana e prende la quota da `/quote`, quindi paga la quota giusta; l'ultima quota include gli extra e `expected_amount` combacia, perché anche l'anteprima li include. Non vede la sezione Extra finché non ricarica: accettabile.
  - Storico del cliente: un pagamento ROMANA mostra ancora "i piatti del tavolo" (anche gli extra); va bene, si lascia.

## Piano a task
- [x] 1. **Migration e modello**: `order_item.extra`, CHECK `people >= 0`; test di `alembic upgrade head` / `downgrade -1` sul DB di prova. — verifica: `uv run alembic upgrade head` e test dei modelli.
- [x] 2. **Test backend dei conti (rossi)**: funzione `conti` (iniziale/extra/residui) con OWN, ROMANA, AMOUNT ed extra; i due scenari dell'intent (quota di B invariata a 25,00; D paga 25,00 + 1,50 e il tavolo si chiude). — verifica: falliscono solo i nuovi.
- [x] 3. **Ordini**: extra deciso sotto lock, aggiunta dopo i pagamenti, rimozione degli extra non pagati, campi nuovi in `OrderItemOut`/`OrderListOut`; aggiornati i test che si aspettano 409 dopo un pagamento. — verifica: `pytest tests/test_orders*.py` (o dove stanno) verdi.
- [x] 4. **Pagamenti**: `conti`, romana sul residuo iniziale, extra nella quota, ultima quota con gli extra (e le loro voci), OWN di soli extra a tavolo vincolato con `people` 0, cassa (voci extra, importo libero ≤ residuo iniziale, `people` 0), `QuoteOut.extras_amount`, `next_share`. — verifica: `uv run pytest` tutto verde, senza toccare i test di 0005/0007/0008.
- [x] 5. **Vista pubblica** e schemi: campi nuovi; `export_openapi` e `npm run api:types`. — verifica: `test_openapi_sync` verde, `npm run build` verde.
- [x] 6. **Concorrenza**: in `test_concurrency.py` ordine extra contro ultima quota (mai un extra su un tavolo chiuso né un extra non pagato a tavolo chiuso) e due pagamenti dello stesso extra. — verifica: verdi; rossi se si toglie il lock dagli ordini.
- [x] 7. **Cameriere** (test prima): sezione Extra, «Aggiungi ordine» dopo un pagamento, ✕ solo sugli extra non pagati, cassa con soli extra senza «persone», messaggio dell'importo libero. — verifica: `npm run test` verde.
- [x] 8. **Cliente** (test prima): `logic.ts`; `ItemPicker`; sezione Extra nel `Hub`; extra nella quota (romana e dividi per) con il totale; ultima quota con la nota; «Paga i tuoi extra» dopo la quota; «Restano gli extra»; `MyPayment` che non si sovrascrive. — verifica: `npm run lint && npm run test && npm run build` verdi.
- [x] 9. **Documenti**: ADR 0005 accettata, `domain.md`, `CLAUDE.md`; intent a `completato`. — verifica: rilettura.
- [x] 10. **Prova nel browser** (cameriere su desktop, cliente su telefono): cameriere aggiunge 2 caffè dopo la prima quota; B paga quota + 1 caffè; l'ultimo vede «Comprende gli extra non pagati» e chiude il tavolo; un extra non pagato si rimuove, uno pagato no. — verifica: screenshot. (Fatta il 2026-12-20 sul percorso completo; la rimozione degli extra è coperta dai test di `test_orders.py` e `WaiterApp.test.tsx`, non provata a mano.)

## Test e verifica
- Criteri A e B: test backend dei passi 2-6 (scenari dell'intent, regole per tipo di pagamento, anteprima, cassa, concorrenza) e test esistenti invariati.
- Criteri C e D: test del frontend dei passi 7-8 e prova nel browser del passo 10.
- Trasversali: ADR, documenti, OpenAPI e tipi allineati (passi 5 e 9), migration provata (passo 1), CI verde.
