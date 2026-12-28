# 0011 — Prenotazioni (design)

- **Intent:** [docs/intents/0011-prenotazioni.md](../intents/0011-prenotazioni.md)
- **Stato:** realizzato
- **ADR collegati:** [0007 — Dati personali delle prenotazioni](../adr/0007-dati-delle-prenotazioni.md) (accettata)

## Contesto
- **Ristoranti**: `Restaurant` ha solo `name`, `slug`, `active`. L'admin centrale li modifica con `PATCH /api/platform/restaurants/{id}` (`RestaurantPatch`) e la schermata `RestaurantSettings` in `platform/PlatformApp.tsx`, che ha già l'interruttore `Toggle`. Non esiste il concetto di modulo opzionale.
- **Isolamento e ruoli** (`app/deps.py`): `StaffUser` (ADMIN e WAITER), `AdminUser`, `RestaurantId`; il `SUPERADMIN` riceve 403 sugli endpoint operativi. I casi stanno in `tests/test_tenancy.py`.
- **Clienti**: `CurrentCustomer` e `OptionalCustomer` (un token non valido vale come ospite). L'email degli account **non è verificata**.
- **Email**: `send_email` (Resend) in `BackgroundTasks`; un errore non fa cadere la richiesta. Senza Resend, in sviluppo il testo va nel log.
- **Link segreti**: il recupero password usa un token nel frammento (`#token=`), che il browser non manda al server.
- **Rate limit**: `ratelimit.colpisci` / `verifica`, soglie `RATE_LIMIT_*`.
- **Ora italiana**: `app/stats.py` la calcola in SQL; in Python non c'è ancora un database dei fusi (`tzdata`).
- **Lavori pianificati**: nell'app nessuno; GitHub Actions ha già un workflow settimanale (`neon-cleanup.yml`) e il secret del DB di produzione (`migrate.yml`).
- **Frontend**: `StaffLayout` accetta `actions` (navigazione); `AdminApp` ha quattro voci, `WaiterApp` nessuna. L'area cliente ha quattro voci, in basso su telefono.

## Approccio

### Modello dati (una migration, solo aggiunte)
**`restaurant.reservations_enabled`**: booleano, default falso anche nel DB.

**`reservation_settings`** (una riga per ristorante, creata al primo salvataggio; se manca valgono i valori iniziali):

| Colonna | Regola |
|---|---|
| `restaurant_id` | chiave primaria |
| `max_people` | 1-100, iniziale 20 |
| `min_notice_hours` | 0-168, iniziale 2 |
| `max_advance_days` | 1-180, iniziale 60 |

**`reservation_window`** (fasce prenotabili): `restaurant_id`, `weekday` (0 = lunedì), `first_time`, `last_time`. Gli orari sono ogni **15 minuti**, da `first_time` a `last_time` **compresi** (è l'ultimo orario prenotabile, non la chiusura). `first_time <= last_time`; una fascia non scavalca la mezzanotte, e due fasce dello stesso giorno non si sovrappongono.

**`reservation`**:

| Colonna | Note |
|---|---|
| `restaurant_id` | indice insieme a `starts_at` |
| `customer_id` | facoltativo, `ON DELETE SET NULL` |
| `people`, `starts_at` | `starts_at` è un istante con fuso |
| `name`, `email`, `phone`, `note` | nulli dopo l'anonimizzazione |
| `note_consent_at` | quando è stato dato il consenso per la nota |
| `status` | vedi sotto |
| `reason` | motivo del rifiuto o della disdetta (max 300) |
| `token` | link personale; unico, nullo dopo l'anonimizzazione |
| `created_at`, `decided_at` | |
| `decided_by` | utente staff, `ON DELETE SET NULL` |
| `anonymized_at` | |

### Stati

| Stato nel DB | Da | Chi | Testo per il cliente |
|---|---|---|---|
| `PENDING` | (creazione) | cliente | In attesa |
| `CONFIRMED` | `PENDING` | ADMIN, WAITER | Confermata |
| `REJECTED` | `PENDING` | ADMIN, WAITER | Rifiutata |
| `CANCELLED` | `PENDING`, `CONFIRMED` | cliente | Annullata da te |
| `REVOKED` | `CONFIRMED` | ADMIN, WAITER | Disdetta dal ristorante |

**«Scaduta» non si salva**: è una `PENDING` con `starts_at` passato, calcolata dal server e mandata come `EXPIRED` nelle risposte. Non serve quindi un lavoro pianificato perché lo stato sia giusto.

Ogni passaggio è permesso solo prima di `starts_at` e avviene in `app/reservations.py` con la riga bloccata da `FOR UPDATE`: chi arriva secondo trova lo stato già cambiato e riceve 409 con il motivo, per esempio «Il cliente ha annullato questa prenotazione».

### Logica (`app/reservations.py`, non fa commit)
- **Fuso**: si aggiunge il pacchetto `tzdata` e si usa `ZoneInfo("Europe/Rome")`. Il client manda data e ora **locali** (`date`, `time`), mai un istante. Un orario che non esiste per il cambio d'ora (02:30 dell'ultima domenica di marzo) non viene proposto né accettato; per quello doppio di ottobre vale il primo.
- `giorni_prenotabili(...)` e `orari_prenotabili(..., giorno)`: funzioni pure su regole, fasce e `adesso`. **La creazione usa le stesse funzioni** per validare, quindi ciò che si propone e ciò che si accetta coincidono.
- `crea`, `conferma`, `rifiuta`, `disdici`, `annulla`, `rimuovi_nota`, `anonimizza_scadute`.

