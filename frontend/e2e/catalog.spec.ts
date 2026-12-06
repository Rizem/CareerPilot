import { expect, test } from '@playwright/test'

test('demo label, catalog, search and keyboard navigation', async ({page}) => {
  await page.goto('/')
  await expect(page.getByText('Демонстрационные данные.')).toBeVisible()
  await page.getByRole('button',{name:'Открыть вакансии'}).click()
  await expect(page.getByRole('heading',{name:'Руководитель IT-направления'})).toBeVisible()
  await page.getByRole('textbox',{name:'Поиск'}).fill('Head of AI')
  await expect(page.getByRole('heading',{name:'Head of AI Implementations'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Руководитель IT-направления'})).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('tab',{name:'Вакансии'}).focus()
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('tab',{name:'Резюме'})).toHaveAttribute('aria-selected','true')
})
