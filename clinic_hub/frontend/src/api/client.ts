// Thin client over Frappe's documented HTTP API (/api/method/*). Uses the session cookie
// and sends the CSRF token on every write. No Desk globals are used.

export type ErrorCode =
  | 'SLOT_CONFLICT'
  | 'STALE_DOCUMENT'
  | 'INVALID_TRANSITION'
  | 'PRACTITIONER_INACTIVE'
  | 'OUTSIDE_SCHEDULE'
  | 'DUPLICATE_PATIENT'
  | 'HAS_LINKED_RECORDS'
  | 'PACKAGE_UNAVAILABLE'
  | 'EXPIRED_BATCH'
  | 'INVALID_THEME'
  | 'FEATURE_DISABLED'
  | 'PERMISSION_DENIED'
  | 'NOT_FOUND'
  | 'RATE_LIMITED'
  | 'NETWORK'
  | 'VALIDATION'
  | 'SERVER'

const EXC_CODES: Record<string, ErrorCode> = {
  SlotConflictError: 'SLOT_CONFLICT',
  StaleDocumentError: 'STALE_DOCUMENT',
  TimestampMismatchError: 'STALE_DOCUMENT',
  InvalidTransitionError: 'INVALID_TRANSITION',
  WorkflowTransitionError: 'INVALID_TRANSITION',
  PractitionerInactiveError: 'PRACTITIONER_INACTIVE',
  OutsideScheduleError: 'OUTSIDE_SCHEDULE',
  DuplicatePatientError: 'DUPLICATE_PATIENT',
  LinkedRecordsError: 'HAS_LINKED_RECORDS',
  PackageUnavailableError: 'PACKAGE_UNAVAILABLE',
  ExpiredBatchError: 'EXPIRED_BATCH',
  InvalidThemeError: 'INVALID_THEME',
  FeatureDisabledError: 'FEATURE_DISABLED',
  PermissionError: 'PERMISSION_DENIED',
  DoesNotExistError: 'NOT_FOUND',
  RateLimitExceededError: 'RATE_LIMITED',
  UniqueValidationError: 'SLOT_CONFLICT',
  DuplicateEntryError: 'SLOT_CONFLICT',
  ValidationError: 'VALIDATION',
  MandatoryError: 'VALIDATION',
}

export class ApiError extends Error {
  constructor(
    message: string,
    public code: ErrorCode,
    public status: number,
    public excType?: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

let csrfToken = ''
export function setCsrfToken(token: string | undefined | null): void {
  csrfToken = token && !token.includes('{{') ? token : ''
}

function stripHtml(text: string): string {
  const div = typeof document !== 'undefined' ? document.createElement('div') : null
  if (!div) return text.replace(/<[^>]+>/g, ' ')
  div.innerHTML = text.replace(/<br\s*\/?>/gi, '\n')
  return (div.textContent || '').trim()
}

export function parseServerMessages(raw: unknown): string[] {
  if (typeof raw !== 'string') return []
  try {
    const list = JSON.parse(raw) as string[]
    return list
      .map((item) => {
        try {
          const obj = JSON.parse(item)
          return stripHtml(String(obj.message ?? item))
        } catch {
          return stripHtml(String(item))
        }
      })
      .filter(Boolean)
  } catch {
    return []
  }
}

export function toApiError(status: number, body: any): ApiError {
  const excType: string | undefined = body?.exc_type
  const messages = parseServerMessages(body?._server_messages)
  const message = messages.join('\n') || body?.message || body?.exception || `Request failed (${status})`
  let code: ErrorCode = (excType && EXC_CODES[excType]) || 'SERVER'
  if (!excType) {
    if (status === 403) code = 'PERMISSION_DENIED'
    else if (status === 404) code = 'NOT_FOUND'
    else if (status === 409) code = 'SLOT_CONFLICT'
    else if (status === 429) code = 'RATE_LIMITED'
    else if (status === 417) code = 'VALIDATION'
  }
  return new ApiError(String(message), code, status, excType)
}

function encodeParams(params: Record<string, unknown>): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    qs.set(k, typeof v === 'object' ? JSON.stringify(v) : String(v))
  }
  return qs.toString()
}

export interface CallOptions {
  method?: 'GET' | 'POST'
  signal?: AbortSignal
}

export async function call<T = any>(
  method: string,
  params: Record<string, unknown> = {},
  opts: CallOptions = {},
): Promise<T> {
  const httpMethod = opts.method || 'GET'
  const url =
    `/api/method/${method}` + (httpMethod === 'GET' && Object.keys(params).length ? `?${encodeParams(params)}` : '')
  const headers: Record<string, string> = { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' }
  let body: string | undefined
  if (httpMethod === 'POST') {
    headers['Content-Type'] = 'application/json'
    if (csrfToken) headers['X-Frappe-CSRF-Token'] = csrfToken
    body = JSON.stringify(params)
  }
  let res: Response
  try {
    res = await fetch(url, { method: httpMethod, headers, body, credentials: 'same-origin', signal: opts.signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Network error. Check your connection.', 'NETWORK', 0)
  }
  let data: any = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok || (data && data.exc_type)) throw toApiError(res.status, data)
  return (data?.message ?? data) as T
}

/** Upload through Frappe's documented /api/method/upload_file endpoint. */
export async function uploadFile(
  file: File,
  opts: { isPrivate?: boolean; maxBytes?: number; accept?: RegExp } = {},
): Promise<string> {
  if (opts.accept && !opts.accept.test(file.name)) throw new ApiError('This file type is not allowed', 'VALIDATION', 0)
  if (opts.maxBytes && file.size > opts.maxBytes) throw new ApiError('File is too large', 'VALIDATION', 0)
  const form = new FormData()
  form.append('file', file, file.name)
  form.append('is_private', opts.isPrivate ? '1' : '0')
  form.append('folder', 'Home')
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (csrfToken) headers['X-Frappe-CSRF-Token'] = csrfToken
  const res = await fetch('/api/method/upload_file', {
    method: 'POST',
    body: form,
    headers,
    credentials: 'same-origin',
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) throw toApiError(res.status, data)
  return data.message.file_url as string
}

export const get = <T = any>(method: string, params?: Record<string, unknown>, signal?: AbortSignal) =>
  call<T>(method, params, { method: 'GET', signal })
export const post = <T = any>(method: string, params?: Record<string, unknown>) =>
  call<T>(method, params, { method: 'POST' })

export const M = {
  boot: 'clinic_hub.api.session.get_boot',
  translations: 'clinic_hub.api.session.get_translations',
  uiConfig: 'clinic_hub.api.ui_config.get_ui_config',
  appt: (m: string) => `clinic_hub.api.appointments.${m}`,
  patients: (m: string) => `clinic_hub.api.patients.${m}`,
  billing: (m: string) => `clinic_hub.api.billing.${m}`,
  enc: (m: string) => `clinic_hub.api.encounters.${m}`,
  pharmacy: (m: string) => `clinic_hub.api.pharmacy.${m}`,
  lab: (m: string) => `clinic_hub.api.lab.${m}`,
  ui: (m: string) => `clinic_hub.api.ui_config.${m}`,
  reports: (m: string) => `clinic_hub.api.reports.${m}`,
  pub: (m: string) => `clinic_hub.api.public.${m}`,
  settings: (m: string) => `clinic_hub.api.settings.${m}`,
}
