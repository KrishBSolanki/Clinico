// Changing a colour in the Master UI Panel is previewed instantly and, after save,
// hot-applied to another open session through the clinic_ui_updated realtime event.
import { expect, test } from '@playwright/test'
import { api, login } from './helpers'

const PRESET = 'E2E Admin Theme'

test('change primary colour, preview it, save and see it applied live elsewhere', async ({ browser }) => {
  const admin = await browser.newPage()
  await login(admin)
  // Role-scoped preset for System Manager so the test never disturbs the clinic's global theme.
  await api(
    admin.request,
    'clinic_hub.api.ui_config.save_preset',
    {
      data: { preset_name: PRESET, scope: 'Role', role: 'System Manager', is_active: 1, theme_tokens: { light: {} } },
    },
    true,
  )

  const observer = await browser.newPage()
  await login(observer)
  await observer.goto('/clinic/')
  const before = await observer.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue('--c-primary').trim(),
  )

  await admin.goto(`/clinic/master-ui?preset=${encodeURIComponent(PRESET)}`)
  await admin.getByTestId('token-light-primary').fill('#7a1fa2')
  const preview = admin.getByTestId('preview-pane')
  await expect.poll(() => preview.evaluate((el) => el.style.getPropertyValue('--c-primary'))).toBe('122 31 162')
  // the app chrome is untouched until save
  expect(await admin.evaluate(() => document.documentElement.style.getPropertyValue('--c-primary'))).not.toBe(
    '122 31 162',
  )

  await admin.getByTestId('save-preset').click()
  await expect(admin.getByRole('status')).toContainText('Saved version')
  await expect
    .poll(
      () => observer.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--c-primary').trim()),
      { timeout: 15_000 },
    )
    .toBe('122 31 162')
  expect(before).not.toBe('122 31 162')

  await api(
    admin.request,
    'clinic_hub.api.ui_config.save_preset',
    { data: { preset_name: PRESET, is_active: 0 } },
    true,
  )
})

test('low-contrast text is blocked with an auto-fix suggestion', async ({ page }) => {
  await login(page)
  await page.goto(`/clinic/master-ui?preset=${encodeURIComponent(PRESET)}`)
  await page.getByTestId('token-light-text').fill('#eeeeee')
  await expect(page.getByRole('alert')).toContainText('needs 4.5:1')
  await page.getByTestId('autofix').first().click()
  await expect(page.getByRole('alert')).toHaveCount(0)
})
