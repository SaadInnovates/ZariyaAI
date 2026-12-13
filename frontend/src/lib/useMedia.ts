import { useEffect, useState } from 'react'

/** True while the media query matches (false where matchMedia is missing, as in tests). Re-renders on change. */
export function useMedia(query: string): boolean {
  const get = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(query).matches
  const [on, setOn] = useState(get)
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const m = window.matchMedia(query)
    const f = () => setOn(m.matches)
    f()
    m.addEventListener('change', f)
    return () => m.removeEventListener('change', f)
  }, [query])
  return on
}

/** Below 640 px (the phone layout of the brief). */
export const usePhone = () => useMedia('(max-width: 639.98px)')
