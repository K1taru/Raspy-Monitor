import { test, expect } from '@playwright/test';

test('six code boxes auto-submit once, clear on failure, and accept pasted codes', { tag: '@desktop' }, async ({ page }) => {
  const codes = [];
  let finishVerification;
  const pendingVerification = new Promise(resolve => { finishVerification = resolve; });
  await page.route('**/auth/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/auth/login/pending') return route.fulfill({ json: { next: null } });
    if (path === '/auth/login/cancel') return route.fulfill({ status: 204 });
    if (path === '/auth/login') {
      return route.fulfill({ json: route.request().method() === 'GET' ? { csrf: 'test' } : { next: 'totp' } });
    }
    if (path === '/auth/mfa') {
      codes.push(route.request().postDataJSON().totp);
      if (codes.length === 1) await pendingVerification;
      return route.fulfill({ status: 400, json: { error: 'Invalid code. Try again.' } });
    }
    return route.fulfill({ status: 401, json: {} });
  });
  await page.goto('/');
  await page.getByLabel('Username').fill('test');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Access system' }).click();
  const boxes = page.locator('.otp-boxes input');
  await expect(boxes).toHaveCount(6);
  expect(await boxes.evaluateAll(inputs => inputs.every(input => !input.placeholder))).toBe(true);
  await page.keyboard.type('01234');
  expect(codes).toEqual([]);
  await page.keyboard.type('5');
  await expect(page.getByRole('status')).toHaveText('Verifying…');
  await expect(page.getByRole('status')).toHaveCSS('animation-name', 'fade-enter');
  await page.keyboard.press('Enter');
  finishVerification();
  await expect(page.getByRole('alert')).toHaveText('Invalid code. Try again.');
  expect(codes).toEqual(['012345']);
  for (const box of await boxes.all()) await expect(box).toHaveValue('');
  await expect(boxes.nth(0)).toBeFocused();
  await page.keyboard.type('1');
  await page.keyboard.press('Backspace');
  await expect(boxes.nth(0)).toHaveValue('');
  await expect(boxes.nth(0)).toBeFocused();
  await boxes.nth(0).evaluate(input => {
    // Exercise the paste handler independently of OS clipboard permissions.
    const paste = new Event('paste', { bubbles: true, cancelable: true });
    Object.defineProperty(paste, 'clipboardData', { value: { getData: () => '654 321' } });
    input.dispatchEvent(paste);
  });
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(boxes.nth(0)).toHaveValue('');
  expect(codes).toEqual(['012345', '654321']);
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Back to sign in' }).click();
  await expect(page.getByLabel('Username')).toBeFocused();
});

test('enrollment waits for a complete password before verifying the code', { tag: '@desktop' }, async ({ page }) => {
  const submissions = [];
  await page.route('**/auth/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/auth/login/pending') return route.fulfill({ json: { next: null } });
    if (path === '/auth/login') return route.fulfill({ json: route.request().method() === 'GET'
      ? { csrf: 'test' } : { next: 'enroll', password_update_required: true } });
    if (path === '/auth/enroll') return route.fulfill({ json: { seed: 'test', qr: '' } });
    if (path === '/auth/enroll/confirm') {
      submissions.push(route.request().postDataJSON());
      return route.fulfill({ status: 400, json: { error: 'Invalid code.' } });
    }
    return route.fulfill({ status: 401, json: {} });
  });
  await page.goto('/');
  await page.getByLabel('Username').fill('test');
  await page.getByLabel('Password', { exact: true }).fill('test');
  await page.getByRole('button', { name: 'Access system' }).click();
  await page.getByLabel('Activation code').fill('activation');
  await page.getByRole('button', { name: 'Verify and continue' }).click();
  await page.getByLabel('Authenticator code, digit 1').fill('123456');
  expect(submissions).toEqual([]);
  await page.getByLabel('New password').pressSequentially('A longer complete passphrase');
  expect(submissions).toEqual([]);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('alert')).toHaveText('Invalid code.');
  expect(submissions).toEqual([{ totp: '123456', new_password: 'A longer complete passphrase' }]);
  await expect(page.getByLabel('New password')).toHaveValue('A longer complete passphrase');
});