### API

**Pubblici** (`app/routers/reservations_public.py`)

| Endpoint | Cosa fa |
|---|---|
| `GET /api/public/restaurants/{slug}` | aggiunge `reservations_enabled` |
| `GET …/{slug}/reservations/days` | `max_people` e i giorni prenotabili; vuoto se gli orari non sono impostati. 404 a modulo spento |
| `GET …/{slug}/reservations/times?date=` | orari di quel giorno |
| `POST …/{slug}/reservations` | crea (`OptionalCustomer`); 409 a modulo spento, 422 fuori regole; risponde con la prenotazione e il token |
| `GET /api/public/reservation` | la prenotazione del link |
| `POST /api/public/reservation/cancel` | annullo |
| `DELETE /api/public/reservation/note` | toglie la nota |

Gli ultimi tre leggono il token dall'header `X-Reservation-Token`. Token sbagliato, assente o anonimizzato: sempre lo stesso 404.

**Cliente registrato** (anch'essi in `reservations_public.py`): `GET /api/customer/reservations`, `POST …/{id}/cancel`, `DELETE …/{id}/note`. Una prenotazione altrui è 404.

**Staff** (`app/routers/reservations.py`, tutti filtrati per `RestaurantId`)

| Endpoint | Ruoli |
|---|---|
| `GET /api/reservations/summary` → `visible`, `enabled`, `pending` | ADMIN, WAITER |
| `GET /api/reservations?scope=upcoming\|past` | ADMIN, WAITER |
| `POST /api/reservations/{id}/confirm`, `/reject`, `/revoke` (`reason?`) | ADMIN, WAITER |
| `GET /api/reservations/settings` | ADMIN, WAITER |
| `PUT /api/reservations/settings` (regole e fasce insieme; 409 a modulo spento) | ADMIN |

- `upcoming` parte dall'inizio di oggi, `past` copre i 30 giorni precedenti.
- `visible` è vero se il modulo è acceso **oppure** ci sono prenotazioni future ancora aperte: è ciò che le lascia gestibili dopo lo spegnimento.
- `/summary` e `/settings` si dichiarano prima di `/{id}`.

**Admin centrale**: `reservations_enabled` in `RestaurantOut` e `RestaurantPatch`.

### Link personale
Ogni prenotazione, anche di chi ha un account, riceve un token casuale da 32 byte. Il link è `FRONTEND_URL/prenotazione#token=…`: il token non finisce nei log. Si conserva **in chiaro**, come `qr_token`, perché va rimesso nelle email successive; un hash non lo permetterebbe e proteggerebbe poco, visto che la stessa riga contiene già tutto ciò che il link mostra (vedi ADR 0007).

Una prenotazione da ospite **non** viene mai collegata a un account con la stessa email: le email non sono verificate, e chiunque potrebbe registrarsi con quella di un altro per leggerne le prenotazioni.

### Email
Quattro testi: richiesta ricevuta, confermata, rifiutata, disdetta. Contengono ristorante, data, ora, persone, motivo e link. **Non contengono nome né nota**: chi prenota può scrivere l'email di un altro, e un testo libero trasformerebbe l'app in un mezzo per spedire messaggi a terzi; la nota inoltre può avere dati sulla salute.

### Limiti contro gli abusi
Le richieste di prenotazione valide contano per IP (10 l'ora) e per email (5 l'ora, chiave con hash). I link sbagliati contano per IP, come i token errati dei tavoli. Soglie in `config.py`.

### Dati personali (ADR 0007)
- **Nota**: `note` compilata senza `note_consent: true` → 422. Il cliente può **togliere la nota** in ogni momento, perché un consenso deve potersi revocare; il locale vede «Nota rimossa dal cliente». È un'aggiunta rispetto all'intent.
- **30 giorni**: `anonimizza_scadute` svuota nome, email, telefono, nota, motivo, token, `customer_id` e `decided_by`. Gira in due modi:
  1. a ogni nuova prenotazione, nella stessa transazione;
  2. una volta al giorno da GitHub Actions, con `python -m app.cli anonymize-reservations` e il secret già usato da `migrate.yml`. Stampa solo il numero di righe.

  In più, **le letture escludono** le prenotazioni oltre i 30 giorni: anche se il lavoro salta un giorno, nessuno le vede.
- **Eliminazione dell'account**: prima di cancellare il cliente, le sue prenotazioni future aperte diventano `CANCELLED` e tutte le sue vengono anonimizzate. Il locale vede «Cliente eliminato».

### Frontend
Codice nuovo in `src/reservations/`; stili con i token del tema e i componenti esistenti (`Modal`, `Toggle`, `.chip`, `.field`).

| Schermata | Dove | Contenuto |
|---|---|---|
| Pulsante «Prenota un tavolo» | `RestaurantHome` | solo a modulo acceso |
| `BookingPage` | `/ristorante/:slug/prenota` | persone (stepper), giorno e ora (solo scelte valide), contatti precompilati se collegato, note con consenso, link all'informativa |
| `ReservationPage` | `/prenotazione#token=` | stato, riepilogo, motivo, «Copia il link», annulla, togli nota |
| `MyReservations` | `/customer/reservations` | prossime in evidenza, poi le altre; quinta voce dell'area cliente |
| `StaffReservations` | `admin/reservations` e `waiter/reservations` | «Da confermare» in alto, poi per giorno; scheda «Passate»; telefono come link `tel:` |
| `SettingsScreen` | `admin/reservations/settings` | fasce per giorno, «copia sugli altri giorni», limiti |
| Interruttore «Prenotazioni» | `RestaurantSettings` (piattaforma) | spiega cosa succede spegnendolo |

- Dopo l'invio si va a `ReservationPage` con il token nell'indirizzo: la pagina si può ricaricare o salvare. A differenza del recupero password il frammento **resta**, altrimenti l'ospite senza email perderebbe la prenotazione.
- **Aggiornamento**: elenco dello staff ogni 10 s; contatore nella navigazione e pagina del cliente ogni 30 s. Non serve la frequenza del conto (3 s), e il polling si ferma a scheda nascosta.
- **Navigazione**: voce «Prenotazioni» con il numero da confermare in `AdminApp`; `WaiterApp` riceve «Sala» e «Prenotazioni». La voce c'è solo se `summary.visible`; altrimenti il cameriere vede la barra di oggi.
- Nella `BookingPage` il giorno è un elenco dei giorni validi e non un calendario nativo, che non sa disattivare i giorni di chiusura.
- Stati con etichetta e colore: in attesa `--warn`, confermata `--ok`, rifiutata e disdetta `--danger`, annullata e scaduta neutre.

## Alternative scartate
- **Tabella generica dei moduli** (`restaurant_module`): c'è un solo modulo. Una colonna booleana è più semplice; se ne arrivano altri si rivede.
- **Fasce come JSON** in una colonna: niente vincoli dal DB, per risparmiare una tabella piccola.
- **Salvare «Scaduta»**: richiede un lavoro puntuale, e tra un passaggio e l'altro lo stato sarebbe sbagliato.
- **Solo pulizia pianificata, o solo durante le richieste**: GitHub sospende i workflow pianificati nei repo pubblici fermi da 60 giorni; un locale senza nuove prenotazioni non farebbe mai scattare l'altra. Insieme si coprono.
- **Vercel Cron**: richiede un endpoint pubblico con un segreto in più; GitHub Actions è già in uso.
- **Verificare l'email prima di inviare**: un passo in più per tutti, e senza Resend nessuno potrebbe prenotare.
- **Fusi in SQL**, come nelle statistiche: qui servono molti orari per giorno e i testi delle email; in Python si provano meglio.

## Impatto
- **API / schema DB:** endpoint sopra; una colonna e tre tabelle nuove. OpenAPI e `schema.d.ts` rigenerati.
- **UI:** quattro pagine nuove e una sezione dello staff; una voce in più nell'area cliente e nella gestione.
- **Migration / deploy / variabili d'ambiente:** una migration compatibile col codice precedente (il CHECK dell'`Enum` va controllato a mano); dipendenza `tzdata`; workflow `anonymize-reservations.yml`, che senza secret finisce senza errore. Nessuna variabile obbligatoria nuova. Il modulo parte spento: il deploy non cambia nulla per nessun locale.
- **Rischi:**
  - *Email non configurata in produzione*: l'ospite ha solo il link a schermo. La pagina lo invita a salvarlo.
  - *Informativa incompleta*: i dati del titolare in `privacyConfig.ts` sono ancora vuoti. **Vanno compilati, e testo e consenso rivisti dal titolare, prima di accendere il modulo su un locale vero.**
  - *Prenotazioni finte*: i limiti le frenano, non le impediscono; decide comunque il locale.
  - *Cinque voci nella barra in basso del cliente*: da provare a 320 px; se non entrano si accorcia «Scansiona QR» in «Scansiona».

