const { test, expect } = require('@playwright/test');
const { mockApi, startAudit, makeResults, claim } = require('./helpers');

const X = '<img src=x onerror="window.__xss=1">';
const PAYLOADS = [X, '"><script>window.__xss=1</script>', "'><svg onload=window.__xss=1>"];
const BAD_URLS = ['javascript:window.__xss=1', 'data:text/html,<script>window.__xss=1</script>', 'JaVaScRiPt:window.__xss=1', 'vbscript:x'];

function evilResults() {
  const qs = [0, 1, 2].map(i => ({ id: `q${i + 1}`, text: `${PAYLOADS[i]} question ${i + 1}` }));
  const start_pages = { A: { url: BAD_URLS[0], label: X }, B: { url: BAD_URLS[1], label: PAYLOADS[1] } };
  const claims = BAD_URLS.map((u, i) => claim({ field: `<b>f${i}</b>`, value: PAYLOADS[i % 3], unit: X, reason: `${X} reason`, status: 'supported',
    passage: { id: `p${i}`, text: `${X} passage ${PAYLOADS[1]}`, url: u } }));
  const r = makeResults({ site: `${X}.example`, qs, start_pages, claims, sku: X });
  r.questions[0].runs.A[0].visited = BAD_URLS;
  r.questions[0].runs.B[0].visited = BAD_URLS;
  r.models = { answer: X, judge: X }; r.prompt_version = X;
  return { r, qs, start_pages };
}

async function noExecution(page) {
  expect(await page.evaluate(() => window.__xss)).toBeUndefined();
  expect(await page.locator('img[src="x"], #audit script, #report script, #evidence script, #audit svg[onload]').count()).toBe(0);
  expect(await page.locator('a[href^="javascript:" i], a[href^="data:" i], a[href^="vbscript:" i]').count()).toBe(0);
}

test('XSS payloads in site, questions, SKUs, reasons, passages and URLs never execute or inject', async ({ page }) => {
  const dialogs = [];
  page.on('dialog', d => { dialogs.push(d.message()); d.dismiss(); });
  const { r, qs, start_pages } = evilResults();
  await mockApi(page, { snapshot: () => ({ status: 200, body: { date: '2030-01-02', site: `${X}.example`, pages_count: 3, start_pages,
    unreachable: [{ url: BAD_URLS[0], reason: X }], error: null } }) }, { qs, start_pages, results: r });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for');
  await expect(page.locator('#report-h')).toContainText('<img src=x');   // shown as text
  await expect(page.locator('#rows')).toContainText('<img src=x');
  await expect(page.locator('#evidence-body')).toContainText('passage');
  await expect(page.locator('#evidence-body .claims tbody tr')).toHaveCount(8);
  await page.waitForTimeout(500);
  await noExecution(page);
  // open every question and the picker too
  await page.locator('#q-pick').click();
  await page.locator('#q-list li').nth(1).click();
  await page.waitForTimeout(200);
  await noExecution(page);
  expect(dialogs).toEqual([]);
});

test('the progress and provider views escape payloads too', async ({ page }) => {
  const dialogs = [];
  page.on('dialog', d => { dialogs.push(d.message()); d.dismiss(); });
  await mockApi(page, {
    snapshot: () => ({ status: 200, body: { date: '2030-01-02', site: 'mock.example', pages_count: 1,
      start_pages: { A: { url: 'https://mock.example/', label: X }, B: null }, unreachable: [{ url: BAD_URLS[1], reason: X }], error: null } }),
    questions: () => ({ status: 502, body: { error: X, step: X } }),
  });
  await startAudit(page, 'colson.com');
  await expect(page.locator('#audit[data-view="provider"]')).toBeVisible();
  await expect(page.locator('#audit')).toContainText('<img src=x');
  await noExecution(page);
  expect(dialogs).toEqual([]);
});

test('javascript: and data: URLs never become links; https ones do', async ({ page }) => {
  const claims = [claim({ passage: { id: 'p', text: 'ok', url: 'https://mock.example/ok' } }), claim({ field: 'bad', passage: { id: 'q', text: 'bad', url: 'javascript:alert(1)' } }),
    claim({ field: 'bad2', passage: { id: 'r', text: 'bad2', url: 'data:text/html,hi' } })];
  const results = makeResults({ claims });
  results.questions[0].runs.A[0].visited = ['javascript:alert(1)', 'data:text/html,hi', 'https://mock.example/v'];
  await mockApi(page, {}, { results });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for');
  const hrefs = await page.locator('#evidence-body a').evaluateAll(a => a.map(x => x.getAttribute('href')));
  expect(hrefs).toContain('https://mock.example/ok');
  expect(hrefs).toContain('https://mock.example/v');
  expect(hrefs.filter(h => !/^https?:\/\//.test(h))).toEqual([]);
  await expect(page.locator('#evidence-body')).toContainText('bad2');   // the claim is still shown
  await expect(page.locator('#evidence-body a[target=_blank]').first()).toHaveAttribute('rel', /noopener/);
});
