// Book -> check in -> consult -> invoice -> pay. Requires `bench execute clinic_hub.demo.create_demo_data`
// and Clinic Settings with "On Completed" invoicing plus a Cash mode of payment.
import { expect, test } from '@playwright/test'
import { login } from './helpers'

test.describe.serial('clinic flow', () => {
  test('book an appointment from the calendar', async ({ page }) => {
    await login(page)
    await page.goto('/clinic/appointments')
    await page.getByRole('button', { name: /^Book/ }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('combobox').fill('Aa')
    await dialog.getByRole('option').first().click()
    const slot = dialog
      .getByRole('radio')
      .filter({ hasNot: page.locator('[disabled]') })
      .first()
    await slot.click()
    await dialog.getByRole('button', { name: 'Book', exact: true }).click()
    await expect(page.getByRole('status')).toContainText('Appointment booked')
  })

  test('check in at reception and see the token in the live queue', async ({ page }) => {
    await login(page)
    await page.goto('/clinic/reception')
    const row = page
      .getByRole('listitem')
      .filter({ has: page.getByRole('button', { name: 'Check in' }) })
      .first()
    await row.getByRole('button', { name: 'Check in' }).click()
    await expect(page.getByRole('status')).toContainText('checked in')
    await expect(page.getByRole('list', { name: 'Waiting' }).getByRole('listitem').first()).toBeVisible()
  })

  test('consult, complete, invoice and collect payment', async ({ page }) => {
    await login(page)
    await page.goto('/clinic/consult')
    await page
      .getByRole('complementary', { name: /Today/ })
      .getByRole('button')
      .filter({ hasText: 'Checked In' })
      .first()
      .click()
    await expect(page).toHaveURL(/\/clinic\/consult\/CE-/)
    await page.getByLabel('Complaints').fill('Fever for two days')
    await page.getByRole('button', { name: /^Save/ }).click()
    await page.getByRole('button', { name: 'Complete', exact: true }).click()
    await expect(page.getByRole('status')).toContainText('Consultation completed')

    await page.goto('/clinic/billing')
    await page.getByRole('button', { name: 'Collect' }).first().click()
    await page.getByRole('dialog').getByRole('button', { name: 'Record payment' }).click()
    await expect(page.getByRole('status')).toContainText('Payment recorded')
  })
})