## Piano a task
- [x] 1. ADR 0007 accettato, intent `in corso` — verifica: ok dell'utente.
- [x] 2. Modelli e migration — verifica: `alembic upgrade head`, `downgrade -1` e di nuovo `upgrade`; `test_models.py`.
- [x] 3. Giorni e orari prenotabili, prima i test (limiti, preavviso, più fasce, cambi d'ora) — verifica: `pytest tests/test_reservations.py`.
- [x] 4. Creazione e passaggi di stato, prima i test (tutta la tabella degli stati, scaduta, nota e consenso) — verifica: test verdi.
- [x] 5. Modulo e regole: `PATCH` dell'admin centrale, `GET/PUT settings`, `summary` — verifica: test di ruoli (403), modulo spento con prenotazioni future.
- [x] 6. Endpoint dello staff e casi in `test_tenancy.py` — verifica: togliendo il filtro per ristorante i test falliscono.
- [x] 7. Endpoint pubblici e del cliente, rate limit — verifica: test su 404 uniforme, 429 (fixture `orologio`), ospite mai collegato a un account con la stessa email.
- [x] 8. Email — verifica: test sui quattro testi, senza nome né nota; un errore di invio non cambia la risposta.
- [x] 9. Concorrenza: conferma e annullo insieme, conferma e rifiuto insieme — verifica: `test_concurrency.py`, che fallisce senza `FOR UPDATE`.
- [x] 10. Anonimizzazione, comando della CLI, workflow, eliminazione dell'account — verifica: test sul confine dei 30 giorni e sulle letture; avvio manuale del workflow dopo il merge.
- [x] 11. OpenAPI, tipi e `client.ts` — verifica: `test_openapi_sync`, `npm run build`.
- [x] 12. Piattaforma: interruttore — verifica: test di `PlatformApp`.
- [x] 13. Staff: elenco, azioni, regole, navigazione con contatore — verifica: test di schermata per ADMIN e WAITER.
- [x] 14. Cliente: prenotazione, pagina del link, area cliente — verifica: test di schermata (ospite, collegato, modulo spento, orari non impostati, nota senza consenso).
- [x] 15. `PrivacyPage`, finestra di eliminazione, `domain.md`, `CLAUDE.md`, `DESIGN.md` — verifica: rilettura incrociata con l'ADR 0007.
- [x] 16. Prova nel browser dello scenario dell'intent, su telefono e desktop, da tastiera; `impeccable audit` — verifica: schermate nella PR.

I task 2-11 e 12-15 possono essere due PR: la prima non cambia nulla di visibile.

## Test e verifica

| Criterio dell'intent | Evidenza |
|---|---|
| A. Attivazione | task 5, 7, 12 |
| B. Regole del locale | task 3, 5, 13 |
| C. Cliente | task 4, 7, 14 |
| D. Ristorante, isolamento, concorrenza | task 6, 9, 13 |
| E. Email | task 8; invio vero solo con Resend configurato |
| F. Dati personali e abusi | task 7, 10, 15 |
| Trasversali | task 2, 11, 15, 16 e controlli della CI |

### Esito (2026-12-28)
- Backend 568 test, frontend 466, lint, formattazione e build verdi. Senza `FOR UPDATE`, senza filtro per ristorante o senza il blocco sul cliente i test dedicati falliscono.
- Scenario dell'intent provato nel browser a 320, 375 e 1280 px, con conferma e rifiuto; contrasto (≥ 4,5:1), bersagli da 44 px e larghezza misurati sulle schermate di prenotazione, elenco dello staff e area cliente.
- La revisione ha aggiunto: esito delle azioni sopra l'elenco (le righe si spostano), valori delle query nascosti negli errori del DB, blocco sul cliente durante l'eliminazione dell'account.
- **Non provati**: l'invio vero delle email (serve Resend) e il workflow `anonymize-reservations.yml` (si avvia a mano dopo il merge; il comando è stato provato in locale).
