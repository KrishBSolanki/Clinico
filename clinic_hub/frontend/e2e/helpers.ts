import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const ADMIN = process.env.CLINIC_ADMIN_USER || 'Administrator'
export const PASSWORD = process.env.CLINIC_ADMIN_PASSWORD || 'admin'

export async function login(page: Page, user = ADMIN, password = PASSWORD): Promise<void> {
  const res = await page.request.post('/api/method/login', { data: { usr: user, pwd: password } })
  expect(res.ok()).toBeTruthy()
}

/** CSRF token for API writes, read from the boot JSON embedded in /clinic. */
export async function csrf(request: APIRequestContext): Promise<string> {
  const html = await (await request.get('/clinic/')).text()
  const m = /<script type="application\/json" id="clinic-boot">([\s\S]*?)<\/script>/.exec(html)
  return m ? JSON.parse(m[1]).csrf_token || '' : ''
}

export async function api<T = any>(
  request: APIRequestContext,
  method: string,
  params: Record<string, unknown> = {},
  post = false,
): Promise<T> {
  const res = post
    ? await request.post(`/api/method/${method}`, {
        data: params,
        headers: { 'X-Frappe-CSRF-Token': await csrf(request) },
      })
    : await request.get(`/api/method/${method}`, { params: params as Record<string, string> })
  expect(res.ok(), await res.text()).toBeTruthy()
  return (await res.json()).message as T
}
