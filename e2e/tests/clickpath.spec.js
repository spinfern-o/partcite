// D73-D76: wrong runs explain themselves (expected vs got, the AI's words), tie labels, clean reasons.
const fs = require('fs');
const path = require('path');
const { test, expect } = require('@playwright/test');
const { mockApi, startAudit, makeResults, claim, runOf } = require('./helpers');

const URL1 = 'https://mock.example/products/sku-1';
const AI = 'The AI’s answer';

// render a contract results object through the mocked API, then open q1's evidence
async function show(page, results, qid = 'q1') {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await mockApi(page, { grade: () => ({ status: 200, body: { results } }) });
  await startAudit(page);
  await expect(page.locator('#report-h')).toContainText('Report for');
  await page.evaluate(id => renderEvidence(id), qid);
  return errors;
}
// q1 with its own fields and runs; q2, q3 stay the helper's correct clarify questions
function withQ1(fields, runsA, runsB) {
  const r = makeResults();
  Object.assign(r.questions[0], fields, { runs: { A: runsA, B: runsB || [runOf('q1', 'B')] } });
  return r;
}
const miss = page => page.locator('#evidence-body .run__miss');

test.describe('wrong runs explain themselves (D73)', () => {
  test('(1) wrong sku: expected linked, got, and the AI words (escaped)', async ({ page }) => {
    const words = 'I recommend SKU-2 <img src=x onerror="window.__xss=1">.';
    const r = withQ1({ acceptable_skus: ['SKU-1'], acceptable_sku_pages: [{ sku: 'SKU-1', url: URL1 }] },
      [runOf('q1', 'A', { sku: 'SKU-2', answer_text: words })]);
    const errors = await show(page, r);
    await expect(miss(page)).toHaveCount(1);
    await expect(miss(page)).toHaveText('Expected SKU-1, got SKU-2.');
    for (const sel of ['#evidence-body .run__miss', '#evidence-body .ev__expect']) {
      const a = page.locator(`${sel} a`, { hasText: 'SKU-1' });
      await expect(a).toHaveAttribute('href', URL1);
      await expect(a).toHaveAttribute('target', '_blank');
      await expect(a).toHaveAttribute('rel', /noopener/);
    }
    await expect(page.locator('#evidence-body')).toContainText(AI);
    await expect(page.locator('#evidence-body')).toContainText(`“${words}”`);
    await expect(page.locator('#evidence-body img')).toHaveCount(0);
    expect(await page.evaluate(() => window.__xss)).toBeUndefined();
    expect(errors).toEqual([]);
  });

  test('(2) clarify expected, recommend got', async ({ page }) => {
    await show(page, withQ1({ expected_response: 'clarify', acceptable_skus: [], acceptable_sku_pages: [] },
      [runOf('q1', 'A', { sku: 'SKU-1' })], [runOf('q1', 'B', { response_type: 'clarify', sku: null, claims: [] })]));
    await expect(miss(page)).toHaveText('Expected a clarifying question, got SKU-1.');
  });

  test('(3) no_match expected, clarify got', async ({ page }) => {
    await show(page, withQ1({ expected_response: 'no_match', acceptable_skus: [], acceptable_sku_pages: [] },
      [runOf('q1', 'A', { response_type: 'clarify', sku: null, claims: [] })],
      [runOf('q1', 'B', { response_type: 'no_match', sku: null, claims: [] })]));
    await expect(miss(page)).toHaveText('Expected a “no part matches” answer, got a clarifying question.');
  });

  test('(4) right sku, 1 of 2 claims not supported', async ({ page }) => {
    await show(page, withQ1({}, [runOf('q1', 'A', { claims: [claim(), claim({ field: 'wheel_diameter', status: 'insufficient', reason: 'no value' })] })]));
    await expect(miss(page)).toHaveText('Right part, but 1 of 2 claims is not supported.');
  });

  test('(5) more than 3 acceptable SKUs', async ({ page }) => {
    const skus = ['SKU-1', 'SKU-3', 'SKU-4', 'SKU-5', 'SKU-6'];
    await show(page, withQ1({ acceptable_skus: skus, acceptable_sku_pages: skus.map(sku => ({ sku, url: null })) },
      [runOf('q1', 'A', { sku: 'SKU-9' })]));
    await expect(miss(page)).toHaveText('Expected one of the 5 acceptable SKUs, got SKU-9.');
    await expect(page.locator('#evidence-body .ev__expect a')).toHaveCount(0);   // null urls stay plain text
  });

  test('(6) correct, not-checked and failed runs show no miss line and no AI words', async ({ page }) => {
    const text = { answer_text: 'I recommend SKU-1.' };
    await show(page, withQ1({ acceptable_sku_pages: [{ sku: 'SKU-1', url: URL1 }] },
      [runOf('q1', 'A', text), runOf('q1', 'A', { repeat: 2, status: 'api_error', error: 'timeout', response_type: null, sku: null, claims: [], visited: [], answer_text: null })],
      [runOf('q1', 'B', { ...text, claims: [claim({ status: 'not_checked', checked_by: null })] })]));
    await expect(page.locator('#evidence-body .run')).toHaveCount(3);
    await expect(miss(page)).toHaveCount(0);
    await expect(page.locator('#evidence-body')).not.toContainText(AI);
  });

  test('(7) old results without the new fields: no miss on correct runs, plain SKUs, no script error', async ({ page }) => {
    const errors = await show(page, makeResults());
    await expect(page.locator('#evidence-body .run')).toHaveCount(2);
    await expect(miss(page)).toHaveCount(0);
    await expect(page.locator('#evidence-body .ev__expect a')).toHaveCount(0);
    await expect(page.locator('#evidence-body .ev__expect')).toContainText('Acceptable SKUs: SKU-1');
    expect(errors).toEqual([]);
  });
});

