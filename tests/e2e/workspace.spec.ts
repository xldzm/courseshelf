import { test, expect, type APIResponse, type Page, type Response } from '@playwright/test';

const password = process.env.DEMO_PASSWORD;
test.skip(!password, 'Set DEMO_PASSWORD to the local demo password.');

function pdf(text = 'Original workspace fixture. searchable platypus.') {
  const stream = `BT /F1 12 Tf 30 140 Td (${text}) Tj ET`;
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>', '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`];
  let result = '%PDF-1.4\n';
  const offsets: number[] = [];
  objects.forEach((object, index) => { offsets.push(result.length); result += `${index + 1} 0 obj\n${object}\nendobj\n`; });
  const xref = result.length;
  result += `xref\n0 6\n0000000000 65535 f \n${offsets.map(offset => `${String(offset).padStart(10, '0')} 00000 n \n`).join('')}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(result);
}

async function login(page: Page, username: string, secret = password!) {
  await page.goto('/login');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(secret);
  for (let attempt = 0; attempt < 3; attempt++) {
    const pending = page.waitForResponse(response => response.url().endsWith('/api/login/') && response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    const response = await pending;
    if (response.status() !== 429) { expect(response.status()).toBe(200); break; }
    await respectThrottle(response);
  }
  await expect(page.getByRole('heading', { name: 'My files', exact: true })).toBeVisible();
}

async function respectThrottle(response: APIResponse | Response) {
  const seconds = Number(response.headers()['retry-after']);
  expect(Number.isFinite(seconds) && seconds > 0 && seconds <= 60).toBe(true);
  await new Promise(resolve => setTimeout(resolve, seconds * 1000 + 250));
}

async function withoutThrottle(request: () => Promise<APIResponse>) {
  for (let attempt = 0; attempt < 4; attempt++) {
    const response = await request();
    if (response.status() !== 429) return response;
    await respectThrottle(response);
  }
  throw new Error('The API remains rate limited after the permitted retries.');
}

async function authPost(page: Page, path: string, data: Record<string, string>) {
  for (let attempt = 0; attempt < 3; attempt++) {
    const response = await page.request.post(path, { headers: { 'X-CSRFToken': await token(page) }, data });
    if (response.status() !== 429) return response;
    await respectThrottle(response);
  }
  throw new Error('Authentication remains throttled after the permitted retries.');
}

async function token(page: Page) { return (await (await page.request.get('/api/session/')).json()).csrf_token as string; }

async function isolatedMember(page: Page, prefix: string) {
  await login(page, 'demo_admin');
  const invitation = await (await page.request.post('/api/manage/invitations/', { headers: { 'X-CSRFToken': await token(page) } })).json();
  await page.request.post('/api/logout/', { headers: { 'X-CSRFToken': await token(page) } });
  const username = `${prefix}_${Date.now()}`;
  const secret = 'Independent-browser-fixture-634!';
  const registered = await authPost(page, '/api/register/', { username, password: secret, invitation: invitation.invitation });
  expect(registered.status()).toBe(201);
  const member = (await registered.json()).user;
  await page.goto('/files');
  await expect(page.getByRole('heading', { name: 'My files', exact: true })).toBeVisible();
  return { username, secret, id: member.id as number };
}

test('100-file organization, real drag and drop, compact density, stable scrolled menus, routes and dark/mobile layout', async ({ page }, testInfo) => {
  test.setTimeout(180000);
  page.setDefaultTimeout(15000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await isolatedMember(page, 'e2e_files');
  const csrf = await token(page);
  const ids: string[] = [];
  const folders: string[] = [];
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    for (let index = 0; index < 101; index++) {
      const response = await page.request.post('/api/resources/', { headers: { 'X-CSRFToken': csrf }, multipart: { title: `E2E file ${String(index).padStart(3, '0')}`, tags: '["e2e-workspace"]', file: { name: `original-${index}.pdf`, mimeType: 'application/pdf', buffer: pdf(`Original workspace fixture ${index}.`) } } });
      expect(response.status()).toBe(201);
      ids.push((await response.json()).id);
    }
    await page.reload();
    await expect(page.locator('.resource-row')).toHaveCount(25);
    const visibleCount = await page.locator('.resource-row').evaluateAll(rows => rows.filter(row => { const rect = row.getBoundingClientRect(); return rect.top >= 64 && rect.bottom <= innerHeight; }).length);
    expect(visibleCount).toBeGreaterThanOrEqual(10);
    await page.getByLabel('Select all files on this page').check();
    await expect(page.getByRole('button', { name: 'Clear', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await expect(page).toHaveURL(/page=2/);
    await expect(page.getByRole('button', { name: 'Clear', exact: true })).toHaveCount(0);
    await expect(page.getByLabel('Select all files on this page')).not.toBeChecked();
    await page.reload();
    await expect(page).toHaveURL(/page=2/);
    await expect(page.locator('.resource-row')).toHaveCount(25);
    await page.getByLabel('Files per page').selectOption('100');
    await expect(page.locator('.resource-row')).toHaveCount(100);
    await page.getByTestId('workspace-scroll').evaluate(element => { element.scrollTop = 450; });
    const headerBefore = await page.locator('.topbar').boundingBox();
    const sidebarBefore = await page.getByRole('complementary', { name: 'Sidebar', exact: true }).boundingBox();
    const scrollBefore = await page.getByTestId('workspace-scroll').evaluate(element => element.scrollTop);
    for (let index = 0; index < 3; index++) {
      await page.getByRole('button', { name: 'Account menu' }).click();
      await expect(page.getByRole('menuitem', { name: 'Profile', exact: true })).toBeVisible();
      expect(await page.locator('.topbar').boundingBox()).toEqual(headerBefore);
      expect(await page.getByRole('complementary', { name: 'Sidebar', exact: true }).boundingBox()).toEqual(sidebarBefore);
      expect(await page.getByTestId('workspace-scroll').evaluate(element => element.scrollTop)).toBe(scrollBefore);
      await page.keyboard.press('Escape');
      await expect(page.getByRole('menu')).toHaveCount(0);
      expect(await page.getByTestId('workspace-scroll').evaluate(element => element.scrollTop)).toBe(scrollBefore);
    }
    await page.getByRole('button', { name: 'Account menu' }).click();
    await page.getByRole('menuitem', { name: 'Profile', exact: true }).click();
    await expect(page).toHaveURL('/account/profile');
    expect(await page.locator('.topbar').boundingBox()).toEqual(headerBefore);
    await page.goBack();
    await expect(page.locator('.resource-row')).toHaveCount(100);
    await page.getByTestId('workspace-scroll').evaluate(element => { element.scrollTop = 0; });
    await page.screenshot({ path: testInfo.outputPath('files-light-desktop.png') });
    await page.getByRole('button', { name: 'Switch to dark mode' }).click();
    await expect(page.locator('html')).toHaveClass(/dark/);
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/dark/);
    await expect(page.locator('.resource-row')).toHaveCount(100);
    await page.screenshot({ path: testInfo.outputPath('files-dark-desktop.png') });
    await page.getByRole('button', { name: 'Collapse sidebar' }).click();
    await expect(page.locator('.app-shell')).toHaveClass(/collapsed/);
    await page.getByRole('button', { name: 'Expand sidebar' }).click();
    for (const name of ['Alpha', 'Beta']) {
      await page.getByRole('button', { name: 'New folder', exact: true }).last().click();
      const dialog = page.getByRole('dialog', { name: 'New folder', exact: true });
      await dialog.getByLabel('Folder name').fill(name);
      await dialog.getByRole('button', { name: 'Save folder' }).click();
      await expect(dialog).not.toBeVisible();
    }
    const folderData = await (await page.request.get('/api/folders/')).json();
    const alpha = folderData.results.find((item: { name: string }) => item.name === 'Alpha');
    const beta = folderData.results.find((item: { name: string }) => item.name === 'Beta');
    folders.push(alpha.id, beta.id);
    await page.getByLabel('Select all files on this page').check();
    await page.getByRole('button', { name: 'Move', exact: true }).click();
    const move = page.getByRole('dialog', { name: 'Move to folder' });
    await move.getByRole('button', { name: 'Alpha', exact: true }).click();
    await move.getByRole('button', { name: 'Move here' }).click();
    await expect(move).not.toBeVisible();
    expect((await (await page.request.get(`/api/resources/?scope=mine&folder_id=${alpha.id}`)).json()).count).toBe(100);
    await page.getByRole('link', { name: /^Alpha/ }).click();
    await page.getByLabel('Files per page').selectOption('100');
    await expect(page.locator('.resource-row')).toHaveCount(100);
    await page.getByLabel('Select all files on this page').check();
    await page.locator('.resource-row').first().dragTo(page.locator(`[data-drop-target="${beta.id}"]`));
    await expect(page.locator('.resource-row')).toHaveCount(0);
    expect((await (await page.request.get(`/api/resources/?scope=mine&folder_id=${beta.id}`)).json()).count).toBe(100);
    await page.locator(`[data-folder-id="${alpha.id}"]`).dragTo(page.locator(`[data-drop-target="${beta.id}"]`));
    await expect.poll(async () => (await (await page.request.get(`/api/folders/${alpha.id}/`)).json()).parent_id).toBe(beta.id);
    await page.getByRole('button', { name: 'Expand folder Beta', exact: true }).click();
    await expect(page.getByRole('link', { name: /^Alpha/ }).first()).toBeVisible();
    await page.getByRole('link', { name: /^Beta/ }).first().click();
    await expect(page.locator('.resource-row')).toHaveCount(25);
    const originalFile = await page.locator('.resource-row').first().getAttribute('data-resource-id');
    await page.route('**/api/resources/bulk/', route => route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ detail: 'Simulated folder conflict. Nothing moved.' }) }));
    await page.locator('.resource-row').first().dragTo(page.locator('[data-drop-target="unfiled"]'));
    await expect(page.getByText('Simulated folder conflict. Nothing moved.', { exact: true })).toBeVisible();
    await expect(page.locator(`.resource-row[data-resource-id="${originalFile}"]`)).toBeVisible();
    await page.unroute('**/api/resources/bulk/');
    await expect(page.locator('[data-sonner-toast]')).toHaveCount(0, { timeout: 15000 });
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.getByRole('button', { name: 'Open sidebar' }).click();
    const navigation = page.getByRole('dialog', { name: 'Navigation', exact: true });
    await expect(navigation).toBeVisible();
    const drawerBounds = await navigation.boundingBox();
    expect(drawerBounds?.x).toBe(0);
    expect(drawerBounds?.y).toBe(0);
    await expect(navigation).toHaveCSS('opacity', '1');
    await page.screenshot({ path: testInfo.outputPath('files-mobile-drawer.png') });
    await navigation.getByRole('button', { name: 'Switch to light mode' }).click();
    await navigation.getByRole('link', { name: 'My files', exact: true }).click();
    await expect(navigation).not.toBeVisible();
    await expect(page.locator('.resource-row')).toHaveCount(25);
    await page.screenshot({ path: testInfo.outputPath('files-mobile.png') });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole('link', { name: /^Beta/ }).click();
    await page.getByLabel('Files per page').selectOption('100');
    const betaFiles = await withoutThrottle(() => page.request.get(`/api/resources/?scope=mine&folder_id=${beta.id}&page_size=100`));
    expect(betaFiles.status()).toBe(200);
    expect((await betaFiles.json()).count).toBe(100);
    const rateLimitNotice = page.getByRole('alert').filter({ hasText: 'Request was throttled.' }).getByRole('button', { name: 'Try again' });
    if (await rateLimitNotice.isVisible().catch(() => false)) await rateLimitNotice.click();
    await expect(page.locator('.resource-row')).toHaveCount(100, { timeout: 30000 });
    const deleting = await page.locator('.resource-row').evaluateAll(rows => rows.map(row => row.getAttribute('data-resource-id')!));
    await page.getByLabel('Select all files on this page').check();
    await page.getByRole('button', { name: 'Delete', exact: true }).click();
    const deletion = page.getByRole('dialog', { name: 'Confirm deletion' });
    await expect(deletion.getByText(/Permanently delete 100 file/)).toBeVisible();
    await expect(deletion.getByText(/Shared files will also disappear/)).toBeVisible();
    let deletionStatus = 0;
    for (let attempt = 0; attempt < 4; attempt++) {
      const deleted = page.waitForResponse(response => response.url().endsWith('/api/resources/bulk/') && response.request().method() === 'POST');
      await deletion.getByRole('button', { name: 'Delete permanently' }).click();
      const response = await deleted;
      deletionStatus = response.status();
      if (deletionStatus !== 429) break;
      await respectThrottle(response);
    }
    expect(deletionStatus).toBe(200);
    for (const identifier of deleting) ids.splice(ids.indexOf(identifier), 1);
    await expect(deletion).not.toBeVisible();
    await expect.poll(async () => (await (await page.request.get(`/api/resources/?scope=mine&folder_id=${beta.id}&page_size=100`)).json()).count, { timeout: 15000 }).toBe(0);
    await expect(page.locator('.resource-row')).toHaveCount(0, { timeout: 15000 });
    expect(errors).toEqual([]);
  } finally {
    testInfo.setTimeout(testInfo.timeout + 90000);
    await page.unrouteAll({ behavior: 'wait' });
    for (let index = 0; index < ids.length; index += 100) {
      const response = await withoutThrottle(() => page.request.post('/api/resources/bulk/', { headers: { 'X-CSRFToken': csrf }, data: { action: 'delete', ids: ids.slice(index, index + 100) } }));
      expect(response.status()).toBe(200);
    }
    for (const identifier of folders) {
      const response = await withoutThrottle(() => page.request.delete(`/api/folders/${identifier}/`, { headers: { 'X-CSRFToken': csrf } }));
      expect([200, 204]).toContain(response.status());
    }
  }
});

