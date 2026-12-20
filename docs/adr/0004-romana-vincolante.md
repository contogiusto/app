# ADR 0004 — La romana vincola il tavolo

**Stato:** accettata (2026-12-19), con il design [0007](../design/0007-romana-vincolante.md). Aggiorna il punto 1 dell'[ADR 0003](0003-modo-di-pagamento-per-pagamento.md). Il punto 1 è a sua volta aggiornato dall'[ADR 0005](0005-ordini-extra.md): gli extra si pagano per voce anche a tavolo alla romana.

## Contesto
Con l'ADR 0003 ogni pagamento ha il suo modo e i modi si mescolano liberamente. Pagare i propri piatti *dopo* che altri hanno pagato alla romana cambia la quota di chi resta e rende il conto iniquo per chi ha pagato per primo.

## Decisione
1. Il modo resta del singolo pagamento (ADR 0003), ma **dal primo pagamento `ROMANA` o `SPLIT` il tavolo è alla romana**: il server rifiuta (409) i pagamenti `OWN` del cliente e gli `SPLIT` con parti diverse da quelle in vigore.
2. Lo stato "alla romana" si ricava dai pagamenti della sessione, sotto il lock `FOR UPDATE`; non è una colonna.
3. Un pagamento alla romana può valere più quote (`Payment.people`), fino alle persone mancanti; l'ultima quota resta l'intero residuo.
4. I pagamenti registrati dal cameriere alla cassa non sono vincolati.

## Conseguenze
- I punti 2-4 dell'ADR 0003 (chiusura a residuo zero, quota calcolata dal server, mai oltre il residuo) restano validi.
- I pagamenti `OWN` vanno fatti prima della romana: il frontend avvisa chi sta per fare il primo pagamento alla romana.
- La cassa può ancora produrre combinazioni miste: è una scelta dello staff, non del cliente.
