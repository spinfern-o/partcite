const { test, expect } = require('@playwright/test');
const { mockApi, json, ok, steps, count, startAudit, view, makeResults, questions, PAGES } = require('./helpers');

const gate = () => { let open; const p = new Promise(r => (open = r)); return { p, open }; };
const failProvider = (n, retry_after = 1) => ({ status: 502, body: { error: 'provider rate limit, retry shortly', step: 'answer', retry_after } });

test.describe('full audit flow (mocked API)', () => {
  test('snapshot, catalog (pending x2), questions, answers A/B, grade (pending), report', async ({ page }) => {
    const g = gate();
    const calls = await mockApi(page, {
      snapshot: () => ok({ date: '2031-05-06', site: 'server-site.example', pages_count: 31,
        start_pages: { A: { url: 'https://server-site.example/', label: 'Overview' }, B: { url: 'https://server-site.example/c/', label: 'Casters guide' } },
        unreachable: [{ url: 'https://server-site.example/specs.pdf', reason: 'pdf (not read yet)' }], error: null }),
      catalog: (b, n) => ok(n < 3 ? { pending: true, step: 'catalog' } : { skus_count: 9 }),
      answer: async (b, n) => { if (n === 6) await g.p; return ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } }); },
      grade: (b, n) => ok(n < 2 ? { pending: true, step: 'grade' } : { results: makeResults({ site: 'server-site.example', date: '2031-05-06' }) }),
    });
    await startAudit(page, 'colson.com');
    await expect(view(page, 'progress')).toBeVisible();
    await expect(page.locator('#audit-h')).toContainText('Auditing server-site.example');   // switches to the server's site after the snapshot
    // progress updates while the last answer is held
    await expect(page.locator('.step.is-now .step__name')).toHaveText('Ask the AI');
    await expect(page.locator('.step.is-now .step__note')).toHaveText('5 of 6 answers');
    await expect(page.locator('.step.is-done')).toHaveCount(3);
    await expect(page.locator('.unreached')).toContainText('specs.pdf');
    await expect(page.locator('.tick--ok')).toHaveCount(5);
    g.open();
    await expect(page.locator('#report-h')).toContainText('Report for server-site.example');
    await expect(page.locator('#report-h')).toContainText('2031-05-06');
    await expect(page.locator('#audit')).toBeHidden();
    await expect(page.locator('#rows .qrow')).toHaveCount(3);
    await expect(page.locator('#overview .app__site')).toHaveText('server-site.example');

    // sequence and counts
    expect(count(calls, 'snapshot')).toBe(1);
    expect(count(calls, 'catalog')).toBe(3);
    expect(count(calls, 'questions')).toBe(1);
    expect(count(calls, 'answer')).toBe(6);
    expect(count(calls, 'grade')).toBe(2);
    expect(steps(calls)).toEqual(['snapshot', 'catalog', 'catalog', 'catalog', 'questions', 'answer', 'answer', 'answer', 'answer', 'answer', 'answer', 'grade', 'grade']);
    // later requests carry the snapshot's site and date
    for (const c of calls.slice(1)) expect(c.body).toMatchObject({ site: 'server-site.example', date: '2031-05-06' });
    expect(calls.slice(5, 11).map(c => `${c.body.question_id}:${c.body.start}`)).toEqual(['q1:A', 'q1:B', 'q2:A', 'q2:B', 'q3:A', 'q3:B']);
  });

  test('a single start page audits only A', async ({ page }) => {
    const sp = { A: { url: 'https://mock.example/', label: 'Overview' }, B: null };
    const calls = await mockApi(page, {}, { start_pages: sp });
    await startAudit(page);
    await expect(page.locator('#report-h')).toContainText('Report for mock.example');
    expect(calls.filter(c => c.step === 'answer').map(c => c.body.start)).toEqual(['A', 'A', 'A']);
    await expect(page.locator('#overview .score--none')).toBeVisible();
  });
});

