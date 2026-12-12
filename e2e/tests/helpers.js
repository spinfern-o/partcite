// Shared helpers. Every /api/* request is mocked here; nothing reaches a real endpoint or provider.
const SITE = 'mock.example', DATE = '2030-01-02';
const PAGES = { A: { url: `https://${SITE}/`, label: 'Overview' }, B: { url: `https://${SITE}/casters/`, label: 'Casters guide' } };

const questions = n => Array.from({ length: n }, (_, i) => ({ id: `q${i + 1}`, text: `Question ${i + 1}: which swivel caster holds ${400 + i} lb?` }));

const metric = (num, den) => ({ num, den });
const summary = n => ({ correct_cited: metric(1, n), correct_clarify_or_nomatch: metric(0, 0), unsupported: metric(0, 1), errors: metric(0, n), not_checked_runs: 0 });

function claim(over = {}) {
  return { field: 'load_capacity', value: 450, unit: 'lb', status: 'supported', checked_by: 'code', reason: '450 lb >= 400 lb',
    passage: { id: 'p1', text: 'SKU-1 holds 450 lb.', url: `https://${SITE}/casters/sku-1` }, ...over };
}
function runOf(qid, start, over = {}) {
  return { synthetic: false, question_id: qid, start, repeat: 1, status: 'ok', error: null, response_type: 'recommend', sku: 'SKU-1',
    visited: [`https://${SITE}/casters/sku-1`], claims: [claim()], ...over };
}
// q1 carries the claims (so the evidence view opens on it); the rest are clarify questions with no claims
function makeResults({ site = SITE, date = DATE, qs = questions(3), start_pages = PAGES, q1 = {}, claims, sku = 'SKU-1' } = {}) {
  const sides = start_pages.B ? ['A', 'B'] : ['A'];
  return { synthetic: false, site, date, models: { answer: 'm-answer', judge: 'm-judge' }, prompt_version: 'v-test', start_pages,
    summary: { A: summary(qs.length), B: start_pages.B ? summary(qs.length) : null }, paired: { wins: 1, ties: 1, losses: 0 },
    questions: qs.map((q, i) => ({ ...q, expected_response: i ? 'clarify' : 'recommend', acceptable_skus: i ? [] : [sku], constraints: [],
      ...(i ? {} : q1),
      runs: Object.fromEntries(sides.map(s => [s, [i ? runOf(q.id, s, { response_type: 'clarify', sku: null, claims: [], visited: [] })
        : runOf(q.id, s, { sku, claims: claims || [claim()] })]])) })) };
}

const json = (status, body) => ({ status, body });
const ok = body => json(200, body);

/** Mock /api/*. handlers[step](body, n, calls) -> {status, body}; n counts calls to that step. Returns the call log. */
async function mockApi(page, handlers = {}, opts = {}) {
  const qs = opts.qs || questions(3), site = opts.site || SITE, date = opts.date || DATE, start_pages = opts.start_pages || PAGES;
  const defaults = {
    snapshot: () => ok({ date, site, pages_count: 31, start_pages, unreachable: [], error: null }),
    catalog: () => ok({ skus_count: 9 }),
    questions: () => ok({ questions: qs.map(({ id, text }) => ({ id, text })) }),
    answer: b => ok({ run: { question_id: b.question_id, start: b.start, status: 'ok' } }),
    grade: () => ok({ results: opts.results || makeResults({ site, date, qs, start_pages }) }),
  };
  const calls = [], counts = {};
  await page.route('**/api/**', async route => {
    const step = new URL(route.request().url()).pathname.split('/').pop();
    const body = route.request().postDataJSON();
    const n = counts[step] = (counts[step] || 0) + 1;
    calls.push({ step, body, n, t: Date.now(), method: route.request().method(), url: route.request().url() });
    const r = await (handlers[step] || defaults[step] || (() => json(404, {})))(body, n, calls);
    await route.fulfill({ status: r.status, contentType: 'application/json', body: JSON.stringify(r.body) });
  });
  return calls;
}
const steps = calls => calls.map(c => c.step);
const count = (calls, step) => calls.filter(c => c.step === step).length;

async function startAudit(page, website = 'colson.com', second) {
  await page.goto('/index.html');
  await page.fill('#site', website);
  if (second) { await page.click('details.second summary'); await page.fill('#second', second); }
  await page.click('#audit-form [type=submit]');
}
const view = (page, v) => page.locator(`#audit[data-view="${v}"]`);

module.exports = { SITE, DATE, PAGES, questions, claim, runOf, makeResults, json, ok, mockApi, steps, count, startAudit, view };
