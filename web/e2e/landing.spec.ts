import { expect, test } from '@playwright/test'

/** The home page: what FundFit does, why a person stays in charge, one click to the example. */

test('the home page says what FundFit does and has one h1, landmarks and the head tags', async ({ page }) => {
  const outside: string[] = []
  page.on('request', (r) => {
    const u = r.url()
    if (!u.startsWith('http://127.0.0.1') && !u.startsWith('data:') && !u.startsWith('blob:')) outside.push(u)
  })
  const health = page.waitForRequest((r) => r.url().endsWith('/api/health'))
  await page.goto('/')
  await health // the free host is woken up in the background

  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Read the call\.\s*Check the facts\.\s*You decide\./)
  await expect(page.getByRole('main')).toBeVisible()
  await expect(page.getByRole('banner')).toBeVisible()
  await expect(page.getByRole('contentinfo')).toBeVisible()
  await expect(page.getByText('Live demo on a free plan; the first load can take about a minute.')).toBeVisible()
  for (const name of ['A human stays in charge', 'How it works', 'Proof, with its limits']) {
    await expect(page.getByRole('heading', { level: 2, name })).toBeAttached()
  }
  await expect(page.getByText('AI proposes, you decide.')).toBeAttached()

  await expect(page).toHaveTitle(/FundFit/)
  await expect(page.locator('meta[name="description"]')).toHaveAttribute('content', /funding call/)
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute('content', /\/og\.png$/)
  const og = await page.request.get('/og.png')
  expect(og.ok()).toBe(true)
  expect(og.headers()['content-type']).toContain('image/png')

  expect(outside, 'nothing is loaded from another site').toEqual([])
})

test('the time figure is never shown without its note', async ({ page }) => {
  await page.goto('/')
  const figures = page.getByText(/min saved/)
  await expect(figures).toHaveCount(1)
  // The note sits in the same card as the figure, so that nobody reads the number alone.
  const card = figures.locator('xpath=ancestor::dd[1]')
  await expect(
    card.getByText('Estimate from one timed call; independent timing is planned. Drafting time is not measured.'),
  ).toBeVisible()
})

test('no claim the project cannot back', async ({ page }) => {
  await page.goto('/')
  const text = (await page.locator('body').innerText()).toLowerCase()
  for (const word of ['in production', 'customers', 'trusted', 'partner', 'testimonial', 'award']) {
    expect(text, word).not.toContain(word)
  }
})

test('the main button opens the application on the fictional example', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Try the fictional example' }).click()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('3. Requirements found in the call')
  await expect(page.getByText('Precomputed example', { exact: true })).toBeVisible()
})

test('keyboard only: skip link first, then the example starts with the Enter key', async ({ page }) => {
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to the main content' })).toBeFocused()
  const target = page.getByRole('link', { name: 'Try the fictional example' })
  for (let i = 0; i < 12 && !(await target.evaluate((el) => el === document.activeElement)); i++) await page.keyboard.press('Tab')
  await expect(target).toBeFocused()
  const box = await target.boundingBox()
  expect(box!.height).toBeGreaterThanOrEqual(44)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('3. Requirements found in the call')
})

test('"How it works" leads to the section and the page never scrolls sideways', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /^How it works$/ }).first().click()
  await expect(page).toHaveURL(/#how$/)
  await expect(page.getByRole('heading', { level: 2, name: 'How it works' })).toBeInViewport()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
  // The drawing has a name and a description for screen readers.
  await expect(page.getByRole('img', { name: 'How FundFit works, step by step' })).toBeAttached()
})

test('with reduced motion nothing is hidden and nothing is animated', async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: 'reduce' })
  const page = await context.newPage()
  await page.goto('/')
  await expect(page.locator('.reveal-hidden')).toHaveCount(0)
  const names = await page.evaluate(() =>
    Array.from(document.querySelectorAll('.hero-in')).map((e) => getComputedStyle(e).animationName),
  )
  expect(names.length).toBeGreaterThan(0)
  expect(names.every((n) => n === 'none')).toBe(true)
  await context.close()
})

test('with normal motion the sections below the first screen appear when scrolled to', async ({ page }) => {
  await page.goto('/')
  const proof = page.locator('#proof')
  await expect(proof).toHaveClass(/reveal-hidden/)
  await proof.scrollIntoViewIfNeeded()
  await expect(proof).not.toHaveClass(/reveal-hidden/)
})

test('a failing health request shows nothing wrong', async ({ page }) => {
  await page.route('**/api/health', (route) => route.abort())
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('the application still opens directly, at /app and with the example flag', async ({ page }) => {
  await page.goto('/app')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('1. Give the funding call')
  await page.goto('/app?example')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('3. Requirements found in the call')
  await expect(page).toHaveURL(/\/app$/) // the flag is gone, a reload does not start it again
  const health = await page.request.get('/api/health')
  expect(await health.json()).toMatchObject({ status: 'ok' })
})

test('an unknown path shows the home page and the application links back to it', async ({ page, viewport }) => {
  await page.goto('/nothing-here')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Read the call/)
  test.skip((viewport?.width ?? 0) < 1024, 'the menu is folded on a phone; the link is the same')
  await page.goto('/app')
  await page.getByRole('link', { name: 'About FundFit (home page)' }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Read the call/)
})
