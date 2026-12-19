# 0010 — Statistiche del ristoratore (design)

- **Intent:** [docs/intents/0010-statistiche-ristoratore.md](../intents/0010-statistiche-ristoratore.md)
- **Stato:** realizzato
- **ADR collegati:** [0005 — Statistiche sui clienti solo aggregate, con soglia minima](../adr/0005-statistiche-clienti-aggregate.md) (accettata)

## Contesto
- **Dati** (`app/models.py`): `Payment` (`amount`, `mode`, `method`, `status`, `people`, `customer_id?`, `created_at`) → `TableSession` (`coperti`, `opened_at`, `closed_at`) → `RestaurantTable.restaurant_id`. `OrderItem` (`quantity`, `unit_price` congelato, `menu_item_id`, `created_at`) → `MenuItem` (`name`, `category` testo). `Customer.city` è facoltativa e libera.
- **Stati dei pagamenti**: online → `COMPLETED`; contante del cliente → `CASH` finché `conferma_contanti` lo porta a `COMPLETED` (la data resta `created_at`); cassa del cameriere → `CASH`+`COMPLETED`. Nessun pagamento `PENDING` viene creato oggi.
- **Chiusura**: `_chiudi` (residuo zero) e `chiudi_forzatamente` (cameriere, anche con residuo > 0) impostano `closed_at`. Un tavolo chiuso a forza può quindi avere ordini non pagati.
- **Nomi dei piatti**: `OrderItem` non congela nome e categoria; eliminare un piatto già ordinato dà 409 (resta la riga, magari non disponibile), ma rinominarlo cambia il nome anche negli ordini vecchi.
- **Auth e isolamento** (`app/deps.py`): `AdminUser` (solo ADMIN operativo: SUPERADMIN → 403, password provvisoria → 403), `RestaurantId` dal DB. `tests/test_tenancy.py` raccoglie i casi.
- **Frontend**: `admin/AdminApp.tsx` (navigazione `NavLink` + sotto-rotte `menu`, `tables`, `users`), `api.staff.*` in `client.ts` con `authed` (supporta `as: 'blob'`, già usato per il QR). Nessuna libreria di grafici nelle dipendenze.
- Non ci sono indici su `payment.created_at`: i volumi di un locale (centinaia di pagamenti al mese) non li richiedono.

## Approccio

### Definizioni (le stesse nell'API, nella pagina e nel CSV)
| Grandezza | Definizione |
|---|---|
| Giorno di un fatto | `(timestamp AT TIME ZONE 'Europe/Rome')::date`, calcolato in SQL (Postgres ha il database dei fusi, anche Neon: niente `tzdata` in Python). |
| **Incassato** | somma di `Payment.amount` con `status = COMPLETED`, giorno = giorno di `created_at`. |
| Contanti da confermare | stessa somma con `status = CASH` (a parte, fuori dal totale). |
| Tavoli serviti | sessioni con `closed_at` nel periodo. Coperti = somma dei loro `coperti`. |
| Scontrino medio | incassato di quei tavoli ÷ tavoli serviti; per coperto ÷ coperti. |
| Piatti e categorie | voci d'ordine dei tavoli serviti nel periodo: quantità e valore `quantity × unit_price` (valore **ordinato**, etichettato così: un tavolo chiuso a forza può non averlo pagato tutto). Raggruppati per `menu_item_id`, con **nome e categoria attuali** del piatto. |
| Orari | incassato per ora del giorno (0-23, ora italiana) dei pagamenti del periodo. |
| Modi e metodi | incassato e numero di pagamenti per `mode` e per `method`. |
| Visita (cliente registrato) | una sessione in cui il cliente ha almeno un pagamento `COMPLETED`. |

Il periodo è `dal`-`al` (date incluse, al massimo 366 giorni). Il **periodo precedente** ha la stessa durata e finisce il giorno prima di `dal`. Oggi e mese in corso sono sempre nella risposta, qualunque sia il periodo.

