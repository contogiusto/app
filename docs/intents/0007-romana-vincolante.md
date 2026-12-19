# 0007 — Romana vincolante, con avviso e più quote in un pagamento

- **Stato:** completato
- **Data:** 2026-12-19
- **Design:** [docs/design/0007-romana-vincolante.md](../design/0007-romana-vincolante.md)
- **PR:** (link, a lavoro finito)

## Problema
Con l'intent 0005 ogni persona sceglie come pagare e i modi si mescolano (ADR 0003). Al tavolo questo crea due problemi:
1. **Equità.** Se alcuni pagano alla romana e poi qualcuno paga solo i propri piatti, la quota di chi resta si ricalcola sul residuo e può diventare molto più alta o più bassa di quella pagata dagli altri. Chi ha pagato alla romana per primo non sa che dopo di lui le regole possono cambiare.
2. **Una quota per pagamento.** Chi paga alla romana paga sempre una sola quota: chi vuole pagare per sé e per un'altra persona (la moglie, un figlio) deve fare due pagamenti o chiedere all'altro di farlo dal suo telefono.

Per: cliente al tavolo.

## Risultato atteso
- Al tavolo si può pagare i propri piatti **solo prima** che qualcuno paghi alla romana. Dal primo pagamento alla romana tutti pagano alla romana, e lo impone il server, non solo l'interfaccia.
- Chi sta per fare il primo pagamento alla romana lo sa: vede un avviso e conferma esplicitamente.
- Chi paga alla romana può pagare più quote in un colpo solo.

## Criteri di successo
Verificabili da test (backend e frontend) e da una prova nel browser del percorso cliente.

**A. Romana vincolante (server)**
- [x] Dopo un pagamento `ROMANA` (o `SPLIT`, che paga come la romana) di qualunque metodo e stato, un pagamento del cliente `OWN` riceve 409 con un messaggio chiaro («Al tavolo si paga alla romana…»).
- [x] Dopo la romana, un `SPLIT` con un numero di parti diverso da quello in vigore riceve 409; con lo stesso numero è accettato (è la stessa quota).
- [x] I pagamenti `OWN` fatti prima della romana restano validi e contano come oggi (residuo e persone mancanti).
- [x] La vista pubblica del tavolo dice se il tavolo è ormai alla romana (`romana_locked`).
- [x] Concorrenza: un `OWN` e un `ROMANA` simultanei non passano entrambi se il `ROMANA` arriva prima (il blocco `FOR UPDATE` già esistente li mette in fila).

**B. Avviso prima della prima romana (frontend)**
- [x] Se il tavolo non è ancora alla romana, chi sceglie «Paga la tua quota» o «Dividi per un altro numero» vede un avviso: chi vuole pagare solo i propri piatti deve farlo prima; procedendo, da lì in poi tutti pagano alla romana. Non può proseguire senza confermare.
- [x] Se il tavolo è già alla romana, l'avviso non compare, e non compaiono «Scegli i tuoi piatti» né «Dividi per un altro numero»; si vede che il tavolo paga alla romana.
- [x] Se nel frattempo qualcuno ha pagato alla romana, chi stava pagando i propri piatti riceve il messaggio del server e torna al tavolo con le opzioni aggiornate (polling di 3 s).

**C. Più quote in un pagamento**
- [x] Chi paga alla romana (o dividi per X) sceglie il numero di quote, da 1 alle persone mancanti; l'importo lo calcola il server (`quote × quota`, e con tutte le quote mancanti l'intero residuo) e il frontend lo mostra soltanto.
- [x] Il pagamento conta come quelle persone (`Payment.people`): le persone mancanti scendono di quel numero.
- [x] Più quote delle persone mancanti, o meno di 1 → 422 con messaggio chiaro.
- [x] Scenario test: 4 coperti, totale 100,00 €; A paga 2 quote alla romana (50,00); restano 2 persone, quota 25,00; B paga 1 quota (25,00), C paga l'ultima (25,00) e il tavolo si chiude. Con 10,00 € e 3 coperti: 2 quote = 6,66, l'ultima 3,34.
- [x] `expected_amount` diverso dall'importo calcolato → 409 «Il conto è cambiato…», come oggi.

**Trasversali**
- [x] ADR che aggiorna l'0003; `docs/domain.md` e `CLAUDE.md` descrivono le nuove regole; OpenAPI e tipi del frontend allineati.
- [x] Ruff, pytest, lint, test e build del frontend verdi; i test esistenti di 0005 restano verdi salvo quelli che verificano proprio il mescolamento dopo la romana (aggiornati alla nuova regola).
- [x] Prova nel browser del percorso cliente su telefono: avviso, più quote, tavolo già alla romana.

## Fuori scope
- Il cameriere alla cassa (vedi design: resta libero).
- Mostrare nel pannello del cameriere che il tavolo è alla romana.
- Tornare indietro dalla romana (annullare un pagamento).
- Dire a chi si riferiscono le quote in più (nomi delle altre persone).

## Vincoli
- Il server è l'unica fonte di quote e chiusura; importi in centesimi.
- Nessuna migration se non serve; se serve, compatibile con il codice precedente (ADR 0002).
- Client vecchi (frontend aperto prima del deploy): devono ricevere errori chiari, non stati incoerenti.
