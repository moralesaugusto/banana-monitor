import { useSyncExternalStore } from 'react'

const QUERY = '(max-width: 767px)' // below Tailwind's md, where the sidebar becomes a menu

function subscribe(changed: () => void) {
  const query = window.matchMedia?.(QUERY)
  query?.addEventListener('change', changed)
  return () => query?.removeEventListener('change', changed)
}

/** Whether the screen is as narrow as a phone's, for what CSS alone cannot lay out. */
export function useNarrow(): boolean {
  return useSyncExternalStore(subscribe, () => window.matchMedia?.(QUERY).matches ?? false)
}
