import { test, expect, type Page } from '@playwright/test';

const password = process.env.DEMO_PASSWORD;
test.skip(!password, 'Set DEMO_PASSWORD to the password used by seed_demo.');

async function login(page: Page, username: string, value = password!) {
  await page.goto('/');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(value);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'My files', exact: true })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole('button', { name: 'Account menu' }).click();
  await page.getByRole('menuitem', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
}

test('profile persists, keyboard menu works, and account switching clears private state', async ({ page }, testInfo) => {
  await login(page, 'demo_alice');
  const original = await (await page.request.get('/api/profile/')).json();
  try {
    await page.getByRole('button', { name: 'Account menu' }).focus();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('menuitem', { name: 'Profile', exact: true })).toBeVisible();
    await page.getByRole('menuitem', { name: 'Profile', exact: true }).click();
    await page.getByLabel('Display name', { exact: true }).fill('Alice · 数据库');
    await page.getByLabel('Bio', { exact: true }).fill('Private biography sentinel for Alice only.');
    await page.getByRole('radio', { name: 'blue', exact: true }).check();
    await page.getByRole('button', { name: 'Save profile' }).click();
    await expect(page.getByText('Profile updated.', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Account menu' })).toContainText('Alice · 数据库');
    await page.screenshot({ path: testInfo.outputPath('profile-desktop.png'), fullPage: true });
    await page.reload();
    await page.getByRole('button', { name: 'Account menu' }).click();
    await page.getByRole('menuitem', { name: 'Profile', exact: true }).click();
    await expect(page.getByLabel('Display name', { exact: true })).toHaveValue('Alice · 数据库');
    await expect(page.getByLabel('Username', { exact: true })).toHaveAttribute('readonly', '');
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole('button', { name: 'Save profile' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: testInfo.outputPath('profile-mobile.png'), fullPage: true });
    await signOut(page);
    await login(page, 'demo_bob');
    await page.getByRole('button', { name: 'Account menu' }).click();
    await page.getByRole('menuitem', { name: 'Profile', exact: true }).click();
    await expect(page.getByLabel('Username', { exact: true })).toHaveValue('demo_bob');
    await expect(page.getByLabel('Bio', { exact: true })).not.toHaveValue('Private biography sentinel for Alice only.');
    await expect(page.getByText('Private biography sentinel for Alice only.', { exact: true })).toHaveCount(0);
  } finally {
    testInfo.setTimeout(testInfo.timeout + 15000);
    await page.request.post('/api/logout/', { headers: { 'X-CSRFToken': (await (await page.request.get('/api/session/')).json()).csrf_token } });
    const token = (await (await page.request.get('/api/session/')).json()).csrf_token;
    await page.request.post('/api/login/', { data: { username: 'demo_alice', password }, headers: { 'X-CSRFToken': token } });
    const signedIn = await (await page.request.get('/api/session/')).json();
    await page.request.patch('/api/profile/', { data: { display_name: original.display_name, bio: original.bio, avatar_color: original.avatar_color }, headers: { 'X-CSRFToken': signedIn.csrf_token } });
  }
});

test('shelf stays mounted through idle refresh, optimistic saves and rollback; dialog geometry stays fixed', async ({ page }) => {
  await login(page, 'demo_bob');
  await page.getByRole('link', { name: 'Shared library', exact: true }).click();
  const firstCard = page.locator('.resource-row').first();
  await expect(firstCard).toBeVisible();
  const title = await firstCard.locator('.file-name').innerText();
  const identifier = await firstCard.getAttribute('data-resource-id');
  const original = await (await page.request.get(`/api/resources/${identifier}/`)).json();
  const card = page.locator(`[data-resource-id="${identifier}"]`);
  const position = await card.boundingBox();
  await card.evaluate(element => {
    const tracked = window as typeof window & { shelfProbe?: { element: Element; unmounted: boolean; observer: MutationObserver } };
    const observer = new MutationObserver(() => { if (tracked.shelfProbe && !element.isConnected) tracked.shelfProbe.unmounted = true; });
    tracked.shelfProbe = { element, unmounted: false, observer };
    observer.observe(document.getElementById('root')!, { childList: true, subtree: true });
  });
  try {
    await page.route('**/api/resources/?*', async route => { await new Promise(resolve => setTimeout(resolve, 600)); await route.continue(); });
    await page.waitForResponse(response => response.url().includes('/api/resources/?') && response.request().method() === 'GET', { timeout: 26000 });
    expect(await card.boundingBox()).toEqual(position);
    await card.getByRole('button', { name: new RegExp(`^(Save|Unsave) `) }).click();
    await expect(card.getByRole('button', { name: new RegExp(`^(Save|Unsave) `) })).toHaveAttribute('aria-pressed', String(!original.is_bookmarked));
    await expect(card.getByRole('button', { name: new RegExp(`^(Save|Unsave) `) })).toBeEnabled();
    expect(await card.boundingBox()).toEqual(position);
    expect(await page.evaluate(() => (window as typeof window & { shelfProbe?: { unmounted: boolean } }).shelfProbe?.unmounted)).toBe(false);
    await page.route(`**/api/resources/${identifier}/bookmark/`, route => route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Simulated save failure.' }) }));
    await card.getByRole('button', { name: new RegExp(`^(Save|Unsave) `) }).click();
    await expect(page.getByText('Simulated save failure.', { exact: true })).toBeVisible();
    await expect(card.getByRole('button', { name: new RegExp(`^(Save|Unsave) `) })).toHaveAttribute('aria-pressed', String(!original.is_bookmarked));
    await page.unroute(`**/api/resources/${identifier}/bookmark/`);
    await card.getByRole('button', { name: title, exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Resource details' });
    await expect(dialog.getByRole('heading', { name: title, exact: true })).toBeVisible();
    const before = await dialog.boundingBox();
    const save = dialog.getByRole('button', { name: /^(Save resource|Saved)$/ });
    const buttonBefore = await save.boundingBox();
    await save.click();
    await expect(save).toBeEnabled();
    expect(await dialog.boundingBox()).toEqual(before);
    expect(await save.boundingBox()).toEqual(buttonBefore);
    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(card.locator('.file-name')).toBeFocused();
  } finally {
    await page.unrouteAll({ behavior: 'wait' });
    const token = (await (await page.request.get('/api/session/')).json()).csrf_token;
    await page.request.fetch(`/api/resources/${identifier}/bookmark/`, { method: original.is_bookmarked ? 'PUT' : 'DELETE', headers: { 'X-CSRFToken': token } });
  }
});

test('invited registration, confirmation feedback, and password change work end to end', async ({ page }) => {
  await login(page, 'demo_admin');
  const session = await (await page.request.get('/api/session/')).json();
  const invitation = await (await page.request.post('/api/invitations/', { headers: { 'X-CSRFToken': session.csrf_token } })).json();
  await signOut(page);
  await page.getByRole('button', { name: 'Join CourseShelf' }).click();
  const username = `e2e_account_${Date.now()}`;
  const initial = 'Fresh-account-reliable-943!';
  const changed = 'Updated-account-reliable-521!';
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Display name', { exact: false }).fill('E2E Test Student');
  await page.getByLabel('Password', { exact: true }).fill(initial);
  await page.getByLabel('Confirm password', { exact: true }).fill('Different-password-851!');
  await page.getByLabel('Invitation code', { exact: true }).fill(invitation.invitation);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('alert')).toContainText('The passwords do not match.');
  await page.getByLabel('Confirm password', { exact: true }).fill(initial);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'My files', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Account menu' }).click();
  await page.getByRole('menuitem', { name: 'Password & security' }).click();
  await page.getByLabel('Current password', { exact: true }).fill(initial);
  await page.getByLabel('New password', { exact: true }).fill(changed);
  await page.getByLabel('Confirm new password', { exact: true }).fill(changed);
  await page.getByRole('button', { name: 'Update password' }).click();
  await expect(page.getByText('Password changed. Your other sessions have been signed out.', { exact: true })).toBeVisible();
  await signOut(page);
  await login(page, username, changed);
  await expect(page.getByRole('button', { name: 'Account menu' })).toContainText('E2E Test Student');
});
