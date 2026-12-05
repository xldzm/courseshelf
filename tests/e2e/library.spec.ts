import { test, expect, type Page } from '@playwright/test';

const password = process.env.DEMO_PASSWORD;
test.skip(!password, 'Set DEMO_PASSWORD to the password used by seed_demo.');

async function login(page: Page, username: string) {
  await page.goto('http://127.0.0.1:5173/');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  const heading = page.getByRole('heading', { name: 'My files', exact: true });
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      await expect(heading).toBeVisible({ timeout: 5000 });
      break;
    } catch (error) {
      const alert = page.getByRole('alert').first();
      const notice = await alert.isVisible().catch(() => false) ? await alert.innerText() : '';
      const retry = notice.match(/Expected available in (\d+) seconds/);
      if (!retry || attempt === 2) throw error;
      await page.waitForTimeout((Number(retry[1]) + 1) * 1000);
      await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    }
  }
  await page.getByRole('link', { name: 'Shared library', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Shared library', exact: true })).toBeVisible();
}

function originalPdf(marker = 'searchableplatypus transactions.') {
  const stream = `BT /F1 12 Tf 30 140 Td (Original browser test: ${marker}) Tj ET`;
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = [0];
  objects.forEach((object, index) => { offsets.push(pdf.length); pdf += `${index + 1} 0 obj\n${object}\nendobj\n`; });
  const xref = pdf.length;
  pdf += `xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map(offset => `${String(offset).padStart(10, '0')} 00000 n \n`).join('')}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(pdf);
}

test('shared shelf, English and Chinese search, responsive layout', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await login(page, 'demo_admin');
  const token = (await (await page.request.get('/api/session/')).json()).csrf_token;
  const fixtures: string[] = [];
  const stamp = Date.now();
  const chineseTitle = `E2E 数据库事务与并发控制 ${stamp}`;
  const englishTitle = `E2E Vectors and spaces ${stamp}`;
  try {
    for (const [index, sample] of [{ title: chineseTitle, description: '数据库课程原创检索测试资料' }, { title: englishTitle, description: 'Original retrieval fixture: eigenvectors and linear algebra.' }].entries()) {
      const uploaded = await page.request.post('/api/resources/', { headers: { 'X-CSRFToken': token }, multipart: { ...sample, visibility: 'public', tags: '["e2e-fixture"]', file: { name: 'e2e-search.pdf', mimeType: 'application/pdf', buffer: originalPdf(`search fixture ${index}`) } } });
      expect(uploaded.status()).toBe(201);
      fixtures.push((await uploaded.json()).id);
    }
  const total = (await (await page.request.get('/api/resources/?scope=shared')).json()).count;
  await page.reload();
  await expect(page.locator('.resource-row[data-resource-id]')).toHaveCount(Math.min(total, 25));
  await page.screenshot({ path: testInfo.outputPath('shared-shelf-desktop.png'), fullPage: true });
  await page.getByRole('textbox', { name: 'Search resources' }).fill('数据库');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByRole('button', { name: chineseTitle, exact: true })).toBeVisible();
  await page.getByRole('textbox', { name: 'Search resources' }).fill('eigenvectors');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByRole('button', { name: englishTitle, exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Clear filters', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator('.resource-row[data-resource-id]')).toHaveCount(Math.min(total, 25));
  await page.screenshot({ path: testInfo.outputPath('shared-shelf-mobile.png'), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
  } finally {
    testInfo.setTimeout(testInfo.timeout + 15000);
    for (const identifier of fixtures) await page.request.delete(`/api/resources/${identifier}/`, { headers: { 'X-CSRFToken': token } });
  }
});

test('upload, parse, share, discuss, revoke and delete across two real sessions', async ({ page, browser }) => {
  await login(page, 'demo_alice');
  const title = `Browser test ${Date.now()}`;
  const csrf = (await (await page.request.get('/api/session/')).json()).csrf_token;
  const uploaded = await page.request.post('/api/resources/', { headers: { 'X-CSRFToken': csrf }, multipart: { title, file: { name: 'original-test.pdf', mimeType: 'application/pdf', buffer: originalPdf() } } });
  expect(uploaded.status()).toBe(201);
  await page.getByRole('link', { name: 'My files', exact: true }).click();
  await page.reload();
  await page.getByRole('button', { name: title, exact: true }).click();
  const detail = page.getByRole('region', { name: 'Resource details' });
  await expect(detail.getByRole('heading', { name: title })).toBeVisible();
  await expect(detail.locator('.file-info')).toContainText('Full text ready', { timeout: 20000 });
  await expect(detail.locator('.visibility-badge')).toHaveText('Private');
  await detail.getByRole('button', { name: 'Edit details' }).click();
  await page.getByLabel('Who can access this?').selectOption('public');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(detail.locator('.visibility-badge')).toHaveText('Shared');

  const bobContext = await browser.newContext({ baseURL: 'http://127.0.0.1:5173' });
  const bobPage = await bobContext.newPage();
  await login(bobPage, 'demo_bob');
  await bobPage.getByRole('textbox', { name: 'Search resources' }).fill('searchableplatypus');
  await bobPage.getByRole('button', { name: 'Search', exact: true }).click();
  await bobPage.getByRole('button', { name: title, exact: true }).click();
  const bobDetail = bobPage.getByRole('dialog', { name: 'Resource details' });
  await bobDetail.getByRole('button', { name: 'Save resource', exact: true }).click();
  await expect(bobDetail.getByRole('button', { name: 'Saved', exact: true })).toBeVisible();
  await bobDetail.getByRole('combobox').selectOption('5');
  await expect(bobDetail).toContainText('5.0 out of 5');
  await bobDetail.getByLabel('Your comment', { exact: true }).fill('Helpful original browser-test note.');
  await bobDetail.getByRole('button', { name: 'Post comment' }).click();
  await expect(bobDetail).toContainText('Helpful original browser-test note.');

  await detail.getByRole('button', { name: 'Edit details' }).click();
  await page.getByLabel('Who can access this?').selectOption('private');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(detail.locator('.visibility-badge')).toHaveText('Private');
  await bobDetail.getByRole('button', { name: 'Close dialog' }).click();
  await bobPage.getByRole('link', { name: 'Saved', exact: true }).click();
  await expect(bobPage.getByRole('heading', { name: 'Resource unavailable' })).toBeVisible();
  await expect(bobPage.getByText(title, { exact: true })).toHaveCount(0);
  await bobPage.getByLabel('Search resources', { exact: true }).fill('searchableplatypus');
  await bobPage.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(bobPage.getByRole('heading', { name: 'No matching files', exact: true })).toBeVisible();
  await bobPage.getByRole('button', { name: 'Clear filters', exact: true }).click();
  await bobPage.getByLabel('Sort resources').selectOption('rating');
  await expect(bobPage.getByRole('heading', { name: 'Resource unavailable' })).toBeVisible();
  const saved = await (await bobContext.request.get('/api/bookmarks/')).json();
  const unavailable = saved.results.find((item: { available: boolean }) => !item.available);
  expect(Object.keys(unavailable).sort()).toEqual(['available', 'id']);
  await bobPage.getByRole('button', { name: 'Remove bookmark', exact: true }).click();
  await detail.getByRole('button', { name: 'Delete resource', exact: true }).click();
  await detail.getByRole('button', { name: 'Confirm deletion' }).click();
  await expect(detail).not.toBeVisible();
  await bobContext.close();
});

test('restricted resources stay private until an owner grants a member access', async ({ page, browser }) => {
  await login(page, 'demo_alice');
  const title = `Restricted browser test ${Date.now()}`;
  const csrf = (await (await page.request.get('/api/session/')).json()).csrf_token;
  const upload = await page.request.post('/api/resources/', {
    headers: { 'X-CSRFToken': csrf },
    multipart: { title, visibility: 'restricted', file: { name: 'restricted-test.pdf', mimeType: 'application/pdf', buffer: originalPdf('restricted access control') } },
  });
  expect(upload.status()).toBe(201);
  const resource = await upload.json();
  const bobContext = await browser.newContext({ baseURL: 'http://127.0.0.1:5173' });
  const bobPage = await bobContext.newPage();
  try {
    await login(bobPage, 'demo_bob');
    expect((await bobPage.request.get(`/api/resources/${resource.id}/`)).status()).toBe(404);

    await page.getByRole('link', { name: 'My files', exact: true }).click();
    await page.reload();
    await page.getByRole('button', { name: `Actions for ${title}` }).click();
    await page.getByRole('menuitem', { name: 'Manage members', exact: true }).click();
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Specified members', exact: true })).toBeVisible();
    await page.getByRole('textbox', { name: 'Search members' }).fill('demo_bob');
    await page.getByRole('button', { name: /demo_bob/ }).click();
    await expect(page.getByRole('button', { name: 'Remove demo_bob' })).toBeVisible();
    await expect.poll(async () => (await bobPage.request.get(`/api/resources/${resource.id}/`)).status()).toBe(200);

    await page.getByRole('button', { name: 'Remove demo_bob' }).click();
    await expect(page.getByRole('button', { name: 'Remove demo_bob' })).toHaveCount(0);
    await expect.poll(async () => (await bobPage.request.get(`/api/resources/${resource.id}/`)).status()).toBe(404);
  } finally {
    await page.request.delete(`/api/resources/${resource.id}/`, { headers: { 'X-CSRFToken': csrf } });
    await bobContext.close();
  }
});
