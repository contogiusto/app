# ADR 0003 — Il modo di pagare è del pagamento, non del tavolo

**Stato:** accettata (2026-12-07), con l'approvazione del design [0005](../design/0005-pagamenti-flessibili.md); il punto 1 è aggiornato dall'[ADR 0004](0004-romana-vincolante.md) (la romana vincola il tavolo)

## Contesto
Finora il tavolo aveva una sola modalità (`ROMANA` o `OWN`), scelta dalla prima persona e valida per tutti. Non permette di mescolare i modi di pagare, di dividere per un numero diverso dai coperti né di registrare un pagamento fatto alla cassa.

## Decisione
1. Ogni `Payment` porta la sua modalità (`ROMANA`, `SPLIT`, `OWN`, `AMOUNT`); `table_session.payment_mode` è deprecato e non si scrive più.
2. Il conto si chiude solo quando il **residuo** (totale − pagamenti) è zero, qualunque sia la combinazione di modi.
3. La quota alla romana è `residuo ÷ persone che mancano` (parti del tavolo − persone già pagate, minimo 1), calcolata dal server; l'ultimo copre il resto. Le "parti" sono i coperti salvo che qualcuno scelga "dividi per X".
4. Un pagamento non può superare il residuo; il controllo sta nella stessa transazione che blocca la sessione con `FOR UPDATE`.

## Conseguenze
- L'equità non è garantita nella modalità mista (accettato).
- Colonna e endpoint legati alla modalità del tavolo restano per una release e poi si tolgono (ADR 0002, expand/contract).
- Ogni nuova modalità deve rispettare i punti 2 e 4.
