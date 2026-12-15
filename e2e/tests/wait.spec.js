// D88: the waiting screen. A fact line per step, the elapsed time, the busy block, resume after a reload, the tab title,
// what screen readers hear, the phone fold, no motion, and nothing of an answer but answered or failed before grading.
const { test, expect } = require('@playwright/test');
const { mockApi, ok, json, count, startAudit, view, questions, claim, runOf } = require('./helpers');

const gate = () => { let open; const p = new Promise(r => (open = r)); return { p, open }; };
const answered = b => ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } });
const busy = (retry_after = 60) => json(502, { error: 'provider busy, retry shortly', step: 'answer', retry_after });
const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });   // the server's day (D30)
// time stands still until the test moves it (install alone lets it run)
const stopClock = async page => { await page.clock.install({ time: new Date('2030-01-02T07:00:00Z') }); await page.clock.pauseAt(new Date('2030-01-02T08:00:00Z')); };

test('each step has its fact line, the step list keeps the counts, and an open questions list stays open (D88)', async ({ page }) => {
  const g = { snapshot: gate(), catalog: gate(), questions: gate(), answer: gate(), grade: gate() };
  await mockApi(page, {
    snapshot: async () => { await g.snapshot.p; return ok({ date: '2030-01-02', site: 'mock.example', pages_count: 31, start_pages: { A: { url: 'https://mock.example/', label: 'Overview' }, B: { url: 'https://mock.example/casters/', label: 'Casters guide' } }, unreachable: [], error: null }); },
    catalog: async () => { await g.catalog.p; return ok({ skus_count: 9 }); },
    questions: async () => { await g.questions.p; return ok({ questions: questions(3).map(({ id, text }) => ({ id, text })) }); },
    answer: async (b, n) => { if (n === 2) await g.answer.p; return answered(b); },
    grade: async () => { await g.grade.p; const { makeResults } = require('./helpers'); return ok({ results: makeResults() }); },
  });
  await startAudit(page);
  const facts = page.locator('#ticks .audit-fact');
  await expect(facts).toHaveText(['Reading up to 40 pages, in 45 seconds at most.']);
  g.snapshot.open();
  await expect(facts).toHaveText(['Looking for part numbers and their specs in the 31 pages read. This is usually the longest wait before the answers start.', 'Starting pages: Overview and Casters guide.']);
  g.catalog.open();
  await expect(facts).toHaveText(['Writing up to 12 buyer questions from the verified specs of 9 part numbers.', 'Starting pages: Overview and Casters guide.']);
  await expect(page.locator('#audit-qs')).toBeHidden();
  g.questions.open();
  await expect(facts).toHaveText(['Now asking Q1, starting from Casters guide.']);
  await expect(page.locator('.step__note')).toHaveText(['31 pages read', '9 with verified specs', '3 questions written', '1 of 6 answers', '']);
  await expect(page.locator('.tick--now')).toHaveCount(1);
  await expect(page.locator('.tick--now')).toHaveAttribute('aria-label', 'Q1 being asked');
  await expect(page.locator('#audit-qs summary')).toHaveText('The 3 questions');
  await expect(page.locator('#audit-qs li')).toHaveText(questions(3).map(q => q.text));
  await page.click('#audit-qs summary');
  await expect(page.locator('#audit-qs')).toHaveAttribute('open', '');
  g.answer.open();
  await expect(facts).toHaveText(['Checking each claim in the 6 answers against your pages.']);
  await expect(page.locator('#audit-qs')).toHaveAttribute('open', '');   // filled once: answers repainting the screen never closed it
  g.grade.open();
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
});

test('one starting page: the fact line says "Starting page" (D88)', async ({ page }) => {
  const g = gate();
  await mockApi(page, { catalog: async () => { await g.p; return ok({ skus_count: 9 }); } }, { start_pages: { A: { url: 'https://mock.example/', label: 'Overview' }, B: null } });
  await startAudit(page);
  await expect(page.locator('#ticks .audit-fact').nth(1)).toHaveText('Starting page: Overview.');
  g.open();
});

