// Partcite site: audit form, progress, overview (layout A), evidence (layout B), error states.
// Contract: docs/results-schema.md. Sample data: frontend/demo/colson.json (synthetic).
// api() calls /api/<step>; demoApi serves ?state=... review states. ?demo=seeded-failure shows the labelled synthetic failure report.

// Limits shown in the copy. tests/test_limits.py checks each against the backend; index.html spans with data-limit are filled from here.
const LIMITS = { questions: 12, answerCalls: 24, minutes: 5, perMinute: 15, dailyGlobal: 10, perVisitor: 1, cacheDays: 7, ipDays: 2, pages: 40, hops: 3, crawlSeconds: 45, pdfMB: 2, pdfPages: 10 };
document.querySelectorAll('[data-limit]').forEach(el => { el.textContent = LIMITS[el.dataset.limit]; });
// D81: Vercel Web Analytics (cookieless counts) loads only on the canonical site, so local runs, previews and the design gate request nothing
if (location.origin === new URL(document.querySelector('link[rel="canonical"]').href).origin) {
  window.va = window.va || function () { (window.vaq = window.vaq || []).push(arguments); };
  document.head.append(Object.assign(document.createElement('script'), { src: '/_vercel/insights/script.js' }));
}

const MSG = {
  unreadable: "couldn't read this site",
  noSkus: '0 SKUs found, not auditable',
  noQuestions: 'too few specs found, not auditable',
  limit: 'daily free limit reached, try tomorrow',
};
const STEPS = [
  { id: 'snapshot', name: 'Read the site' },
  { id: 'catalog', name: 'Find part numbers' },
  { id: 'questions', name: 'Write questions' },
  { id: 'answer', name: 'Ask the AI' },
  { id: 'grade', name: 'Check every claim' },
];
const FIELD = {
  part_number: 'Part number', product_type: 'Product type', wheel_diameter: 'Wheel diameter',
  load_capacity: 'Load capacity', max_temperature: 'Max temperature',
};
const STATUS = {
  supported: 'Supported', contradicted: 'Contradicted', insufficient: 'Not enough evidence',
  not_checked: 'Not checked', needs_judge: 'Waiting for judge',
};
const RESPONSE = { recommend: 'Recommends a part', clarify: 'Asks a clarifying question', no_match: 'Says no part matches' };

const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
// crawled URLs are untrusted: only http(s) becomes a link
const safeUrl = u => { try { const x = new URL(u); return /^https?:$/.test(x.protocol) ? x.href : null; } catch { return null; } };
const shortUrl = u => String(u).replace(/^https?:\/\//, '').replace(/\/$/, '');
const frac = m => (m ? `${m.num} / ${m.den}` : '–');
const fieldName = f => FIELD[f] || String(f).replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());

/* ---------------------------------------------------------------- scoring helpers (contract, "Metrics") */
const notChecked = run => run.claims.some(c => c.status === 'not_checked');
// mirrors backend units.normalize_sku: no spaces, hyphens or unicode dashes, uppercase
const normSku = s => String(s ?? '').replace(/[\s\-\u2010-\u2015\u2212]/g, '').toUpperCase();
function correct(q, run) {
  if (run.status !== 'ok') return false;
  if (q.expected_response !== 'recommend') return run.response_type === q.expected_response;
  return run.response_type === 'recommend' && !!normSku(run.sku) && q.acceptable_skus.some(k => normSku(k) === normSku(run.sku))
    && run.claims.length > 0 && run.claims.every(c => c.status === 'supported');
}
function sideScore(q, side) {
  const runs = q.runs[side] || [];
  const counted = runs.filter(r => !notChecked(r));
  return { num: counted.filter(r => correct(q, r)).length, den: counted.length, skipped: runs.length - counted.length };
}
function pairedResult(q, hasB) {
  if (!hasB) return null;
  const a = sideScore(q, 'A'), b = sideScore(q, 'B');
  if (a.skipped || b.skipped) return { key: 'out', label: 'Left out, not checked' };
  if (a.num > b.num) return { key: 'win', label: 'A wins' };
  if (a.num < b.num) return { key: 'loss', label: 'B wins' };
  if (a.den > 0 && b.den > 0 && a.num === 0) return { key: 'contradicted', label: 'Tie, neither correct' };
  if (a.num === a.den && b.num === b.den && a.den > 0) return { key: 'supported', label: 'Tie, both correct' };
  return { key: 'tie', label: 'Tie' };
}

