const { test, expect } = require('@playwright/test');
const { view, mockApi, startAudit, json } = require('./helpers');

const WIDTHS = [1440, 1280, 375];
const PAGES = [['landing', '/index.html', null], ['seeded-failure', '/index.html?demo=seeded-failure', null],
  ['progress', '/index.html?state=progress', 'progress'], ['unreadable', '/index.html?state=unreadable', 'unreadable'],
  ['no-skus', '/index.html?state=no-skus', 'no-skus'], ['no-questions', '/index.html?state=no-questions', 'no-questions'],
  ['limit', '/index.html?state=limit', 'limit'],
  ['provider', null, 'provider'], ['done', '/index.html?state=done', 'done']];

for (const w of WIDTHS) for (const [name, url, v] of PAGES) {
  test(`no horizontal overflow at ${w}px: ${name}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: 800 });
    if (!url) {   // ?state=provider never reaches its view (known bug), so reach it through the mocked API
      await mockApi(page, { answer: (b, n) => (n > 4 ? json(502, { error: 'answer provider unavailable', step: 'answer' }) : { status: 200, body: { run: { question_id: b.question_id, start: b.start, status: 'ok' } } }) });
      await startAudit(page);
    } else await page.goto(url);
    if (v === 'done') await expect(page.locator('#report-h')).toContainText('Report for', { timeout: 30000 });
    else if (v) await expect(view(page, v)).toBeVisible({ timeout: 8000 });
    else await expect(page.locator('#rows .qrow').first()).toBeVisible();
    await page.waitForTimeout(900);   // entry animations settle
    const m = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, inner: innerWidth }));
    expect(m.doc).toBeLessThanOrEqual(m.inner);
    expect(m.body).toBeLessThanOrEqual(m.inner);
  });
}
