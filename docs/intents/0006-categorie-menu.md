# 0006 — Categorie del menù gestite dal ristoratore

- **Stato:** completato
- **Data:** 2026-12-19
- **Design:** [docs/design/0006-categorie-menu.md](../design/0006-categorie-menu.md)
- **PR:** [#37](https://github.com/contogiusto/app/pull/37)

## Problema
Oggi la categoria di un piatto è testo libero (`menu_item.category`): nella finestra del piatto c'è un campo con suggerimenti presi dalle sei categorie del prototipo e da quelle già usate. Il ristoratore non può preparare le sue categorie (Antipasti, Primi, Pizze, Bevande…) prima di inserire i piatti, né deciderne l'ordine; un errore di battitura ("Bevande " o "bevande") crea una categoria nuova senza accorgersene, e l'ordine in cui le categorie compaiono è fisso (quelle del prototipo prima, le altre in ordine alfabetico).

## Risultato atteso
Nella schermata Menù il ristoratore ha un elenco delle **sue** categorie: le crea, le rinomina, le mette in ordine e cancella quelle che non usa più. Creando o modificando un piatto sceglie la categoria da un **menu a tendina** con quelle categorie (e può crearne una nuova da lì senza uscire dalla finestra). Il menù — nel pannello, per il cameriere e per il cliente — segue l'ordine scelto.

## Criteri di successo
- [x] Il ristoratore crea una categoria senza piatti e la ritrova nella tendina della finestra del piatto.
- [x] La finestra del piatto ha una tendina (`<select>`) con le categorie del ristorante nell'ordine scelto; «Nuova categoria…» permette di aggiungerne una al volo.
- [x] Rinominare una categoria sposta con sé tutti i suoi piatti; due categorie con lo stesso nome (senza distinzione di maiuscole e spazi) nello stesso ristorante non sono ammesse (409).
- [x] Una categoria con piatti non si elimina (409 con messaggio che lo spiega); una vuota sì.
- [x] L'ordine delle categorie si cambia dal pannello e il menù del cameriere e del cliente lo rispetta.
- [x] Le categorie di un ristorante non sono visibili né modificabili dallo staff di un altro (casi in `tests/test_tenancy.py`).
- [x] Dopo la migration, ogni ristorante esistente ha già come categorie quelle dei suoi piatti, nell'ordine di oggi.

## Fuori scope
- Colori o icone scelti dal ristoratore per categoria (restano quelli attuali per nome, grigio per le altre).
- Sottocategorie, descrizioni o foto delle categorie.
- Disattivare un'intera categoria in un colpo (si fa piatto per piatto, come oggi).

## Vincoli
- Migration compatibile con il codice precedente (ADR 0002): `menu_item.category` resta una colonna di testo, così la versione vecchia continua a funzionare durante il deploy.
- Nessun costo aggiuntivo; nessuna nuova dipendenza.
