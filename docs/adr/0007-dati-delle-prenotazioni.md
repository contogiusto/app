# ADR 0007 — Dati personali delle prenotazioni

**Stato:** accettata (2026-12-28), con il design [0011](../design/0011-prenotazioni.md)

## Contesto
Con le prenotazioni (intent [0011](../intents/0011-prenotazioni.md)) l'app raccoglie per la prima volta dati di contatto di persone **senza account**, e una nota libera in cui è previsto che si scrivano allergie e intolleranze. Sono dati sulla salute, una categoria particolare per l'art. 9 del GDPR. L'ospite deve poter rivedere e annullare la prenotazione senza una password.

## Decisione
1. **Minimo indispensabile**: nome, email, telefono e, se la persona vuole, una nota. Li vedono solo lo staff del locale e chi ha prenotato; l'admin centrale no.
2. **Nota solo con consenso esplicito**, registrato con la data. Si revoca togliendo la nota, senza annullare la prenotazione. Il testo non compare mai in email, log, statistiche o esportazioni.
3. **30 giorni**: passato questo tempo dalla data prenotata si cancellano i dati personali, il motivo scritto dal locale e ogni collegamento a un account o a un utente dello staff. Restano ristorante, persone, date e stato. Le letture escludono le prenotazioni oltre il termine anche se la pulizia è in ritardo. Eliminare l'account anticipa la cancellazione.
4. **Link personale come unica chiave dell'ospite**: token casuale da 32 byte, nel frammento dell'indirizzo e in un header, mai nell'URL delle chiamate. È salvato in chiaro, perché va ripetuto nelle email successive.
5. **Nessun collegamento per email**: una prenotazione da ospite non si associa a un account con lo stesso indirizzo, perché le email non sono verificate.
6. **Le email non riportano testo scritto da chi prenota**, che può aver indicato l'indirizzo di un'altra persona.

## Conseguenze
- Il locale non ha uno storico nominativo dei clienti che prenotano: è una scelta.
- Chi ha il link può vedere e annullare la prenotazione, come succede con un'email inoltrata. Chi legge il database vede i link, ma nella stessa riga ha già i dati che mostrano.
- Statistiche future sulle prenotazioni possono usare solo i dati anonimi, e per i clienti vale la soglia dell'[ADR 0006](0006-statistiche-clienti-aggregate.md).
- Informativa e testo del consenso vanno approvati dal titolare prima di accendere il modulo per un locale vero.
- Se in futuro si verificano le email, il punto 5 si può rivedere.
