// Realtime via Frappe's socket.io server. Events carry IDs only; listeners refetch.
import { io, type Socket } from 'socket.io-client'

let socket: Socket | null = null
const handlers = new Map<string, Set<(data: any) => void>>()

export function socketUrl(siteName: string, port: number | null | undefined, loc: Location = window.location): string {
  // Dev server proxies /socket.io; production nginx serves it on the same origin.
  if (import.meta.env.DEV || !loc.port || !port) return `${loc.protocol}//${loc.host}/${siteName}`
  return `${loc.protocol}//${loc.hostname}:${port}/${siteName}`
}

export function connect(siteName: string, port?: number | null): void {
  if (socket || !siteName) return
  socket = io(socketUrl(siteName, port), {
    withCredentials: true,
    reconnectionDelayMax: 10000,
    transports: ['websocket', 'polling'],
  })
  for (const [event, set] of handlers) for (const h of set) socket.on(event, h)
}

export function on(event: string, handler: (data: any) => void): () => void {
  if (!handlers.has(event)) handlers.set(event, new Set())
  handlers.get(event)!.add(handler)
  socket?.on(event, handler)
  return () => {
    handlers.get(event)?.delete(handler)
    socket?.off(event, handler)
  }
}

export function disconnect(): void {
  socket?.disconnect()
  socket = null
}
