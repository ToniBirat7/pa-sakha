import { useEffect } from 'react'

/** A sheet or dialog gives focus back to what opened it when it closes, so a keyboard or
 * screen reader user is not left at the top of the page. */
export function useReturnFocus(): void {
  useEffect(() => {
    const from = document.activeElement
    return () => {
      if (from instanceof HTMLElement && from.isConnected) from.focus()
    }
  }, [])
}