/* ---------------------------------------------------------------- the API (demo stub for T11) */
let demo = null;
const demoFile = new URLSearchParams(location.search).get('demo') === 'seeded-failure' ? 'seeded-failure' : 'colson';
const loadDemo = () => demo || (demo = fetch(`demo/${demoFile}.json`).then(r => {
  if (!r.ok) throw new Error(`demo/${demoFile}.json: HTTP ${r.status}`);
  return r.json();
}));
const scenario = new URLSearchParams(location.search).get('state');
let providerFailed = false;
const wait = ms => new Promise(r => setTimeout(r, ms));

async function demoApi(step, body) {
  const d = await loadDemo();
  await wait(scenario === 'progress' && step === 'answer' && d.questions.findIndex(q => q.id === body.question_id) === 3 ? 1e9 : 220);
  if (step === 'snapshot') {
    if (scenario === 'unreadable') return { status: 422, body: { error: MSG.unreadable } };
    if (scenario === 'limit') return { status: 429, body: { error: MSG.limit, scope: 'visitor' } };
    // pages_count and unreachable: the contract's example response (docs/results-schema.md)
    return { status: 200, body: { pages_count: 31, start_pages: d.start_pages, error: null, unreachable: [
      { url: 'https://colson.example/specs.pdf', reason: 'pdf (no text)' },
      { url: 'https://colson.example/private', reason: 'robots.txt' },
      { url: 'https://colson.example/old', reason: '403' }] } };
  }
  if (step === 'catalog') return scenario === 'no-skus'
    ? { status: 200, body: { skus_count: 0, message: MSG.noSkus } } : { status: 200, body: { skus_count: 9 } };
  if (step === 'questions') return scenario === 'no-questions'
    ? { status: 200, body: { questions: [], message: MSG.noQuestions } } : { status: 200, body: { questions: d.questions.map(q => ({ id: q.id, text: q.text })) } };
  if (step === 'answer') {
    if (scenario === 'provider' && !providerFailed && d.questions.findIndex(q => q.id === body.question_id) === 2 && body.start === 'A') {
      providerFailed = true;
      return { status: 502, body: { error: 'answer provider unavailable', step: 'answer' } };
    }
    const q = d.questions.find(x => x.id === body.question_id);
    return { status: 200, body: { run: q.runs[body.start][0] } };
  }
  if (step === 'grade') return { status: 200, body: { results: d } };
  throw new Error(`unknown step ${step}`);
}
// real API: relative URL only. A network failure is treated like a 502 with retry_after 10 (a short wait, since no provider limit is involved; the backend's RETRY_AFTER_S is 60 for provider limits).
async function realApi(step, body) {
  try {
    const r = await fetch('/api/' + step, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return { status: r.status, body: await r.json().catch(() => ({})) };
  } catch {
    return { status: 502, body: { error: 'network error', step, retry_after: 10 } };
  }
}
const api = scenario ? demoApi : realApi;
const MAX_RETRIES = 3;   // provider-limit retries per step: 3 x 60 s covers one per-minute window, then we show the error
const BUSY = 'provider busy, retry shortly';   // the server's 503 body (D44)
const BUSY_RETRIES = 8;  // busy waits retry_after x 1,2,4,5,5,5,5,5: 32 min at 60 s, then the busy view (D44)
const MAX_PENDING = 60;  // "send it again" rounds per step; a cap so a step that never finishes cannot loop forever
let busy = false;   // one audit at a time: submit and Retry are ignored while a run is in flight

/* ---------------------------------------------------------------- the run */
const run = { body: null, step: 0, questions: [], starts: [], done: new Map(), snapshot: null, note: '' };
const WORKING = { catalog: 'Reading catalog…', grade: 'Checking claims…' };

function readForm(form) {
  const site = form.elements.website, second = form.elements.second;
  const norm = v => { v = v.trim(); if (!v) return null; if (!/^https?:\/\//i.test(v)) v = `https://${v}`;
    try { const u = new URL(v); return /^https?:$/.test(u.protocol) && u.hostname.includes('.') ? u : false; } catch { return false; } };
  const host = u => u.hostname.replace(/^www\./, '');   // the server's site_of drops www too
  const errs = [];
  const a = norm(site.value);
  if (!a) errs.push([site, 'Write a web address, like colson.com.']);
  const b = second.value.trim() ? norm(second.value) : null;
  if (b === false) errs.push([second, 'Write a web address for the second page, or leave it empty.']);
  else if (a && b && host(b) !== host(a)) errs.push([second, `Use a page on ${a.hostname}, the site you entered.`]);
  [site, second].forEach(el => { el.removeAttribute('aria-invalid'); $(`#${el.id}-err`).hidden = true; });
  errs.forEach(([el, text]) => { el.setAttribute('aria-invalid', 'true'); const e = $(`#${el.id}-err`); e.textContent = text; e.hidden = false; });
  if (errs.length) { errs[0][0].focus(); return null; }
  const d = new Date(), date = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const body = { site: a.hostname, date, website: a.href };
  if (b) body.start_urls = [a.href, b.href];
  return body;
}

// One step request. pending:true means "send it again" (not a retry); a 502 with retry_after waits, then retries up to
// MAX_RETRIES (BUSY_RETRIES with a growing wait for the busy error).
async function call(step, extra = {}) {
  for (let retries = 0, pends = 0, waited = 0; ;) {
    const res = await api(step, { site: run.body.site, date: run.body.date, ...extra });
    const b = res.body || {};
    if (res.status === 422) throw { view: 'unreadable' };
    if (res.status === 429) throw { view: 'limit', scope: b.scope };
    if (res.status === 200 && b.pending) {
      if (++pends > MAX_PENDING) throw { view: 'provider', message: 'still working, try again', step };
      run.note = WORKING[step] || ''; paintProgress(); await wait(500); continue;
    }
    const isBusy = res.status === 502 && b.error === BUSY, max = isBusy ? BUSY_RETRIES : MAX_RETRIES;
    if (res.status === 502 && b.retry_after && retries < max) {
      retries++;
      const s = Math.max(1, Math.round(b.retry_after)) * (isBusy ? Math.min(2 ** (retries - 1), 5) : 1);
      const end = Date.now() + s * 1000;   // a wall-clock deadline: background tabs throttle timers
      waited += s;
      for (let t = s; t > 0; t = Math.ceil((end - Date.now()) / 1000)) {
        run.note = `${isBusy ? 'The AI provider is busy. Finished steps are saved' : b.error || 'Provider busy'}. Retrying in ${t} s (retry ${retries} of ${max})`;
        paintProgress(t === s);   // screen readers hear each retry once, not every second
        await wait(Math.min(1000, end - Date.now()));
      }
      run.note = '';
      continue;
    }
    if (res.status >= 400) throw { view: 'provider', message: b.error, step: b.step || step, busy: isBusy, waited };
    run.note = '';
    return b;
  }
}

async function go(from = 0) {
  busy = true;
  document.querySelectorAll('#audit-form [type=submit]').forEach(b => { b.disabled = true; });
  showAudit('progress');
  try {
    for (run.step = from; run.step < STEPS.length; run.step++) {
      paintProgress();
      const id = STEPS[run.step].id;
      if (id === 'snapshot') {
        const body = { website: run.body.website };
        if (run.body.start_urls) body.start_urls = run.body.start_urls;
        run.snapshot = await call('snapshot', body);
        // the server sets site and date (D30); every later step uses them
        run.body.site = run.snapshot.site || run.body.site;
        run.body.date = run.snapshot.date || run.body.date;
        const h = $('#audit-h');
        if (h?.firstChild) h.firstChild.textContent = `Auditing ${run.body.site}. `;
        run.starts = run.snapshot.start_pages.B ? ['A', 'B'] : ['A'];
      } else if (id === 'catalog') {
        const r = await call('catalog');
        if (!r.skus_count) throw { view: 'no-skus' };
      } else if (id === 'questions') {
        const r = await call('questions');
        if (!r.questions.length) throw { view: 'no-questions' };
        run.questions = r.questions;
      } else if (id === 'answer') {
        for (const q of run.questions) for (const s of run.starts) {
          const key = `${q.id}:${s}`;
          if (run.done.has(key)) continue;   // a retry resumes at the first missing answer
          run.done.set(key, (await call('answer', { question_id: q.id, start: s })).run);
          paintProgress();
        }
      } else if (id === 'grade') {
        const { results } = await call('grade');
        renderResults(results, true);
      }
    }
  } catch (e) {
    if (!e || !e.view) { console.error(e); showAudit('provider', { message: String(e && e.message || e), step: STEPS[run.step]?.id }); return; }
    showAudit(e.view, e);
  } finally {
    busy = false;
    document.querySelectorAll('#audit-form [type=submit]').forEach(b => { b.disabled = false; });
  }
}

/* ---------------------------------------------------------------- progress and states */
function showAudit(view, info = {}) {
  const sec = $('#audit');
  sec.hidden = false;
  sec.dataset.view = view;
  const body = $('#audit-body');
  const site = esc(run.body?.site || '');
  if (view === 'progress') {
    body.innerHTML = `<div class="section-head"><h2 id="audit-h">Auditing ${site}. <span class="muted">About ${LIMITS.minutes} minutes.</span></h2></div>
      <div class="grid audit-grid"><ol class="steps span-5" id="steps"></ol><div class="span-7 audit-side" id="ticks"></div></div>
      <p class="sr-only" role="status" aria-live="polite" id="audit-live"></p>`;
    paintProgress();
  } else {
    const stepName = esc((STEPS.find(s => s.id === info.step) || STEPS[run.step] || {}).name || info.step);
    const retryBtn = '<button class="btn btn--primary" type="button" data-act="retry">Retry this step</button>';
    const views = {
      unreadable: [MSG.unreadable, 'The site blocked us (HTTP 403 or robots.txt), took too long, or shows its pages only with JavaScript. Nothing was scored.', '<button class="btn btn--secondary" type="button" data-act="edit">Try another address</button>'],
      'no-skus': [MSG.noSkus, `We read the site but found no part numbers on its pages, so there is nothing to ask an AI about.${siteNote()}`, '<button class="btn btn--secondary" type="button" data-act="edit">Try another address</button>'],
      'no-questions': [MSG.noQuestions, `We found part numbers, but too few specs stated next to them to write a question an AI could be checked on.${siteNote()}`, '<button class="btn btn--secondary" type="button" data-act="edit">Try another address</button>'],
      limit: [MSG.limit, info.scope === 'global' ? `Today’s ${LIMITS.dailyGlobal} free audits are used. The sample report below shows what an audit returns.` : 'You have used today’s free audit. The sample report below shows what an audit returns.', '<a class="btn btn--secondary" href="#report">See the sample report</a>'],
      // the snapshot is a crawl, not an AI call; a non-JSON reply has no message, so the "with:" clause goes
      provider: info.busy
        ? ['The AI provider is busy', `We retried “${stepName}” for ${Math.round(info.waited / 60)} minutes. Finished steps are kept. Press Retry this step, or enter the same site again later today (until midnight Pacific time) to continue without using another free audit.`, retryBtn]
        : [info.step === 'snapshot' ? 'Reading the site failed' : 'The AI provider failed', `It stopped at “${stepName}”${info.message ? ` with: ${esc(info.message)}` : ''}. Finished steps are kept; a retry starts where it stopped.`, retryBtn],
    }[view];
    // a provider error keeps the answers already collected on screen, so "finished steps are kept" is visible
    const kept = view === 'provider' && run.done.size ? `<div class="state__kept"><p class="audit-now">${run.done.size} of ${run.questions.length * run.starts.length} answers kept</p>${ticksHtml()}</div>` : '';
    body.innerHTML = `<div class="grid audit-grid"><div class="state span-6" role="alert"><div class="section-head"><h2 id="audit-h">${esc(views[0])}</h2><p>${views[1]}</p></div><div class="btn-row">${views[2]}</div></div>${kept ? `<div class="span-5 start-8">${kept}</div>` : ''}</div>`;
  }
  sec.scrollIntoView({ block: 'start' });
  $('#audit-h').setAttribute('tabindex', '-1');
  $('#audit-h').focus({ preventScroll: true });
}

// D40: a site-structure note, not a measured finding; we don't render JavaScript, so we can't tell whether specs hide there
function siteNote() {
  const pdfs = (run.snapshot?.unreachable || []).filter(u => String(u.reason).startsWith('pdf (')).length;
  return ` We don't run JavaScript, so specs a page shows only through scripts were not read.${pdfs ? ` ${pdfs} PDF${pdfs === 1 ? ' was' : 's were'} skipped (scanned, over ${LIMITS.pdfMB} MB or damaged).` : ''}`;
}

function ticksHtml() {
  if (!run.questions.length) return '';
  return `<table class="ticks"><caption class="t-label">Answers, one tick per question and starting page</caption>
      <thead><tr><th scope="col">Question</th>${run.starts.map(s => `<th scope="col">${esc(run.snapshot.start_pages[s].label)}</th>`).join('')}</tr></thead>
      <tbody>${run.questions.map((q, i) => `<tr><th scope="row">Q${i + 1}</th>${run.starts.map(s => {
        const r = run.done.get(`${q.id}:${s}`);
        const [cls, txt] = !r ? ['wait', 'Waiting'] : r.status === 'ok' ? ['ok', 'Answered'] : ['err', 'Failed'];
        return `<td><span class="tick tick--${cls}" role="img" aria-label="${txt}"></span></td>`; }).join('')}</tr>`).join('')}</tbody></table>`;
}

// a same-day repeat gets the first audit's cached snapshot (cached: true), whose start pages may not be the ones entered;
// a fresh crawl that dropped an unreadable start page shows it under "Not read" instead
function otherStarts() {
  if (run.snapshot?.cached !== true || !run.snapshot.start_pages) return false;
  const want = [...new Set((run.body.start_urls || [run.body.website]).map(u => u.split('#')[0]))];
  const got = ['A', 'B'].map(s => run.snapshot.start_pages[s]?.url).filter(Boolean);
  return run.body.start_urls ? want.length !== got.length || want.some(u => !got.includes(u)) : got[0] !== want[0];
}

function paintProgress(announce = true) {
  const steps = $('#steps');
  if (!steps) return;
  const total = run.questions.length * run.starts.length;
  steps.innerHTML = STEPS.map((s, i) => {
    const state = i < run.step ? 'done' : i === run.step ? 'now' : 'next';
    let note = '';
    if (s.id === 'snapshot' && run.snapshot) note = `${run.snapshot.pages_count} pages read`;
    if (s.id === 'answer' && total) note = `${run.done.size} of ${total} answers`;
    return `<li class="step is-${state}"${state === 'now' ? ' aria-current="step"' : ''}><span class="step__dot" aria-hidden="true"></span><span class="step__name">${esc(s.name)}</span><span class="step__note">${esc(note)}</span></li>`;
  }).join('');
  const live = `Step ${run.step + 1} of ${STEPS.length}: ${STEPS[run.step].name}${run.note ? `. ${run.note}` : ''}`;
  if (announce) $('#audit-live').textContent = live;
  const side = $('#ticks');
  const unr = run.snapshot?.unreachable || [];
  const ticks = ticksHtml();
  side.innerHTML = `<p class="audit-now">Step ${run.step + 1} of ${STEPS.length}: ${esc(STEPS[run.step].name)}</p>${run.note ? `<p class="note">${esc(run.note)}</p>` : ''}${otherStarts() ? '<p class="muted cached-starts">This site was already audited today; showing that audit’s starting pages.</p>' : ''}${ticks}
    ${unr.length ? `<div class="unreached"><p class="t-label">Not read</p><ul>${unr.map(u => `<li><span class="mono">${esc(shortUrl(u.url))}</span><span class="muted">${esc(u.reason)}</span></li>`).join('')}</ul></div>` : ''}`;
}

/* ---------------------------------------------------------------- overview (layout A) */
let results = null;
function renderResults(r, live) {
  results = r;
  const hasB = !!r.start_pages.B;
  const lab = s => esc(r.start_pages[s].label);
  $('#report-h').innerHTML = live
    ? `Report for ${esc(r.site)}. <span class="muted">Audited ${esc(r.date)}.</span>`
    : `Sample report: ${esc(r.site)}`;
  const sides = hasB ? ['A', 'B'] : ['A'];
  const tag = r.synthetic ? '<span class="tag tag--synthetic">Synthetic data</span>' : '';
  const metrics = [
    ['correct_cited', 'Right part, every claim backed'],
    ['correct_clarify_or_nomatch', 'Clarified or said no match when it should'],
    ['unsupported', 'Recommendations not backed by your pages'],
    ['errors', 'Answers that failed'],
  ];
  $('#overview').innerHTML = `
    <div class="app__bar"><span class="app__site mono">${esc(r.site)}</span><span class="muted">${esc(r.date)}</span>${tag}</div>
    <div class="app__body">
      <div class="scores">${sides.map(s => `<div class="score">
          <p class="t-label">Starting page ${s}: ${lab(s)}</p>
          <p class="score__num">${frac(r.summary[s].correct_cited)}</p>
          <p class="score__what">correct and cited</p>
          ${safeUrl(r.start_pages[s].url) ? `<a class="link mono score__url" href="${esc(safeUrl(r.start_pages[s].url))}" rel="noopener nofollow" target="_blank">${esc(shortUrl(r.start_pages[s].url))}</a>` : ''}
        </div>`).join('')}
        ${hasB ? '' : '<div class="score score--none"><p class="t-label">Starting page B</p><p class="score__what">No second starting page found, so only A was audited.</p></div>'}
      </div>
      <div class="tiles">${metrics.map(([k, name]) => `<div class="tile-m"><p class="tile-m__name">${name}</p>
          ${sides.map(s => `<p class="tile-m__val"><span class="muted">${s}</span> ${frac(r.summary[s][k])}</p>`).join('')}</div>`).join('')}
      </div>
      <p class="paired">${hasB ? `Paired by question, ${lab('A')} against ${lab('B')}: <b>${r.paired.wins} won</b>, <b>${r.paired.ties} tied</b>, <b>${r.paired.losses} lost</b>.` : 'Paired results need two starting pages.'}</p>
      ${r.questions.length < LIMITS.questions ? `<p class="note">Only ${r.questions.length} of ${LIMITS.questions} questions could be built. We ask a question only when the specs we verified on your pages decide its right answer. A part whose specs we couldn’t verify might fit a question, and then we can’t say which parts fit it, or that none does.</p>` : ''}
      ${sides.some(s => r.summary[s].not_checked_runs) ? `<p class="note">${sides.filter(s => r.summary[s].not_checked_runs).map(s => `${lab(s)}: ${r.summary[s].not_checked_runs} run${r.summary[s].not_checked_runs === 1 ? '' : 's'} not checked`).join(' · ')}. The judge model was unavailable, so those runs are left out of the scores.</p>` : ''}
    </div>`;

  $('#rows').innerHTML = r.questions.map((q, i) => {
    const p = pairedResult(q, hasB);
    const per = sides.map(s => { const x = sideScore(q, s); return `<abbr title="Starting page ${s}: ${lab(s)}">${s}</abbr> ${x.num}/${x.den}${x.skipped ? ` <span class="muted">(${x.skipped} not checked)</span>` : ''}`; }).join(' · ');
    return `<li class="qrow">
      <span class="qrow__n mono">Q${i + 1}</span>
      <span class="qrow__text"><a href="#evidence" data-q="${esc(q.id)}">${esc(q.text)}</a><span class="qrow__exp">Expected: ${esc(RESPONSE[q.expected_response] || q.expected_response).toLowerCase()}</span></span>
      <span class="qrow__per">${per}</span>
      ${p ? `<span class="tag tag--${p.key}">${p.label}</span>` : '<span></span>'}
    </li>`;
  }).join('');
  // open on the first question whose answers carry claims, so the evidence view shows what it is for
  const firstWithClaims = r.questions.find(q => ['A', 'B'].some(s => (q.runs[s] || []).some(run => run.claims && run.claims.length)));
  renderEvidence((firstWithClaims || r.questions[0]).id);
  $('#footer-models').textContent = `Answer model ${r.models.answer} · judge ${r.models.judge} · prompt ${r.prompt_version}`;
  if (live) { $('#audit').hidden = true; $('#report').scrollIntoView({ block: 'start' }); }
}

/* ---------------------------------------------------------------- evidence (layout B) */
// D75: internal passage and page ids leave the reasons at display time; recorded results keep them
const reasonText = r => String(r ?? '')
  .replace(/^(matches catalog .*) at \S+$/, '$1')
  .replace(/^(value matches catalog but cited passage is not its evidence) \(.*\)$/, '$1')
  .replace(/^cited passage .* not found on page .*$/, 'cited passage not found on the cited page');
// D73: an expected SKU links to the page where code verified it (acceptable_sku_pages, same order); old results have none
function skuHtml(q, i) {
  const sku = q.acceptable_skus[i], url = safeUrl((q.acceptable_sku_pages || [])[i]?.url);
  return url ? `<a class="link mono" href="${esc(url)}" rel="noopener nofollow" target="_blank">${esc(sku)}</a>` : `<span class="mono">${esc(sku)}</span>`;
}
const orList = xs => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} or ${xs[xs.length - 1]}` : xs[0]);
const OTHER = { clarify: 'a clarifying question', no_match: 'a “no part matches” answer' };
function missLine(q, run) {
  const rightPart = q.expected_response === 'recommend' && run.response_type === 'recommend' && !!normSku(run.sku)
    && q.acceptable_skus.some(k => normSku(k) === normSku(run.sku));
  if (rightPart) {
    const n = run.claims.length, k = run.claims.filter(c => c.status !== 'supported').length;
    return n ? `Right part, but ${k} of ${n} claims ${k === 1 ? 'is' : 'are'} not supported.` : 'Right part, but the answer cites no evidence.';
  }
  const skus = q.acceptable_skus;
  const e = q.expected_response === 'recommend'
    ? (skus.length > 3 ? `one of the ${skus.length} acceptable SKUs` : orList(skus.map((_, i) => skuHtml(q, i))))
    : OTHER[q.expected_response] || esc(q.expected_response);
  // D79i: a placeholder the model wrote for the part number ("null", "none", blank) reads as none; what it wrote stays quoted
  const said = typeof run.sku === 'string' ? run.sku.trim() : '';
  const g = run.response_type === 'recommend'
    ? (['', 'NULL', 'NONE'].includes(normSku(run.sku)) ? `a recommendation with no part number${said ? ` (the AI wrote “${esc(said)}”)` : ''}` : `<span class="mono">${esc(run.sku)}</span>`)
    : OTHER[run.response_type] || esc(run.response_type);
  return `Expected ${e}, got ${g}.`;
}
function claimRow(c) {
  const by = c.checked_by === 'code' ? ['code', 'Checked by code'] : c.checked_by === 'judge' ? ['judge', 'AI-judged'] : ['none', 'Not checked'];
  const value = c.value === null ? '<span class="muted">not stated</span>' : `${esc(c.value)}${c.unit ? ` ${esc(c.unit)}` : ''}`;
  const url = c.passage && safeUrl(c.passage.url);
  const passage = c.passage
    ? `<blockquote class="passage"><p>“${esc(c.passage.text)}”</p>${url ? `<a class="link mono" href="${esc(url)}" rel="noopener nofollow" target="_blank">${esc(shortUrl(c.passage.url))}</a>` : ''}</blockquote>`
    : '<p class="muted">No passage cited.</p>';
  return `<tr>
    <th scope="row">${esc(fieldName(c.field))}<span class="claim__val">${value}</span></th>
    <td><span class="tag tag--${esc(c.status)}">${esc(STATUS[c.status] || c.status)}</span><span class="badge-by badge-by--${by[0]}">${by[1]}</span></td>
    <td><p class="claim__reason">${esc(reasonText(c.reason))}</p>${passage}</td>
  </tr>`;
}
function runCard(q, run, label) {
  const ok = correct(q, run);
  const head = `<div class="run__head"><h4>${label} · run ${esc(run.repeat)}</h4>${run.status === 'ok'
    ? (notChecked(run) ? '<span class="tag tag--not_checked">Not checked</span>' : `<span class="tag tag--${ok ? 'supported' : 'contradicted'}">${ok ? 'Correct' : 'Not correct'}</span>`)
    : '<span class="tag tag--error">Failed</span>'}</div>`;
  if (run.status !== 'ok') return `<article class="run">${head}<p>The answer failed (<span class="mono">${esc(run.status)}</span>): ${esc(run.error)}. It counts in errors.</p></article>`;
  const visited = run.visited.length
    ? `<ul class="visited">${run.visited.map(u => { const s = safeUrl(u); return `<li>${s ? `<a class="link mono" href="${esc(s)}" rel="noopener nofollow" target="_blank">${esc(shortUrl(u))}</a>` : esc(u)}</li>`; }).join('')}</ul>`
    : '<p class="muted">No pages beyond the starting page.</p>';
  const miss = !ok && !notChecked(run)
    ? `<p class="run__miss">${missLine(q, run)}</p>${run.answer_text ? `<p class="t-label">The AI’s answer</p><blockquote class="passage"><p>“${esc(run.answer_text)}”</p></blockquote>` : ''}`
    : '';
  return `<article class="run">${head}${miss}
    <dl class="run__facts"><div><dt>Answer</dt><dd>${esc(RESPONSE[run.response_type] || run.response_type)}</dd></div>
      <div><dt>SKU</dt><dd class="mono">${run.sku ? esc(run.sku) : '<span class="muted">none</span>'}</dd></div></dl>
    ${run.claims.length ? `<table class="claims"><caption class="sr-only">Claims in this answer</caption><thead><tr><th scope="col">Claim</th><th scope="col">Verdict</th><th scope="col">Reason and passage</th></tr></thead><tbody>${run.claims.map(claimRow).join('')}</tbody></table>`
      : '<p class="muted">No claims to check in this answer.</p>'}
    <div class="run__pages"><p class="t-label">Pages visited</p>${visited}</div>
  </article>`;
}
/* question picker: a button plus a fixed-position listbox that always opens at Q1 and stays inside the viewport */
let current = null, active = 0;
function placeList() {
  const btn = $('#q-pick'), list = $('#q-list'), r = btn.getBoundingClientRect(), gap = 6, edge = 8;
  const below = innerHeight - r.bottom - gap - edge, above = r.top - gap - Math.max(edge, document.querySelector('header')?.getBoundingClientRect().bottom || 0);  // sticky header stays uncovered
  const want = Math.min(list.scrollHeight, 360), up = below < want && above > below;
  Object.assign(list.style, { left: `${r.left}px`, width: `${r.width}px`, maxHeight: `${Math.max(120, up ? above : below)}px`,
    top: up ? 'auto' : `${r.bottom + gap}px`, bottom: up ? `${innerHeight - r.top + gap}px` : 'auto' });
}
function setActive(i, scroll = true) {
  const opts = [...$('#q-list').children];
  active = Math.max(0, Math.min(opts.length - 1, i));
  opts.forEach((o, k) => o.classList.toggle('is-active', k === active));
  $('#q-list').setAttribute('aria-activedescendant', `qo-${active}`);
  if (scroll) opts[active].scrollIntoView({ block: 'nearest' });
}
function openList() {
  const list = $('#q-list');
  list.hidden = false;
  $('#q-pick').setAttribute('aria-expanded', 'true');
  placeList();
  list.scrollTop = 0;
  setActive(results.questions.findIndex(x => x.id === current), false);
  list.focus({ preventScroll: true });
}
function closeList(refocus) {
  $('#q-list').hidden = true;
  $('#q-pick').setAttribute('aria-expanded', 'false');
  if (refocus) $('#q-pick').focus({ preventScroll: true });
}
function choose(i) { closeList(true); renderEvidence(results.questions[i].id); }

function renderEvidence(qid) {
  const r = results, q = r.questions.find(x => x.id === qid);
  if (!q) return;
  const sides = r.start_pages.B ? ['A', 'B'] : ['A'];
  const qn = r.questions.findIndex(x => x.id === qid);
  $('#q-pick').innerHTML = `<span>Q${qn + 1}. ${esc(q.text)}</span><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4.5 6 8.5l4-4"/></svg>`;
  $('#q-list').innerHTML = r.questions.map((x, i) => `<li role="option" id="qo-${i}" data-id="${esc(x.id)}" aria-selected="${x.id === qid}">Q${i + 1}. ${esc(x.text)}</li>`).join('');
  current = qid;
  const skus = q.acceptable_skus.length ? q.acceptable_skus.map((_, i) => skuHtml(q, i)).join(', ') : 'none (no part should be recommended)';
  $('#evidence-body').innerHTML = `
    <p class="ev__expect">Expected: ${esc(RESPONSE[q.expected_response] || q.expected_response).toLowerCase()} · Acceptable SKUs: <span class="mono">${skus}</span></p>
    <div class="ev__cols ev__cols--${sides.length}">${sides.map(s => `<section class="ev__col" aria-label="Starting page ${s}">
      <h3>Answers from ${esc(r.start_pages[s].label)} <span class="muted">· starting page ${s}</span></h3>
      ${(q.runs[s] || []).map(run => runCard(q, run, esc(r.start_pages[s].label))).join('') || '<p class="muted">No runs.</p>'}
    </section>`).join('')}</div>`;
}

