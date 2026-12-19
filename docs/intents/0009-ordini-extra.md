# 0009 — Ordini extra dopo il primo pagamento

- **Stato:** completato
- **Data:** 2026-12-19
- **Design:** [docs/design/0009-ordini-extra.md](../design/0009-ordini-extra.md)
- **PR:** (link, a lavoro finito)

## Problema
Oggi, appena al tavolo c'è un pagamento, il cameriere non può più aggiungere ordini (409): il conto è "congelato". Al ristorante però capita di continuo: qualcuno ha già pagato la sua quota e poi il tavolo ordina caffè, un amaro, un dolce in più. Il cameriere non ha modo di metterli sul conto del tavolo e deve incassarli a parte, fuori dall'app, oppure chiudere forzatamente la sessione.

Il motivo del blocco è giusto: se un ordine nuovo entrasse nel conto da dividere, le quote alla romana già pagate diventerebbero sbagliate e chi ha già pagato dovrebbe pagare di nuovo.

Per: cameriere (inserisce gli ordini) e cliente al tavolo (paga).

## Risultato atteso
- Dopo il primo pagamento il cameriere può ancora aggiungere ordini: sono **extra**, tenuti separati dal conto iniziale.
- Il conto iniziale resta com'era: le quote alla romana si calcolano solo su quello, e chi ha già pagato la sua quota non vede cambiare nulla.
- Gli extra si pagano **piatto per piatto**: chi paga la quota può aggiungere gli extra che ha preso, e chi ha già pagato può tornare a pagare i suoi extra.
- Gli extra che nessuno ha pagato finiscono nell'**ultima quota**: chi chiude il conto alla romana paga anche quelli, così il tavolo si chiude con lui.

## Criteri di successo
Verificabili da test (backend e frontend) e da una prova nel browser di cameriere e cliente.

**A. Inserire gli extra (server)**
- [x] A sessione `OPEN` con almeno un pagamento (di qualunque modo, metodo e stato), `POST /api/sessions/{id}/orders` è accettato e la voce risulta **extra**; senza pagamenti la voce è normale, come oggi.
- [x] Gli ordini restano vietati a sessione chiusa (409, come oggi).
- [x] Una voce extra che nessuno ha ancora pagato (`paid_quantity` = 0) si può rimuovere; una voce extra pagata, anche in parte, no (409). Le voci del conto iniziale restano non rimovibili dopo il primo pagamento, come oggi.
- [x] Le viste della sessione (staff e pubblica) dicono per ogni voce se è extra, e danno i totali separati: conto iniziale, extra, extra ancora da pagare.
- [x] Il prezzo dell'extra è congelato all'ordine come per ogni voce (`unit_price`).

**B. Quote e pagamenti (server)**
- [x] La quota alla romana e il «dividi per» si calcolano sul **residuo del conto iniziale** (totale iniziale − quanto pagato su di esso), mai sugli extra. Scenario: 4 coperti, conto iniziale 100,00 €, A paga una quota (25,00), poi il cameriere aggiunge 2 caffè extra da 1,50 → la quota di B resta 25,00.
- [x] Un pagamento alla romana o «dividi per» può includere voci extra con quantità: importo = quote + somma degli extra scelti; le quantità non superano quanto resta da pagare di ogni voce (409).
- [x] Si può fare un pagamento di **soli extra** anche dopo aver pagato la propria quota e anche a tavolo alla romana (è l'unica eccezione al divieto di pagare per piatti dell'ADR 0004); non cambia le persone mancanti.
- [x] **L'ultima quota paga gli extra rimasti**: quando un pagamento copre le ultime persone mancanti, il suo importo è il residuo del conto iniziale più tutti gli extra non ancora pagati. Scenario: dopo A, B e C (25,00 ciascuno) e un caffè extra pagato da A (1,50), D paga 25,00 + 1,50 dell'altro caffè e il tavolo si chiude.
- [x] L'anteprima `GET …/quote` dice quanto della cifra è quota e quanto sono extra rimasti (per l'ultima quota), così il cliente lo vede prima di pagare.
- [x] Se nel frattempo il cameriere aggiunge un extra o qualcuno ne paga uno, `expected_amount` diverso → 409 «Il conto è cambiato: ora paghi X», come oggi.
- [x] Prima della romana, chi paga i propri piatti (`OWN`) può scegliere anche gli extra.
- [x] Il tavolo si chiude solo quando il residuo complessivo (conto iniziale + extra) è zero.
- [x] Cassa del cameriere: può registrare anche voci extra; resta libera come oggi.
- [x] Concorrenza: due persone che pagano lo stesso extra, o un extra pagato mentre un altro paga l'ultima quota, non portano a pagare due volte la stessa voce (il blocco `FOR UPDATE` già esistente li mette in fila; test in `test_concurrency.py`).

**C. Cameriere (frontend)**
- [x] Nel pannello del tavolo si possono aggiungere piatti anche dopo un pagamento; finiscono in una sezione **«Extra»** distinta dalla comanda iniziale, con il loro totale e quanto ne resta da pagare.
- [x] Le voci extra non pagate hanno il pulsante per toglierle; le altre no.

**D. Cliente (frontend)**
- [x] Nella schermata del tavolo gli extra compaiono in una sezione «Extra» separata dagli ordini, con cosa resta da pagare; la quota mostrata resta quella del conto iniziale.
- [x] Pagando la quota (romana o «dividi per») si possono aggiungere gli extra presi, con le quantità; il totale da pagare li somma e il server lo conferma.
- [x] Chi ha già pagato vede gli extra ancora da pagare e un pulsante per pagarli (scelta per piatto, poi metodo di pagamento).
- [x] Chi sta per pagare l'ultima quota vede che nella cifra ci sono anche gli extra rimasti, con il loro importo.
- [x] La barra di avanzamento tiene conto anche degli extra (pagato ÷ totale complessivo).

**Trasversali**
- [x] ADR che aggiorna 0003 e 0004 (ordini dopo il pagamento, extra fuori dalla romana, ultima quota); `docs/domain.md` e `CLAUDE.md` descrivono le nuove regole; OpenAPI e tipi del frontend allineati.
- [x] Migration compatibile con il codice precedente (ADR 0002) se serve una colonna.
- [x] I test esistenti che verificano il 409 sugli ordini dopo un pagamento sono aggiornati alla nuova regola; gli altri restano verdi. Ruff, pytest, lint, test e build verdi.
- [x] Prova nel browser: cameriere aggiunge un extra dopo un pagamento, un cliente lo paga con la sua quota, un altro chiude il tavolo con l'ultima quota che include l'extra rimasto.

## Fuori scope
- Extra dopo la chiusura del tavolo (a conto chiuso si apre una nuova sessione, come oggi).
- Dividere gli extra alla romana.
- Ordini inseriti dal cliente (gli ordini li inserisce sempre il cameriere).
- Notifiche al cliente quando arriva un extra (basta il polling di 3 s).
- Dire chi ha preso quale extra.
- Rimuovere o modificare voci del conto iniziale dopo il primo pagamento.

## Vincoli
- Il server è l'unica fonte di quote, extra rimasti e chiusura; importi in centesimi; il frontend non ricalcola.
- Client vecchi (frontend aperto prima del deploy): una quota o un pagamento chiesti dal frontend vecchio devono dare la cifra giusta o un 409 chiaro, mai un pagamento che lascia il tavolo aperto senza modo di chiuderlo.
- Zero costi: nessun servizio nuovo; niente WebSocket (polling).
