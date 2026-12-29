/** Chiavi di React Query del pannello: dopo una scrittura su piatti o categorie si invalidano entrambe. */
export const MENU_KEY = ['admin', 'menu'] as const
export const CATEGORIES_KEY = ['admin', 'categories'] as const
/** Tavoli e sale: ogni scrittura può cambiare entrambi (conteggi, nomi, ordine). */
export const TABLES_KEY = ['admin', 'tables'] as const
export const ROOMS_KEY = ['admin', 'rooms'] as const
