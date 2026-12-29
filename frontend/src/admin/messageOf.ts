import { ApiError } from '../api/client'

/** Testo per l'utente di un errore: quello dell'API è già pronto. */
export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova'
