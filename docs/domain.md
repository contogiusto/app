# Dominio

Il dominio dell'app com'è oggi. Se cambia una regola, si aggiorna prima questo file (vedi [sdlc.md](sdlc.md)).

## Ruoli
- **Admin centrale** (`SUPERADMIN`): gestisce i ristoranti e gli utenti admin di ciascuno; non vede menu, tavoli né conti dei locali (interfaccia: fase 3b, oggi solo CLI).
- **Ristoratore** (`/admin`, `ADMIN` di un ristorante): CRUD menu (nome, prezzo, categoria, disponibilità); gestione tavoli e QR; gestisce gli utenti del proprio locale (altri admin e camerieri, con password provvisoria da cambiare al primo accesso); vede le **statistiche** del locale (incassi, tavoli, piatti, modi di pagamento, clienti solo in forma aggregata).
- **Cameriere** (`/waiter`): apre la sessione di un tavolo indicando i **coperti**, aggiunge ordini, conferma pagamenti in contanti, può chiudere forzatamente la sessione.
- **Cliente** (`/table/:tableId?token=...`): accede dal QR (anche senza account), vede ordini in tempo reale, paga la propria quota. Può avere un account (`/customer/*`) per lo storico dei pagamenti.

## Entità
```
Restaurant (slug, active) └── AppUser (SUPERADMIN: nessun ristorante)
Restaurant └── MenuItem (name, category, price, available)
Table (restaurantId, number, qrCodeToken)
TableSession (tableId, openedAt, closedAt, status, coperti, parts?, paymentMode[deprecato], version)   # tabella `table_session`
  └── OrderItem (sessionId, menuItemId, quantity, unitPrice, addedBy)   # unitPrice = prezzo congelato all'ordine
Payment (sessionId, amount, mode, paymentMethod, status, people, customerNickname, customerId?, recordedBy?)
  └── PaymentItem (paymentId, orderItemId, quantity)   # modalità OWN (anche dalla cassa a voci)
```

## Regole chiave
- `coperti` lo imposta il cameriere all'apertura. **Il modo di pagare è del singolo pagamento** (`Payment.mode`: `ROMANA`, `SPLIT` = dividi per X, `OWN` = propri piatti, `AMOUNT` = importo libero, solo dalla cassa): in uno stesso tavolo i modi si mescolano ([ADR 0003](adr/0003-modo-di-pagamento-per-pagamento.md)). `table_session.payment_mode` è deprecato.
- `PaymentMode` (pagamento) ≠ `PaymentMethod` (come si paga): `ONLINE` → `COMPLETED` (simulato); `CASH` → `CASH`, poi il cameriere conferma. I pagamenti registrati dal cameriere nascono `CASH` + `COMPLETED`.
- Grandezze: `residuo` = totale − pagamenti; `parti` = `table_session.parts` o, se vuoto, `coperti`; `persone_pagate` = somma di `Payment.people` (ogni pagamento conta 1, salvo la cassa che può indicare più persone); `persone_mancanti` = max(1, parti − persone_pagate).
- ROMANA: quota = residuo ÷ persone_mancanti (per difetto al centesimo); con una persona mancante, o quota sotto il centesimo, si paga l'intero residuo (l'ultimo copre il resto). SPLIT (dividi per X): imposta `parts = X` (persone_pagate < X ≤ coperti; un tavolo già diviso in più parti dei coperti prima di questa regola finisce con le parti in vigore) e paga come ROMANA. **Romana vincolante** ([ADR 0004](adr/0004-romana-vincolante.md)): dal primo pagamento ROMANA o SPLIT (di qualunque metodo e stato) il tavolo paga solo alla romana: il cliente non può più pagare OWN né cambiare le parti (409); i pagamenti OWN fatti prima restano validi; la cassa del cameriere resta libera. Chi paga alla romana può pagare più **quote** (da 1 alle persone mancanti): importo = quote × quota, con tutte le quote mancanti l'intero residuo; il pagamento conta come quelle persone (`Payment.people`). OWN: voci con quantità, importo ≤ residuo. AMOUNT: importo libero ≤ residuo (solo cassa).
- **Extra** ([ADR 0005](adr/0005-ordini-extra.md)): un ordine inserito quando la sessione ha già un pagamento è un extra (`OrderItem.extra`). Il conto si divide in conto iniziale ed extra: `residuo_iniziale` = totale iniziale − (pagamenti − extra pagati per voce), `residuo_extra` = totale extra − extra pagati. ROMANA e SPLIT si calcolano solo sul residuo iniziale; gli extra si pagano per voce: insieme alla quota (voci extra nel pagamento), con un OWN di soli extra (permesso anche a tavolo alla romana, conta 0 persone) o alla cassa (soli extra = 0 persone). **L'ultima quota** paga il residuo iniziale più tutti gli extra non pagati e ne registra le voci. L'importo libero della cassa copre solo il residuo iniziale, e lo stesso vale per la parte di piatti del conto iniziale in un pagamento per voci (le quote non registrano piatti). Un extra non pagato si rimuove; la comanda iniziale no, dopo il primo pagamento.
- **Chiusura**: sessione chiusa quando il residuo è zero, con qualunque combinazione di modi. Un pagamento non supera mai il residuo. L'equità in modalità mista (OWN prima della romana, cassa) non è garantita.
- Cassa: il cameriere (ADMIN/WAITER del ristorante) registra un pagamento per chi non usa l'app: voci o importo, per N persone, intestato a «Cliente alla cassa», senza account (`customer_id` nullo), con `recorded_by` = utente staff.
- Concorrenza: la sessione si blocca con `FOR UPDATE` nella logica dei pagamenti; una sola sessione `OPEN` per tavolo (indice unico parziale); conflitto → HTTP 409.
- **Multi-ristorante**: ogni dato appartiene a un ristorante e un utente staff vede solo il suo; l'admin centrale non ha ristorante. Un ristorante disattivato blocca staff e clienti.
- Auth: JWT stateless. Pubblici: lettura menu, QR, vista pubblica sessione, scelta modalità, creazione pagamenti. Cameriere/ristoratore: sessioni, ordini, conferma cassa. Solo ristoratore: CRUD menu, tavoli, rigenerazione QR.
- Account dei clienti: registrazione/login con email e password, storico pagamenti, eliminazione (il pagamento resta, anonimizzato). Nessuna verifica dell'email alla registrazione (scelta di prodotto); recupero password con link via email (1 ora, uso singolo). Il cliente vede i ristoranti dove ha pagato. Dettagli in [CLAUDE.md](../CLAUDE.md).
- **Statistiche** (intent 0010, [ADR 0006](adr/0006-statistiche-clienti-aggregate.md)): il giorno è quello in ora italiana; *incassato* = pagamenti `COMPLETED` (i contanti `CASH` da confermare a parte); tavoli serviti = sessioni chiuse nel periodo; piatti = valore ordinato ai tavoli serviti, al prezzo dell'ordine, con nome e categoria attuali; *visita* = sessione con almeno un pagamento completato del cliente. I clienti si vedono **solo aggregati**, con soglia di 5 clienti per gruppo.
