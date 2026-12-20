# ADR 0006 — Statistiche sui clienti solo aggregate, con soglia minima

**Stato:** accettata (2026-12-19), con il design [0010](../design/0010-statistiche-ristoratore.md).

## Contesto
Con l'intent [0010](../intents/0010-statistiche-ristoratore.md) il ristoratore vede le statistiche del suo locale, compreso un quadro dei clienti registrati che ci hanno pagato. L'informativa dice che il ristorante riceve i dati dei pagamenti fatti ai suoi tavoli per i propri conti. Un'analisi **per persona** (frequenza, spesa, preferenze di un cliente) sarebbe profilazione: un trattamento nuovo, con un'altra base giuridica (di solito il consenso esplicito e revocabile) e con obblighi di informativa e di revoca che oggi non abbiamo. Anche un dato aggregato su un gruppo piccolissimo (la spesa media di "tutti i clienti di Lodi", che sono uno) identifica una persona.

## Decisione
1. Le statistiche dello staff sui clienti sono **solo aggregate**: nessun endpoint, CSV o schermata per lo staff espone id, nome, email, nome indicato al tavolo o altre caratteristiche di un singolo cliente insieme ai suoi dati di spesa o di frequenza.
2. **Soglia minima K = 5**, applicata a ogni gruppo mostrato:
   - se i clienti registrati del periodo sono meno di K, si mostra solo il **numero** dei pagamenti da account e da ospite: nessun importo (con un cliente solo l'incassato da account sarebbe la sua spesa, e quello da ospite la darebbe per differenza dal totale), nessuna media, nessuna ripartizione;
   - le città con meno di K clienti e quelle non indicate confluiscono in «Altre o non indicate», che a sua volta si mostra solo se arriva a K;
   - «nuovi» e «di ritorno» si mostrano solo se **entrambi** arrivano a K (l'uno è il complemento dell'altro).
3. Le statistiche si calcolano a richiesta dai dati esistenti; non si salvano profili né aggregati per cliente.
4. Una futura vista per persona richiede un intent e un ADR nuovi, con consenso esplicito per ristorante, revoca e aggiornamento dell'informativa.

## Conseguenze
- L'informativa cita le statistiche aggregate e anonime, senza consenso nuovo.
- Ogni nuova statistica sui clienti deve rispettare la soglia, e i test controllano che JSON e CSV non contengano dati personali dei clienti di prova.
- Il ristoratore non può fare marketing mirato dall'app: è una scelta, non una mancanza.
- La soglia riduce la precisione nei locali piccoli o nei periodi brevi (molte voci accorpate o nascoste).
- **Rischio residuo accettato**: confrontando due periodi che si sovrappongono e differiscono di un solo cliente (spesa media × numero di clienti) si può risalire alla spesa di quel cliente nel giorno di differenza. Nessuna soglia sui singoli periodi lo impedisce; servirebbe aggiungere rumore ai numeri, sproporzionato per un ristorante che vede comunque i pagamenti ai propri tavoli per i suoi conti. Se in futuro le statistiche si estendono (per esempio a più ristoranti o a terzi), questa scelta va rivista.