/* ---------------------------------------------------------------- wiring */
document.addEventListener('DOMContentLoaded', async () => {
  const form = $('#audit-form');
  form.addEventListener('submit', e => {
    e.preventDefault();
    if (busy) return;
    const body = readForm(form);
    if (!body) return;
    Object.assign(run, { body, step: 0, questions: [], starts: [], done: new Map(), snapshot: null, note: '' });
    providerFailed = false;
    go(0);
  });
  $('#audit').addEventListener('click', e => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (act === 'retry' && !busy) { run.note = ''; go(run.step); }
    if (act === 'edit') { $('#site').focus(); $('#site').select(); }
  });
  // "Run an audit" links: the browser scrolls to the form, then the address field takes focus (after the fragment jump, which resets focus)
  document.addEventListener('click', e => { if (e.target.closest('a[href="#audit-form"]')) setTimeout(() => $('#site').focus({ preventScroll: true })); });
  // D81: a click on the quote link is one Vercel Web Analytics event, its name only (no address or other data)
  document.addEventListener('click', e => { if (e.target.closest('a[href="#quote"], a[href^="mailto:"]')) window.va?.('event', { name: 'Quote link click' }); });
  // D82: the kit resets the quote form only after /api/quote answered 2xx, so a reset is one sent request (no data)
  $('#quote-form').addEventListener('reset', () => window.va?.('event', { name: 'Quote request sent' }));
  $('#rows').addEventListener('click', e => {
    const a = e.target.closest('a[data-q]');
    if (!a) return;
    renderEvidence(a.dataset.q);
    $('#q-pick').focus({ preventScroll: true });
  });
  const btn = $('#q-pick'), list = $('#q-list');
  btn.addEventListener('click', () => (list.hidden ? openList() : closeList(true)));
  btn.addEventListener('keydown', e => { if (e.key === 'ArrowDown' && list.hidden) { e.preventDefault(); openList(); } });
  list.addEventListener('click', e => { const i = [...list.children].indexOf(e.target.closest('li')); if (i >= 0) choose(i); });
  list.addEventListener('keydown', e => {
    const n = list.children.length, k = e.key;
    if (k === 'ArrowDown') setActive(active + 1); else if (k === 'ArrowUp') setActive(active - 1);
    else if (k === 'Home') setActive(0); else if (k === 'End') setActive(n - 1);
    else if (k === 'Enter' || k === ' ') choose(active);
    else if (k === 'Escape') closeList(true);
    else if (k === 'Tab') { closeList(false); return; }
    else return;
    e.preventDefault();
  });
  document.addEventListener('mousedown', e => { if (!list.hidden && !e.target.closest('.q-field')) closeList(false); });
  const reflow = () => { if (!list.hidden) placeList(); };
  addEventListener('resize', reflow); addEventListener('scroll', reflow, { passive: true });
  try { renderResults(await loadDemo(), false); }
  catch (err) { console.error(err); $('#overview').innerHTML = '<p class="note">The sample report could not load.</p>'; }
  if (scenario) {   // reviewer screenshots: ?state=progress|unreadable|no-skus|no-questions|limit|provider|done
    $('#site').value = 'colson.example';
    form.requestSubmit();
  }
});
