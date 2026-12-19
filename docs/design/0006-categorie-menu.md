# 0006 — Categorie del menù gestite dal ristoratore (design)

- **Intent:** [docs/intents/0006-categorie-menu.md](../intents/0006-categorie-menu.md)
- **Stato:** realizzato
- **ADR collegati:** [0002 — migration al deploy](../adr/0002-migration-al-deploy.md)

## Contesto
- `MenuItem.category` è `String(60)` libero (`backend/app/models.py`), validato solo in lunghezza da `MenuItemIn`.
- `elenco_menu` (`backend/app/routers/menu.py`) ordina per `category, name`; lo usano `/api/menu`, `/api/menu/all` e il menù pubblico (`/api/public/restaurants/{slug}/menu`).
- Frontend: `admin/MenuScreen.tsx` raggruppa i piatti con `groupByCategory` e un ordine fisso (`DEFAULT_CATEGORIES` prima, poi alfabetico); `DishForm` usa un `<input list>` con `<datalist>`. Il cameriere (`waiter/MenuPicker`) e il cliente raggruppano a loro volta per categoria.
- `CategoryDot` (`ui/primitives.tsx`) dà il colore per nome alle sei categorie del prototipo.

## Approccio
**Tabella nuova `menu_category`** (`id`, `restaurant_id` FK, `name` String(60), `position` int) con indice unico su `(restaurant_id, lower(name))`. `menu_item.category` **resta testo** (nessuna FK): è la scelta compatibile con la versione precedente del codice e con i conti già chiusi; la coerenza la tiene il backend.

Regole (in `app/menu_categories.py`, che non fa commit; errori di dominio con `app/errors.py`):
- nome: spazi esterni tolti e spazi interni compressi, 1-60 caratteri; doppione nello stesso ristorante (confronto senza maiuscole) → 409 «Esiste già la categoria X».
- creazione: in fondo (`position = max + 1`).
- rinomina: aggiorna nella stessa transazione `menu_item.category` dei piatti del ristorante con il vecchio nome.
- eliminazione: 409 «La categoria X ha N piatti: spostali o eliminali prima» se usata; altrimenti la cancella.
- ordine: `PUT /api/menu/categories/order` con l'elenco completo degli id; deve contenere esattamente le categorie del ristorante (altrimenti 422), le posizioni diventano 0..n-1.
- salvando un piatto (`POST`/`PUT /api/menu`) con una categoria che non esiste, la si crea in fondo (stesso confronto senza maiuscole: «bevande» finisce in «Bevande» e il piatto prende il nome esatto della categoria). Così restano validi i client vecchi e la «Nuova categoria…» della finestra del piatto non ha bisogno di una seconda chiamata.

Endpoint (router `menu`, tutti filtrati per `RestaurantId`; lettura staff, scrittura `AdminUser`):
- `GET /api/menu/categories` → `[{id, name, position, item_count}]` in ordine.
- `POST /api/menu/categories` `{name}` → 201.
- `PUT /api/menu/categories/{id}` `{name}` → rinomina.
- `DELETE /api/menu/categories/{id}` → 204 / 409.
- `PUT /api/menu/categories/order` `{ids: [...]}` → elenco aggiornato.
- `elenco_menu` ordina per posizione della categoria (join esterno su nome, categorie sconosciute in fondo), poi nome. Il menù pubblico espone anche l'ordine implicitamente (l'elenco è già ordinato); il frontend smette di riordinare per `DEFAULT_CATEGORIES` e mantiene l'ordine di arrivo.

Migration: crea la tabella e la riempie, per ogni ristorante, con i nomi distinti di `menu_item.category` nell'ordine di oggi (le sei del prototipo prima, poi alfabetico). Downgrade: drop della tabella.

UI (`src/admin/`):
- `MenuScreen`: accanto a «Nuovo piatto» un pulsante «Categorie» che apre `CategoriesDialog` (in `Modal`): elenco con frecce su/giù, rinomina in linea, elimina (disabilitato con spiegazione se ci sono piatti) e campo «Nuova categoria». Le categorie vuote compaiono nella pagina come sezioni con «Nessun piatto».
- `DishForm`: `<select>` con le categorie del ristorante + ultima voce «Nuova categoria…», che mostra un campo di testo; se non esiste ancora nessuna categoria si parte da quel campo. Il piatto nuovo propone la prima categoria.
- `admin/keys.ts`: chiavi `['admin', 'menu']` e `['admin', 'categories']`, invalidate insieme dopo ogni scrittura.
- Cameriere e cliente: nessun cambio di schermata, solo l'ordine di arrivo.

## Alternative scartate
- **Solo frontend** (tendina con le categorie già usate + «nuova»): non si possono creare categorie vuote né ordinarle, cioè proprio ciò che il ristoratore chiede.
- **FK `menu_item.category_id`** al posto del testo: più pulita, ma rompe la versione precedente durante il deploy (ADR 0002) e richiede di toccare ordini, storico e menù pubblico. Si può fare in un secondo momento togliendo la colonna di testo con una migration a due passi.

## Impatto
- **API / schema DB:** tabella `menu_category`; 5 endpoint nuovi; `MenuItemIn` invariato; ordine di `elenco_menu` cambiato. OpenAPI e `schema.d.ts` da rigenerare.
- **UI:** `MenuScreen`, `DishForm`, nuovo `CategoriesDialog`; `client.ts` con `api.staff.menu.categories.*` (modifica concordata con questo design).
- **Migration / deploy / variabili d'ambiente:** una migration compatibile, da applicare su Neon prima del deploy come le altre; nessuna variabile nuova.
- **Rischi:** rinomina concorrente con un salvataggio di piatto (si accetta: l'ultimo vince, al più si crea di nuovo la categoria vecchia); elenco `order` non aggiornato se un altro admin ha aggiunto una categoria nel frattempo (422, il frontend ricarica).

## Piano a task
- [x] 1. Modello `MenuCategory` + migration con riempimento — verifica: `alembic upgrade head`/`downgrade -1` sul DB locale, test della migration sui dati esistenti.
- [x] 2. `app/menu_categories.py` e test (crea, doppione, rinomina con piatti, elimina usata/vuota, ordine, creazione implicita al salvataggio del piatto) — verifica: `pytest`.
- [x] 3. Endpoint, ordine in `elenco_menu`, casi in `test_tenancy.py` — verifica: `pytest`, test di tenancy che falliscono togliendo il filtro.
- [x] 4. OpenAPI e tipi del frontend — verifica: `test_openapi_sync`, `npm run build`.
- [x] 5. `client.ts`, `CategoriesDialog`, `DishForm` con tendina, sezioni vuote, ordine di arrivo — verifica: test Vitest delle schermate.
- [x] 6. Prova nel browser (crea categoria vuota → tendina; rinomina; riordina e controlla menù del cameriere) — verifica: screenshot.

## Test e verifica
Ogni criterio dell'intent ha un test backend (regole e tenancy) o un test di schermata Vitest; la prova manuale del punto 6 chiude l'ordine nel menù del cameriere e del cliente.
