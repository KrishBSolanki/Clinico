import { defineStore } from 'pinia'
import { ApiError } from '@/api/client'
import { t } from '@/i18n'

export interface Toast {
  id: number
  kind: 'info' | 'success' | 'warning' | 'danger'
  text: string
}

const FRIENDLY: Record<string, string> = {
  SLOT_CONFLICT: 'That time was just taken. Pick another slot.',
  STALE_DOCUMENT: 'Someone else changed this record. It has been reloaded.',
  PERMISSION_DENIED: 'You do not have permission to do that.',
  NETWORK: 'Network error. Check your connection.',
  RATE_LIMITED: 'Too many attempts. Please wait a moment.',
}

let seq = 0

export const useToast = defineStore('toast', {
  state: () => ({ items: [] as Toast[] }),
  actions: {
    push(text: string, kind: Toast['kind'] = 'info', ms = 4500) {
      const id = ++seq
      this.items.push({ id, kind, text })
      if (ms > 0) setTimeout(() => this.dismiss(id), ms)
      return id
    },
    success(text: string) {
      return this.push(text, 'success')
    },
    error(err: unknown) {
      if (err instanceof ApiError) {
        const friendly = FRIENDLY[err.code]
        const text = friendly && (!err.message || err.code !== 'VALIDATION') ? t(friendly) : err.message
        return this.push(text || t('Something went wrong'), 'danger', 7000)
      }
      return this.push(err instanceof Error ? err.message : t('Something went wrong'), 'danger', 7000)
    },
    dismiss(id: number) {
      this.items = this.items.filter((x) => x.id !== id)
    },
  },
})