### Clienti, solo aggregati (ADR 0005)
Per il periodo, sui pagamenti `COMPLETED` del ristorante:
- pagamenti e incassato **da account / da ospite** (la cassa conta come ospite; gli account eliminati sono già ospiti);
- clienti registrati distinti; di questi **nuovi** (prima visita in assoluto nel locale dentro il periodo) e **di ritorno** (almeno una visita prima del periodo);
- visite medie per cliente e spesa media per cliente;
- **città**: `lower(trim(city))` (mostrata con l'iniziale maiuscola), `NULL`/vuota → «Non indicata».

**Soglia `K = 5`** (costante `K_ANONIMATO` in `app/stats.py`), regole dell'ADR 0005: con meno di 5 clienti registrati nel periodo `sufficient: false` e restano solo i **numeri** dei pagamenti da account e da ospite (`account_revenue` e `guest_revenue` nulli); le città sotto 5 e quelle non indicate confluiscono in «Altre o non indicate», mostrato solo se arriva a 5; `new_customers` e `returning_customers` sono nulli se uno dei due è sotto 5. La pagina spiega «Troppo pochi clienti registrati…». Nessun campo della risposta contiene id, nomi, email o `customer_nickname`.

### Backend
- **`app/stats.py`** (logica pura su `Session`, niente commit): `statistiche(db, restaurant_id, dal, al, oggi) -> Statistiche` e `csv_statistiche(stats) -> str`. Query aggregate in SQL (`GROUP BY` sul giorno, sull'ora, su modo/metodo, su piatto), una funzione per sezione, tutte con il join fino a `restaurant_table.restaurant_id = :rid`. `oggi` è un parametro: il router lo legge dal DB (`(now() AT TIME ZONE 'Europe/Rome')::date`), i test lo passano fisso. I giorni senza incassi si riempiono con zero in Python.
- **`app/routers/stats.py`**:
  - `GET /api/stats?from=YYYY-MM-DD&to=YYYY-MM-DD` → `StatsOut` (`AdminUser`, `RestaurantId`). `from > to` o più di 366 giorni → 422.
  - `GET /api/stats/export.csv?from=&to=` → `text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="statistiche-<slug>-<dal>-<al>.csv"`.
- **Schemi** (`app/schemas.py`): `StatsOut` con `period`, `previous_period`, `today`, `month_to_date`, `daily[]` (`date`, `revenue`, `previous_revenue`), `hourly[]`, `tables` (`served`, `coperti`, `avg_per_table`, `avg_per_coperto`), `dishes[]` e `categories[]` (`name`, `quantity`, `value`), `modes[]`, `methods[]`, `customers` (`sufficient`, `payments_account`, `payments_guest`, … `cities[]`). Importi come stringhe decimali, come il resto dell'API.
- **CSV**: separatore `;`, decimali con la virgola, date `gg/mm/aaaa`, UTF-8 con BOM (Excel italiano lo apre senza importazione guidata). Un file a sezioni separate da una riga vuota: *Riepilogo*, *Per giorno*, *Piatti*, *Categorie*, *Modi di pagamento*, *Clienti (aggregati)*. Ogni cella di testo che inizia con `= + - @` o tabulazione riceve un apostrofo davanti (**CSV injection**: i nomi dei piatti li scrive il ristoratore, ma il file si apre in Excel). Il CSV si costruisce dallo stesso oggetto `Statistiche` della pagina, quindi i numeri coincidono per costruzione.

### Frontend (`src/admin/`)
- `AdminApp.tsx`: voce di navigazione **Statistiche** e rotta `stats` (la rotta predefinita resta `menu`).
- `api.staff.stats.{get(from,to), csv(from,to)}` in `client.ts` (aggiunta concordata in questo design: due righe nello stesso schema di `tables.qr`).
- `StatsScreen.tsx`: barra del periodo (Oggi · Questo mese · Mese scorso · Intervallo con due `<input type="date">`; il periodo sta nella query string `?dal=&al=` così si può ricaricare e condividere), schede numeriche in alto (oggi, mese, periodo con variazione sul precedente, contanti da confermare), poi le sezioni. Pulsante «Scarica CSV» (blob → link temporaneo, come la stampa del QR). `useQuery(['admin','stats',dal,al])` senza polling: i numeri si aggiornano al cambio di periodo o al ritorno sulla scheda.
- `stats/charts.tsx`: grafici in **HTML/CSS scritti a mano** (barre come `div`, con i token del tema): colonne per giorno con il periodo precedente come segno leggero, barre orizzontali per piatti/categorie/modi, colonne per ora. Ogni grafico ha `role="img"` con un titolo che riassume e accanto la **tabella dei valori** (in un `<details>` «Vedi i numeri»), quindi i dati restano leggibili senza vedere il grafico. Importi con `.tnum`, `prefers-reduced-motion` rispettato. Si segue la skill `dataviz` per colori e forme, e `impeccable` per la revisione.
- `stats/period.ts` (funzioni pure: scorciatoie → date, validazione dell'intervallo, formattazione) con test.
- Stati: caricamento (scheletri discreti), errore (`ErrorNote`), vuoto («Nessun incasso in questo periodo» con le schede a zero, senza grafici vuoti).

### Informativa e documenti
`PrivacyPage`: nel paragrafo «Chi riceve i dati dei pagamenti» si aggiunge che il ristorante vede anche **statistiche aggregate e anonime** (mai per singolo cliente, gruppi sotto 5 persone accorpati) sui clienti registrati che hanno pagato nel locale, compresa la città se indicata. Si aggiornano `domain.md` (ruolo ristoratore, definizioni) e `CLAUDE.md` (endpoint, regola dell'anonimato, `test_tenancy`).

## Alternative scartate
- **Tabelle aggregate precalcolate** (per giorno/ristorante): servirebbe un job pianificato (cron di Vercel o GitHub Actions) e la loro coerenza con le conferme dei contanti in ritardo. Con i volumi di un locale le query dirette bastano; si potrà aggiungere un indice su `payment.created_at` se servirà.
- **Libreria di grafici** (Recharts, Chart.js): 50-100 kB in più per quattro grafici semplici e uno stile da riadattare ai token. Si scrivono a mano in HTML/CSS.
- **Calcolo dei numeri nel frontend** dai pagamenti grezzi: contrario alla regola «il server calcola», scaricherebbe dati personali (nomi al tavolo) solo per sommarli, e CSV e pagina potrebbero divergere.
- **CSV generato nel browser**: stessa ragione; il server costruisce già l'oggetto.
- **Congelare nome e categoria del piatto negli ordini** (colonne nuove in `order_item` con migration e riempimento): risolverebbe i piatti rinominati, ma tocca il percorso degli ordini per un caso raro. Si raggruppa per `menu_item_id` col nome attuale; vedi la modifica al criterio dell'intent più sotto.
- **Fuso orario per ristorante** (colonna `timezone`): oggi tutti i locali sono in Italia; `Europe/Rome` è una costante.

## Impatto
- **API / schema DB:** due endpoint nuovi solo ADMIN; **nessuna migration**. OpenAPI e `schema.d.ts` rigenerati.
- **UI:** una schermata nuova nell'area ristoratore; nessuna modifica a cameriere e cliente (salvo il testo dell'informativa).
- **Migration / deploy / variabili d'ambiente:** nessuna.
- **Rischi:**
  - *Re-identificazione*: mitigata dalla soglia K e da test che cercano nel JSON e nel CSV nomi, email e nickname dei clienti di prova.
  - *Fuso e cambio d'ora*: tutto in SQL con `AT TIME ZONE`, con test sui confini (00:30, 23:30, ultima domenica di marzo e ottobre).
  - *Tempi su Vercel*: una decina di query aggregate su un ristorante; se l'intervallo massimo (366 giorni) risultasse lento in anteprima si riduce.
  - *Etichette*: «valore ordinato» dei piatti ≠ «incassato»; la pagina lo dice per non far sembrare sbagliati i conti.

### Modifica all'intent (approvata)
Il criterio «un piatto poi eliminato o rinominato compare con i dati dell'epoca» diventa: *prezzi dell'epoca (`unit_price`); nome e categoria attuali del piatto; un piatto non più disponibile o non più nel menu visibile compare comunque*. Se invece il nome storico è importante, si sceglie l'alternativa delle colonne congelate (una migration in più).

## Piano a task
- [x] 1. ADR 0005 e modifica al criterio dell'intent — verifica: approvati dall'utente.
- [x] 2. Test (rossi) di `app/stats.py` per incassato e contanti da confermare, confini del giorno (00:30/23:30, cambi d'ora), giorni a zero, periodo precedente, oggi/mese — verifica: `pytest tests/test_stats.py` fallisce per le ragioni giuste.
- [x] 3. `app/stats.py`: riepilogo, per giorno, per ora, modi/metodi — verifica: test del passo 2 verdi.
- [x] 4. Test e codice per tavoli/coperti/scontrino medio e piatti/categorie (prezzi congelati, tavolo chiuso a forza, piatto non disponibile) — verifica: test verdi.
- [x] 5. Test e codice per i clienti aggregati: account/ospite, nuovi/di ritorno, medie, città normalizzate, soglia K (città accorpate, sezione con meno di 5 clienti), nessun dato personale nella struttura — verifica: test verdi.
- [x] 6. `csv_statistiche`: formato italiano, BOM, sezioni, apostrofo contro la CSV injection, numeri uguali all'oggetto — verifica: test sul testo prodotto.
- [x] 7. Router `stats.py` + schemi + registrazione in `main.py`; test API (403 per WAITER, SUPERADMIN e password provvisoria; 422 su intervallo non valido; intestazioni del CSV); casi in `test_tenancy.py` (dati di un altro locale esclusi dal JSON e dal CSV) — verifica: `pytest`, e togliendo il filtro per ristorante il test di tenancy fallisce.
- [x] 8. `export_openapi` + `npm run api:types`; `api.staff.stats` in `client.ts` — verifica: `test_openapi_sync` verde, `npm run build`.
- [x] 9. `stats/period.ts` con test (scorciatoie, mese scorso a gennaio, intervalli invalidi) — verifica: `npm run test`.
- [x] 10. `StatsScreen` + `stats/charts.tsx` + voce e rotta in `AdminApp`; test di schermata con `vi.mock` di `api.staff` (schede, cambio periodo, stato vuoto, errore, sezione clienti insufficiente, download CSV) — verifica: `npm run lint && npm run test`.
- [x] 11. Informativa (`PrivacyPage`), `domain.md`, `CLAUDE.md` — verifica: rilettura incrociata con l'ADR.
- [x] 12. Prova nell'app vera con dati di esempio su tablet e desktop: periodi, grafici, tabelle dei valori da tastiera, contrasto, CSV aperto in un foglio di calcolo; `impeccable audit` sulla schermata — verifica: schermate allegate alla PR.

### Note di realizzazione
- La tabella dei valori e il riassunto `role="img"` sostituiscono il suggerimento da tastiera; al passaggio del mouse una riga sopra il grafico mostra il valore della colonna.
- Il periodo di un giorno solo non mostra l'andamento (una colonna non dice nulla): restano schede e orari.
- Sotto i 900 px la navigazione della gestione va su una riga propria della barra dello staff (solo CSS di `admin.css`, con `:has`): con quattro voci non entrava più.
- `conftest.py` legge `TEST_DATABASE_NAME` (default invariato), per lanciare i test da più worktree senza cancellarsi il DB a vicenda.

## Test e verifica
| Criterio dell'intent | Evidenza |
|---|---|
| Solo ADMIN, voce di menu | test API 403 (WAITER, SUPERADMIN); test di `AdminApp` |
| Isolamento | `test_tenancy.py` sul JSON e sul CSV |
| Incassato e contanti a parte | `test_stats.py` con pagamenti misti, al centesimo |
| Giorno in ora italiana | test sui confini e sui cambi d'ora |
| Periodi e confronto | test di `period.ts` e di `stats.py` (giorni a zero, periodo precedente) |
| Piatti e categorie | test con prezzo cambiato dopo l'ordine e piatto non disponibile |
| Tavoli, coperti, orari | test di `stats.py` |
| Modi e metodi | test di `stats.py` |
| Clienti solo aggregati, soglia | test che cercano dati personali in JSON e CSV; test della soglia |
| CSV | test sul testo + apertura manuale in un foglio di calcolo |
| Stati, accessibilità | test di schermata + prova nel browser e `impeccable audit` |
| Informativa e docs | diff della PR |
