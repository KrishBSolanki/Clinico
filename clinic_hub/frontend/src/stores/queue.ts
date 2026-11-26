import { defineStore } from 'pinia'
import { get, M, post } from '@/api/client'

export interface QueueToken {
  name: string
  appointment: string
  patient: string
  patient_name: string
  practitioner: string
  token_number: number
  state: 'Waiting' | 'Called' | 'In Room' | 'Done' | 'Skipped'
  called_at?: string
  room?: string
  branch?: string
  priority?: number
}

export const useQueue = defineStore('queue', {
  state: () => ({ tokens: [] as QueueToken[], loading: false }),
  getters: {
    columns: (s) => ({
      Waiting: s.tokens.filter((t) => t.state === 'Waiting'),
      Called: s.tokens.filter((t) => t.state === 'Called'),
      'In Room': s.tokens.filter((t) => t.state === 'In Room'),
      Done: s.tokens.filter((t) => t.state === 'Done' || t.state === 'Skipped'),
    }),
  },
  actions: {
    async fetch(branch?: string) {
      this.loading = true
      try {
        this.tokens = await get<QueueToken[]>(M.appt('get_queue'), { branch: branch || undefined })
      } finally {
        this.loading = false
      }
    },
    async setState(token: string, state: QueueToken['state']) {
      const t = this.tokens.find((x) => x.name === token)
      const prev = t?.state
      if (t) t.state = state // optimistic: queue states are low-risk
      try {
        await post(M.appt('set_queue_state'), { token, state })
      } catch (e) {
        if (t && prev) t.state = prev
        throw e
      }
    },
  },
})