test('(8) overview tie tags (D74)', async ({ page }) => {
  const wrong = (q, s, repeat = 1) => runOf(q, s, { sku: 'SKU-2', repeat });
  const r = makeResults();
  const qs = r.questions;
  for (const q of qs) Object.assign(q, { expected_response: 'recommend', acceptable_skus: ['SKU-1'] });
  qs[0].runs = { A: [wrong('q1', 'A')], B: [wrong('q1', 'B')] };
  qs[1].runs = { A: [runOf('q2', 'A')], B: [runOf('q2', 'B')] };
  qs[2].runs = { A: [runOf('q3', 'A'), wrong('q3', 'A', 2)], B: [runOf('q3', 'B'), wrong('q3', 'B', 2)] };
  await show(page, r);
  const tag = i => page.locator('#rows .qrow').nth(i).locator('.tag');
  await expect(tag(0)).toHaveText('Tie, neither correct');
  await expect(tag(0)).toHaveClass(/tag--contradicted/);
  await expect(tag(1)).toHaveText('Tie, both correct');
  await expect(tag(1)).toHaveClass(/tag--supported/);
  await expect(tag(2)).toHaveText('Tie');
  await expect(tag(2)).toHaveClass(/tag--tie/);
});

test('(9) internal ids leave the reasons (D75)', async ({ page }) => {
  const reasons = ['matches catalog 450 lb at page_003_p2', 'value matches catalog but cited passage is not its evidence (page_003_p2)',
    'cited passage page_003_p9 not found on page page_003', '450 lb >= 400 lb'];
  await show(page, withQ1({}, [runOf('q1', 'A', { claims: reasons.map(reason => claim({ reason })) })]));
  await expect(page.locator('#evidence-body .ev__col').first().locator('.claim__reason')).toHaveText([
    'matches catalog 450 lb', 'value matches catalog but cited passage is not its evidence',
    'cited passage not found on the cited page', '450 lb >= 400 lb']);
});

