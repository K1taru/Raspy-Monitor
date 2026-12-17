import { expect, test } from '@playwright/test';

const timestamp = '2026-01-01T00:00:00Z';
const longProcessName = 'raspy-monitor-background-metrics-collector.service';
const metrics = {
  timestamp,
  uptime: 7920,
  cpu: { count: 4, temperature: 51.4, percent: 24, frequency: 1500, per_core: [20, 30, 26, 20] },
  memory: { percent: 51, used: 4294967296, total: 8589934592, available: 4294967296 },
  disk: { percent: 80.5, used: 138201072599, total: 171798691840, free: 33597619241 },
  network: { bytes_recv: 139000000000, bytes_sent: 1300000000 },
};

test.beforeEach(async ({ page }) => {
  // Exercise the production build with deterministic, disposable display data.
  await page.route('**/auth/verify', route => route.fulfill({
    json: { user: { username: 'responsive-monitor-administrator', is_admin: true } },
  }));
  await page.route('**/capabilities', route => route.fulfill({ json: { hardware_controls: false } }));
  await page.route('**/metrics/current', route => route.fulfill({ json: metrics }));
  await page.route('**/metrics/history?*', route => route.fulfill({
    json: [
      { timestamp, cpu_temp: 51.4, cpu_percent: 24, ram_percent: 51, disk_percent: 80.5 },
      { timestamp: '2026-01-01T00:01:00Z', cpu_temp: 49, cpu_percent: 22, ram_percent: 53, disk_percent: 80.5 },
    ],
  }));
  await page.route('**/processes', route => route.fulfill({
    json: [
      { pid: 217, name: longProcessName, cpu: 30, memory: 1.2, memory_mb: 100 },
      { pid: 421, name: 'rpicam-vid', cpu: 8, memory: 15.2, memory_mb: 1245 },
    ],
  }));
});

function navButton(page, name) {
  return page.getByRole('navigation', { name: 'Dashboard sections' }).getByRole('button', { name, exact: true });
}

async function expectPageFits(page, width) {
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await expect.poll(() => page.evaluate(() => document.documentElement.clientWidth)).toBe(width);
  await expect.poll(() => page.evaluate(() =>
    document.documentElement.scrollWidth - document.documentElement.clientWidth
  )).toBeLessThanOrEqual(1);
}