test('in-app management invites, disables, moderates and loses access after privacy revocation', async ({ page, browser }, testInfo) => {
  test.setTimeout(180000);
  page.setDefaultTimeout(15000);
  await isolatedMember(page, 'e2e_manage');
  const studentSession = await (await page.request.get('/api/session/')).json();
  const studentId = studentSession.user.id;
  const csrf = studentSession.csrf_token;
  const identifiers: string[] = [];
  for (const visibility of ['public', 'private']) {
    const response = await page.request.post('/api/resources/', { headers: { 'X-CSRFToken': csrf }, multipart: { title: `E2E moderation ${visibility} ${studentId}`, visibility, file: { name: 'moderation.pdf', mimeType: 'application/pdf', buffer: pdf(`Original moderation fixture ${visibility} ${studentId}.`) } } });
    expect(response.status()).toBe(201);
    identifiers.push((await response.json()).id);
  }
  const discussion = await page.request.post(`/api/resources/${identifiers[0]}/comments/`, { headers: { 'X-CSRFToken': csrf }, data: { body: 'Original test comment to moderate.' } });
  expect(discussion.status()).toBe(201);
  const adminContext = await browser.newContext({ baseURL: 'http://127.0.0.1:5173', viewport: { width: 1440, height: 900 } });
  const admin = await adminContext.newPage();
  try {
    await login(admin, 'demo_admin');
    await admin.getByRole('link', { name: 'Invitations', exact: true }).click();
    await expect(admin).toHaveURL('/manage/invitations');
    await admin.getByRole('button', { name: 'Create invitation' }).click();
    await expect(admin.getByRole('dialog', { name: 'Invitation created' })).toBeVisible();
    await admin.getByRole('button', { name: 'Close dialog' }).click();
    const firstInvitation = admin.locator('[data-invitation-id]').first();
    await firstInvitation.getByRole('button', { name: 'Revoke', exact: true }).click();
    await admin.getByRole('dialog', { name: 'Revoke invitation' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(firstInvitation).toContainText('revoked');
    await admin.getByRole('link', { name: 'Shared content', exact: true }).click();
    await admin.getByLabel('Search shared content').fill(`E2E moderation`);
    await admin.getByRole('button', { name: 'Search', exact: true }).click();
    await expect(admin.getByRole('button', { name: `E2E moderation private ${studentId}`, exact: true })).toHaveCount(0);
    const row = admin.locator(`[data-managed-resource="${identifiers[0]}"]`);
    await row.getByRole('button', { name: 'Block', exact: true }).click();
    await admin.getByRole('dialog', { name: 'Block content' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(row.getByRole('button', { name: 'Unblock', exact: true })).toBeVisible();
    await row.getByRole('button', { name: `Review E2E moderation public ${studentId}` }).click();
    const review = admin.getByRole('dialog', { name: 'Review shared content' });
    await expect(review).toContainText('Original test comment to moderate.');
    await review.getByRole('button', { name: 'Remove comment' }).click();
    await review.getByRole('button', { name: 'Confirm removal' }).click();
    await expect(review).not.toContainText('Original test comment to moderate.');
    await page.request.patch(`/api/resources/${identifiers[0]}/`, { headers: { 'X-CSRFToken': csrf }, data: { visibility: 'private' } });
    await expect(review.getByRole('heading', { name: 'Content unavailable' })).toBeVisible({ timeout: 25000 });
    await expect(review.getByText(`E2E moderation public ${studentId}`, { exact: true })).toHaveCount(0);
    await review.getByRole('button', { name: 'Close dialog' }).click();
    await admin.getByRole('link', { name: 'Users', exact: true }).click();
    await admin.getByLabel('Search users').fill(studentSession.user.username);
    await admin.getByRole('button', { name: 'Search', exact: true }).click();
    const memberRow = admin.locator(`[data-user-id="${studentId}"]`);
    await memberRow.getByRole('button', { name: 'Disable', exact: true }).click();
    await admin.getByRole('dialog', { name: 'Disable account' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(memberRow.getByRole('button', { name: 'Enable', exact: true })).toBeVisible();
    expect((await page.request.get('/api/resources/?scope=mine')).status()).toBe(403);
    await admin.screenshot({ path: testInfo.outputPath('users-management.png') });
    await memberRow.getByRole('button', { name: 'Enable', exact: true }).click();
    await admin.getByRole('dialog', { name: 'Enable account' }).getByRole('button', { name: 'Confirm', exact: true }).click();
    await expect(memberRow.getByRole('button', { name: 'Disable', exact: true })).toBeVisible();
    expect(adminContext.pages()).toHaveLength(1);
  } finally {
    testInfo.setTimeout(testInfo.timeout + 20000);
    const adminToken = await token(admin);
    await admin.request.patch(`/api/manage/users/${studentId}/`, { headers: { 'X-CSRFToken': adminToken }, data: { is_active: true } });
    await authPost(page, '/api/login/', { username: studentSession.user.username, password: 'Independent-browser-fixture-634!' });
    const cleanup = await page.request.post('/api/resources/bulk/', { headers: { 'X-CSRFToken': await token(page) }, data: { action: 'delete', ids: identifiers } });
    expect(cleanup.status()).toBe(200);
    await adminContext.close();
  }
});
