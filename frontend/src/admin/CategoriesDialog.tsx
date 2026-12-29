import { useQueryClient } from '@tanstack/react-query'
import { api, type MenuCategoryOut } from '../api/client'
import { CategoryDot } from '../ui/primitives'
import { CATEGORIES_KEY, MENU_KEY } from './keys'
import { dishCount } from './menuSections'
import { NamedListDialog } from './NamedListDialog'

/**
 * Gestione delle categorie: nuova, rinomina, sposta su/giù, elimina (solo se vuota). Rinominare
 * sposta con sé i piatti (lo fa il server), quindi dopo ogni scrittura si ricaricano anche i piatti.
 */
export function CategoriesDialog({ categories, onClose }: { categories: MenuCategoryOut[]; onClose: () => void }) {
  const queryClient = useQueryClient()
  return (
    <NamedListDialog
      title="Categorie del menù"
      newLabel="Nuova categoria"
      placeholder="Es. Antipasti"
      listLabel="Categorie"
      emptyText="Ancora nessuna categoria: aggiungi quelle del tuo menù (Antipasti, Primi, Bevande…) e le ritroverai nella tendina quando crei un piatto."
      footnote={
        categories.some((c) => c.item_count > 0)
          ? 'Si eliminano solo le categorie senza piatti. Rinominando una categoria i suoi piatti la seguono.'
          : undefined
      }
      items={categories}
      lead={(c) => <CategoryDot category={c.name} size={9} />}
      describe={(c) => dishCount(c.item_count)}
      cannotRemove={(c) => (c.item_count > 0 ? 'Ha dei piatti: spostali o eliminali prima' : undefined)}
      onCreate={(name) => api.staff.menu.categories.create(name)}
      onRename={(id, name) => api.staff.menu.categories.rename(id, name)}
      onRemove={(id) => api.staff.menu.categories.remove(id)}
      onReorder={async (ids) => queryClient.setQueryData(CATEGORIES_KEY, await api.staff.menu.categories.reorder(ids))}
      refresh={() =>
        Promise.all([
          queryClient.invalidateQueries({ queryKey: CATEGORIES_KEY }),
          queryClient.invalidateQueries({ queryKey: MENU_KEY }),
        ])
      }
      onClose={onClose}
    />
  )
}
