import { useEffect, useState, type RefObject } from 'react'

const supported = () => typeof IntersectionObserver !== 'undefined'

/** Vero da quando l'elemento arriva vicino allo schermo in poi (subito, se il browser non sa dirlo). */
export function useSeen(ref: RefObject<HTMLElement | null>): boolean {
  const [seen, setSeen] = useState(() => !supported())
  useEffect(() => {
    const node = ref.current
    if (seen || !node) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setSeen(true)
      },
      // Lo scorrimento è del contenitore, non della finestra: senza `root` il margine non varrebbe.
      { root: node.closest('.scroll'), rootMargin: '300px' },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [ref, seen])
  return seen
}
