import { useQueryClient } from '@tanstack/react-query'
import { api, type Room } from '../api/client'
import { tableCount } from '../staff/rooms'
import { ROOMS_KEY } from './keys'
import { NamedListDialog } from './NamedListDialog'

/** Gestione delle sale: nuova, rinomina, sposta su/giù, elimina (i tavoli restano, senza sala). */
export function RoomsDialog({
  rooms,
  refresh,
  onClose,
}: {
  rooms: Room[]
  refresh: () => Promise<unknown>
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  return (
    <NamedListDialog
      title="Sale del ristorante"
      newLabel="Nuova sala"
      placeholder="Es. Terrazza"
      listLabel="Sale"
      emptyText="Ancora nessuna sala: aggiungi gli ambienti del locale (Interno, Terrazza, Primo piano…) e poi sposta i tavoli in ognuno. Se il locale è piccolo puoi farne a meno."
      footnote={rooms.length > 0 ? 'I camerieri vedono le sale in questo ordine.' : undefined}
      items={rooms}
      describe={(r) => tableCount(r.table_count)}
      confirmRemove={(r) =>
        r.table_count > 0
          ? `Eliminare la sala «${r.name}»? ${
              r.table_count === 1 ? 'Il suo tavolo resterà' : `I suoi ${r.table_count} tavoli resteranno`
            } in «Senza sala», con QR e conti aperti.`
          : undefined
      }
      onCreate={(name) => api.staff.rooms.create(name)}
      onRename={(id, name) => api.staff.rooms.rename(id, name)}
      onRemove={(id) => api.staff.rooms.remove(id)}
      onReorder={async (ids) => queryClient.setQueryData(ROOMS_KEY, await api.staff.rooms.reorder(ids))}
      refresh={refresh}
      onClose={onClose}
    />
  )
}