test.describe('the sample reports', () => {
  test('(10) colson sample: no internal ids, one miss line per wrong ok run, linked q_1 SKU', async ({ page }) => {
    const d = JSON.parse(fs.readFileSync(path.join(__dirname, '../../frontend/demo/colson.json'), 'utf8'));
    // the contract's rule (docs/results-schema.md, Metrics), computed here from the JSON
    const norm = s => String(s ?? '').replace(/[\s\-‐-―−]/g, '').toUpperCase();
    const isCorrect = (q, r) => q.expected_response !== 'recommend' ? r.response_type === q.expected_response
      : r.response_type === 'recommend' && !!norm(r.sku) && q.acceptable_skus.some(k => norm(k) === norm(r.sku))
        && r.claims.length > 0 && r.claims.every(c => c.status === 'supported');
    const expected = d.questions.reduce((n, q) => n + Object.values(q.runs).flat()
      .filter(r => r.status === 'ok' && !r.claims.some(c => c.status === 'not_checked') && !isCorrect(q, r)).length, 0);
    expect(expected).toBeGreaterThan(0);
    await page.goto('/index.html');
    await expect(page.locator('#rows .qrow')).toHaveCount(12);
    const seen = await page.evaluate(ids => ids.map(id => {
      renderEvidence(id);
      const b = document.querySelector('#evidence-body');
      return { text: b.textContent, miss: b.querySelectorAll('.run__miss').length };
    }), d.questions.map(q => q.id));
    for (const s of seen) expect(s.text).not.toMatch(/page_\d+_p\d+/);
    expect(seen.reduce((n, s) => n + s.miss, 0)).toBe(expected);
    await page.evaluate(() => renderEvidence('q_1'));
    await expect(page.locator('#evidence-body .ev__expect a', { hasText: 'AX1022808' }))
      .toHaveAttribute('href', 'https://www.colsongroup.com/cg-max-maroon-10-x-2-wheel-with-precision-ball-bearing-ax1022808');
  });

  test('(11) seeded-failure shows the AI words on its not-correct run', async ({ page }) => {
    await page.goto('/index.html?demo=seeded-failure');
    await expect(page.locator('#evidence-body .run__miss')).toHaveCount(1);
    await expect(page.locator('#evidence-body')).toContainText(AI);
  });

  test('(12) no sideways scroll at 390x844 and 320x700 with q_2 open', async ({ page }) => {
    for (const [width, height] of [[390, 844], [320, 700]]) {
      await page.setViewportSize({ width, height });
      await page.goto('/index.html');
      await expect(page.locator('#rows .qrow')).toHaveCount(12);
      await page.evaluate(() => renderEvidence('q_2'));
      await expect(page.locator('#evidence-body .ev__expect')).toContainText('38PM08228S');
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${width}x${height}`).toBeLessThanOrEqual(0);
    }
  });
});

// D78 (replaces D77's test): at 1440x900 #evidence is the rule's two screens whatever the question, and no run card
// is stretched past its content, so the space above #faq is the picked question's own (the section-gaps waiver's premise)
test('(13) #evidence is two screens at 1440x900 and no run card has a blank tail, for every sample question (D78)', async ({ page }) => {
  const d = JSON.parse(fs.readFileSync(path.join(__dirname, '../../frontend/demo/colson.json'), 'utf8'));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/index.html');
  await expect(page.locator('#rows .qrow')).toHaveCount(12);
  const seen = await page.evaluate(ids => ids.map(id => {
    renderEvidence(id);
    const ev = document.querySelector('#evidence').getBoundingClientRect();
    return { id, h: Math.round(ev.height), tails: [...document.querySelectorAll('#evidence .run')].map(r => {
      const cs = getComputedStyle(r);
      return Math.round(r.getBoundingClientRect().bottom - r.lastElementChild.getBoundingClientRect().bottom - parseFloat(cs.paddingBottom) - parseFloat(cs.borderBottomWidth));
    }) };
  }), d.questions.map(q => q.id));
  for (const s of seen) {
    expect(s.h, s.id).toBe(1800);
    expect(s.tails.length, s.id).toBeGreaterThan(0);
    for (const t of s.tails) expect(t, s.id).toBeLessThanOrEqual(1);
  }
});

// D78: where a question row is one line (>=1024), its longest result tags end inside the row's line
test('(14) the longest overview tags end inside their row at 1440, 1280 and 1024 (D78)', async ({ page }) => {
  const wrong = (q, s) => runOf(q, s, { sku: 'SKU-2' });
  const r = makeResults();
  const qs = r.questions;
  for (const q of qs) Object.assign(q, { expected_response: 'recommend', acceptable_skus: ['SKU-1'] });
  qs[0].runs = { A: [wrong('q1', 'A')], B: [wrong('q1', 'B')] };
  qs[1].runs = { A: [runOf('q2', 'A', { claims: [claim({ status: 'not_checked', checked_by: null })] })], B: [runOf('q2', 'B')] };
  qs[2].runs = { A: [runOf('q3', 'A')], B: [runOf('q3', 'B')] };
  await show(page, r);
  await expect(page.locator('#rows .qrow > .tag')).toHaveText(['Tie, neither correct', 'Left out, not checked', 'Tie, both correct']);
  for (const [width, height] of [[1440, 900], [1280, 800], [1024, 768]]) {
    await page.setViewportSize({ width, height });
    const over = await page.locator('#rows .qrow').evaluateAll(rows => rows.map(row => row.querySelector(':scope > .tag').getBoundingClientRect().right - row.getBoundingClientRect().right));
    for (const o of over) expect(o, `${width}x${height}`).toBeLessThanOrEqual(0);
  }
});
// D79: the public sample is an answer_v3 audit, so every wrong run in it shows the AI's own words under its miss line
test('(15) colson sample: every wrong run shows the AI’s own words (D79)', async ({ page }) => {
  const d = JSON.parse(fs.readFileSync(path.join(__dirname, '../../frontend/demo/colson.json'), 'utf8'));
  const norm = s => String(s ?? '').replace(/[\s\-‐-―−]/g, '').toUpperCase();
  const isCorrect = (q, r) => q.expected_response !== 'recommend' ? r.response_type === q.expected_response
    : r.response_type === 'recommend' && !!norm(r.sku) && q.acceptable_skus.some(k => norm(k) === norm(r.sku))
      && r.claims.length > 0 && r.claims.every(c => c.status === 'supported');
  const wrong = d.questions.flatMap(q => Object.values(q.runs).flat()
    .filter(r => r.status === 'ok' && !r.claims.some(c => c.status === 'not_checked') && !isCorrect(q, r)));
  expect(wrong.length).toBeGreaterThan(0);
  for (const r of wrong) expect(typeof r.answer_text, `${r.question_id} ${r.start}`).toBe('string');
  await page.goto('/index.html');
  await expect(page.locator('#rows .qrow')).toHaveCount(d.questions.length);
  const seen = await page.evaluate(ids => ids.flatMap(id => {
    renderEvidence(id);
    return [...document.querySelectorAll('#evidence-body .run__miss')].map(m => {
      const label = m.nextElementSibling, quote = label && label.nextElementSibling;
      return label && label.textContent === 'The AI’s answer' && quote && quote.matches('blockquote.passage') ? quote.textContent : null;
    });
  }), d.questions.map(q => q.id));
  expect(seen.filter(t => t === null)).toEqual([]);
  expect(seen.sort()).toEqual(wrong.map(r => `“${r.answer_text}”`).sort());
});

// D79i: a part-number placeholder the model wrote ("null", "none", blank) reads as no part number; a non-blank one is quoted as written
for (const [sku, said] of [['null', ' (the AI wrote “null”)'], [' None ', ' (the AI wrote “None”)'], ['   ', ''], [null, ''], ['NULL-7', null]]) {
  test(`(16) a recommend run with SKU ${JSON.stringify(sku)} reads ${said === null ? 'as that SKU' : 'as no part number'} (D79i)`, async ({ page }) => {
    const errors = await show(page, withQ1({ acceptable_skus: ['SKU-1'] }, [runOf('q1', 'A', { sku })]));
    await expect(miss(page)).toHaveText(said === null ? `Expected SKU-1, got ${sku}.` : `Expected SKU-1, got a recommendation with no part number${said}.`);
    expect(errors).toEqual([]);
  });
}
