/** Etichetta ogni `every` colonne, più l'ultima se non è troppo vicina alla precedente. */
export function showLabel(i: number, total: number, every: number): boolean {
  if (i % every === 0) return true
  return i === total - 1 && i % every >= Math.ceil(every / 2)
}
