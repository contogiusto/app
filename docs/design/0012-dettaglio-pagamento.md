# 0012 — Cosa ha pagato ciascuno, nel riepilogo dopo il pagamento (design)

- **Intent:** [docs/intents/0012-dettaglio-pagamento.md](../intents/0012-dettaglio-pagamento.md)
- **Stato:** realizzato
- **ADR collegati:** [0003](../adr/0003-modo-di-pagamento-per-pagamento.md), [0005](../adr/0005-ordini-extra.md)

## Contesto
- `app/payments.py` (`_registra`) crea i `payment_item` per OWN, per la cassa a piatti, per gli extra aggiunti alla quota e per quelli compresi nell'ultima quota. ROMANA, SPLIT e AMOUNT senza extra non ne hanno.
- `PaymentOut` è la risposta di `POST /api/public/tables/{id}/payments` e degli endpoint staff (elenco, creazione, cassa, conferma), ma non contiene i piatti.
- Cliente: `customer/screens.tsx` (`Hub` e `Settled`); `customer/storage.ts` ricorda `MyPayment` (importo e metodo) per 6 ore. A sessione chiusa la vista pubblica dà `session: null`: quello che si mostra in «Tavolo saldato» può venire solo dal browser.
- Staff: `waiter/SessionPanel.tsx`, `PaymentRow`. Il ristoratore usa la stessa schermata.

## Approccio
1. **API.** `PaymentOut` ha in più `items`: `[{name, quantity, unit_price, extra}]`, vuoto se il pagamento non copre piatti. Una funzione in `app/payments.py` legge le voci di più pagamenti con una sola query (prezzo da `order_item.unit_price`) e la usano tutti gli endpoint che rispondono con `PaymentOut`.
2. **Riservatezza.** `PublicPaymentOut` non cambia: il cliente riceve i piatti solo nella risposta al proprio pagamento.
3. **Memoria del browser.** `MyPayment` ha in più `mode` e `items`, facoltativi: un pagamento salvato prima del deploy si mostra come oggi. Gli extra pagati a parte vanno in una chiave propria (`extras`), con sessione e scadenza come il pagamento, e si accumulano.
4. **Cliente.** Un componente `PaidItems` (righe «2× Nome … prezzo») usato in `Hub` e `Settled`:
   - OWN: titolo «Hai pagato i tuoi piatti» (alla cassa resta «Pagherai alla cassa»), poi l'elenco; in `Settled` «Hai pagato» al posto di «La tua quota».
   - ROMANA e SPLIT: testo di oggi; con extra, riga «Quota» (importo meno extra) e righe degli extra.
   - Extra a parte: gruppo «Extra pagati».
   - Se il browser non ha il dettaglio (altro dispositivo, storage bloccato) si vede solo l'importo, come oggi.
5. **Staff.** In `PaymentRow` l'elenco dei piatti sta sotto la riga, sempre visibile (niente da aprire durante il servizio), con «extra» accanto alle voci extra.

## Alternative scartate
- **Piatti nella vista pubblica del tavolo:** si aggiornerebbero da soli, ma tutti vedrebbero cosa ha pagato ciascuno, e il riconoscimento per nome confonde due persone omonime.
- **Salvare la selezione fatta sul telefono, senza toccare l'API:** non copre gli extra dell'ultima quota, che sceglie il server, e allo staff servirebbe comunque l'API.
- **Elenco a scomparsa per lo staff:** un tocco in più per ogni pagamento; gli elenchi sono corti.

## Impatto
- **API / schema DB:** campo aggiunto a `PaymentOut`, compatibile con i client vecchi. Nessuna migration.
- **UI:** `Hub`, `Settled`, `PaymentRow`.
- **Rischi:** l'elenco dei pagamenti è in polling ogni 3 s: una query in più a richiesta, non una per pagamento. Il browser ricorda anche i piatti: l'informativa (`PrivacyPage`, «Cosa salva il browser») va aggiornata.

## Piano a task
- [x] 1. `PaymentOut.items` in tutti gli endpoint, OpenAPI e tipi — verifica: pytest su OWN, cassa a piatti, quota con extra, ultima quota, quota semplice (vuoto), prezzo cambiato nel menu, vista pubblica senza piatti.
- [x] 2. Memoria del browser: `mode`, `items`, extra a parte — verifica: Vitest, compreso un pagamento salvato nel formato vecchio.
- [x] 3. Riepilogo del cliente in `Hub` e `Settled` — verifica: Vitest per OWN, cassa, quota con extra, soli extra, ricaricamento.
- [x] 4. Piatti in `PaymentRow` — verifica: Vitest per OWN, cassa, quota con extra, quota semplice.
- [x] 5. Informativa, `domain.md`, `CLAUDE.md` — verifica: rilettura e test di `PrivacyPage`.
- [x] 6. Controlli completi e prova nel browser — verifica: criteri dell'intent spuntati con evidenza.

## Test e verifica
Test automatici per ogni criterio, poi un tavolo vero in locale: una persona paga i suoi piatti online, una alla cassa, il cameriere aggiunge un extra e l'ultima quota chiude il conto; si controllano telefono e pannello di sala a ogni passo.

## Esito
- Backend 572 test verdi, frontend 475; lint, build e ruff puliti.
- Provato nel browser con un tavolo da 4: piatti online, contanti a piatti poi confermati, extra a parte, quota con extra, ultima quota. Cliente a 375 px, staff a 768 e 1280 px, dettaglio visibile anche a sessione chiusa.
- Trovato e corretto durante la prova: con molti piatti «Tavolo saldato» superava lo schermo e veniva tagliato; ora scorre.
- Rispetto al piano: anche lo staff vede la riga «Quota» accanto agli extra, così le righe sommano all'importo.
- Dalla code review: se il tavolo si chiudeva mentre il pagamento era in volo, il riepilogo perdeva una parte. La sessione ora si legge dalla risposta al pagamento, con un test che riproduce il caso.