test('change password checks confirmation and can reveal both new entries', { tag: '@responsive' }, async ({ page, context, baseURL }) => {
  const submissions = [];
  const currentPassword = 'Current fixture passphrase';
  const nextPassword = 'A new fixture passphrase';
  await context.addCookies([{ url: baseURL, name: 'raspy-csrf', value: 'fixture-token' }]);
  await page.route('**/auth/change-password', route => {
    submissions.push(route.request().postDataJSON());
    return route.fulfill({ json: { message: 'Password changed. Sign in again.' } });
  });
  await page.setViewportSize({ width: 320, height: 740 });
  await page.goto('/');
  await page.getByLabel('Account menu').click();
  await page.getByRole('button', { name: 'Change password' }).click();

  const dialog = page.getByRole('dialog', { name: 'Change password' });
  const current = dialog.getByLabel('Current password');
  const password = dialog.getByLabel('New password', { exact: true });
  const confirmation = dialog.getByLabel('Confirm new password');
  await expect(current).toBeFocused();
  await expect(password).toHaveAttribute('type', 'password');
  await expect(confirmation).toHaveAttribute('type', 'password');
  await current.fill(currentPassword);
  await password.fill(nextPassword);
  await confirmation.fill('A different fixture passphrase');
  await dialog.getByRole('button', { name: 'Show password' }).press('Enter');
  await expect(current).toHaveAttribute('type', 'password');
  await expect(password).toHaveAttribute('type', 'text');
  await expect(confirmation).toHaveAttribute('type', 'text');
  await expect(password).toHaveValue(nextPassword);
  await dialog.getByRole('button', { name: 'Hide password' }).click();
  await expect(confirmation).toHaveAttribute('type', 'password');
  await expectPageFits(page, 320);

  await dialog.getByRole('button', { name: 'Confirm action' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Passwords do not match.');
  await expect(confirmation).toBeFocused();
  expect(submissions).toEqual([]);

  await confirmation.fill(nextPassword);
  await expect(confirmation).not.toHaveAttribute('aria-invalid', 'true');
  await confirmation.press('Enter');
  await expect(page.getByRole('button', { name: 'Access system' })).toBeVisible();
  expect(submissions).toEqual([{ password: currentPassword, new_password: nextPassword }]);
});

test('fan curve faders and numeric fields edit the same points at 320px', { tag: '@responsive' }, async ({ page, context, baseURL }) => {
  const points = [30, 33, 36, 39, 42, 45].map((temp, index) => ({ temp, speed: index * 20 }));
  const submissions = [];
  await context.addCookies([{ url: baseURL, name: 'raspy-csrf', value: 'fixture-token' }]);
  await page.route('**/capabilities', route => route.fulfill({ json: { hardware_controls: true } }));
  await page.route('**/system/governor', route => route.fulfill({ json: { current: 'ondemand', available: ['ondemand'] } }));
  await page.route('**/system/fan', route => route.fulfill({ json: { available: true, mode: 'auto', speed: 40, rpm: 1500 } }));
  await page.route('**/system/fan/curve', route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { points } });
    submissions.push(route.request().postDataJSON());
    return route.fulfill({ json: { message: 'Fan curve updated' } });
  });

  await page.setViewportSize({ width: 320, height: 740 });
  await page.goto('/?tab=control');
  const bank = page.getByRole('region', { name: 'Fan curve points' });
  const fader = bank.getByRole('slider', { name: 'Point 1 fan speed', exact: true });
  const speed = bank.getByRole('spinbutton', { name: 'Point 1 speed (%)', exact: true });
  const temperature = index => bank.getByRole('spinbutton', { name: `Point ${index} temperature (°C)`, exact: true });
  await expect(fader).toHaveCSS('writing-mode', 'vertical-lr');
  await expectPageFits(page, 320);
  expect(await bank.evaluate(element => element.scrollWidth > element.clientWidth)).toBe(true);
  await speed.fill('37');
  await expect(fader).toHaveValue('37');
  await fader.press('ArrowUp');
  await expect(speed).toHaveValue('38');

  await temperature(1).fill('90');
  await temperature(1).press('Enter');
  expect(submissions).toEqual([]);
  await page.getByRole('button', { name: 'Add Point' }).click();
  await expect(temperature(7)).toBeFocused();
  await expect(temperature(7)).toHaveValue('100');
  await expect(temperature(7)).toBeInViewport();
  await bank.getByRole('button', { name: 'Remove point 7' }).click();
  await expect(temperature(6)).toBeFocused();
  await expect(temperature(6)).toHaveValue('90');
  for (let step = 0; step < 10; step++) {
    await page.keyboard.press('Shift+Tab');
    const focusIsVisible = await bank.evaluate(element => {
      const focused = document.activeElement;
      const viewport = element.getBoundingClientRect();
      const control = focused.getBoundingClientRect();
      return element.contains(focused) && control.left >= viewport.left - 1 && control.right <= viewport.right + 1;
    });
    expect(focusIsVisible).toBe(true);
  }

  const save = page.getByRole('button', { name: 'Save Curve' });
  await temperature(6).fill('111');
  await save.click();
  await expect(temperature(6)).toBeFocused();
  expect(submissions).toEqual([]);
  await temperature(6).fill('96');
  await save.click();
  await expect(page.getByText('Fan curve saved')).toBeVisible();
  expect(submissions).toEqual([{ points: [...points.slice(1), { temp: 96, speed: 38 }] }]);
});

