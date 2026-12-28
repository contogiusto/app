# 0011 — Prenotazioni

- **Stato:** completato
- **Data:** 2026-12-28
- **Design:** [docs/design/0011-prenotazioni.md](../design/0011-prenotazioni.md)
- **PR:** (link, a lavoro finito)
- **Dipende da:** [0003](0003-multi-ristorante.md) (ristoranti, admin centrale, indirizzi), [0004](0004-account-cliente-ristoranti.md) (area del cliente, email con Resend)

## Problema
Chi vuole prenotare un tavolo oggi deve farlo fuori dall'app, per telefono o a voce, e il ristorante tiene le prenotazioni su carta o altrove. Il cliente non ha un posto dove controllare se la richiesta è stata accettata; il locale non ha un elenco unico delle richieste a cui rispondere.

Non tutti i ristoranti però prendono prenotazioni: la funzione deve esserci solo dove serve.

Per: cliente (prenota), ristoratore e cameriere (rispondono), admin centrale (decide quali locali hanno il modulo).

## Risultato atteso
- L'**admin centrale** attiva o disattiva il modulo prenotazioni per ogni ristorante. Dove è spento, il locale si presenta come oggi.
- Dalla pagina pubblica di un locale col modulo attivo il **cliente**, con account o da ospite, chiede un tavolo per un numero di persone, una data e un'ora, e lascia nome, email e telefono. Può aggiungere una nota, per esempio per allergie e intolleranze.
- La richiesta nasce **in attesa**. Il cliente la ritrova, con il suo stato, nella propria area se ha un account, oppure da un link personale se è ospite. Può annullarla.
- L'**admin del locale e i camerieri** vedono le richieste in arrivo e le confermano o le rifiutano, con un motivo facoltativo. Il cliente vede la risposta nell'app e la riceve via email. Possono anche disdire una prenotazione già confermata.
- L'**admin del locale** decide in quali giorni e orari si può prenotare, per quante persone e con quanto anticipo.

## Criteri di successo
Verificabili da test (backend e frontend) e da una prova nel browser di admin centrale, ristoratore, cameriere e cliente.

**A. Attivazione del modulo**
- [x] L'admin centrale accende e spegne il modulo per il singolo ristorante dalla pagina Piattaforma; `ADMIN` e `WAITER` non possono (403). I ristoranti esistenti e quelli nuovi partono col modulo **spento**.
- [x] A modulo mai attivato, la pagina pubblica non propone di prenotare e lo staff non vede la sezione prenotazioni.
- [x] A modulo spento una nuova richiesta è rifiutata dal server, anche se il cliente aveva la pagina già aperta.
- [x] Se il modulo si spegne quando ci sono prenotazioni future, lo staff continua a vederle e a rispondere, e il cliente a vederle e ad annullarle.
- [x] Un ristorante disattivato non riceve prenotazioni.

**B. Regole del locale**
- [x] L'admin del locale imposta, per ogni giorno della settimana, nessuna, una o più fasce orarie prenotabili (es. pranzo e cena); un `WAITER` non può modificarle (403).
- [x] L'admin del locale imposta massimo di persone, preavviso minimo e giorni massimi di anticipo. Valori iniziali: 20 persone, 2 ore, 60 giorni.
- [x] Una richiesta fuori dagli orari, nel passato, oltre i limiti o con meno di 1 persona è rifiutata dal server con un messaggio che dice cosa correggere. Il modulo del cliente propone solo scelte valide.
- [x] Finché il locale non ha impostato orari, il cliente legge che le prenotazioni non sono ancora aperte e l'admin del locale è invitato a impostarli.
- [x] Date e orari sono in **ora italiana**, qualunque sia il fuso del browser, anche nei giorni del cambio d'ora.
- [x] Cambiare le regole non modifica le prenotazioni già inviate.

**C. Cliente**
- [x] Per prenotare bastano persone, data, ora, nome, email e telefono, senza account. Chi è collegato trova nome ed email già compilati.
- [x] C'è un campo **note** facoltativo (al massimo 500 caratteri) che suggerisce allergie, intolleranze ed esigenze particolari. Se è compilato serve il consenso esplicito a trattare quei dati, con una casella mai già spuntata; se è vuoto la casella non compare. Il server rifiuta una nota senza consenso. Il cliente può togliere la nota in ogni momento, senza annullare la prenotazione.
- [x] Dopo l'invio il cliente vede il riepilogo e lo stato «In attesa», ed è chiaro che il tavolo **non è ancora confermato**.
- [x] Chi ha un account vede nella sua area le prenotazioni di tutti i locali, con le prossime in attesa e confermate in evidenza; quelle rifiutate, annullate o passate restano distinguibili.
- [x] L'ospite rivede la prenotazione da un link personale, mostrato dopo l'invio e mandato via email. Senza il link giusto non si ottiene nessun dato, e la risposta non dice se la prenotazione esiste.
- [x] Il cliente annulla una prenotazione in attesa o confermata, dopo una conferma e fino all'orario prenotato; dopo non può più.
- [x] Un cliente non vede né annulla le prenotazioni di un altro.

