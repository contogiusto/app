# Design system — Conto Giusto

Fonte di verità del codice: [`frontend/src/styles/theme.css`](frontend/src/styles/theme.css). Questo file spiega le scelte; se cambi un token, aggiorna entrambi. Contesto di prodotto in [PRODUCT.md](PRODUCT.md); la decisione di partenza in [docs/design/0001-restyling-interfaccia.md](docs/design/0001-restyling-interfaccia.md).

## Direzione
**Segnaletica milanese**: la grafica di servizio italiana del Novecento (cartelli della metro, orari, ricevute). Fondo gesso, inchiostro verde-nero, verde bottiglia come colore di marca, titoli in grotesque pesante e stretta, il numero come protagonista. Modalità *Operate*: scansione veloce e controlli noti; il carattere sta in tipografia, colore e dettagli di segnaletica (la banda in cima alle schermate, i tavoli come tondi di linea). Solo tema chiaro.

## Colore (OKLCH)
Neutri gesso (tinta ~100°), testo inchiostro 170°, accento verde bottiglia 165°. Verde vivo = pagato, zafferano = attesa, rosso segnale = errore. Le categorie del menu usano i colori delle linee metro.

| Ruolo | Token | Uso |
|---|---|---|
| Sfondo / superficie | `--bg`, `--surface`, `--surface-2` | app / card e schermate / righe in rilievo |
| Testo | `--text`, `--text-2`, `--text-3` | primario / secondario / suggerimenti (≥ 4.5:1) |
| Bordi, velature | `--border`, `--border-strong`, `--wash-1/2`, `--scrim` | divisori e campi / hover / sfondo dei modali |
| Accento | `--accent`, `--accent-deep`, `--accent-tint`, `--on-accent`, `--on-accent-soft` | azione primaria, selezione, focus, link; `--on-accent-soft` è il testo secondario sull'accento pieno |
| Successo | `--ok`, `--ok-deep`, `--ok-tint`, `--ok-border` | pagato, online |
| Attesa | `--warn`, `--warn-deep`, `--warn-tint` | alla cassa, da confermare |
| Errore | `--danger`, `--danger-deep`, `--danger-tint` | errori, azioni distruttive |
| Categorie/avatar | `--cat-1…6` (+ `-tint`) | punti categoria del menu, iniziali |

Regole: l'accento verde bottiglia **non** significa successo (quello è `--ok`, più chiaro e vivo); gli errori usano `--danger-*`. Nessun colore scritto a mano nei componenti (eccezione: foglio di stampa del QR).

## Tipografia
**Bricolage Grotesque Variable** (`@fontsource-variable/bricolage-grotesque`) per i titoli `.display` (700, tracking −0.03em); **Instrument Sans Variable** (`@fontsource-variable/instrument-sans`) per il testo e per gli importi (`.display.tnum`, cifre tabulari). Corpo 16 px / 1.45; titoli di pagina fino a 54 px. Font self-hosted.

## Forme e profondità
Raggi: 8, 12 (`--r-md`, bottoni e campi), 18 (card), 26, pillola per i chip. Bordi da 1 px, ombre verde scuro morbide; `--shadow-lg` solo per modali. Segnaletica: ogni schermata `.app-bg` ha in cima una banda verde con tratto zafferano e rosso che si disegna all'ingresso; il numero del tavolo è un tondo (pieno se occupato, vuoto se libero).

