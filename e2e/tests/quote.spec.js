const { test, expect } = require('@playwright/test');

// D82: "Request a quote" sits beside "Run an audit" in the hero and opens the on-page quote form; the form posts to
// /api/quote (mocked here, never a real send) and says what happened
const FILL = { '#q-name': 'Ada Buyer', '#q-company': 'Acme Casters', '#q-site': 'acme.example', '#q-email': 'ada@acme.example', '#q-note': 'About 300 pages' };
const fill = async page => { for (const [s, v] of Object.entries(FILL)) await page.locator(s).fill(v); };
const SENT = 'Quote request sent. We reply by email.';
const FAILED = 'Not sent. Your words are still here: try again later, or email the request with the link below.';

test.describe('quote request form (D82)', () => {
  test('the quote action follows the audit action in the hero only; every quote link opens the form', async ({ page }) => {
    await page.goto('/index.html');
    const b = page.locator('#audit-form .btn-row > .btn');
    await expect(b).toHaveCount(2);
    await expect(b.nth(0)).toHaveClass(/btn--primary/);
    await expect(b.nth(0)).toHaveText('Run an audit');
    await expect(b.nth(1)).toHaveClass(/btn--secondary/);
    await expect(b.nth(1)).toHaveText('Request a quote');
    await expect(b.nth(1)).toHaveAttribute('href', '#quote');
    await expect(page.locator('header .nav__actions a')).toHaveCount(1);
    await expect(page.locator('#contact .closing__cta .btn')).toHaveCount(1);
    await expect(page.locator('a[href="#quote"]')).toHaveText(['Request a quote', 'Request a quote']);
    await expect(page.locator('#contact .footer__col a[href="#quote"]')).toHaveText('Request a quote');
    await expect(page.locator('a[href^="mailto:"]')).toHaveCount(1);
    await expect(page.locator('#quote a[href^="mailto:"]')).toHaveText('email the request');
  });

  for (const [w, h] of [[1440, 900], [1280, 800], [1024, 768], [390, 844], [320, 700]]) {
    test(`the hero's two actions share one row, and the quote button opens the form below the header at ${w}x${h}`, async ({ page }) => {
      await page.setViewportSize({ width: w, height: h });
      await page.goto('/index.html');
      await page.waitForTimeout(900);
      const [row, run, quote] = await page.locator('#audit-form .btn-row, #audit-form .btn-row > .btn').evaluateAll(els => els.map(e => e.getBoundingClientRect().toJSON()));
      expect(quote.top).toBe(run.top);
      expect(quote.height).toBe(run.height);
      expect(quote.left).toBeGreaterThan(run.right);
      expect(quote.right).toBeLessThanOrEqual(row.right + 0.5);
      if (h > 700) expect(quote.bottom).toBeLessThanOrEqual(h);
      await page.locator('#audit-form a[href="#quote"]').click();
      await page.waitForTimeout(400);
      const m = await page.evaluate(() => ({ h2: document.querySelector('#quote-h').getBoundingClientRect().top, header: document.querySelector('header.nav').getBoundingClientRect().bottom }));
      expect(m.h2).toBeGreaterThanOrEqual(m.header);
      expect(m.h2).toBeLessThan(h);
    });
  }

  test('the quote section is one screen at 1440x900 and 1280x800, and one to two screens at 390x844', async ({ page }) => {
    for (const [w, h] of [[1440, 900], [1280, 800], [390, 844]]) {
      await page.setViewportSize({ width: w, height: h });
      await page.goto('/index.html');
      await page.waitForTimeout(900);
      const q = await page.evaluate(() => document.querySelector('#quote').getBoundingClientRect().height);
      if (w > 1000) expect(Math.abs(q - h)).toBeLessThanOrEqual(1.5);
      else { expect(q).toBeGreaterThanOrEqual(h - 1.5); expect(q).toBeLessThanOrEqual(2 * h + 1.5); }
    }
  });

  test('an empty send names each missing field and sends nothing', async ({ page }) => {
    const calls = [];
    await page.route('**/api/quote', r => { calls.push(r.request()); return r.fulfill({ status: 200, body: '{"ok":true}' }); });
    await page.goto('/index.html');
    await page.locator('#quote button[type="submit"]').click();
    await expect(page.locator('#quote [data-form-status]')).toHaveText('4 fields to fix.');
    for (const [id, text] of [['q-name', 'Write your name.'], ['q-company', 'Write your company’s name.'], ['q-site', 'Write your website’s address.'], ['q-email', 'Write an email address with an @.']]) {
      await expect(page.locator(`#${id}`)).toHaveAttribute('aria-invalid', 'true');
      await expect(page.locator(`#${id}-err`)).toHaveText(text);
    }
    await expect(page.locator('#q-name')).toBeFocused();
    expect(calls).toEqual([]);
  });

  test('a sent request posts the five fields and an empty honeypot, says so and clears the form', async ({ page }) => {
    let req = null;
    await page.route('**/api/quote', r => { req = r.request(); return r.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' }); });
    await page.goto('/index.html');
    await fill(page);
    await page.locator('#quote button[type="submit"]').click();
    await expect(page.locator('#quote [data-form-status]')).toHaveText(SENT);
    expect(req.method()).toBe('POST');
    const body = req.postData();
    for (const [name, v] of [['name', 'Ada Buyer'], ['company', 'Acme Casters'], ['website', 'acme.example'], ['email', 'ada@acme.example'], ['note', 'About 300 pages'], ['fax', '']])
      expect(body).toContain(`name="${name}"\r\n\r\n${v}\r\n`);
    await expect(page.locator('#q-name')).toHaveValue('');
  });

  for (const status of [429, 503]) {
    test(`a ${status} keeps every word and points to the email link`, async ({ page }) => {
      await page.route('**/api/quote', r => r.fulfill({ status, contentType: 'application/json', body: '{"error":"x"}' }));
      await page.goto('/index.html');
      await fill(page);
      await page.locator('#quote button[type="submit"]').click();
      await expect(page.locator('#quote [data-form-status]')).toHaveText(FAILED);
      for (const [s, v] of Object.entries(FILL)) await expect(page.locator(s)).toHaveValue(v);
      await expect(page.locator('#quote a[href^="mailto:"]')).toHaveAttribute('href', /^mailto:[^@\s?]+@[^@\s?]+\?subject=Partcite%20report%20quote$/);
    });
  }

  test('on the canonical site: quote links queue "Quote link click" and a sent request "Quote request sent", names only', async ({ page, baseURL }) => {
    await page.goto('/index.html');
    const site = new URL(await page.locator('link[rel="canonical"]').getAttribute('href')).origin;
    await page.route(`${site}/**`, async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.startsWith('/_vercel/insights/')) return route.fulfill({ contentType: 'application/javascript', body: '' });
      if (path === '/api/quote') return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' });
      return route.fulfill({ response: await route.fetch({ url: baseURL + path }) });
    });
    await page.goto(`${site}/index.html`);
    await page.waitForLoadState('networkidle');
    await page.locator('#audit-form a[href="#quote"]').click();
    await fill(page);
    await page.locator('#quote button[type="submit"]').click();
    await expect(page.locator('#quote [data-form-status]')).toHaveText(SENT);
    await page.evaluate(() => document.addEventListener('click', e => e.preventDefault()));  // the mailto must not leave the page
    await page.locator('#quote a[href^="mailto:"]').click();
    expect(await page.evaluate(() => (window.vaq || []).map(a => [...a]))).toEqual([
      ['event', { name: 'Quote link click' }], ['event', { name: 'Quote request sent' }], ['event', { name: 'Quote link click' }]]);
  });

  test('the form keeps nothing in the browser and the page says how long the request is kept', async ({ page }) => {
    await page.route('**/api/quote', r => r.fulfill({ status: 200, body: '{"ok":true}' }));
    await page.goto('/index.html');
    await fill(page);
    await page.locator('#quote button[type="submit"]').click();
    await expect(page.locator('#quote [data-form-status]')).toHaveText(SENT);
    expect(await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie])).toEqual([0, 0, '']);
    await expect(page.locator('#quote')).toContainText('We use your request only to reply. It reaches us by email, and the site’s copy is deleted after 90 days.');
    await expect(page.locator('#faq .faq__item').filter({ has: page.locator('h3', { hasText: 'What Partcite keeps about an audit' }) }))
      .toContainText('Your IP address is kept 2 days, only for rate limits.');
  });
});
