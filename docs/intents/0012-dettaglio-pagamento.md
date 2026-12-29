# 0012 — Cosa ha pagato ciascuno, nel riepilogo dopo il pagamento

- **Stato:** completato
- **Data:** 2026-12-29
- **Design:** [docs/design/0012-dettaglio-pagamento.md](../design/0012-dettaglio-pagamento.md)
- **PR:** [contogiusto/app#46](https://github.com/contogiusto/app/pull/46)

## Problema
Dopo un pagamento si vede quanto è stato pagato, non che cosa.
- **Cliente:** chi ha scelto i propri piatti legge «Quota saldata online — Hai pagato 18,00 €» (e a tavolo chiuso «La tua quota: 18,00 €»), senza i piatti. Li ritrova solo nello storico, se ha un account.
- **Ristoratore e cameriere:** nel pannello del tavolo ogni pagamento mostra nome, metodo, modo («Propri piatti») e importo. Se un cliente contesta o chiede cosa ha pagato, non c'è risposta.

Il server registra già i piatti di ogni pagamento (`payment_item`): manca solo mostrarli.

## Risultato atteso
- Il cliente che ha pagato i propri piatti ne vede l'elenco con quantità e prezzi, appena paga e anche sulla schermata «Tavolo saldato».
- Lo staff vede sotto ogni pagamento i piatti che copre.
- Chi ha pagato una quota legge che è una quota, con gli eventuali extra pagati insieme.

## Criteri di successo
**A. Cliente**
- [x] Dopo un pagamento con «Scegli i tuoi piatti» il riquadro verde elenca i piatti pagati (quantità, nome, prezzo); la somma è l'importo pagato e non si parla di «quota».
- [x] L'elenco c'è anche se si paga alla cassa, dopo un ricaricamento della pagina e su «Tavolo saldato».
- [x] Chi paga alla romana o «dividi per» vede quota ed extra pagati insieme, su righe distinte; senza extra non compare nessun elenco.
- [x] Gli extra pagati a parte si aggiungono al riepilogo senza sostituire il primo pagamento; chi ha pagato solo extra vede comunque il riepilogo a tavolo chiuso.
- [x] Gli altri commensali non vedono i piatti pagati da ciascuno: la vista pubblica del tavolo resta com'è.

**B. Staff (cameriere e ristoratore)**
- [x] Nel pannello del tavolo ogni pagamento per piatti (cliente o cassa) elenca i piatti con le quantità.
- [x] Un pagamento a quota con extra elenca gli extra, indicati come tali; una quota o un importo libero senza piatti non ha elenco.
- [x] Il dettaglio resta visibile dopo la conferma dei contanti e nella sessione appena chiusa.

**Trasversali**
- [x] Il prezzo mostrato è quello dell'ordine, non quello attuale del menu.
- [x] OpenAPI e tipi allineati; ruff, pytest, lint, test e build verdi.
- [x] Prova nel browser su telefono (cliente) e su tablet e desktop (staff).

## Fuori scope
- Un archivio dei conti chiusi per il ristoratore: oggi, lasciata la sessione chiusa, i suoi pagamenti non si riaprono da nessuna schermata. Sarebbe un intent a parte.
- Lo storico dell'account, che mostra già i piatti.
- Ricevute da scaricare, stampare o inviare per email.
- Dire quali piatti copre una quota alla romana: è una parte del conto, non un insieme di piatti.

## Vincoli
- Nessuna migration: i dati ci sono già.
- Il frontend non ricalcola importi dovuti; mostra quelli del server.
