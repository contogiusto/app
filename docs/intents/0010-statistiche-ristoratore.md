# 0010 — Statistiche del ristoratore

- **Stato:** in corso
- **Data:** 2026-12-19
- **Design:** [docs/design/0010-statistiche-ristoratore.md](../design/0010-statistiche-ristoratore.md)
- **PR:** (link, a lavoro finito)
- **Dipende da:** [0003](0003-multi-ristorante.md) (dati per ristorante), [0005](0005-pagamenti-flessibili.md) (modi di pagamento e cassa)

## Problema
Il ristoratore ha nell'app tutti i conti del suo locale, ma non ha modo di leggerli nel loro insieme: per sapere quanto ha incassato oggi o questo mese, quali piatti vendono, quando il locale è pieno o quanti clienti tornano deve rifare i conti a mano o fuori dall'app. Lo 0003 aveva lasciato fuori le "statistiche aggregate".

## Risultato atteso
Nella gestione del ristorante (`ADMIN`) c'è una pagina **Statistiche** che, per un periodo scelto, mostra:
- l'**incassato** di oggi e del mese, e quello del periodo, con l'andamento giorno per giorno e il confronto con il periodo precedente;
- **piatti e categorie** più venduti, per quantità e per incasso;
- **tavoli e coperti**: tavoli serviti, coperti, scontrino medio per tavolo e per coperto, orari di punta;
- **modi di pagamento**: romana, dividi per X, propri piatti, cassa; online e contanti;
- un quadro **anonimo e aggregato** dei clienti: quanti pagamenti arrivano da clienti registrati e quanti da ospiti, clienti registrati nuovi e abituali, frequenza e spesa media, città di provenienza (dove indicata).

I dati si possono scaricare in **CSV** per il periodo scelto. Il ristoratore non vede mai un cliente per nome in questa pagina.

## Criteri di successo
- [ ] La pagina è raggiungibile dalla navigazione della gestione solo con ruolo `ADMIN`; un `WAITER` e l'admin centrale (`SUPERADMIN`) ricevono 403 dagli endpoint e non vedono la voce di menu.
- [ ] **Isolamento**: ogni dato riguarda solo il ristorante dell'utente; i casi sono in `tests/test_tenancy.py` e un test fallisce se si toglie il filtro per ristorante.
- [ ] **Incassato** = somma dei pagamenti `COMPLETED` (online e contanti confermati, cassa compresa); i contanti ancora da confermare (`CASH`) compaiono a parte e non entrano nel totale. Un test con pagamenti misti verifica le cifre al centesimo.
- [ ] Il giorno va da mezzanotte a mezzanotte **ora italiana** (anche nei giorni del cambio d'ora): un pagamento delle 00:30 di oggi conta per oggi, uno delle 23:30 di ieri per ieri, verificato da test.
- [ ] Periodi: scorciatoie **Oggi**, **Questo mese**, **Mese scorso** e un **intervallo di date** scelto a mano; ogni cifra si aggiorna col periodo. L'andamento mostra un valore per ogni giorno del periodo (zero nei giorni senza incassi) e il confronto con il periodo precedente di pari durata.
- [ ] Piatti e categorie: classifica per quantità e per valore ordinato calcolata sui prezzi congelati negli ordini (`unit_price`), non sul menu attuale; nome e categoria sono quelli attuali del piatto, e un piatto non più disponibile compare comunque.
- [ ] Tavoli e coperti: numero di tavoli serviti (sessioni chiuse nel periodo), coperti, scontrino medio per tavolo e per coperto, distribuzione degli incassi per fascia oraria.
- [ ] Modi di pagamento: ripartizione per modo (`ROMANA`, `SPLIT`, `OWN`, `AMOUNT`) e per metodo (online, contanti), in importo e in numero.
- [ ] **Clienti, solo aggregati**: nessuna risposta dell'API né cella del CSV contiene nome, email, nome indicato al tavolo o id di un cliente. Un gruppo con meno di una soglia minima di clienti (es. una città con 2 clienti) non si mostra da solo ma confluisce in «Altro», verificato da test.
- [ ] **CSV**: per il periodo scelto si scarica un file che si apre correttamente in un foglio di calcolo italiano (importi con la virgola, date leggibili) e contiene gli stessi numeri della pagina.
- [ ] Stati vuoto (nessun incasso nel periodo), caricamento ed errore gestiti; grafici leggibili su tablet e computer, con i numeri accessibili anche senza vedere il grafico (testo o tabella) e contrasto AA.
- [ ] L'informativa (`PrivacyPage`) dice che il ristorante vede statistiche aggregate e anonime sui clienti registrati che hanno pagato nel locale; `domain.md` e `CLAUDE.md` sono aggiornati.

## Fuori scope
- Qualunque vista **per persona** dei clienti (elenco nominativo, piatti preferiti di un cliente, scheda cliente): richiederebbe un consenso esplicito e revocabile, eventualmente un intent futuro.
- Marketing verso i clienti (email, promozioni, segmenti da contattare).
- Statistiche per l'admin centrale su tutti i ristoranti.
- Statistiche per il cameriere, obiettivi, previsioni, magazzino e costi (margini).
- Export in formati diversi dal CSV, invio automatico dei report via email.
- Fatturato "ordinato ma non incassato" e giorno di servizio che scavalca la mezzanotte.

## Vincoli
- **Zero costi**: nessun servizio esterno di analytics o grafici a runtime; tutto calcolato dal nostro backend su Postgres (Neon free) dentro i limiti di tempo di Vercel serverless.
- I numeri li calcola il server; il frontend li mostra (stessa regola di quote e conti).
- Importi in centesimi interi, senza errori di arrotondamento tra totale, ripartizioni e CSV.
- Dati personali: solo aggregati anonimi, con la soglia minima contro la re-identificazione; i pagamenti di account eliminati restano nei totali come ospiti anonimi.
- I pagamenti sono ancora simulati: le cifre sono vere per l'app, non sono un dato contabile o fiscale.
- Interfaccia in italiano, design system di `DESIGN.md` (token di `theme.css`, `.tnum` per gli importi).
