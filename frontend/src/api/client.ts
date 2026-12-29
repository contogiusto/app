/**
 * Client tipizzato dell'API. I tipi arrivano da `schema.d.ts`, generato dall'OpenAPI del
 * backend (`npm run api:types`): se l'API cambia e i tipi no, la CI lo segnala.
 */

import type { components } from './schema'

type Schemas = components['schemas']

export type TokenResponse = Schemas['TokenResponse']
export type UserOut = Schemas['UserOut']
export type MenuItemOut = Schemas['MenuItemOut']
export type MenuCategoryOut = Schemas['MenuCategoryOut']
export type PublicTable = Schemas['PublicTableOut']
export type PublicSession = Schemas['PublicSessionOut']
export type PaymentIn = Schemas['PaymentIn']
export type PaymentOut = Schemas['PaymentOut']
export type PaidItem = Schemas['PaidItemOut']
export type CashierPaymentIn = Schemas['CashierPaymentIn']
export type Quote = Schemas['QuoteOut']
export type PaymentMode = Schemas['PaymentOut']['mode']
/** Modalità del tavolo (deprecata): solo queste due. */
type TableMode = Schemas['ModeIn']['payment_mode']
export type UserRole = Schemas['UserRole']
export type StaffTable = Schemas['TableOut']
export type Room = Schemas['RoomOut']
export type StaffSession = Schemas['SessionOut']
export type OpenSession = Schemas['OpenSessionOut']
export type OrderItem = Schemas['OrderItemOut']
export type OrderList = Schemas['OrderListOut']
export type PaymentList = Schemas['PaymentListOut']
export type MenuItemIn = Schemas['MenuItemIn']
export type Customer = Schemas['CustomerOut']
export type CustomerAuth = Schemas['CustomerAuthOut']
export type CustomerRegister = Schemas['CustomerRegisterIn']
export type CustomerUpdate = Schemas['CustomerUpdateIn']
export type CustomerPayment = Schemas['CustomerPaymentOut']
export type VisitedRestaurant = Schemas['VisitedRestaurantOut']
export type PublicRestaurant = Schemas['PublicRestaurantOut']
export type Restaurant = Schemas['RestaurantOut']
export type RestaurantIn = Schemas['RestaurantIn']
export type RestaurantPatch = Schemas['RestaurantPatch']
export type StaffUser = Schemas['StaffUserOut']
export type StaffUserIn = Schemas['StaffUserIn']
export type StaffUserPatch = Schemas['StaffUserPatch']
export type Stats = Schemas['StatsOut']
export type Reservation = Schemas['ReservationOut']
export type ReservationCreated = Schemas['ReservationCreatedOut']
export type ReservationIn = Schemas['ReservationIn']
export type ReservationDays = Schemas['ReservationDaysOut']
export type StaffReservation = Schemas['StaffReservationOut']
export type ReservationSummary = Schemas['ReservationSummaryOut']
export type ReservationSettings = Schemas['ReservationSettingsSchema']

/** Errore restituito dall'API (o di rete, con status 0). `message` è già pronto per l'utente. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  headers?: Record<string, string>
  signal?: AbortSignal
  /** Come leggere la risposta: JSON (default) o file binario (es. il QR in SVG). */
  as?: 'json' | 'blob'
}

const BASE_URL = import.meta.env.VITE_API_BASE ?? ''

async function detailOf(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json()
    const detail = (data as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return 'Dati non validi'
  } catch {
    // corpo assente o non JSON (es. errore 500 del server): si usa il messaggio generico
  }
  return `Errore del server (${response.status})`
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, headers = {}, signal, as = 'json' } = options
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      signal,
      headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Connessione assente: riprova tra poco')
  }
  if (!response.ok) throw new ApiError(response.status, await detailOf(response))
  if (response.status === 204) return undefined as T
  return (as === 'blob' ? await response.blob() : await response.json()) as T
}

/**
 * Collegamento con lo stato di login dello staff (lo imposta `AuthProvider`). Sta qui, e non
 * nel contesto React, perché il client è usato anche fuori dai componenti.
 */
type StaffAuthHandlers = {
  /** Token da usare, o null se non c'è o è già scaduto. */
  getToken: () => string | null
  /** Chiamato quando la sessione non vale più (401 o token scaduto): fa il logout. */
  onUnauthorized: () => void
  /** Chiamato se il server dice che la password va cambiata (reimpostata mentre si era collegati). */
  onPasswordChangeRequired?: () => void
}
let staffAuth: StaffAuthHandlers | null = null

