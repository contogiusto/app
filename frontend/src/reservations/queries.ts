import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api } from '../api/client'

const LIST_POLL_MS = 10_000
/** Contatore nella barra e pagine del cliente: una risposta può aspettare mezzo minuto. */
export const SLOW_POLL_MS = 30_000

type Polled = { state: { error: Error | null } }
/** Con un 4xx il problema non passa da solo: inutile continuare a chiedere. */
export const pollEvery = (ms: number) => (query: Polled) => {
  const error = query.state.error
  return error instanceof ApiError && error.status >= 400 && error.status < 500 ? false : ms
}

export const useReservationSummary = () =>
  useQuery({
    queryKey: ['reservations', 'summary'],
    queryFn: api.staff.reservations.summary,
    refetchInterval: pollEvery(SLOW_POLL_MS),
  })

export const useStaffReservations = (scope: 'upcoming' | 'past') =>
  useQuery({
    queryKey: ['reservations', 'list', scope],
    queryFn: () => api.staff.reservations.list(scope),
    refetchInterval: pollEvery(LIST_POLL_MS),
  })

export const useReservationSettings = () =>
  useQuery({ queryKey: ['reservations', 'settings'], queryFn: api.staff.reservations.settings })

export function useRefreshReservations() {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: ['reservations'] })
}