test.describe('retries', () => {
  test('502 retry_after:1 shows the countdown, then repeats the same request', async ({ page }) => {
    const calls = await mockApi(page, { answer: (b, n) => (n === 1 ? failProvider() : ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } })) });
    await startAudit(page);
    await expect(page.locator('#ticks .note')).toContainText('Retrying in 1 s (retry 1 of 3)');
    await expect(page.locator('#report-h')).toContainText('Report for mock.example');
    const ans = calls.filter(c => c.step === 'answer');
    expect(ans.length).toBe(7);
    expect(ans[1].body).toEqual(ans[0].body);
    expect(ans[0].body).toMatchObject({ question_id: 'q1', start: 'A' });
  });

  test('four 502s on one request give the provider-error state; Retry resumes without re-asking finished answers', async ({ page }) => {
    let fails = 0;
    const calls = await mockApi(page, { answer: (b, n, all) => {
      if (b.question_id === 'q2' && b.start === 'A' && fails < 4) { fails++; return failProvider(); }
      return ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } });
    } });
    await startAudit(page);
    await expect(view(page, 'provider')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('#audit-h')).toHaveText('The AI provider failed');
    await expect(page.locator('#audit')).toContainText('Ask the AI');
    await expect(page.locator('#audit')).toContainText('provider rate limit, retry shortly');
    await expect(page.locator('.state__kept')).toContainText('2 of 6 answers kept');
    const q2a = () => calls.filter(c => c.step === 'answer' && c.body.question_id === 'q2' && c.body.start === 'A').length;
    expect(q2a()).toBe(4);
    await page.getByRole('button', { name: 'Retry this step' }).click();
    await expect(page.locator('#report-h')).toContainText('Report for mock.example');
    const ans = calls.filter(c => c.step === 'answer').map(c => `${c.body.question_id}:${c.body.start}`);
    expect(ans.filter(k => k === 'q1:A').length).toBe(1);
    expect(ans.filter(k => k === 'q1:B').length).toBe(1);
    expect(ans.filter(k => k === 'q2:A').length).toBe(5);
    for (const s of ['snapshot', 'catalog', 'questions']) expect(count(calls, s)).toBe(1);
  });
});