test.describe('Touch layouts', { tag: '@responsive' }, () => {
  test.use({
    hasTouch: true,
    isMobile: async ({ browserName }, use) => use(browserName !== 'firefox'),
  });

  test('320px phone filters processes and reaches the last column', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 740 });
    await page.goto('/?tab=processes');
    await expect(navButton(page, 'Processes')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('heading', { name: 'Running Processes' })).toBeVisible();
    await expectPageFits(page, 320);

    const table = page.getByRole('region', { name: 'Process table' });
    const rows = table.getByRole('row');
    await expect(rows.nth(1)).toContainText(longProcessName);
    await page.getByRole('button', { name: 'Sort by Used Memory' }).tap();
    await expect(rows.nth(1)).toContainText('rpicam-vid');
    const search = page.getByRole('searchbox', { name: 'Search processes' });
    await search.tap();
    await search.fill('collector');
    await expect(rows).toHaveCount(2);
    await expect(rows.nth(1)).toContainText(longProcessName);

    const status = rows.nth(1).getByRole('cell', { name: 'Running' });
    await expect(status).not.toBeInViewport();
    const tableScroll = await table.evaluate(el => {
      el.scrollLeft = el.scrollWidth;
      return el.scrollLeft;
    });
    expect(tableScroll).toBeGreaterThan(0);
    await expect(status).toBeInViewport({ ratio: 1 });
    await expectPageFits(page, 320);
  });

  test('tablet changes the history range and visible metrics by touch', async ({ page }) => {
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto('/');
    await navButton(page, 'Charts').tap();
    await expect(page.getByRole('heading', { name: 'System Performance History' })).toBeVisible();
    await expect(page).toHaveURL(/\?tab=charts$/);
    const range = page.getByRole('button', { name: '6 hours' });
    const history = page.waitForResponse(response => new URL(response.url()).searchParams.get('hours') === '6');
    await range.tap();
    expect((await history).ok()).toBe(true);
    await expect(range).toHaveAttribute('aria-pressed', 'true');
    const ram = page.getByRole('button', { name: 'RAM Usage (%)' });
    await ram.tap();
    await expect(ram).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('application', { name: 'System readings by time' })).toBeInViewport();
    await expectPageFits(page, 768);
  });

  test('short landscape keeps camera confirmation reachable and returns focus', async ({ page }) => {
    await page.setViewportSize({ width: 844, height: 390 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    const account = page.getByLabel('Account menu');
    await account.tap();
    await page.getByRole('button', { name: 'View Server' }).tap();
    const dialog = page.getByRole('dialog', { name: 'View Server' });
    await expect(dialog.getByLabel('Current password')).toBeFocused();
    await expect(dialog).toHaveCSS('animation-name', 'none');
    const confirm = dialog.getByRole('button', { name: 'Confirm action' });
    await confirm.tap({ trial: true });
    await expect(confirm).toBeInViewport({ ratio: 1 });
    await expectPageFits(page, 844);

    await dialog.getByRole('button', { name: 'Cancel' }).tap();
    await expect(dialog).toBeHidden();
    await expect(account).toBeFocused();
  });
});

test('overview reflows across both breakpoints and preserves disclosure state', { tag: '@responsive' }, async ({ page }) => {
  await page.goto('/');
  const cpu = page.getByRole('button', { name: 'CPU Performance' });
  const memory = page.getByRole('button', { name: 'Memory', exact: true });
  const disk = page.getByRole('button', { name: 'Disk Storage' });
  await cpu.press('Enter');
  await expect(cpu).toHaveAttribute('aria-expanded', 'false');
  await expect(cpu).toHaveCSS('outline-style', 'solid');

  for (const [width, columns] of [[767, 1], [768, 2], [769, 2], [1215, 2], [1216, 3], [1217, 3], [767, 1]]) {
    await test.step(`${width}px, ${columns} columns`, async () => {
      await page.setViewportSize({ width, height: 900 });
      await expectPageFits(page, width);
      await expect(cpu).toHaveAttribute('aria-expanded', 'false');

      const [cpuBox, memoryBox, diskBox] = await Promise.all([cpu.boundingBox(), memory.boundingBox(), disk.boundingBox()]);
      if (columns === 3) {
        expect(cpuBox.y).toBeCloseTo(memoryBox.y);
        expect(memoryBox.y).toBeCloseTo(diskBox.y);
        expect(cpuBox.x).toBeLessThan(memoryBox.x);
      } else {
        expect(cpuBox.y).toBeLessThan(memoryBox.y);
        if (columns === 2) expect(memoryBox.y).toBeCloseTo(diskBox.y);
        if (columns === 1) expect(memoryBox.y).toBeLessThan(diskBox.y);
      }
    });
  }
  await cpu.press('Space');
  await expect(cpu).toHaveAttribute('aria-expanded', 'true');
  await expect(page.getByText('Core 0', { exact: true })).toBeVisible();
  await expect(cpu).toHaveCSS('font-family', /^Orbitron/);
  const temperature = page.getByText('51.4', { exact: true });
  await expect(temperature).toHaveCSS('background-image', /^linear-gradient/);
  await expect(temperature).toHaveCSS('background-clip', 'text');
  await expect(page.getByText('80.5', { exact: true })).toHaveCSS('color', 'rgb(249, 199, 110)');
});

