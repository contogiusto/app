# ADR 0005 — Ordini extra dopo il primo pagamento

**Stato:** accettata (2026-12-20), con il design [0009](../design/0009-ordini-extra.md). Aggiorna l'[ADR 0003](0003-modo-di-pagamento-per-pagamento.md) e l'[ADR 0004](0004-romana-vincolante.md).

## Contesto
Dal primo pagamento il conto era congelato: nessun ordine nuovo (409), perché un ordine in più avrebbe cambiato le quote alla romana già pagate. Al tavolo però si ordina anche dopo aver pagato (caffè, amari, dolci) e il cameriere non aveva modo di metterlo sul conto.

## Decisione
1. **Un ordine inserito quando la sessione ha già almeno un pagamento è un extra** (`order_item.extra`, deciso al momento dell'inserimento sotto lo stesso lock `FOR UPDATE` dei pagamenti, e mai cambiato dopo).
2. **Il conto si divide in due parti**: conto iniziale (voci non extra) ed extra. `extra pagati` = somma delle voci extra pagate (`payment_item`); `pagato sul conto iniziale` = pagamenti − extra pagati. La romana e il «dividi per» si calcolano solo sul **residuo del conto iniziale**; gli extra si pagano solo per voce.
3. **Pagare gli extra è sempre permesso**, anche a tavolo alla romana (eccezione al punto 1 dell'ADR 0004): un pagamento `OWN` fatto solo di extra conta **0 persone** (`payment.people` può valere 0); un pagamento alla romana può includere voci extra oltre alle quote.
4. **L'ultima quota paga gli extra rimasti**: il pagamento alla romana che copre le ultime persone mancanti paga il residuo del conto iniziale più tutti gli extra non pagati, e ne registra le voci, così la sessione si chiude con lui.
5. **L'importo libero della cassa copre solo il conto iniziale**: gli extra alla cassa si registrano per voce, così ogni extra risulta pagato o no voce per voce.
6. Un extra non ancora pagato si può rimuovere; le voci del conto iniziale restano non rimovibili dopo il primo pagamento.

## Conseguenze
- I punti 2-4 dell'ADR 0003 (chiusura a residuo zero, quota calcolata dal server, mai oltre il residuo) e il resto dell'ADR 0004 restano validi.
- Le quote già pagate non cambiano mai per un extra; cambia solo la cifra dell'ultima quota, protetta da `expected_amount` (409 se è cambiata).
- Ordini e pagamenti della stessa sessione si mettono in fila sullo stesso lock.
- Il CHECK `payment_people_positive` diventa `people >= 0` (migration compatibile: il codice vecchio scrive sempre almeno 1).
