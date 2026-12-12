const { test, expect } = require('@playwright/test');

test.describe('landing', () => {
  test('loads clean, same-origin only, title', async ({ page, baseURL }) => {
    const errors = [], bad = [], origins = new Set();
    page.on('console', m => m.type() === 'error' && errors.push(m.text()));
    page.on('pageerror', e => errors.push(String(e)));
    page.on('requestfailed', r => bad.push(`${r.url()} ${r.failure()?.errorText}`));
    page.on('response', r => r.status() >= 400 && bad.push(`${r.url()} ${r.status()}`));
    page.on('request', r => { const u = new URL(r.url()); if (/^https?:$/.test(u.protocol)) origins.add(u.origin); });
    await page.goto('/index.html');
    await page.waitForLoadState('networkidle');
    await expect(page).toHaveTitle(/Partcite/);
    expect(errors).toEqual([]);
    expect(bad).toEqual([]);
    expect([...origins]).toEqual([new URL(baseURL).origin]);
  });

  test('sample report: colsongroup.com, A 3/6, B 3/6, 12 rows, not synthetic', async ({ page }) => {
    await page.goto('/index.html');
    await expect(page.locator('#overview .app__site')).toHaveText('colsongroup.com');
    const scores = page.locator('#overview .score');
    await expect(scores).toHaveCount(2);
    await expect(scores.nth(0)).toContainText('Starting page A');
    await expect(scores.nth(0).locator('.score__num')).toHaveText('3 / 6');
    await expect(scores.nth(1)).toContainText('Starting page B');
    await expect(scores.nth(1).locator('.score__num')).toHaveText('3 / 6');
    await expect(page.locator('#rows .qrow')).toHaveCount(12);
    await expect(page.locator('.tag--synthetic')).toHaveCount(0);
    await expect(page.getByText('Synthetic data')).toHaveCount(0);
  });

  test('FAQ items present', async ({ page }) => {
    await page.goto('/index.html');
    const h3 = page.locator('#faq .faq__item h3');
    await expect(h3).toHaveCount(7);
    for (const t of ['What Partcite keeps about an audit', 'Why audit scores change between runs', 'What the audit measures', 'How many audits you can run'])
      await expect(h3.filter({ hasText: t })).toHaveCount(1);
  });

  test('seeded-failure demo: synthetic tag, wheel-vs-caster claim contradicted by code', async ({ page }) => {
    await page.goto('/index.html?demo=seeded-failure');
    await expect(page.locator('#overview .tag--synthetic')).toHaveText('Synthetic data');
    const row = page.locator('#evidence-body tr', { has: page.locator('th', { hasText: 'Product type' }) });
    await expect(row.locator('.tag--contradicted')).toHaveText('Contradicted');
    await expect(row.locator('.badge-by')).toHaveText('Checked by code');
    await expect(row).toContainText('wheel');
  });
});