test('desktop views scale up to a shared cap on wide displays', { tag: '@responsive' }, async ({ page }) => {
  await page.route('**/cicd/status?*', route => route.fulfill({
    json: {
      projects: ['Raspy-Monitor', 'Portfolio'],
      repository: 'example/raspy-monitor',
      workflow: 'release.yml',
      allow_pull: true,
      pi: { configured: true, ready: true, checked_at: timestamp, pull: { available: true, state: 'inactive' } },
    },
  }));
  await page.goto('/?tab=cicd');
  const view = page.getByRole('main');
  for (const [width, frame, heading, control] of [
    [1280, 1120, 18, 36],
    [1520, 1260, 20.25, 40.5],
    [1808, 1400, 22.5, 45],
    [2560, 1400, 22.5, 45],
  ]) {
    await test.step(`${width}px desktop`, async () => {
      await page.setViewportSize({ width, height: 900 });
      for (const [tab, title] of [
        ['Overview', 'System Information'],
        ['Charts', 'System Performance History'],
        ['Processes', 'Running Processes'],
        ['CI/CD', 'CI/CD'],
      ]) {
        await navButton(page, tab).press('Enter');
        const panelHeading = view.getByRole('heading', { name: title, exact: true });
        await expect.poll(() => panelHeading.evaluate(el => parseFloat(getComputedStyle(el).fontSize))).toBeCloseTo(heading, 1);
        // Subpixel rounding of the responsive root size compounds across the 70rem frame.
        await expect.poll(async () => Math.abs((await view.boundingBox()).width - frame)).toBeLessThan(2);
        await expectPageFits(page, width);
      }
      const checkRelease = view.getByRole('button', { name: 'Check for release' });
      await expect.poll(() => checkRelease.evaluate(el => parseFloat(getComputedStyle(el).minHeight))).toBeCloseTo(control, 1);
      await checkRelease.click({ trial: true });
    });
  }
});

test('dashboard motion follows pointer input, keyboard input, and reduced motion', { tag: '@responsive' }, async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');

  const view = page.getByRole('main');
  const charts = navButton(page, 'Charts');
  const processes = navButton(page, 'Processes');
  const overview = navButton(page, 'Overview');
  await expect(view).toHaveCSS('animation-name', 'surface-enter');
  await expect(page.getByRole('heading', { name: 'Raspy Monitor' })).toHaveCSS('background-clip', 'text');

  await charts.click();
  await processes.click();
  await expect(view).toHaveCSS('animation-name', 'surface-enter');
  await expect(page.getByRole('heading', { name: 'Running Processes' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'System Performance History' })).toHaveCount(0);

  await overview.press('Enter');
  await expect(view).toHaveCSS('animation-name', 'none');

  const memory = page.getByRole('button', { name: 'Memory', exact: true });
  const memoryContent = page.locator('#memory-metrics');
  await memory.click();
  await expect(memoryContent).toBeHidden();
  await memory.click();
  await expect(memoryContent).toHaveCSS('transition-duration', '0.18s, 0.18s');
  await memory.press('Enter');
  await memory.press('Enter');
  await expect(memoryContent).toBeVisible();
  await expect(memoryContent).toHaveCSS('transition-duration', '0s');

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await charts.click();
  await expect(view).toHaveCSS('animation-name', 'none');
  await expect(page.getByRole('heading', { name: 'System Performance History' })).toBeVisible();
});