test.describe('errors', () => {
  for (const scope of ['visitor', 'global']) {
    test(`429 ${scope} shows the limit view plus the demo`, async ({ page }) => {
      await mockApi(page, { snapshot: () => json(429, { error: 'daily free limit reached, try tomorrow', scope }) });
      await startAudit(page);
      await expect(view(page, 'limit')).toBeVisible();
      await expect(page.locator('#audit-h')).toHaveText('daily free limit reached, try tomorrow');
      await expect(page.locator('#audit')).toContainText(scope === 'global' ? 'free audits are used' : 'You have used today');
      await expect(page.locator('#overview .app__site')).toHaveText('colsongroup.com');
    });
  }

  test('422 shows the unreadable view', async ({ page }) => {
    await mockApi(page, { snapshot: () => json(422, { error: "couldn't read this site" }) });
    await startAudit(page);
    await expect(view(page, 'unreadable')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText("couldn't read this site");
  });

  test('skus_count 0 shows no-skus and stops', async ({ page }) => {
    const calls = await mockApi(page, { catalog: () => ok({ skus_count: 0, message: '0 SKUs found, not auditable' }) });
    await startAudit(page);
    await expect(view(page, 'no-skus')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText('0 SKUs found, not auditable');
    expect(steps(calls)).toEqual(['snapshot', 'catalog']);
  });

  test('questions [] shows no-questions and stops (D40)', async ({ page }) => {
    const calls = await mockApi(page, { questions: () => ok({ questions: [], message: 'too few specs found, not auditable' }) });
    await startAudit(page);
    await expect(view(page, 'no-questions')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText('too few specs found, not auditable');
    expect(steps(calls)).toEqual(['snapshot', 'catalog', 'questions']);
  });

  test('400 "run snapshot first" shows the error view and does not loop', async ({ page }) => {
    const calls = await mockApi(page, { catalog: () => json(400, { error: 'run snapshot first' }) });
    await startAudit(page);
    await expect(view(page, 'provider')).toBeVisible();
    await expect(page.locator('#audit')).toContainText('run snapshot first');
    await page.waitForTimeout(1500);
    expect(steps(calls)).toEqual(['snapshot', 'catalog']);
  });

  test('a 502 without retry_after fails at once', async ({ page }) => {
    const calls = await mockApi(page, { questions: () => json(502, { error: 'answer provider unavailable', step: 'questions' }) });
    await startAudit(page);
    await expect(view(page, 'provider')).toBeVisible();
    expect(count(calls, 'questions')).toBe(1);
  });
});

test.describe('guards', () => {
  test('double-click and double-submit start ONE audit', async ({ page }) => {
    const g = gate();
    const calls = await mockApi(page, { snapshot: async () => { await g.p; return json(422, { error: "couldn't read this site" }); } });
    await page.goto('/index.html');
    await page.fill('#site', 'colson.com');
    await page.dblclick('#audit-form [type=submit]');
    await page.evaluate(() => { const f = document.querySelector('#audit-form'); f.requestSubmit(); f.requestSubmit(); });
    await page.press('#site', 'Enter');
    await page.waitForTimeout(500);
    g.open();
    await expect(view(page, 'unreadable')).toBeVisible();
    expect(count(calls, 'snapshot')).toBe(1);
  });

  test('more than 60 pending responses show "still working, try again", with a wait between calls', async ({ page }) => {
    test.setTimeout(90000);
    const calls = await mockApi(page, { catalog: () => ok({ pending: true, step: 'catalog' }) });
    await startAudit(page);
    await expect(page.locator('#ticks .note')).toHaveText('Reading catalog…', { timeout: 10000 });
    await expect(view(page, 'provider')).toBeVisible({ timeout: 70000 });
    await expect(page.locator('#audit')).toContainText('still working, try again');
    const cat = calls.filter(c => c.step === 'catalog');
    expect(cat.length).toBe(61);
    const gaps = cat.slice(1).map((c, i) => c.t - cat[i].t);
    expect(gaps.reduce((a, b) => a + b) / gaps.length).toBeGreaterThan(400);
    await page.waitForTimeout(1000);
    expect(count(calls, 'catalog')).toBe(61);
  });
});

test.describe('review fixes', () => {
  test('a SKU counts as correct whatever its case, spaces or dashes (like the server)', async ({ page }) => {
    const results = makeResults();
    results.questions[0].runs.A[0].sku = 'sku 1';
    results.questions[0].runs.B[0].sku = 'SKU‑1';   // non-breaking hyphen
    await mockApi(page, {}, { results });
    await startAudit(page, 'mock.example');
    await expect(page.locator('#rows .qrow').first().locator('.qrow__per')).toHaveText('A 1/1 · B 1/1');
  });

  test('a cached audit with other start pages says so in the progress view', async ({ page }) => {
    const g = gate();
    await mockApi(page, { catalog: async () => { await g.p; return ok({ skus_count: 9 }); },
      snapshot: () => ok({ date: '2030-01-02', site: 'mock.example', pages_count: 31, start_pages: PAGES, unreachable: [], error: null, cached: true }) });
    await startAudit(page, 'mock.example', 'mock.example/wheels');
    await expect(page.locator('#ticks .cached-starts')).toHaveText('This site was already audited today; showing that audit’s starting pages.');
    g.open();
  });

  test('a fresh crawl that dropped an unreadable start page shows no cached note', async ({ page }) => {
    const g = gate();
    await mockApi(page, { catalog: async () => { await g.p; return ok({ skus_count: 9 }); },
      snapshot: () => ok({ date: '2030-01-02', site: 'mock.example', pages_count: 31, start_pages: PAGES, error: null, cached: false,
        unreachable: [{ url: 'https://mock.example/wheels', reason: '403' }] }) });
    await startAudit(page, 'mock.example', 'mock.example/wheels');
    await expect(page.locator('.unreached')).toContainText('mock.example/wheels');
    await expect(page.locator('#ticks .cached-starts')).toHaveCount(0);
    g.open();
  });

  test('no cached-start note when the start pages are the ones entered', async ({ page }) => {
    const g = gate();
    await mockApi(page, { catalog: async () => { await g.p; return ok({ skus_count: 9 }); } });
    await startAudit(page, 'mock.example');
    await expect(page.locator('#ticks .audit-now')).toContainText('Find part numbers');
    await expect(page.locator('#ticks .cached-starts')).toHaveCount(0);
    g.open();
  });
});

test.describe('error copy', () => {
  test('a non-JSON 500 on the snapshot: no dangling "with:", and no AI headline', async ({ page }) => {
    await mockApi(page, { snapshot: () => json(500, undefined) });
    await startAudit(page);
    await expect(view(page, 'provider')).toBeVisible();
    await expect(page.locator('#audit-h')).not.toContainText('AI');
    const text = await page.locator('#audit .state p').first().textContent();
    expect(text).toContain('It stopped at “Read the site”.');
    expect(text).not.toContain('with:');
  });

  test('a failure with a message keeps the "with:" clause and the AI headline', async ({ page }) => {
    await mockApi(page, { questions: () => json(502, { error: 'answer provider unavailable', step: 'questions' }) });
    await startAudit(page);
    await expect(page.locator('#audit-h')).toHaveText('The AI provider failed');
    await expect(page.locator('#audit')).toContainText('It stopped at “Write questions” with: answer provider unavailable.');
  });
});

test.describe('provider busy', () => {   // D44: a 503 waits longer and retries up to 8 times
  const busy = (retry_after = 1) => ({ status: 502, body: { error: 'provider busy, retry shortly', step: 'answer', retry_after } });

  test('two busy 502s back off x1 then x2, repeat the same request, then the report renders', async ({ page }) => {
    const calls = await mockApi(page, { answer: (b, n) => (n <= 2 ? busy() : ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } })) });
    await startAudit(page);
    await expect(page.locator('#ticks .note')).toContainText('The AI provider is busy. Finished steps are saved. Retrying in 1 s (retry 1 of 8)');
    await expect(page.locator('#ticks .note')).toContainText('Retrying in 2 s (retry 2 of 8)');
    await expect(page.locator('#report-h')).toContainText('Report for mock.example');
    const ans = calls.filter(c => c.step === 'answer');
    expect(ans.length).toBe(8);
    expect(ans[1].body).toEqual(ans[0].body);
    expect(ans[2].body).toEqual(ans[0].body);
    expect(ans[0].body).toMatchObject({ question_id: 'q1', start: 'A' });
  });

  test('8 busy retries give the busy view with same-day resume copy; Retry resumes without re-asking finished answers', async ({ page }) => {
    await page.clock.install();
    let fails = 0;
    const calls = await mockApi(page, { answer: b => {
      if (b.question_id === 'q2' && b.start === 'A' && fails < 9) { fails++; return busy(60); }
      return ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } });
    } });
    await startAudit(page);
    for (let k = 1; k <= 8; k++) {
      await expect(page.locator('#ticks .note')).toContainText(`(retry ${k} of 8)`);
      await page.clock.fastForward('05:00');   // every wait is at most 5 x 60 s
    }
    await expect(view(page, 'provider')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText('The AI provider is busy');
    await expect(page.locator('#audit')).toContainText('We retried “Ask the AI” for 32 minutes.');
    await expect(page.locator('#audit')).toContainText('midnight Pacific time');
    await expect(page.locator('.state__kept')).toContainText('2 of 6 answers kept');
    const q2a = () => calls.filter(c => c.step === 'answer' && c.body.question_id === 'q2' && c.body.start === 'A').length;
    expect(q2a()).toBe(9);
    await page.getByRole('button', { name: 'Retry this step' }).click();
    await expect(page.locator('#report-h')).toContainText('Report for mock.example');
    const ans = calls.filter(c => c.step === 'answer').map(c => `${c.body.question_id}:${c.body.start}`);
    expect(ans.filter(k => k === 'q1:A').length).toBe(1);
    expect(ans.filter(k => k === 'q1:B').length).toBe(1);
    expect(q2a()).toBe(10);
    for (const s of ['snapshot', 'catalog', 'questions']) expect(count(calls, s)).toBe(1);
  });
});

// D85: a catalog whose verified specs settle fewer questions than LIMITS.questions; the report says how many and why
test('fewer questions than the limit: the report says so (D85)', async ({ page }) => {
  await mockApi(page, {}, { qs: questions(2) });
  await startAudit(page);
  await expect(page.locator('#rows .qrow')).toHaveCount(2);
  await expect(page.locator('#overview .note')).toHaveText('Only 2 of 12 questions could be built. We ask a question only when the specs we verified on your pages decide its right answer. A part whose specs we couldn’t verify might fit a question, and then we can’t say which parts fit it, or that none does.');
});

test('a full audit has no fewer-questions note (D85)', async ({ page }) => {
  await mockApi(page, {}, { qs: questions(12) });
  await startAudit(page);
  await expect(page.locator('#rows .qrow')).toHaveCount(12);
  await expect(page.locator('#overview')).not.toContainText('could be built');
});