test('editing, small screens, reduced motion, and challenge recovery', { tag: '@desktop' }, async ({ page }, testInfo) => {
  const codes = [];
  await page.route('**/auth/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/auth/login/pending') return route.fulfill({ json: codes.length === 1
      ? { next: 'totp', csrf: 'restored' } : { next: null } });
    if (path === '/auth/login') return route.fulfill({ json: route.request().method() === 'GET'
      ? { csrf: 'test' } : { next: 'totp' } });
    if (path === '/auth/mfa') {
      codes.push(route.request().postDataJSON().totp);
      expect(route.request().headers()['x-csrf-token']).toBe(codes.length === 1 ? 'test' : 'restored');
      return route.fulfill({ status: 401, json: { code: 'challenge_failed' } });
    }
    return route.fulfill({ status: 401, json: {} });
  });
  await page.goto('/');
  await page.getByLabel('Username').fill('test');
  await page.getByLabel('Password', { exact: true }).fill('test');
  await page.getByRole('button', { name: 'Access system' }).click();
  const boxes = page.locator('.otp-boxes input');
  await expect(boxes).toHaveCount(6);
  await expect(page.getByRole('button', { name: 'Verify and continue' })).toHaveCount(0);
  await page.keyboard.type('a01b23');
  await expect(boxes.nth(0)).toHaveValue('0');
  await expect(boxes.nth(3)).toHaveValue('3');
  await boxes.nth(1).focus();
  await page.keyboard.type('9');
  await expect(boxes.nth(1)).toHaveValue('9');
  await expect(boxes.nth(2)).toBeFocused();
  expect(codes).toEqual([]);
  const motion = await page.locator('.login-stage').evaluate(stage => {
    stage.style.animation = 'none';
    void stage.offsetWidth;
    stage.style.animation = '';
    const replay = stage.getAnimations().find(item => item.animationName === 'surface-enter');
    replay.pause();
    const samples = [0, 90, 180].map(time => {
      replay.currentTime = time;
      return Number(getComputedStyle(stage).opacity);
    });
    replay.cancel();
    return { samples, name: getComputedStyle(stage).animationName, duration: getComputedStyle(stage).animationDuration };
  });
  expect(motion.name).toBe('surface-enter');
  expect(motion.duration).toBe('0.18s');
  expect(motion.samples[0]).toBe(0);
  expect(motion.samples[1]).toBeGreaterThan(0);
  expect(motion.samples[1]).toBeLessThan(1);
  expect(motion.samples[2]).toBe(1);
  await page.screenshot({ path: testInfo.outputPath('otp-desktop.png') });
  await page.setViewportSize({ width: 320, height: 740 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('otp-mobile.png') });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await boxes.first().evaluate(input => getComputedStyle(input).transitionProperty)).toBe('none');
  await expect(page.locator('.login-stage')).toHaveCSS('animation-name', 'none');
  await boxes.nth(4).fill('4');
  await boxes.nth(5).fill('5');
  await expect(page.getByRole('alert')).toHaveText('Verification was interrupted. Enter a fresh code.');
  await expect(boxes.first()).toBeFocused();
  await boxes.first().fill('654321');
  await expect(page.getByRole('alert')).toHaveText('Your sign-in attempt has ended. Use Back to sign in to start again.');
  await expect(boxes.first()).not.toBeEditable();
  await boxes.nth(1).press('Backspace');
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByLabel('Username')).toHaveCount(0);
  expect(codes).toEqual(['092345', '654321']);
  await page.getByRole('button', { name: 'Back to sign in' }).click();
  await expect(page.getByLabel('Username')).toBeFocused();
});
