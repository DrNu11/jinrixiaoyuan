import { expect, test } from '@playwright/test'

/** 登录页在未认证时应可达，并具备基本可访问性。 */
test('未登录访问首页会跳到登录页', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByRole('heading', { name: '签到控制台' })).toBeVisible()
})

test('登录表单可键盘操作', async ({ page }) => {
  await page.goto('/login')
  await page.keyboard.press('Tab')
  await expect(page.locator('#u')).toBeFocused()          // 首个可聚焦元素是用户名
})

test('错误凭据给出提示且不泄露细节', async ({ page }) => {
  await page.goto('/login')
  await page.fill('#u', 'admin')
  await page.fill('#p', 'wrong-password-xyz')
  await page.getByRole('button', { name: /登录/ }).click()
  const alert = page.getByRole('alert')
  await expect(alert).toBeVisible()
  await expect(alert).not.toContainText('wrong-password-xyz')
})

test('移动端视口下登录页可用', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/login')
  await expect(page.locator('#u')).toBeVisible()
  await expect(page.getByRole('button', { name: /登录/ })).toBeVisible()
})
