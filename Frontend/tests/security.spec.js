import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';

test.use({ timezoneId: 'Asia/Manila' });

test('HTTPS enrollment, private polling, charts, cross-tab refresh, and revocation', async ({ page, context }) => {
  test.setTimeout(90_000);
  const origin = process.env.PUBLIC_ORIGIN;
  const violations = [];
  let refreshes = 0;
  context.on('request', (request) => {
    if (request.url().endsWith('/auth/refresh')) refreshes++;
  });
  await context.addInitScript(() => {
    window.raspyCspViolations = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.raspyCspViolations.push(event.violatedDirective);
    });
  });
  await page.goto(origin);
  await page.getByLabel('Username').fill('browser-test');
  await page.getByLabel('Password', { exact: true }).fill('Browser fixture sample passphrase');
  await page.getByRole('button', { name: 'Continue securely' }).click();
  await page.getByLabel('Activation code').fill('browser-fixture-activation');
  await page.getByRole('button', { name: 'Verify and continue' }).click();
  await expect(page.getByAltText('Authenticator setup QR code')).toBeVisible();
  const seed = await page.locator('code').innerText();
  const code = () => execFileSync(process.env.RASPY_TEST_PYTHON, [
    '-c', 'import sys,pyotp; print(pyotp.TOTP(sys.argv[1]).now())', seed,
  ], { encoding: 'utf8' }).trim();
  const initialCode = code();
  const historyResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/metrics/history' && response.ok());
  await page.getByLabel('Authenticator code, digit 1').fill(initialCode);
  await expect(page.getByText('browser-test', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'CI/CD', exact: true }).click();
  await expect(page.getByText('Pi deployment state is available when Raspy Monitor runs from an installed release.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open GitHub Actions' })).toBeVisible();
  await page.getByRole('button', { name: /charts/i }).click();
  await expect(page.locator('.recharts-wrapper').first()).toBeVisible();
  const [sample] = await (await historyResponse).json();
  const { age, label } = await page.evaluate(timestamp => {
    const sampledAt = new Date(timestamp);
    return {
      age: Date.now() - sampledAt.getTime(),
      label: sampledAt.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }),
    };
  }, sample.timestamp);
  expect(Math.abs(age)).toBeLessThan(5 * 60_000);
  await expect(page.locator('.recharts-xAxis').getByText(label, { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /control/i }).click();
  await page.getByRole('button', { name: 'Manual', exact: true }).click();
  await expect(page.getByText('Fan settings updated')).toBeVisible();
  const speedRequest = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/system/fan' && response.request().method() === 'POST');
  const speedSlider = page.locator('.fan-slider');
  await expect(speedSlider).toBeEnabled();
  await speedSlider.press('ArrowRight');
  await page.getByRole('button', { name: 'Apply fan speed' }).click();
  const speedResponse = await speedRequest;
  expect(speedResponse.ok()).toBe(true);
  expect(speedResponse.request().postDataJSON()).toEqual({ speed: 51 });
  await page.getByRole('button', { name: 'Save Curve' }).click();
  await expect(page.getByText('Fan curve saved')).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);

  await page.getByLabel('Account menu').click();
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByLabel('Current password')).toBeVisible();
  await expect(page.getByLabel('Fresh authenticator code')).toHaveCount(0);
  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByLabel('Account menu').click();

  await page.getByRole('button', { name: /reboot/i }).click();
  await page.getByLabel('Current password').fill('Browser fixture sample passphrase');
  await expect.poll(code, { timeout: 35_000, intervals: [500] }).not.toBe(initialCode);
  await page.getByLabel('Fresh authenticator code').fill(code());
  await page.getByRole('button', { name: 'Confirm action' }).click();
  await expect(page.getByText('System rebooting...')).toBeVisible();

  violations.push(...await page.evaluate(() => window.raspyCspViolations));
  const tab = await context.newPage();
  await tab.goto(origin);
  await expect(tab.getByText('browser-test', { exact: true })).toBeVisible();
  await context.clearCookies({ name: '__Host-raspy-access' });
  await Promise.all([page.reload(), tab.reload()]);
  await expect(page.getByText('browser-test', { exact: true })).toBeVisible();
  await expect(tab.getByText('browser-test', { exact: true })).toBeVisible();
  expect(refreshes).toBe(1);
  violations.push(...await page.evaluate(() => window.raspyCspViolations));
  violations.push(...await tab.evaluate(() => window.raspyCspViolations));
  expect(violations).toEqual([]);
  await page.locator('.account-menu summary').click();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByLabel('Username')).toBeVisible();
  await tab.reload();
  await expect(tab.getByLabel('Username')).toBeVisible();
});
