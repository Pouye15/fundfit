import { expect, test } from '@playwright/test'

/** The live path in a real browser, with scripted fake models (no network, no key). It checks the
 * progress, the flagged sentence, the edit and the cost panel, which the examples cannot show. */
test('a pasted call is analysed, reviewed and exported', async ({ page }) => {
  const h1 = page.getByRole('heading', { level: 1 })
  // Remember which live regions the page scrolled into view.
  await page.addInitScript(() => {
    const seen: string[] = ((window as unknown as { __scrolled: string[] }).__scrolled = [])
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (...args) {
      seen.push(`${this.getAttribute('role')}:${this.getAttribute('aria-live')}`)
      return original.apply(this, args as [])
    }
  })
  await page.goto('/app')
  await page
    .getByLabel('Text of the call')
    .fill(
      'Eligibility\nApplicants must be registered companies in an African country.\nFounders must be at least 18 years old.\n' +
        'Startups with more than 50 employees are not eligible.\nApplications close on March 18, 2026.\n',
    )
  await page.getByRole('button', { name: 'Continue to the founder facts' }).click()
  await expect(h1).toHaveText('2. Founder facts')
  await page.getByLabel('Country').fill('Senegal')
  await page.getByLabel('Team size').fill('3')
  await page
    .getByLabel('Facts, one per line')
    .fill('We build a mobile payments app for market traders in Dakar.\nWe have 350 paying merchants.')
  await page.getByRole('button', { name: 'Analyse the call' }).click()

  await expect(h1).toHaveText('3. Requirements found in the call')
  // The progress panel was brought into view when the analysis started.
  expect(await page.evaluate(() => (window as unknown as { __scrolled: string[] }).__scrolled)).toContain('status:polite')
  await expect(page.getByText('Precomputed example', { exact: true })).toHaveCount(0) // this one is live
  // The invented quote was dropped by code and is listed, never shown as a requirement.
  await page.getByRole('button', { name: /Quotes that could not be found in the call/ }).click()
  await expect(page.getByText('Founders must have raised at least $1 million.')).toBeVisible()
  await page.getByRole('button', { name: 'Continue to eligibility', exact: true }).click()

  // The matcher cited a fact that does not exist: the verdict is forced to unknown.
  await expect(page.getByText('Set to unknown by a rule: the model cited no valid fact.')).toBeVisible()
  await page.getByRole('radio', { name: 'Apply', exact: true }).check()
  await page.getByLabel('A short reason (required)').fill('Meets the knockouts.')
  await page.getByRole('button', { name: 'Confirm my decision' }).click()

  await expect(h1).toHaveText('5. Draft answers')
  await expect(page.getByText('Unsupported claim', { exact: true })).toBeVisible() // "40%" is in no cited fact
  const groups = page.getByRole('radiogroup')
  const n = await groups.count()
  expect(n).toBe(5)
  for (let i = 0; i < n; i++) {
    const action = i === 1 ? 'Edit' : i === 2 ? 'Reject' : 'Approve'
    await groups.nth(i).getByRole('radio', { name: action }).check()
  }
  await page.getByLabel('Sentence 2').fill('') // remove the unsupported sentence
  await page.getByRole('button', { name: 'Finish my review' }).click()

  await expect(h1).toHaveText('6. Export')
  const link = page.getByRole('link', { name: /Download the answers/ })
  const href = (await link.getAttribute('href'))!
  const md = await (await page.request.get(href)).text()
  expect(md).not.toContain('40%')
  expect(md).toContain('We build a mobile payments app for market traders in Dakar.')
  await expect(page.locator('dt:has-text("Model calls") + dd')).not.toHaveText('0')
  await expect(page.getByText('Failed calls')).toBeVisible()
})

test('a failed step says what happened, keeps the data and can be tried again', async ({ page }) => {
  await page.goto('/app')
  await page.getByLabel('Text of the call').fill('Applicants must be registered in France.')
  await page.getByRole('button', { name: 'Continue to the founder facts' }).click()
  await page.getByLabel('Facts, one per line').fill('We are registered in France.')
  let fail = true
  await page.route('**/api/sessions/*/analyse', (route) => {
    if (!fail) return route.continue()
    fail = false
    return route.fulfill({
      status: 429,
      contentType: 'application/json',
      body: JSON.stringify({ message: 'The free model quota is used up for now. Try again later or open the examples.' }),
    })
  })
  await page.getByRole('button', { name: 'Analyse the call' }).click()
  const alert = page.getByRole('alert')
  await expect(alert).toContainText('The free model quota is used up for now.')
  await expect(alert).toContainText('Nothing you typed was lost.')
  await expect(page.getByLabel('Facts, one per line')).toHaveValue('We are registered in France.')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('3. Requirements found in the call')
})
