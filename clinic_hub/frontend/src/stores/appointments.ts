import { defineStore } from 'pinia'
import { ApiError, get, M, post } from '@/api/client'

export interface Appointment {
  name: string
  patient: string
  patient_name: string
  practitioner: string
  practitioner_name: string
  service?: string
  room?: string
  branch?: string
  appointment_date: string
  start_time: string
  end_time?: string
  duration?: number
  status: string
  mode?: string
  token_number?: number
  sales_invoice?: string
  invoice_status?: string
  outstanding_amount?: number
  is_follow_up?: number
  fee_amount?: number
  modified: string
  allowed_actions?: string[]
}

export interface Practitioner {
  name: string
  practitioner_name: string
  department?: string
  calendar_color?: string
}

export function toMinutes(time: string): number {
  const [h, m] = time.split(':').map(Number)
  return h * 60 + (m || 0)
}

export function fmtTime(time: string): string {
  return (time || '').slice(0, 5)
}

export function addDays(date: string, days: number): string {
  const d = new Date(date + 'T00:00:00')
  d.setDate(d.getDate() + days)
  return localISO(d)
}

export function localISO(d: Date = new Date()): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export const useAppointments = defineStore('appointments', {
  state: () => ({
    date: localISO(),
    view: 'day' as 'day' | 'week' | 'list',
    practitioner: '' as string,
    items: [] as Appointment[],
    practitioners: [] as Practitioner[],
    loading: false,
    error: null as string | null,
  }),
  getters: {
    range(state): [string, string] {
      if (state.view === 'week') {
        const d = new Date(state.date + 'T00:00:00')
        const monday = addDays(state.date, -((d.getDay() + 6) % 7))
        return [monday, addDays(monday, 6)]
      }
      return [state.date, state.date]
    },
    byPractitioner(state): Record<string, Appointment[]> {
      const out: Record<string, Appointment[]> = {}
      for (const a of state.items) (out[a.practitioner] ||= []).push(a)
      return out
    },
  },
  actions: {
    async fetch(branch?: string) {
      this.loading = true
      this.error = null
      try {
        const [from, to] = this.range
        const res = await get<{ appointments: Appointment[]; practitioners: Practitioner[] }>(M.appt('calendar'), {
          from_date: from,
          to_date: to,
          practitioner: this.practitioner || undefined,
          branch: branch || undefined,
        })
        this.items = res.appointments
        this.practitioners = res.practitioners
      } catch (e) {
        this.error = e instanceof Error ? e.message : String(e)
      } finally {
        this.loading = false
      }
    },
    /** Optimistic move; rolls back and refetches when the server rejects (conflict or stale). */
    async reschedule(name: string, date: string, time: string, practitioner?: string) {
      const idx = this.items.findIndex((a) => a.name === name)
      if (idx < 0) return
      const before = { ...this.items[idx] }
      this.items[idx] = {
        ...before,
        appointment_date: date,
        start_time: time + ':00',
        practitioner: practitioner || before.practitioner,
      }
      try {
        const updated = await post<Appointment>(M.appt('reschedule'), {
          name,
          appointment_date: date,
          start_time: time,
          modified: before.modified,
          practitioner: practitioner && practitioner !== before.practitioner ? practitioner : undefined,
        })
        this.items[idx] = { ...this.items[idx], ...updated }
      } catch (e) {
        this.items[idx] = before
        if (e instanceof ApiError && (e.code === 'STALE_DOCUMENT' || e.code === 'SLOT_CONFLICT')) await this.fetch()
        throw e
      }
    },
    async act(name: string, action: string, reason?: string) {
      const current = this.items.find((a) => a.name === name)
      const updated = await post<Appointment>(M.appt('transition'), {
        name,
        action,
        reason,
        modified: current?.modified,
      })
      this.upsert(updated)
      return updated
    },
    upsert(appt: Appointment) {
      const idx = this.items.findIndex((a) => a.name === appt.name)
      if (idx >= 0) this.items[idx] = { ...this.items[idx], ...appt }
      else this.items.push(appt)
    },
  },
})