test('the elapsed time counts up as plain text, outside every live region (D88)', async ({ page }) => {
  await stopClock(page);
  await mockApi(page, { snapshot: () => new Promise(() => {}) });
  await startAudit(page);
  await expect(page.locator('#audit .section-head p')).toHaveText('Usually about 5 minutes; up to 15 if the AI provider is busy. Running for 0:00.');
  await page.clock.fastForward(65000);
  await expect(page.locator('#audit-time')).toHaveText('Running for 1:05.');
  expect(await page.locator('#audit-time').evaluate(e => !!e.closest('[aria-live], [role="status"], [role="alert"], [role="timer"]'))).toBe(false);
  await expect(page.locator('#audit-live')).not.toContainText('Running');
});

test('a busy wait shows the busy block with the 32-minute limit and "you can leave" (D88)', async ({ page }) => {
  await stopClock(page);
  let fails = 0;
  await mockApi(page, { answer: b => (b.question_id === 'q2' && b.start === 'A' && fails++ < 1 ? busy(60) : answered(b)) });
  await startAudit(page);
  await expect(page.locator('#ticks .note.busy')).toHaveText('The AI provider is busy. Finished steps are saved. Retrying in 60 s (retry 1 of 8). If it stays busy, we keep retrying this step for up to 32 minutes in all. You can leave this tab open and come back.');
  await expect(page).toHaveTitle('Step 4 of 5: retrying · Partcite');
  await page.clock.fastForward(61000);
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
});

test('a rate-limit wait is tinted but has no busy line (D88)', async ({ page }) => {
  await mockApi(page, { answer: (b, n) => (n === 1 ? json(502, { error: 'provider rate limit, retry shortly', step: 'answer', retry_after: 1 }) : answered(b)) });
  await startAudit(page);
  await expect(page.locator('#ticks .note.busy')).toContainText('Retrying in 1 s (retry 1 of 3)');
  await expect(page.locator('#ticks .note.busy')).not.toContainText('If it stays busy');
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
});

test('a reload offers to continue the same audit, which re-sends the same request, and a finished audit is forgotten (D88)', async ({ page }) => {
  const day = today();
  const calls = await mockApi(page, { catalog: (b, n) => (n === 1 ? new Promise(() => {}) : ok({ skus_count: 9 })) }, { date: day });
  await startAudit(page, 'mock.example', 'mock.example/casters/');
  await expect(page.locator('.step.is-now .step__name')).toHaveText('Find part numbers');
  expect(await page.evaluate(() => JSON.parse(sessionStorage.getItem('partcite-audit'))))
    .toEqual({ site: 'mock.example', date: day, website: 'https://mock.example/', start_urls: ['https://mock.example/', 'https://mock.example/casters/'] });
  await page.reload();
  await expect(view(page, 'resume')).toBeVisible();
  await expect(page.locator('#audit-h')).toHaveText('The audit of mock.example didn’t finish');
  await expect(page.locator('#audit')).toContainText('The page was reloaded or left while it ran. Finished steps are saved until midnight Pacific time, so continuing doesn’t use another free audit.');
  expect(count(calls, 'snapshot')).toBe(1);   // showing the button sends nothing
  await page.getByRole('button', { name: 'Continue the audit of mock.example' }).click();
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
  const snaps = calls.filter(c => c.step === 'snapshot');
  expect(snaps.length).toBe(2);
  expect(snaps[1].body).toEqual(snaps[0].body);   // the same website and start pages: the server's same-day cache, no new quota
  expect(await page.evaluate(() => sessionStorage.getItem('partcite-audit'))).toBeNull();
  await page.reload();
  await expect(page.locator('#rows .qrow').first()).toBeVisible();
  await expect(page.locator('#audit')).toBeHidden();
});

test('a saved audit from another Pacific day is dropped, with no button and no request (D88)', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('partcite-audit', JSON.stringify({ site: 'mock.example', date: '2000-01-01', website: 'https://mock.example/' })));
  const calls = await mockApi(page);
  await page.goto('/index.html');
  await expect(page.locator('#rows .qrow').first()).toBeVisible();
  await expect(page.locator('#audit')).toBeHidden();
  expect(await page.evaluate(() => sessionStorage.getItem('partcite-audit'))).toBeNull();
  expect(calls).toEqual([]);
});