export function setStaffAuth(handlers: StaffAuthHandlers | null) {
  staffAuth = handlers
}

const SESSION_EXPIRED = 'Sessione scaduta: accedi di nuovo'
/** Messaggio del server quando la password provvisoria non è ancora stata cambiata. */
const PASSWORD_CHANGE_REQUIRED = 'Devi cambiare la password prima di continuare'

/** Richiesta autenticata: aggiunge il token e, su 401, riporta lo staff al login. */
async function authed<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = staffAuth?.getToken() ?? null
  if (token === null) {
    staffAuth?.onUnauthorized()
    throw new ApiError(401, SESSION_EXPIRED)
  }
  try {
    return await request<T>(path, { ...options, headers: { ...options.headers, ...bearer(token) } })
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) staffAuth?.onUnauthorized()
    if (error instanceof ApiError && error.status === 403 && error.message === PASSWORD_CHANGE_REQUIRED) {
      staffAuth?.onPasswordChangeRequired?.()
    }
    throw error
  }
}

/**
 * Come `StaffAuthHandlers`, per l'account del cliente (lo imposta `AccountProvider`). Il cliente
 * può anche non essere collegato: pagare al tavolo funziona da ospite.
 */
let customerAuth: StaffAuthHandlers | null = null

export function setCustomerAuth(handlers: StaffAuthHandlers | null) {
  customerAuth = handlers
}

/** Richiesta con l'account del cliente: aggiunge il token e, su 401, esegue il logout. */
async function authedCustomer<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = customerAuth?.getToken() ?? null
  if (token === null) {
    customerAuth?.onUnauthorized()
    throw new ApiError(401, SESSION_EXPIRED)
  }
  try {
    return await request<T>(path, { ...options, headers: { ...options.headers, ...bearer(token) } })
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) customerAuth?.onUnauthorized()
    throw error
  }
}

/** Header per le azioni al tavolo: con un cliente collegato il server lega l'azione al suo account. */
const customerHeader = (): Record<string, string> => {
  const token = customerAuth?.getToken() ?? null
  return token === null ? {} : bearer(token)
}

const bearer = (token: string) => ({ Authorization: `Bearer ${token}` })
// Il token del QR viaggia in un header, non nell'URL, per restare fuori dai log di accesso.
const tableToken = (token: string) => ({ 'X-Table-Token': token })
// Stessa regola per il link personale di una prenotazione.
const reservationToken = (token: string) => ({ 'X-Reservation-Token': token })

