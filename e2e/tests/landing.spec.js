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

  test('sample report: colsongroup.com, A 1/6, B 3/6, 12 rows, not synthetic', async ({ page }) => {
    await page.goto('/index.html');
    await expect(page.locator('#overview .app__site')).toHaveText('colsongroup.com');
    const scores = page.locator('#overview .score');
    await expect(scores).toHaveCount(2);
    await expect(scores.nth(0)).toContainText('Starting page A');
    await expect(scores.nth(0).locator('.score__num')).toHaveText('1 / 6');
    await expect(scores.nth(1)).toContainText('Starting page B');
    await expect(scores.nth(1).locator('.score__num')).toHaveText('3 / 6');
    await expect(page.locator('#rows .qrow')).toHaveCount(12);
    await expect(page.locator('.tag--synthetic')).toHaveCount(0);
    await expect(page.getByText('Synthetic data')).toHaveCount(0);
  });

  test('FAQ items present', async ({ page }) => {
    await page.goto('/index.html');
    const h3 = page.locator('#faq .faq__item h3');
    await expect(h3).toHaveCount(8);
    for (const t of ['What Partcite keeps about an audit', 'Why audit scores change between runs', 'What the audit measures', 'How many audits you can run', 'Which catalogs the audit fits'])
      await expect(h3.filter({ hasText: t })).toHaveCount(1);
  });

  test('sitemap sentence in step 1 and FAQ (D57)', async ({ page }) => {
    await page.goto('/index.html');
    await expect(page.locator('body')).toContainText('links deep or listed in your sitemap');
    await expect(page.locator('#faq .faq__item').filter({ has: page.locator('h3', { hasText: 'What the audit measures' }) }))
      .toContainText('Product pages listed in your sitemap are read for the answer key too');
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

for (const [w, h] of [[1288, 600], [1288, 700], [1440, 700], [1440, 900], [1024, 700], [390, 844]]) {
  test(`footer wordmark sits above the logo and links at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.locator('#contact').scrollIntoViewIfNeeded();
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => {
      const r = document.createRange(); r.selectNodeContents(document.querySelector('#contact .close__word'));
      return { glyph: r.getBoundingClientRect().bottom, logo: document.querySelector('#contact .nav__logo').getBoundingClientRect().top, links: document.querySelector('#contact .closing__links').getBoundingClientRect().top };
    });
    expect(m.glyph).toBeLessThanOrEqual(m.logo);
    expect(m.glyph).toBeLessThanOrEqual(m.links);
  });
}

test('footer logo scrolls to the top', async ({ page }) => {
  await page.setViewportSize({ width: 1288, height: 700 });
  await page.goto('/index.html');
  await page.locator('#contact').scrollIntoViewIfNeeded();
  await page.locator('#contact .nav__logo').click();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(5);
});

// short desktop viewports: each section grows past the screen rather than lay its last rows over the next one
const SHORT = [[1024, 700], [1288, 700], [1280, 720], [1024, 768], [1440, 900], [390, 844]];
for (const [w, h] of SHORT) {
  test(`how-it-works cards stay inside their section at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.locator('#how').scrollIntoViewIfNeeded();
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      cards: Math.max(...[...document.querySelectorAll('#how .card')].map(c => c.getBoundingClientRect().bottom)),
      section: document.querySelector('#how').getBoundingClientRect().bottom,
      next: document.querySelector('#report-h').getBoundingClientRect().top,
    }));
    expect(m.cards).toBeLessThanOrEqual(m.section);
    expect(m.cards).toBeLessThanOrEqual(m.next);
  });

  test(`last FAQ items sit above the footer at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.locator('#faq').scrollIntoViewIfNeeded();
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      items: Math.max(...[...document.querySelectorAll('#faq .faq__item:last-child')].map(c => c.getBoundingClientRect().bottom)),
      section: document.querySelector('#faq').getBoundingClientRect().bottom,
      footer: document.querySelector('#contact').getBoundingClientRect().top,
    }));
    expect(m.items).toBeLessThanOrEqual(m.section);
    expect(m.items).toBeLessThanOrEqual(m.footer);
  });
}

// a phone: the four method cards fit #how's two screens (--hm: 2); the design gate's screen-height rule, tol 1.5 (D62)
test('method section is at most two phone screens at 390x844 (D62)', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/index.html');
  await page.waitForTimeout(900);
  const h = await page.evaluate(() => document.querySelector('#how').getBoundingClientRect().height);
  expect(h).toBeLessThanOrEqual(2 * 844 + 1.5);
});

for (const [w, h] of [[900, 700], [1024, 600], [1024, 700], [1200, 700], [1279, 600], [1288, 700], [1280, 720], [1440, 900], [390, 844]]) {
  test(`hero content stays inside the hero at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      content: Math.max(...[...document.querySelectorAll('.hero__grid > *')].map(c => c.getBoundingClientRect().bottom)),
      hero: document.querySelector('.hero').getBoundingClientRect().bottom,
      next: document.querySelector('#how-h').getBoundingClientRect().top,
    }));
    expect(m.content).toBeLessThanOrEqual(m.hero);
    expect(m.content).toBeLessThanOrEqual(m.next);
  });
}

// every "Run an audit" link lands the form below the sticky header, with the address field focused
for (const [w, h, sel] of [[1288, 700, 'header .nav__actions a[href="#audit-form"]'], [1288, 700, '#contact a[href="#audit-form"]'], [390, 844, '#contact a[href="#audit-form"]'], [1024, 700, '#contact a[href="#audit-form"]']]) {
  test(`"Run an audit" (${sel.split(' ')[0]}) shows the form below the header at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.locator(sel).scrollIntoViewIfNeeded();
    await page.locator(sel).click();
    await expect.poll(() => page.evaluate(() => document.activeElement && document.activeElement.id)).toBe('site');
    await page.waitForTimeout(400);
    const m = await page.evaluate(() => ({
      label: document.querySelector('label[for="site"]').getBoundingClientRect().top,
      header: document.querySelector('header.nav').getBoundingClientRect().bottom,
    }));
    expect(m.label).toBeGreaterThanOrEqual(m.header);
  });
}

// D85: the question and answer-call counts are maximums; a sparse catalog gives fewer
test('landing copy says up to 12 questions and up to 24 answer calls (D85)', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('.hero__lead')).toContainText('An AI answers up to 12 buyer questions from your site');
  await expect(page.locator('#how .card h3').nth(1)).toHaveText('Asks up to 12 questions');
  await expect(page.locator('#faq')).toContainText('one audit makes up to 24 answer calls before the checking starts');
  await expect(page.locator('#overview')).not.toContainText('could be built');
});
