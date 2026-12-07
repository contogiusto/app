# 0005 — Pagamenti flessibili: dividi per X, modalità mista, cassa

- **Stato:** completato
- **Data:** 2026-12-07
- **Design:** [docs/design/0005-pagamenti-flessibili.md](../design/0005-pagamenti-flessibili.md)
- **PR:** [#36](https://github.com/contogiusto/app/pull/36)

## Problema
Oggi il tavolo ha **una sola modalità** (`ROMANA` o `OWN`), scelta dalla prima persona e valida per tutti. Mancano tre cose:
1. La romana divide sempre per i **coperti**: a un tavolo di 10 che vuole "smezzare in 2" non c'è modo di farlo.
2. Chi ha scelto la modalità non può essere affiancato da chi vuole pagare diversamente: se uno paga la quota alla romana, un altro non può pagare solo i propri piatti.
3. Chi non usa l'app e paga direttamente alla cassa non ha un posto nel conto: il cameriere può solo confermare un contante già dichiarato dal cliente, non registrare un pagamento di sua iniziativa.

Per: cliente al tavolo (1, 2) e cameriere (3).

## Risultato atteso
- Il cliente può dividere il conto **per un numero di persone a sua scelta** (non per forza i coperti), anche dopo che qualcuno ha già pagato.
- Ogni persona sceglie **come** paga al momento di pagare (quota alla romana, dividi per X, propri piatti). Il sistema ricalcola sul residuo e il tavolo si chiude quando il conto è coperto, senza che il cameriere faccia conti a mano. Si accettano i limiti noti della modalità mista (es. l'equità non è garantita se i piatti pagati valgono molto più o molto meno di una quota).
- Il cameriere può **registrare direttamente un pagamento** alla cassa per qualcuno che non usa l'app, intestato a un cliente generico ("Cliente alla cassa"), indicando i piatti o un importo.

## Criteri di successo
Verificabili da test (backend e frontend) e da una prova nell'app.

**A. Dividi per X**
- [x] Il cliente può scegliere "dividi per X" con X intero (anche diverso dai coperti, es. 10 coperti e X = 2), maggiore delle persone che hanno già pagato e al massimo 100. Un X non valido è rifiutato con messaggio chiaro.
- [x] X è il numero **totale di parti** del conto: la quota è `residuo ÷ (X − persone già pagate)` in centesimi, per difetto; con una sola persona mancante è l'intero residuo. Il frontend mostra soltanto la quota calcolata dal server.
- [x] X può essere cambiato anche dopo che esistono pagamenti (purché maggiore delle persone già pagate): la quota si ricalcola sul residuo in quel momento.
- [x] Dopo X pagamenti (uno per parte) il conto risulta coperto al centesimo (nessun centesimo perso o in eccesso: chi paga per ultimo copre il resto).

**B. Modalità mista**
- [x] Il tavolo non ha più una modalità unica obbligatoria: ogni pagamento è `romana`, `dividi per X` o `propri piatti`, scelto da chi paga, e più modalità convivono nello stesso conto.
- [x] Scenario test: tavolo di 4 coperti, totale 100,00 €; A paga la quota alla romana (25,00), B paga solo i propri piatti (30,00); la quota alla romana di chi viene dopo è `residuo ÷ persone che mancano` = 45,00 ÷ 2 = 22,50, e chi paga per ultimo copre il resto.
- [x] "Persone che mancano" = coperti − persone che hanno già pagato, a prescindere dalla modalità usata; non scende mai sotto 1.
- [x] I piatti già pagati non sono selezionabili da altri; la quota alla romana non dà diritto a piatti specifici.
- [x] Il tavolo si chiude da solo quando il residuo è zero (con ogni combinazione di modalità), e **mai** prima; non è possibile pagare più del residuo.
- [x] Rimane vero: ordini e rimozioni si bloccano appena esiste un pagamento (409), come oggi.
- [x] Due pagamenti concorrenti non fanno superare il residuo né lo coprono due volte (la suite di concorrenza esistente resta verde ed è estesa al caso misto).

**C. Pagamento registrato dal cameriere**
- [x] Il cameriere (e l'ADMIN del ristorante) può registrare un pagamento alla cassa scegliendo le **voci** pagate oppure un **importo libero** fino al residuo e, se serve, per quante persone sta pagando (default 1); nessun nome da digitare: il pagamento è intestato a "Cliente alla cassa".
- [x] Il pagamento nasce già confermato (metodo cassa, nessun passo "da confermare") e concorre subito a residuo e chiusura.
- [x] Il pagamento appare nell'elenco pagamenti del tavolo, riconoscibile come "registrato dal cameriere" (e da quale utente).
- [x] Il cliente al tavolo vede il residuo aggiornato entro il polling di 3 s.
- [x] Un utente di un altro ristorante riceve 404; un cliente non può usare l'endpoint (401/403). Caso aggiunto a `tests/test_tenancy.py`.
- [x] Il pagamento registrato dal cameriere non è mai collegato a un account cliente e non compare in nessuno storico cliente.

**Trasversali**
- [x] `docs/domain.md` e `CLAUDE.md` descrivono le nuove regole (la modalità non è più per tavolo); OpenAPI e tipi del frontend allineati.
- [x] Ruff, pytest, lint, test e build del frontend verdi; nessuna regressione sui test esistenti di ROMANA e OWN (anche se la forma del dato cambia, il comportamento per chi usa una sola modalità resta uguale).
- [x] Interfaccia provata su telefono (cliente) e tablet (cameriere): stati vuoto, errore e caricamento, tastiera, bersagli ≥ 44 px.

## Fuori scope
- Collegamento reale a un provider di pagamento (restano simulati, nessun form carta).
- Mance, sconti, rimborsi o storno di un pagamento registrato.
- Intestare il pagamento alla cassa a una persona con nome o account.
- Dividere in parti **disuguali** o per percentuali.
- Modificare il numero di coperti dopo l'apertura.
- Scontrino/fiscalizzazione.

## Vincoli
- Importi in centesimi interi, il server è l'unica fonte di quote e chiusura (il frontend non ricalcola).
- Migration Alembic compatibile con la versione di codice precedente (ADR 0002); nessun costo aggiuntivo (vincolo zero costi), niente WebSocket (polling).
- Pagamenti per lo staff in `app/payments.py` con `FOR UPDATE` sulla sessione.
- La modalità del tavolo oggi è un dato condiviso (`paymentMode` e la scelta idempotente della prima persona): il design deve dire cosa ne è e come migrare le sessioni già aperte.

## Domande aperte (da chiudere nel design)
- Con X libero a ogni pagamento, "chi paga per ultimo copre il resto" va definito senza ambiguità (es. quando X = persone che mancano, oppure solo quando il residuo resta sotto una quota).
- Massimo di X ammesso e se X può superare i coperti.
- Importo libero del cameriere: è consentito anche per ordini non ancora pagati in parte da piatti, e come si concilia con il conteggio delle "persone che mancano"?