export const api = {
  /** `restaurant` è lo slug del ristorante dello staff; senza, accede l'admin centrale. */
  login: (username: string, password: string, restaurant?: string) =>
    request<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: restaurant ? { username, password, restaurant } : { username, password },
    }),

  /** Cambio della propria password (chiede quella attuale). */
  changePassword: (currentPassword: string, newPassword: string) =>
    authed<TokenResponse>('/api/auth/change-password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword },
    }),

  /** Pagina pubblica di un ristorante (nome); 404 se non esiste o è disattivato. */
  restaurant: (slug: string) =>
    request<PublicRestaurant>(`/api/public/restaurants/${encodeURIComponent(slug)}`),

  me: (token: string) => request<UserOut>('/api/auth/me', { headers: bearer(token) }),

  menu: () => request<MenuItemOut[]>('/api/menu'),

  /**
   * Percorso staff (cameriere e ristoratore): richieste col token del login corrente.
   * Le scritture di menu e tavoli, e il QR, sono solo per ADMIN (altrimenti 403).
   */
  staff: {
    tables: {
      list: () => authed<StaffTable[]>('/api/tables'),
      /** `roomId` nullo = «Senza sala». */
      create: (number: number, roomId: number | null) =>
        authed<StaffTable>('/api/tables', { method: 'POST', body: { number, room_id: roomId } }),
      /** Tutti i tavoli da `first` a `last`, oppure nessuno se un numero esiste già (409). */
      createMany: (first: number, last: number, roomId: number | null) =>
        authed<StaffTable[]>('/api/tables/bulk', {
          method: 'POST',
          body: { first, last, room_id: roomId },
        }),
      /** Cambia solo la sala: numero, QR e conto aperto restano. */
      move: (tableIds: number[], roomId: number | null) =>
        authed<void>('/api/tables/room', {
          method: 'PUT',
          body: { table_ids: tableIds, room_id: roomId },
        }),
      regenerateQr: (tableId: number) =>
        authed<void>(`/api/tables/${tableId}/qr/regenerate`, { method: 'POST' }),
      /** L'SVG del QR richiede l'header Authorization: un <img src> non lo manda, quindi si
       * scarica come file; per mostrarlo vedi `useQrUrl`. */
      qr: (tableId: number) => authed<Blob>(`/api/tables/${tableId}/qr.svg`, { as: 'blob' }),
    },

    /** Sale del ristorante, anche vuote (scrittura solo ADMIN). La sala di ogni tavolo è già in
     * `tables.list`: al cameriere basta quello. */
    rooms: {
      list: () => authed<Room[]>('/api/rooms'),
      create: (name: string) => authed<Room>('/api/rooms', { method: 'POST', body: { name } }),
      rename: (id: number, name: string) =>
        authed<Room>(`/api/rooms/${id}`, { method: 'PUT', body: { name } }),
      /** I tavoli della sala restano, senza sala. */
      remove: (id: number) => authed<void>(`/api/rooms/${id}`, { method: 'DELETE' }),
      reorder: (ids: number[]) =>
        authed<Room[]>('/api/rooms/order', { method: 'PUT', body: { ids } }),
    },

    /** Prenotazioni del proprio ristorante (ADMIN e WAITER; `saveSettings` solo ADMIN). */
    reservations: {
      summary: () => authed<ReservationSummary>('/api/reservations/summary'),
      list: (scope: 'upcoming' | 'past') =>
        authed<StaffReservation[]>(`/api/reservations?scope=${scope}`),
      confirm: (id: number) =>
        authed<StaffReservation>(`/api/reservations/${id}/confirm`, { method: 'POST' }),
      /** Rifiuta una richiesta in attesa. */
      reject: (id: number, reason: string) =>
        authed<StaffReservation>(`/api/reservations/${id}/reject`, { method: 'POST', body: { reason } }),
      /** Disdice una prenotazione già confermata. */
      revoke: (id: number, reason: string) =>
        authed<StaffReservation>(`/api/reservations/${id}/revoke`, { method: 'POST', body: { reason } }),
      settings: () => authed<ReservationSettings>('/api/reservations/settings'),
      saveSettings: (data: ReservationSettings) =>
        authed<ReservationSettings>('/api/reservations/settings', { method: 'PUT', body: data }),
    },

    /** Statistiche del ristorante (solo ADMIN): `from`/`to` sono date AAAA-MM-GG incluse. */
    stats: {
      get: (from: string, to: string) =>
        authed<Stats>(`/api/stats?${new URLSearchParams({ from, to })}`),
      csv: (from: string, to: string) =>
        authed<Blob>(`/api/stats/export.csv?${new URLSearchParams({ from, to })}`, { as: 'blob' }),
    },

    sessions: {
      open: (tableId: number, coperti: number) =>
        authed<StaffSession>('/api/sessions', {
          method: 'POST',
          body: { table_id: tableId, coperti },
        }),
      /** Tutte le sessioni aperte con importi e contanti da confermare, in una sola richiesta. */
      listOpen: () => authed<OpenSession[]>('/api/sessions/open'),
      get: (sessionId: number) => authed<StaffSession>(`/api/sessions/${sessionId}`),
      setMode: (sessionId: number, paymentMode: TableMode) =>
        authed<StaffSession>(`/api/sessions/${sessionId}/mode`, {
          method: 'PUT',
          body: { payment_mode: paymentMode },
        }),
      close: (sessionId: number) =>
        authed<StaffSession>(`/api/sessions/${sessionId}/close`, { method: 'POST' }),
    },

    orders: {
      list: (sessionId: number) => authed<OrderList>(`/api/sessions/${sessionId}/orders`),
      add: (sessionId: number, menuItemId: number, quantity: number) =>
        authed<OrderItem>(`/api/sessions/${sessionId}/orders`, {
          method: 'POST',
          body: { menu_item_id: menuItemId, quantity },
        }),
      remove: (sessionId: number, itemId: number) =>
        authed<void>(`/api/sessions/${sessionId}/orders/${itemId}`, { method: 'DELETE' }),
    },

    payments: {
      list: (sessionId: number) => authed<PaymentList>(`/api/sessions/${sessionId}/payments`),
      create: (sessionId: number, payment: PaymentIn) =>
        authed<PaymentOut>(`/api/sessions/${sessionId}/payments`, {
          method: 'POST',
          body: payment,
        }),
      /** Il cameriere registra chi ha pagato alla cassa (piatti o importo): nasce già confermato. */
      recordCashier: (sessionId: number, payment: CashierPaymentIn) =>
        authed<PaymentOut>(`/api/sessions/${sessionId}/cashier-payments`, {
          method: 'POST',
          body: payment,
        }),
      confirmCash: (paymentId: number) =>
        authed<PaymentOut>(`/api/payments/${paymentId}/confirm`, { method: 'PUT' }),
    },

    /** Utenti del proprio ristorante (solo ADMIN). */
    users: {
      list: () => authed<StaffUser[]>('/api/users'),
      create: (data: StaffUserIn) => authed<StaffUser>('/api/users', { method: 'POST', body: data }),
      update: (userId: number, data: StaffUserPatch) =>
        authed<StaffUser>(`/api/users/${userId}`, { method: 'PATCH', body: data }),
      resetPassword: (userId: number, password: string) =>
        authed<void>(`/api/users/${userId}/reset-password`, { method: 'POST', body: { password } }),
      remove: (userId: number) => authed<void>(`/api/users/${userId}`, { method: 'DELETE' }),
    },

    /** Admin centrale (SUPERADMIN): ristoranti e utenti dei ristoranti. */
    platform: {
      restaurants: () => authed<Restaurant[]>('/api/platform/restaurants'),
      createRestaurant: (data: RestaurantIn) =>
        authed<Restaurant>('/api/platform/restaurants', { method: 'POST', body: data }),
      updateRestaurant: (id: number, data: RestaurantPatch) =>
        authed<Restaurant>(`/api/platform/restaurants/${id}`, { method: 'PATCH', body: data }),
      users: (restaurantId: number) =>
        authed<StaffUser[]>(`/api/platform/restaurants/${restaurantId}/users`),
      createUser: (restaurantId: number, data: StaffUserIn) =>
        authed<StaffUser>(`/api/platform/restaurants/${restaurantId}/users`, {
          method: 'POST',
          body: data,
        }),
      updateUser: (restaurantId: number, userId: number, data: StaffUserPatch) =>
        authed<StaffUser>(`/api/platform/restaurants/${restaurantId}/users/${userId}`, {
          method: 'PATCH',
          body: data,
        }),
      resetUserPassword: (restaurantId: number, userId: number, password: string) =>
        authed<void>(`/api/platform/restaurants/${restaurantId}/users/${userId}/reset-password`, {
          method: 'POST',
          body: { password },
        }),
      removeUser: (restaurantId: number, userId: number) =>
        authed<void>(`/api/platform/restaurants/${restaurantId}/users/${userId}`, {
          method: 'DELETE',
        }),
    },

    menu: {
      /** Solo i piatti disponibili: per la comanda del cameriere (ADMIN e WAITER). */
      available: () => authed<MenuItemOut[]>('/api/menu'),
      all: () => authed<MenuItemOut[]>('/api/menu/all'),
      create: (item: MenuItemIn) =>
        authed<MenuItemOut>('/api/menu', { method: 'POST', body: item }),
      update: (itemId: number, item: MenuItemIn) =>
        authed<MenuItemOut>(`/api/menu/${itemId}`, { method: 'PUT', body: item }),
      remove: (itemId: number) => authed<void>(`/api/menu/${itemId}`, { method: 'DELETE' }),
      /** Categorie del ristorante nell'ordine scelto (lettura staff, scrittura solo ADMIN). */
      categories: {
        list: () => authed<MenuCategoryOut[]>('/api/menu/categories'),
        create: (name: string) =>
          authed<MenuCategoryOut>('/api/menu/categories', { method: 'POST', body: { name } }),
        rename: (categoryId: number, name: string) =>
          authed<MenuCategoryOut>(`/api/menu/categories/${categoryId}`, { method: 'PUT', body: { name } }),
        remove: (categoryId: number) =>
          authed<void>(`/api/menu/categories/${categoryId}`, { method: 'DELETE' }),
        reorder: (ids: number[]) =>
          authed<MenuCategoryOut[]>('/api/menu/categories/order', { method: 'PUT', body: { ids } }),
      },
    },
  },

  /** Account del cliente: serve per lo storico dei pagamenti e per non riscrivere i propri dati. */
  /** Prenotazioni del cliente, anche ospite: `token` è quello del link personale. */
  reservations: {
    days: (slug: string) =>
      request<ReservationDays>(`/api/public/restaurants/${encodeURIComponent(slug)}/reservations/days`),
    times: (slug: string, date: string) =>
      request<{ times: string[] }>(
        `/api/public/restaurants/${encodeURIComponent(slug)}/reservations/times?${new URLSearchParams({ date })}`,
      ),
    create: (slug: string, data: ReservationIn) =>
      request<ReservationCreated>(`/api/public/restaurants/${encodeURIComponent(slug)}/reservations`, {
        method: 'POST',
        body: data,
        headers: customerHeader(),
      }),
    get: (token: string) =>
      request<Reservation>('/api/public/reservation', { headers: reservationToken(token) }),
    cancel: (token: string) =>
      request<Reservation>('/api/public/reservation/cancel', {
        method: 'POST',
        headers: reservationToken(token),
      }),
    removeNote: (token: string) =>
      request<Reservation>('/api/public/reservation/note', {
        method: 'DELETE',
        headers: reservationToken(token),
      }),
  },

  customer: {
    register: (data: CustomerRegister) =>
      request<CustomerAuth>('/api/customer/auth/register', { method: 'POST', body: data }),
    login: (email: string, password: string) =>
      request<CustomerAuth>('/api/customer/auth/login', {
        method: 'POST',
        body: { email, password },
      }),
    me: () => authedCustomer<Customer>('/api/customer/me'),
    update: (data: CustomerUpdate) =>
      authedCustomer<Customer>('/api/customer/me', { method: 'PUT', body: data }),
    /** Elimina l'account e i dati personali (i pagamenti restano, anonimi). Chiede la password. */
    remove: (password: string) =>
      authedCustomer<void>('/api/customer/me', { method: 'DELETE', body: { password } }),
    /** Con `restaurant` (slug) solo i pagamenti di quel ristorante. */
    payments: (restaurant?: string) =>
      authedCustomer<CustomerPayment[]>(
        restaurant
          ? `/api/customer/payments?restaurant=${encodeURIComponent(restaurant)}`
          : '/api/customer/payments',
      ),
    /** I ristoranti dove il cliente ha pagato, dall'ultimo visitato. */
    restaurants: () => authedCustomer<VisitedRestaurant[]>('/api/customer/restaurants'),
    /** Le prenotazioni fatte con l'account, in tutti i ristoranti. */
    reservations: () => authedCustomer<Reservation[]>('/api/customer/reservations'),
    cancelReservation: (id: number) =>
      authedCustomer<Reservation>(`/api/customer/reservations/${id}/cancel`, { method: 'POST' }),
    removeReservationNote: (id: number) =>
      authedCustomer<Reservation>(`/api/customer/reservations/${id}/note`, { method: 'DELETE' }),
    /** Cambio della propria password (chiede quella attuale); dà un token nuovo. */
    changePassword: (currentPassword: string, newPassword: string) =>
      authedCustomer<CustomerAuth>('/api/customer/me/password', {
        method: 'POST',
        body: { current_password: currentPassword, new_password: newPassword },
      }),
    /** Spedisce il link di recupero password: la risposta è la stessa per ogni email. */
    requestPasswordReset: (email: string) =>
      request<{ detail: string }>('/api/customer/auth/password-reset/request', {
        method: 'POST',
        body: { email },
      }),
    confirmPasswordReset: (token: string, password: string) =>
      request<void>('/api/customer/auth/password-reset/confirm', {
        method: 'POST',
        body: { token, password },
      }),
  },

  /** Percorso cliente: si accede col tavolo e il token del QR, senza account. */
  table: {
    view: (tableId: number, token: string, signal?: AbortSignal) =>
      request<PublicTable>(`/api/public/tables/${tableId}`, {
        headers: tableToken(token),
        signal,
      }),

    /** Quanto pagherebbe ora chi sceglie `mode` per `shares` quote (lo calcola il server: il frontend non rifà i conti). */
    quote: (
      tableId: number,
      token: string,
      mode: 'ROMANA' | 'SPLIT',
      parts?: number,
      shares?: number,
      signal?: AbortSignal,
    ) => {
      const query = new URLSearchParams({ mode })
      if (parts !== undefined) query.set('parts', String(parts))
      if (shares !== undefined) query.set('shares', String(shares))
      return request<Quote>(`/api/public/tables/${tableId}/quote?${query}`, {
        headers: tableToken(token),
        signal,
      })
    },

    /** Con un cliente collegato il pagamento finisce nel suo storico; senza, si paga da ospite. */
    pay: (tableId: number, token: string, payment: PaymentIn) =>
      request<PaymentOut>(`/api/public/tables/${tableId}/payments`, {
        method: 'POST',
        headers: { ...tableToken(token), ...customerHeader() },
        body: payment,
      }),
  },
}
