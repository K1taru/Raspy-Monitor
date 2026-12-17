import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';

test.use({ timezoneId: 'Asia/Manila' });

test('HTTPS enrollment, private polling, charts, cross-tab refresh, and revocation', { tag: '@desktop' }, async ({ page, context }, testInfo) => {
  test.setTimeout(90_000);
  const username = `browser-test-${testInfo.project.name}`;
  await context.setExtraHTTPHeaders({ 'X-Raspy-Fixture-Browser': testInfo.project.name });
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
  await page.goto('/');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill('Browser fixture sample passphrase');
  await page.getByRole('button', { name: 'Access system' }).click();
  await page.getByLabel('Activation code').fill(`browser-fixture-activation-${testInfo.project.name}`);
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
  await expect(page.getByText(username, { exact: true })).toBeVisible();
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
  const speed = Number(await speedSlider.inputValue()) + 1;
  await speedSlider.press('ArrowRight');
  await page.getByRole('button', { name: 'Apply fan speed' }).click();
  const speedResponse = await speedRequest;
  expect(speedResponse.ok()).toBe(true);
  expect(speedResponse.request().postDataJSON()).toEqual({ speed });
  await page.getByRole('button', { name: 'Save Curve' }).click();
  await expect(page.getByText('Fan curve saved')).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);

  const accountMenu = page.getByLabel('Account menu');
  await accountMenu.click();
  await page.getByRole('button', { name: 'View Server' }).click();
  const cameraPrompt = page.getByRole('dialog', { name: 'View Server' });
  await expect(cameraPrompt.getByLabel('Current password')).toBeFocused();
  await expect(cameraPrompt.getByLabel('Fresh authenticator code')).toHaveCount(0);
  await cameraPrompt.getByLabel('Current password').fill('Wrong password');
  await cameraPrompt.getByRole('button', { name: 'Confirm action' }).click();
  await expect(cameraPrompt.getByRole('alert')).toHaveText('Current password rejected');
  let previewToken;
  await page.route('**/camera/preview', route => {
    previewToken = route.request().headers()['x-camera-token'];
    return route.fulfill({ status: 503, json: { error: 'The Pi camera could not start.' } });
  });
  const cameraAuthorization = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/camera/authorize' && response.ok());
  await cameraPrompt.getByLabel('Current password').fill('Browser fixture sample passphrase');
  await cameraPrompt.getByRole('button', { name: 'Confirm action' }).click();
  await expect(cameraPrompt.getByRole('alert')).toHaveText('The Pi camera could not start.');
  const authorization = await cameraAuthorization;
  expect(authorization.request().postDataJSON()).toEqual({ password: 'Browser fixture sample passphrase' });
  expect(previewToken).toBe((await authorization.json()).token);
  await cameraPrompt.getByRole('button', { name: 'Close' }).click();
  await expect(accountMenu).toBeFocused();
  await accountMenu.click();
  await page.getByRole('button', { name: 'View Server' }).click();
  await expect(cameraPrompt.getByLabel('Current password')).toHaveValue('');
  await cameraPrompt.getByRole('button', { name: 'Cancel' }).click();
  await expect(accountMenu).toBeFocused();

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
  await tab.goto('/');
  await expect(tab.getByText(username, { exact: true })).toBeVisible();
  await context.clearCookies({ name: '__Host-raspy-access' });
  await Promise.all([page.reload(), tab.reload()]);
  await expect(page.getByText(username, { exact: true })).toBeVisible();
  await expect(tab.getByText(username, { exact: true })).toBeVisible();
  expect(refreshes).toBe(1);
  violations.push(...await page.evaluate(() => window.raspyCspViolations));
  violations.push(...await tab.evaluate(() => window.raspyCspViolations));
  expect(violations).toEqual([]);
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page.getByLabel('Username')).toBeVisible();
  await tab.reload();
  await expect(tab.getByLabel('Username')).toBeVisible();

  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill('Browser fixture sample passphrase');
  await page.getByRole('button', { name: 'Access system' }).click();
  const firstDigit = page.getByLabel('Authenticator code, digit 1');
  const wrongCode = code() === '000000' ? '000001' : '000000';
  await firstDigit.fill(wrongCode);
  await expect(page.getByRole('alert')).toHaveText('That code was incorrect or expired. Enter a fresh code.');
  await expect(firstDigit).toBeFocused();
  await page.reload();
  await expect(firstDigit).toBeFocused();
  await expect(firstDigit).toHaveValue('');
  await expect(page.getByLabel('Username')).toHaveCount(0);
  await page.getByRole('button', { name: 'Back to sign in' }).click();
  await page.reload();
  await expect(page.getByLabel('Username')).toBeFocused();
});
