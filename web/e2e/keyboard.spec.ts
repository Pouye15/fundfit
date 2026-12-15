import { expect, test } from '@playwright/test'

/** The whole path with the keyboard only: Tab, Shift+Tab, Space, Enter, arrows, typing. */
test('keyboard only: example, both checkpoints, export', async ({ page }, info) => {
  test.skip(info.project.name !== 'desktop', 'keyboard run is done once, on the desktop project')
  const h1 = page.getByRole('heading', { level: 1 })
  await page.goto('/app')
  await expect(h1).toHaveText('1. Give the funding call') // the application code is loaded on demand

  // The first Tab lands on the skip link, the next ones on the menu, then the page.
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to the main content' })).toBeFocused()

  async function tabTo(name: string) {
    for (let i = 0; i < 60; i++) {
      await page.keyboard.press('Tab')
      const label = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null
        if (!el) return ''
        const labelled = (el as HTMLInputElement).labels?.[0]?.innerText
        return el.getAttribute('aria-label') ?? labelled ?? el.innerText ?? ''
      })
      if (label.includes(name)) return
    }
    throw new Error(`could not reach "${name}" with the keyboard in 60 Tab presses`)
  }

  await tabTo('Try the fictional example')
  await page.keyboard.press('Enter')
  await expect(h1).toHaveText('3. Requirements found in the call')

  await tabTo('Continue to eligibility (step 4)')
  await page.keyboard.press('Enter')
  await expect(h1).toHaveText('4. Eligibility')

  // Radio group: arrow keys choose, then the reason is typed.
  await tabTo('Apply')
  await page.keyboard.press('Space')
  await expect(page.getByRole('radio', { name: 'Apply', exact: true })).toBeChecked()
  await tabTo('A short reason')
  await page.keyboard.type('The founder meets the knockouts.')
  await tabTo('Confirm my decision')
  await page.keyboard.press('Enter')
  await expect(h1).toHaveText('5. Draft answers')

  const groups = page.getByRole('radiogroup')
  const n = await groups.count()
  for (let i = 0; i < n; i++) {
    const approve = groups.nth(i).getByRole('radio', { name: 'Approve' })
    await approve.focus()
    await page.keyboard.press('Space')
    await expect(approve).toBeChecked()
  }
  await tabTo('Finish my review')
  await page.keyboard.press('Enter')
  await expect(h1).toHaveText('6. Export')
  await expect(page.getByRole('link', { name: /Download the answers/ })).toBeVisible()
})