test('the tab title follows the run: the step, the answer count, the finish, a stop (D88)', async ({ page }) => {
  const g = gate(), h = gate();
  await mockApi(page, {
    catalog: async () => { await g.p; return ok({ skus_count: 9 }); },
    answer: async (b, n) => { if (n === 2) await h.p; return answered(b); },
  });
  await page.goto('/index.html');
  await expect(page).toHaveTitle('Partcite: AI answer audits for industrial parts makers');
  await page.fill('#site', 'colson.com');
  await page.click('#audit-form [type=submit]');
  await expect(page).toHaveTitle('Step 2 of 5: Find part numbers · Partcite');
  g.open();
  await expect(page).toHaveTitle('Step 4 of 5: 1 of 6 answers · Partcite');
  h.open();
  await expect(page).toHaveTitle('Report ready · Partcite');
});

test('a stopped audit says so in the tab title (D88)', async ({ page }) => {
  await mockApi(page, { catalog: () => ok({ skus_count: 0, message: '0 SKUs found, not auditable' }) });
  await startAudit(page);
  await expect(view(page, 'no-skus')).toBeVisible();
  await expect(page).toHaveTitle('Audit stopped · Partcite');
});

// what the polite live region is given, in order: each step once, every 6th answer, each retry once, and the finish by focus
const listen = page => page.addInitScript(() => {
  window.said = [];
  new MutationObserver(ms => { for (const m of ms) if (m.target.id === 'audit-live') for (const n of m.addedNodes) window.said.push(n.textContent); })
    .observe(document, { subtree: true, childList: true });
});

test('screen readers hear each step once and every 6th answer, then the report heading takes focus (D88)', async ({ page }) => {
  await listen(page);
  await mockApi(page, {}, { qs: questions(12) });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
  await expect(page.locator('#report-h')).toBeFocused();
  expect(await page.evaluate(() => window.said)).toEqual(['Step 1 of 5: Read the site', 'Step 2 of 5: Find part numbers', 'Step 3 of 5: Write questions',
    'Step 4 of 5: Ask the AI', '6 of 24 answers', '12 of 24 answers', '18 of 24 answers', 'Step 5 of 5: Check every claim']);
});

test('screen readers hear each retry once, not its countdown, and the step is not repeated after it (D88)', async ({ page }) => {
  await listen(page);
  let fails = 0;
  await mockApi(page, { answer: b => (b.question_id === 'q2' && b.start === 'A' && fails++ < 2 ? busy(1) : answered(b)) });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for mock.example', { timeout: 15000 });
  expect(await page.evaluate(() => window.said)).toEqual(['Step 1 of 5: Read the site', 'Step 2 of 5: Find part numbers', 'Step 3 of 5: Write questions',
    'Step 4 of 5: Ask the AI',
    'Step 4 of 5: Ask the AI. The AI provider is busy. Finished steps are saved. Retrying in 1 s (retry 1 of 8)',
    'Step 4 of 5: Ask the AI. The AI provider is busy. Finished steps are saved. Retrying in 2 s (retry 2 of 8)',
    'Step 5 of 5: Check every claim']);
});

for (const [w, h] of [[390, 844], [320, 700]]) {
  test(`phone ${w}x${h}: the current step with its count and the fact line sit above the fold; all steps open on request (D88)`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    const g = gate();
    await mockApi(page, { answer: async (b, n) => { if (n === 6) await g.p; return answered(b); } }, { qs: questions(12) });
    await startAudit(page);
    await expect(page.locator('.step.is-now .step__note')).toHaveText('5 of 24 answers');
    await expect(page.locator('.step:visible')).toHaveCount(1);
    for (const sel of ['.step.is-now', '#ticks .audit-fact']) {
      const b = await page.locator(sel).boundingBox();
      expect(b.y).toBeGreaterThanOrEqual(56);   // under the fixed header
      expect(b.y + b.height).toBeLessThanOrEqual(h);
    }
    const all = page.getByRole('button', { name: 'Show all 5 steps' });
    await expect(all).toHaveAttribute('aria-expanded', 'false');
    await all.click();
    await expect(page.locator('.step:visible')).toHaveCount(5);
    await expect(page.locator('.steps-all')).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator('.steps-all')).toHaveText('Show the current step');
    g.open();
  });
}