**D. Ristorante**
- [x] `ADMIN` e `WAITER` vedono le prenotazioni del proprio locale, con quelle in attesa in evidenza e le altre per data; ognuna mostra persone, data e ora, nome, telefono, email, stato e nota. La presenza di una nota si nota già dall'elenco, prima di confermare.
- [x] Una nuova richiesta compare nella pagina aperta senza ricaricarla, e chi lavora in un'altra sezione vede quante ne restano in attesa.
- [x] `ADMIN` e `WAITER` confermano o rifiutano una richiesta in attesa; nel rifiuto possono scrivere un breve motivo, che il cliente legge.
- [x] `ADMIN` e `WAITER` possono disdire una prenotazione confermata fino all'orario prenotato, dopo una conferma e con un motivo facoltativo; il cliente la vede come disdetta dal locale, distinta da un rifiuto e da un suo annullo.
- [x] Una richiesta senza risposta entro l'orario prenotato risulta «Scaduta» per il locale e per il cliente, e non si può più confermare, rifiutare o annullare.
- [x] Una prenotazione annullata dal cliente risulta annullata e non si può più confermare.
- [x] Se due persone rispondono insieme, o il cliente annulla mentre il locale conferma, vale una sola azione e l'altra riceve un messaggio chiaro (test in `test_concurrency.py`).
- [x] **Isolamento**: ogni prenotazione e ogni regola riguarda un solo ristorante; quelle di un altro rispondono 404. I casi sono in `test_tenancy.py` e falliscono se si toglie il filtro. L'admin centrale non vede le prenotazioni (403).

**E. Email**
- [x] Il cliente riceve un'email alla ricezione della richiesta, alla conferma, al rifiuto e alla disdetta del locale (con il motivo, se c'è). Il testo della nota non compare mai nelle email né nei log.
- [x] Se l'invio non riesce o Resend non è configurato, la richiesta o la risposta è registrata lo stesso e lo stato si vede nell'app.

**F. Dati personali e abusi**
- [x] 30 giorni dopo la data prenotata nome, email, telefono, nota e motivo del rifiuto o della disdetta vengono cancellati e il link dell'ospite smette di funzionare; restano solo dati anonimi (persone, data, stato).
- [x] Eliminando l'account, le prenotazioni future ancora aperte sono annullate e i dati personali di tutte le sue prenotazioni cancellati.
- [x] L'invio di prenotazioni è limitato contro le richieste a raffica; oltre il limite si riceve il messaggio «Troppi tentativi…».
- [x] L'informativa (`PrivacyPage`) e la finestra di eliminazione dell'account dicono quali dati si raccolgono, chi li vede e per quanto, compresi i dati sulla salute scritti nelle note e il consenso che li riguarda; l'informativa è raggiungibile dal modulo di prenotazione.

**Trasversali**
- [x] Migration compatibile con il codice precedente (ADR 0002); OpenAPI e tipi del frontend allineati; `domain.md` e `CLAUDE.md` aggiornati.
- [x] Stati vuoto, caricamento ed errore gestiti; schermate usabili da telefono e da tastiera, contrasto AA.
- [x] Ruff, pytest, lint, test e build verdi.
- [x] Prova nel browser: l'admin centrale attiva il modulo, il ristoratore imposta gli orari, un ospite e un cliente registrato prenotano, il cameriere ne conferma una e ne rifiuta una con motivo, entrambi vedono la risposta, uno annulla.

## Fuori scope
- Calcolo dei posti liberi, limite di coperti per fascia e conferma automatica: decide sempre il locale.
- Assegnare un tavolo alla prenotazione o aprire da lì la sessione del tavolo.
- Modificare una prenotazione (si annulla e se ne invia un'altra) o proporre un altro orario.
- Chiusure straordinarie e festivi: il locale rifiuta le singole richieste.
- Prenotazioni inserite dallo staff per chi telefona.
- Caparre, penali e segnalazione di chi non si presenta.
- Promemoria, SMS, WhatsApp e notifiche push.
- Statistiche sulle prenotazioni ed elenco o ricerca dei ristoranti che le accettano.
- Avvisi via email al locale: nuove richieste e annulli si vedono solo nell'app (oggi un ristorante non ha un indirizzo email registrato).
- Elenco strutturato degli allergeni e confronto con il menu: la nota è testo libero, la valuta il locale.

## Vincoli
- **Zero costi**: nessun servizio nuovo oltre a Resend, già previsto; niente WebSocket (polling, ADR 0001).
- Le email partono solo con Resend configurato (`RESEND_API_KEY`, `EMAIL_FROM`): l'app deve funzionare anche senza.
- Le regole le applica il server; il frontend le mostra.
- Raccogliere solo i dati necessari a gestire la prenotazione. Allergie e intolleranze sono dati sulla salute (categoria particolare, art. 9 GDPR): consenso esplicito, visibili solo allo staff del locale e al cliente. Informativa e testo del consenso vanno fatti rivedere dal titolare.
- Interfaccia in italiano, design system di `DESIGN.md`.
