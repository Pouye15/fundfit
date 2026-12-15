import { expect, test, type Page } from '@playwright/test'

/** One full pass on the fictional example: no key, no model call, both checkpoints. */
async function openExample(page: Page) {
  await page.goto('/app')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('1. Give the funding call')
  await page.getByRole('button', { name: 'Try the fictional example' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('3. Requirements found in the call')
}

test('example from the first click to the export, with both human checkpoints', async ({ page }) => {
  await openExample(page)

  // Split view: a quote in the text leads to its card, and the card leads back.
  const firstMark = page.locator('mark[id^="mark-"]').first()
  const id = (await firstMark.getAttribute('id'))!.replace('mark-', '')
  await firstMark.getByRole('button').click()
  await expect(page.locator(`#req-${id}`)).toBeFocused()
  await page.locator(`#req-${id}`).getByRole('button', { name: /^Show in the call/ }).click()
  await expect(page.locator(`#mark-${id}`)).toBeVisible()

  const badge = page.getByText('Precomputed example', { exact: true })
  await expect(badge).toBeVisible() // a stored result is never shown as a live run

  await page.getByRole('button', { name: 'Continue to eligibility', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('4. Eligibility')
  await expect(badge).toBeVisible()

  // Checkpoint 1 cannot be skipped: no choice and no reason gives a plain message.
  await page.getByRole('button', { name: 'Confirm my decision' }).click()
  await expect(page.getByRole('alert')).toContainText('Choose Apply or Do not apply, and write a short reason.')
  await page.getByRole('radio', { name: 'Apply', exact: true }).check()
  await page.getByLabel('A short reason (required)').fill('The founder meets the knockouts.')
  await page.getByRole('button', { name: 'Confirm my decision' }).click()

  // Checkpoint 2 cannot be skipped either.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('5. Draft answers')
  await page.getByRole('button', { name: 'Finish my review' }).click()
  await expect(page.getByRole('alert')).toContainText('Nothing is automatic')
  const groups = page.getByRole('radiogroup')
  // Once the flagged answer has a choice, the message about it disappears.
  await groups.nth(0).getByRole('radio', { name: 'Approve' }).check()
  await expect(page.getByRole('alert')).toHaveCount(0)
  const n = await groups.count()
  for (let i = 0; i < n; i++) {
    await groups.nth(i).getByRole('radio', { name: 'Approve' }).check()
  }
  await page.getByRole('button', { name: 'Finish my review' }).click()

  await expect(page.getByRole('heading', { level: 1 })).toHaveText('6. Export')
  await expect(badge).toBeVisible()
  await expect(page.getByRole('link', { name: /Download the answers/ })).toBeVisible()
  await expect(page.getByRole('heading', { level: 2, name: 'Your decision log' })).toBeVisible()
  await expect(page.getByText('Precomputed example: no model was called in this session.')).toBeVisible()
})

test('the notice and the steps stay on screen while a long step scrolls', async ({ page, viewport }) => {
  test.skip((viewport?.width ?? 0) < 1024, 'the side bar and the sticky notice are for wide screens')
  await openExample(page)
  await page.getByRole('button', { name: 'Continue to eligibility', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('4. Eligibility')
  await page.getByRole('button', { name: 'Confirm my decision' }).scrollIntoViewIfNeeded()
  await expect(page.getByRole('button', { name: 'Confirm my decision' })).toBeInViewport()
  await expect(page.getByText('Precomputed example', { exact: true })).toBeInViewport()
  await expect(page.getByRole('navigation', { name: 'Progress' })).toBeInViewport()
})

test('"do not apply" stops before any draft', async ({ page }) => {
  await openExample(page)
  await page.getByRole('button', { name: 'Continue to eligibility', exact: true }).click()
  await page.getByRole('radio', { name: 'Do not apply' }).check()
  await page.getByLabel('A short reason (required)').fill('Not eligible this year.')
  await page.getByRole('button', { name: 'Confirm my decision' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('6. Export')
  await expect(page.getByText('You decided not to apply')).toBeVisible()
  await expect(page.getByRole('link', { name: /Download the checklist/ })).toBeVisible()
  await expect(page.getByRole('link', { name: /Download the answers/ })).toHaveCount(0)
})

test('the call, facts and own key are kept in memory only', async ({ page }) => {
  await page.goto('/app')
  await page.getByLabel('Text of the call').fill('Applicants must be registered in France.')
  await page.getByRole('button', { name: 'Continue to the founder facts' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('2. Founder facts')
  const menu = page.getByRole('button', { name: /^Menu: cost/ })
  if (await menu.isVisible()) await menu.click() // on a phone the menu is folded
  await page.getByRole('button', { name: 'Use your own free API key (optional)' }).filter({ visible: true }).click()
  const key = 'test-key-not-real-0000'
  await page.getByLabel('Key', { exact: true }).filter({ visible: true }).fill(key)
  const stored = await page.evaluate(() => ({
    local: JSON.stringify(Object.entries(localStorage)),
    session: JSON.stringify(Object.entries(sessionStorage)),
    cookie: document.cookie,
    url: location.href,
  }))
  for (const where of Object.values(stored)) expect(where).not.toContain(key)
})

test('no request leaves the site', async ({ page, baseURL }) => {
  const outside: string[] = []
  page.on('request', (r) => {
    const u = r.url()
    if (!u.startsWith(baseURL!) && !u.startsWith('data:') && !u.startsWith('blob:')) outside.push(u)
  })
  await openExample(page)
  expect(outside).toEqual([])
})
