# 0007 — Romana vincolante, con avviso e più quote in un pagamento (design)

- **Intent:** [docs/intents/0007-romana-vincolante.md](../intents/0007-romana-vincolante.md)
- **Stato:** realizzato
- **ADR collegati:** [0004 — La romana vincola il tavolo](../adr/0004-romana-vincolante.md) (aggiorna l'[0003](../adr/0003-modo-di-pagamento-per-pagamento.md))

## Contesto
- `backend/app/payments.py`: `crea_pagamento` accetta `ROMANA`, `SPLIT` e `OWN` in qualunque ordine; la quota è `quota_romana(residuo, persone_mancanti)`; ogni pagamento del cliente ha `people = 1`. `registra_alla_cassa` (cameriere) accetta voci o importo per N persone. Il blocco `FOR UPDATE` sulla sessione mette in fila i pagamenti.
- `Payment.people` esiste già (0005) ed entra in `persone_pagate`: le quote multiple non richiedono colonne nuove.
- `routers/public.py`: `GET /quote?mode=&parts=` (anteprima), `POST /payments` (`PaymentIn`: `mode`, `split_count`, `items`, `expected_amount`), vista `PublicSessionOut` (`next_share`, `parts`, `people_left`…).
- Frontend `customer/`: `Hub` → `QuotaAction` con «Paga la tua quota» (va diretto a `Method` con `next_share`), «Dividi per un altro numero» (`SplitSelect`, quota dal server), «Scegli i tuoi piatti» (`OwnSelect`).

## Approccio

### Quando il tavolo è "alla romana"
`romana_vincolante(pagamenti)` = esiste almeno un pagamento con `mode` in (`ROMANA`, `SPLIT`), **di qualunque metodo e stato** (anche un contante non ancora confermato: la persona ha già scelto). Si ricava dai pagamenti, sotto lo stesso lock: nessuna colonna nuova, nessuna migration, e la regola vale anche per le sessioni già aperte al deploy.

### Regole del server (in `crea_pagamento`, dopo il lock)
Se il tavolo è alla romana:
- `OWN` → 409 «Al tavolo si paga alla romana: non si possono più pagare solo i propri piatti».
- `SPLIT` con `split_count` ≠ parti in vigore → 409 «Al tavolo si paga alla romana in N parti»; con lo stesso numero è accettato (identico a `ROMANA`).
- `ROMANA` → come oggi, più le quote multiple.

Prima della romana tutto resta com'è oggi: `OWN` libero, `SPLIT` può cambiare le parti.

**Scelte sulle domande aperte**
- **SPLIT** conta come romana: il primo `SPLIT` fissa le parti *e* vincola il tavolo; da lì in poi le parti non cambiano più (niente «Dividi per un altro numero»). Motivo: SPLIT paga già come la romana; lasciare cambiare X dopo farebbe cambiare la quota a metà tavolo, lo stesso problema di equità che l'intent vuole togliere.
- **OWN già pagati prima** restano validi: contano 1 persona e il loro importo esce dal residuo, come oggi. È proprio il caso che l'avviso suggerisce («chi vuole pagare i propri piatti lo faccia prima»).
- **Cassa del cameriere**: resta **libera** (voci o importo, per N persone) anche dopo la romana. Motivo: lo staff è fidato ed è la valvola di sicurezza per la realtà (qualcuno lascia contanti, un conto da sistemare); bloccarlo lascerebbe come unica uscita la chiusura forzata. Il conteggio resta coerente perché il pagamento di cassa conta le sue persone e il suo importo esce dal residuo. Un'opzione «quota alla romana» nella finestra della cassa è un possibile seguito, fuori scope.

### Più quote (`shares`)
- `PaymentIn.shares: int | None` (default 1), valido per `ROMANA` e `SPLIT`; ignorato per `OWN` (422 se > 1 con `OWN`, per non lasciare dati senza senso).
- Con `mancanti` = persone mancanti (con le parti in vigore o quelle nuove dello SPLIT): `1 ≤ shares ≤ mancanti`, altrimenti 422 («Puoi pagare da 1 a N quote»).
- Importo, funzione pura `importo_quote(residuo, mancanti, shares)`: se `shares ≥ mancanti` → l'intero residuo; altrimenti `q = floor(residuo ÷ mancanti)`; se `q = 0` (quota sotto il centesimo) → l'intero residuo; altrimenti `q × shares`. Con `shares = 1` coincide con l'attuale `quota_romana`. Così la somma torna sempre al totale e l'ultima quota copre il resto.
- Il pagamento si salva con `people = shares`.
- Anteprima: `GET /quote?mode=ROMANA|SPLIT&parts=X&shares=N` → `QuoteOut` con `amount` (per le N quote), `shares`, `parts`, `people_left`. Con lo stesso controllo dei limiti (422). `next_share` resta la quota di una persona.
- `expected_amount` resta il controllo: si confronta con l'importo delle N quote.

### Vista pubblica
`PublicSessionOut.romana_locked: bool`. Il frontend lo usa per decidere avviso e opzioni; il server resta l'arbitro.

### Frontend cliente
- **Nuovo passo `romana`** (`RomanaSelect` in `screens.tsx`), aperto da «Paga la tua quota»: stepper «Quote» da 1 a `people_left` (nascosto se `people_left = 1`), importo da `/quote` (`placeholderData` come `SplitSelect`), testo «Paghi per N persone». Poi `Method` come oggi, con `mode: 'ROMANA'`, `shares`, `expected_amount`.
- **`SplitSelect`** riceve lo stesso stepper «Quote» (il massimo dipende dalle parti scelte: `parts − people_paid`) e la stessa conferma.
- **Avviso** (solo se `!romana_locked`), nel corpo di `RomanaSelect` e `SplitSelect`: riquadro di avviso con testo «Chi vuole pagare solo i propri piatti deve farlo prima di te. Pagando alla romana, da qui in poi tutti al tavolo pagheranno alla romana.» e una casella «Ho capito» obbligatoria: «Continua» resta disabilitato finché non è spuntata. Componente riusabile `RomanaWarning`.
- **Tavolo già alla romana**: `QuotaAction` mostra solo «Paga la tua quota» e una nota «Il tavolo paga alla romana in N parti»; spariscono «Dividi per un altro numero» e «Scegli i tuoi piatti».
- Se il server risponde 409 (es. qualcuno ha appena pagato alla romana mentre si sceglievano i piatti), `Method` mostra il messaggio come oggi; «Indietro» da `OWN` con tavolo ormai vincolato riporta al tavolo (il polling aggiorna le opzioni).
- Nessun ricalcolo locale: le cifre vengono tutte da `next_share` o `/quote`.

### Client vecchi
Un frontend aperto prima del deploy non manda `shares` (vale 1) e non conosce `romana_locked`: se prova un `OWN` dopo la romana riceve il 409 col messaggio, che `Method` già mostra. Nessuno stato incoerente.

## Alternative scartate
- **Colonna `table_session.romana_locked`** (o riuso di `payment_mode`): ridondante rispetto ai pagamenti e richiede una migration expand/contract; derivarlo dai pagamenti sotto lock è esatto e gratuito. `payment_mode` resta deprecato (ADR 0003).
- **Bloccare anche la cassa dopo la romana**: più coerente sulla carta, ma toglie allo staff la possibilità di registrare ciò che è successo davvero.
- **Conferma dell'avviso imposta dal server** (campo `accept_romana` obbligatorio nel primo pagamento): l'avviso è un'informazione per la persona, non un consenso legale; il server impone già la regola che conta (niente OWN dopo). Aggiungerebbe un campo che i client vecchi non mandano.
- **SPLIT lasciato libero dopo la romana**: la quota cambierebbe a metà tavolo, contro lo scopo dell'intent.
- **Quote multiple come N pagamenti separati**: storico e chip dei pagatori sporchi, N richieste, e rischio di metà pagamenti riusciti.

## Impatto
- **API / schema DB:** `PaymentIn.shares` (nuovo, facoltativo), `GET /quote` con `shares`, `QuoteOut.shares`, `PublicSessionOut.romana_locked`. Nuovi 409/422 descritti sopra. **Nessuna migration.**
- **UI:** cliente: passo `romana`, stepper quote, avviso con conferma, `QuotaAction` ridotto a tavolo vincolato. Cameriere e ristoratore invariati.
- **Migration / deploy / variabili d'ambiente:** nessuna.
- **Rischi:** test 0005 che mescolano OWN dopo ROMANA vanno riscritti (il comportamento cambia di proposito); `test_concurrency` deve restare verde. Quote multiple e "ultima quota = residuo": coperti dai test della funzione pura.

## Piano a task
- [x] 1. Test-first `importo_quote` (1 quota = `quota_romana`; N quote; tutte le mancanti = residuo; quota sotto il centesimo) e implementazione — verifica: pytest.
- [x] 2. Test-first romana vincolante in `test_payments.py`/`test_public.py`: OWN dopo ROMANA → 409, dopo SPLIT → 409, OWN prima resta valido, SPLIT con altre parti dopo → 409, con le stesse → 201, cassa libera dopo la romana; aggiornare i test 0005 che mescolavano dopo la romana — verifica: pytest.
- [x] 3. Test-first `shares` su `POST /payments` e `/quote` (scenario 100 €/4 coperti; 10 €/3 coperti; limiti 422; `people` salvato; `expected_amount`) e `romana_locked` nella vista — verifica: pytest.
- [x] 4. Caso concorrente OWN + ROMANA in `test_concurrency.py` — verifica: pytest.
- [x] 5. Export OpenAPI + `npm run api:types`; `client.ts` (`quote` con `shares`) — verifica: `test_openapi_sync`, `npm run build`.
- [x] 6. Frontend: `RomanaWarning`, `RomanaSelect`, stepper quote in `SplitSelect`, `QuotaAction` con `romana_locked`, `submit` con `shares` — test Vitest in `CustomerApp.test.tsx` (avviso blocca «Continua»; tavolo vincolato senza OWN/Split; più quote mandano `shares` e l'importo del server; 409 mostrato) — verifica: `npm run test`, lint.
- [x] 7. ADR 0004, `docs/domain.md`, `CLAUDE.md` — verifica: lettura.
- [x] 8. Prova nel browser (telefono) col DB locale, ristorante `prova`: tavolo nuovo, un OWN, avviso e prima romana con 2 quote, secondo telefono senza opzioni OWN/Split — verifica: schermate.

## Test e verifica
Criteri A e C dai test backend (pytest, inclusa la concorrenza); B e la parte cliente di C da Vitest e dalla prova nel browser; trasversali dai controlli della CI.