test('phone 320x700: a busy wait keeps the busy block and the fact line above the fold (D88)', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await stopClock(page);
  await mockApi(page, { catalog: () => json(502, { error: 'provider busy, retry shortly', step: 'catalog', retry_after: 60 }) });
  await startAudit(page);
  await expect(page.locator('#ticks .note.busy')).toContainText('(retry 1 of 8)');
  for (const sel of ['#ticks .note.busy', '#ticks .audit-fact >> nth=0']) {
    const b = await page.locator(sel).boundingBox();
    expect(b.y + b.height).toBeLessThanOrEqual(700);
  }
});

for (const reducedMotion of ['reduce', 'no-preference']) {
  test(`nothing on the waiting screen moves (${reducedMotion}) (D88)`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    const g = gate();
    await mockApi(page, { answer: async (b, n) => { if (n === 2) await g.p; return answered(b); } });
    await startAudit(page);
    await expect(page.locator('.tick--now')).toHaveCount(1);
    expect(await page.locator('#audit').evaluate(e => e.getAnimations({ subtree: true }).length)).toBe(0);
    g.open();
  });
}

test('before grading the screen shows no reply type, SKU, answer text or claim value, only answered or failed (D88)', async ({ page }) => {
  const g = gate();
  const said = { response_type: 'recommend', sku: 'SKU-SECRET-9', answer_text: 'Pick SKU-SECRET-9, it holds 987 lb.', claims: [claim({ value: 987 })] };
  await mockApi(page, {
    answer: b => ok({ run: b.question_id === 'q3' && b.start === 'B' ? runOf(b.question_id, b.start, { status: 'api_error', error: 'x' }) : runOf(b.question_id, b.start, said) }),
    grade: async () => { await g.p; const { makeResults } = require('./helpers'); return ok({ results: makeResults() }); },
  });
  await startAudit(page);
  await expect(page.locator('.step.is-now .step__name')).toHaveText('Check every claim');
  await expect(page.locator('.tick--ok')).toHaveCount(5);
  await expect(page.locator('.tick--err')).toHaveCount(1);
  const shown = await page.locator('#audit').evaluate(e => e.outerHTML) + await page.title();
  for (const s of ['SKU-SECRET-9', 'Pick', '987', 'recommend', 'Recommends', 'clarif', 'no_match']) expect(shown).not.toContain(s);
  for (const label of await page.locator('#ticks .tick').evaluateAll(ts => ts.map(t => t.getAttribute('aria-label')))) expect(label).toMatch(/^Q\d+ (answered|failed)$/);
  g.open();
});

test('a hidden tab sends the next "send it again" request without the half-second wait (D88)', async ({ page }) => {
  await stopClock(page);   // a half-second wait would never end
  await page.addInitScript(() => Object.defineProperty(document, 'hidden', { get: () => true }));
  const calls = await mockApi(page, { catalog: (b, n) => ok(n < 4 ? { pending: true, step: 'catalog' } : { skus_count: 9 }) });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for mock.example');
  expect(count(calls, 'catalog')).toBe(4);
});

test('a stopped run keeps its answered ticks and shows no question as being asked (D88)', async ({ page }) => {
  await mockApi(page, { answer: (b, n) => (n === 3 ? json(502, { error: 'answer provider unavailable', step: 'answer' }) : answered(b)) });
  await startAudit(page);
  await expect(view(page, 'provider')).toBeVisible();
  await expect(page.locator('.state__kept .tick--ok')).toHaveCount(2);
  await expect(page.locator('.state__kept .tick--now')).toHaveCount(0);
  await expect(page).toHaveTitle('Audit stopped · Partcite');
});
