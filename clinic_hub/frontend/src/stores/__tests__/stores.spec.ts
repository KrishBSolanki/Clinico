import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ApiError, parseServerMessages, setCsrfToken, toApiError } from '@/api/client'
import { setOverrides, setTranslations, t } from '@/i18n'
import { addDays, useAppointments } from '../appointments'
import { useQueue } from '../queue'
import { readEmbeddedBoot } from '../session'
import { useUI } from '../ui'
import { useToast } from '../toast'

function mockFetch(handler: (url: string, init?: RequestInit) => { status?: number; body: unknown }) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const { status = 200, body } = handler(url, init)
    return { ok: status < 400, status, json: async () => body } as Response
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.unstubAllGlobals()
  setOverrides({})
  setTranslations({})
})

describe('api client', () => {
  it('maps Frappe exceptions to stable codes', () => {
    const err = toApiError(409, {
      exc_type: 'SlotConflictError',
      _server_messages: JSON.stringify([JSON.stringify({ message: 'Taken' })]),
    })
    expect(err.code).toBe('SLOT_CONFLICT')
    expect(err.message).toBe('Taken')
    expect(toApiError(403, {}).code).toBe('PERMISSION_DENIED')
    expect(toApiError(417, { exc_type: 'StaleDocumentError' }).code).toBe('STALE_DOCUMENT')
    expect(parseServerMessages('not json')).toEqual([])
  })
  it('sends the CSRF token on POST and ignores template placeholders', async () => {
    const fetch = mockFetch(() => ({ body: { message: { ok: true } } }))
    const { post } = await import('@/api/client')
    setCsrfToken('{{ csrf_token }}')
    await post('x.y')
    expect((fetch.mock.calls[0][1]!.headers as Record<string, string>)['X-Frappe-CSRF-Token']).toBeUndefined()
    setCsrfToken('abc123')
    await post('x.y', { a: 1 })
    expect((fetch.mock.calls[1][1]!.headers as Record<string, string>)['X-Frappe-CSRF-Token']).toBe('abc123')
  })
})

describe('i18n', () => {
  it('applies label overrides before translations', () => {
    setTranslations({ Patients: 'Patienten' })
    expect(t('Patients')).toBe('Patienten')
    setOverrides({ Patient: 'Client' })
    expect(t('New Patient')).toBe('New Client')
    expect(t('Token {0}', 7)).toBe('Token 7')
  })
})

describe('session', () => {
  it('reads embedded boot and ignores un-rendered Jinja', () => {
    document.body.innerHTML = '<script type="application/json" id="clinic-boot">{{ boot | tojson }}</script>'
    expect(readEmbeddedBoot()).toBeNull()
    document.body.innerHTML = '<script type="application/json" id="clinic-boot">{"user":"a@b.c","roles":[]}</script>'
    expect(readEmbeddedBoot()?.user).toBe('a@b.c')
  })
})

describe('ui store', () => {
  it('falls back to bundled tokens when config fails to load', async () => {
    mockFetch(() => ({ status: 500, body: { exc_type: 'Exception' } }))
    const ui = useUI()
    await ui.load()
    expect(ui.config.fallback).toBe(true)
    expect(document.documentElement.style.getPropertyValue('--c-primary')).toBe('15 107 99')
  })
  it('applies server config (hot update path)', async () => {
    const ui = useUI()
    const cfg = JSON.parse(JSON.stringify(ui.config))
    cfg.fallback = false
    cfg.tokens.light.primary = '#123456'
    cfg.user.color_mode = 'light'
    cfg.hidden.menu = ['lab']
    mockFetch(() => ({ body: { message: cfg } }))
    await ui.load()
    expect(document.documentElement.style.getPropertyValue('--c-primary')).toBe('18 52 86')
    expect(ui.isHidden('menu', 'lab')).toBe(true)
  })
})

describe('appointments store', () => {
  it('computes week ranges', () => {
    const s = useAppointments()
    s.date = '2026-11-26' // Thursday
    s.view = 'week'
    expect(s.range).toEqual(['2026-11-23', '2026-11-29'])
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  })
  it('rolls back an optimistic reschedule on conflict and refetches', async () => {
    const s = useAppointments()
    s.items = [
      {
        name: 'A1',
        patient: 'P',
        patient_name: 'P',
        practitioner: 'D',
        practitioner_name: 'D',
        appointment_date: '2026-11-26',
        start_time: '09:00:00',
        status: 'Scheduled',
        modified: 'm1',
      },
    ]
    let calls = 0
    mockFetch((url) => {
      calls++
      if (url.includes('reschedule')) return { status: 409, body: { exc_type: 'SlotConflictError' } }
      return { body: { message: { appointments: s.items, practitioners: [] } } }
    })
    await expect(s.reschedule('A1', '2026-11-26', '10:00')).rejects.toBeInstanceOf(ApiError)
    expect(s.items[0].start_time).toBe('09:00:00')
    expect(calls).toBe(2)
  })
})

describe('queue store', () => {
  it('groups tokens and reverts failed state changes', async () => {
    const q = useQueue()
    q.tokens = [
      {
        name: 'T1',
        appointment: 'A',
        patient: 'P',
        patient_name: 'P',
        practitioner: 'D',
        token_number: 1,
        state: 'Waiting',
      },
      {
        name: 'T2',
        appointment: 'B',
        patient: 'Q',
        patient_name: 'Q',
        practitioner: 'D',
        token_number: 2,
        state: 'Done',
      },
    ]
    expect(q.columns.Waiting).toHaveLength(1)
    mockFetch(() => ({ status: 403, body: { exc_type: 'PermissionError' } }))
    await expect(q.setState('T1', 'Called')).rejects.toBeInstanceOf(ApiError)
    expect(q.tokens[0].state).toBe('Waiting')
  })
})

describe('toast store', () => {
  it('shows friendly messages for known codes', () => {
    const toast = useToast()
    toast.error(new ApiError('x', 'SLOT_CONFLICT', 409))
    expect(toast.items[0].text).toContain('just taken')
  })
})
