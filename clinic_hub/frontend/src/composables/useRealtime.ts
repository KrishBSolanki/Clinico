import { onBeforeUnmount } from 'vue'
import { on } from '@/realtime/socket'

/** Subscribe for the component's lifetime. Handlers should refetch, not trust payload state. */
export function useRealtime(event: string, handler: (data: any) => void): void {
  let timer: ReturnType<typeof setTimeout> | undefined
  // coalesce bursts (e.g. bulk check-ins) into one refetch
  const off = on(event, (data) => {
    clearTimeout(timer)
    timer = setTimeout(() => handler(data), 250)
  })
  onBeforeUnmount(() => {
    clearTimeout(timer)
    off()
  })
}

/** Global keyboard shortcuts, ignored while typing in a field. */
export function useShortcuts(map: Record<string, (e: KeyboardEvent) => void>): void {
  const listener = (e: KeyboardEvent) => {
    const target = e.target as HTMLElement | null
    const typing = !!target && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
    const key = [e.ctrlKey || e.metaKey ? 'mod' : '', e.altKey ? 'alt' : '', e.key.toLowerCase()]
      .filter(Boolean)
      .join('+')
    const fn = map[key]
    if (fn && (!typing || key.startsWith('mod+'))) {
      e.preventDefault()
      fn(e)
    }
  }
  window.addEventListener('keydown', listener)
  onBeforeUnmount(() => window.removeEventListener('keydown', listener))
}
