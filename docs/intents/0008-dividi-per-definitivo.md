# 0008 — «Dividi per» definitivo, con tetto ai coperti e avviso più chiaro

- **Stato:** completato
- **Data:** 2026-12-19
- **Design:** [docs/design/0008-dividi-per-definitivo.md](../design/0008-dividi-per-definitivo.md)
- **PR:** (link, a lavoro finito)

## Problema
Con l'intent 0007 «Dividi per un altro numero» mostra lo stesso avviso di «Paga la tua quota» e il server rifiuta un secondo «dividi per» con un numero diverso. Restano tre problemi:
1. **L'avviso è ridondante.** Titolo, testo e casella ripetono tre volte «si paga alla romana» e il testo si allunga senza dire di più.
2. **Non dice che la scelta è definitiva.** Chi divide per X non sa che da quel momento il numero di parti non si cambia più, per nessuno al tavolo.
3. **Si può dividere per più dei coperti** (oggi fino a 100). Dividere un tavolo da 4 in 10 parti lascia una parte del conto che nessuno paga finché qualcuno non paga più quote, e il tavolo non si chiude.

Per: cliente al tavolo.

## Risultato atteso
- Chi sta per fare il primo pagamento alla romana (quota o «dividi per») legge un avviso breve che dice tutto una volta sola: da ora si paga in parti uguali, la scelta non si cambia, chi vuole pagare solo i suoi piatti lo faccia prima.
- Nel «dividi per» l'avviso dice anche il numero di parti scelto ed è chiaro che quel numero resta.
- Non si può dividere per più dei coperti del tavolo.

## Criteri di successo
Verificabili da test (backend e frontend) e da una prova nel browser del percorso cliente.

**A. Tetto ai coperti (server)**
- [x] `SPLIT` con `split_count` maggiore dei coperti della sessione → 422 con messaggio chiaro (es. «Al tavolo siete in 4: dividi al massimo in 4 parti»), sia su `POST …/payments` sia su `GET …/quote`.
- [x] Con `split_count` uguale ai coperti il pagamento è accettato; restano valide le regole attuali (più delle persone che hanno già pagato; dopo la romana solo le parti in vigore, altrimenti 409).
- [x] La vista pubblica del tavolo dà al frontend il numero di coperti (se non c'è già), così lo stepper non chiede al server valori impossibili.

**B. Stepper del «dividi per» (frontend)**
- [x] Lo stepper delle parti va da «persone che hanno già pagato + 1» ai coperti; il pulsante «+» si disabilita sui coperti.
- [x] Se i coperti sono pari alle persone che hanno già pagato + 1, lo stepper resta fermo e il resto della schermata funziona.

**C. Avviso più asciutto (frontend)**
- [x] Un solo avviso, senza ripetizioni: un titolo breve, una frase che dice cosa cambia per il tavolo e che non si torna indietro, una casella di conferma corta. Proposta di testo:
  - quota: **«Scelta definitiva»** — «Da ora tutto il tavolo paga in parti uguali. Chi vuole pagare solo i suoi piatti lo faccia prima di te.» — casella «Ho capito».
  - dividi per: **«Scelta definitiva»** — «Da ora tutto il tavolo paga in X parti uguali e il numero non si cambia più. Chi vuole pagare solo i suoi piatti lo faccia prima di te.» (X aggiornato con lo stepper) — casella «Ho capito».
- [x] Senza la casella spuntata «Continua» resta disabilitato, come oggi; a tavolo già alla romana l'avviso non compare.
- [x] La frase sotto la scheda («Chi paga dopo di te alla romana userà le stesse parti») si toglie se l'avviso la dice già.

**Trasversali**
- [x] `docs/domain.md` e `CLAUDE.md` riportano il nuovo limite (persone_pagate < X ≤ coperti); OpenAPI e tipi del frontend allineati se cambia uno schema.
- [x] Ruff, pytest, lint, test e build del frontend verdi.
- [x] Prova nel browser su telefono: avviso della quota, avviso del dividi per con X che cambia, stepper fermo ai coperti.

## Fuori scope
- Cambiare i coperti dopo l'apertura del tavolo (se il cameriere ha sbagliato i coperti, oggi non si correggono: è un altro intent).
- Annullare un «dividi per» già pagato.
- La cassa del cameriere (resta libera, ADR 0004).

## Vincoli
- Il server è l'unica fonte di quote e limiti; il frontend li mostra soltanto.
- Client vecchi (frontend aperto prima del deploy) che chiedono più parti dei coperti ricevono il 422 col messaggio, non stati incoerenti.
- Nessuna migration prevista.