## Componenti
- **Bottone** `.btn` (+ `--lg`, `--ghost`, `--dark`, `--ok` = successo, `--danger`, `--block`): minimo 44 px, `:active` scale .97, hover solo con puntatore preciso.
- **Campo** `.field`: 16 px (niente zoom su iOS), bordo 1 px, focus con anello `--accent-tint`; **etichetta** `.field-label`.
- **Card** `.card`, **chip** `.chip` (`--accent`, `--ok`, `--warn`, `--text`), **bottone icona** `.iconbtn` (40 px).
- **Stati delle prenotazioni** (`reservations/StatusChip.tsx`): in attesa `.chip--warn`, confermata `.chip--ok`, rifiutata o disdetta `--danger-tint`/`--danger-deep`, annullata e scaduta `.chip` neutro. Gli orari sono radio a forma di bottone (`.res-time`), pieni d'accento se scelti.
- **Filtro per sala** (`waiter/RoomFilter.tsx`): tendina nativa a tutta larghezza (`.field`, freccia propria), una riga sola su ogni schermo; ogni voce dice i tavoli o, se ce ne sono, i contanti da confermare. Con una sala scelta, i contanti delle altre stanno in un avviso zafferano da 44 px che riporta a «Tutte le sale». Resta in vista mentre l'elenco scorre.
- **Scelta multipla** (`.pick`, `.move-bar` in `admin.css`): caselle compatte e barra fissa in basso con conteggio, destinazione e azione.
- **Elenco di nomi ordinabile** (`admin/NamedListDialog.tsx`): categorie del menù e sale; la conferma di eliminazione si apre nella riga, non in una seconda finestra.
- `.sr-only`: testo solo per i lettori di schermo.
- Primitive e layout condivisi in `frontend/src/ui/`; modali in `admin/Modal.tsx` e `waiter/parts.tsx`.
- **Card in evidenza** `.card--hero`: accento pieno con bagliore, testo bianco, bottone bianco; **una sola per schermata**, per la cifra che conta (la quota da pagare).
- **Elementi premibili** `.pressable`: bordo accento e sollevamento in hover (solo puntatore preciso), `scale(.985)` in pressione.
- **Finestre modali** `.modal-backdrop` / `.modal-panel`: al centro su desktop, *bottom sheet* con maniglia su telefono (≤ 560 px). Il pannello del cameriere scorre da destra.
- **Barre** `.glass` (intestazioni, navigazione in basso): superficie traslucida con sfocatura.
- **Barra dello staff** `.staff-bar` (`staff/StaffLayout.tsx` + `staff/staff.css`, uguale per ristoratore, cameriere e admin centrale): su una riga sopra 1100 px; sotto, le `actions` (es. `.admin-nav`) vanno su una riga propria a tutta larghezza e scorrono in orizzontale; sotto 560 px «Password» ed «Esci» diventano pulsanti solo icona da 44 px (il testo resta per i lettori di schermo) e titolo e nome utente si troncano coi puntini. Le schermate non aggiungono regole proprie per la barra.
- **Marchio** `ui/Logo.tsx` (tondo diviso a metà) e `public/favicon.svg`.

## Movimento
Principio: il movimento serve a orientarsi (da dove arriva una schermata), a confermare (pressione, pagamento riuscito) e a far notare un cambio (importo che si aggiorna). Il caso raro e positivo, il pagamento riuscito, è l'unico con una celebrazione (anello, segno che si disegna, coriandoli); le azioni frequenti del cameriere restano quasi istantanee.
- **Cambio di passo** `.step` (cliente): dissolvenza + 10 px dal basso, .34 s.
- **Importi** `<Money animate>`: conteggio ease-out 450 ms quando il valore cambia; non parte al primo render, con movimento ridotto né nei test.
- **Staff**: `.enter` (ingresso delle schermate), `.stagger` su liste di tavoli, piatti e tavoli del ristoratore (a cascata, solo al primo montaggio: il polling non le rianima).
- **Bottoni** `.btn`: riflesso di luce che attraversa al passaggio del mouse, rimbalzo elastico al rilascio; `.chip` compare con scala elastica; il marchio ruota al passaggio sulla barra; la banda di segnaletica si disegna all'ingresso; interruttori e icone scattano con `--ease-spring`.
- `.skeleton` (scheletro con riflesso) è nel tema ma non ancora usato.
Ease-out forte `--ease` (cubic-bezier .23,1,.32,1); `--ease-spring` solo per piccoli elementi (chip, icone, interruttori). Durate: feedback di pressione .16 s, ingressi .26-.3 s, mai oltre. Si animano solo `transform`, `opacity` e colori, mai `all`. `prefers-reduced-motion` azzera tutto. Il polling non deve provocare animazioni (solo `.flash` quando un valore cambia davvero).

## Accessibilità
Focus visibile uniforme (`:focus-visible`, 2 px accento); bersagli ≥ 44 px per le azioni principali; messaggi d'errore con `role="alert"`; nessuna informazione solo a colore (gli stati hanno etichetta).

## Cosa non fare
Gradienti decorativi (oltre a `.card--hero`, ai bagliori di `.app-bg` e alla banda di segnaletica), grane e texture, ombre colorate fuori dai bottoni pieni, accento su stati di errore/successo, importi in proporzionali, altre font, colori hex nei componenti.
