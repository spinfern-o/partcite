const { test, expect } = require('@playwright/test');

// D81: Vercel Web Analytics loads only on the canonical site; a quote-link click is one named event with no data; the FAQ says so
test.describe('analytics (D81)', () => {
  test('a local copy asks for no analytics script and defines no va; the FAQ names the counting', async ({ page }) => {
    const asked = [];
    page.on('request', r => asked.push(new URL(r.url()).pathname));
    await page.goto('/index.html');
    await page.waitForLoadState('networkidle');
    expect(asked.filter(p => p.startsWith('/_vercel/'))).toEqual([]);
    expect(await page.evaluate(() => typeof window.va)).toBe('undefined');
    await expect(page.locator('#faq .faq__item').filter({ has: page.locator('h3', { hasText: 'What Partcite keeps about an audit' }) }))
      .toContainText('Vercel counts visits without cookies.');
  });

  test('on the canonical site: one analytics script, and a quote-link click queues one event, its name only', async ({ page, baseURL }) => {
    await page.goto('/index.html');
    const site = new URL(await page.locator('link[rel="canonical"]').getAttribute('href')).origin;
    const insights = [];
    await page.route(`${site}/**`, async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.startsWith('/_vercel/insights/')) { insights.push(path); return route.fulfill({ contentType: 'application/javascript', body: '' }); }
      return route.fulfill({ response: await route.fetch({ url: baseURL + path }) });
    });
    await page.goto(`${site}/index.html`);
    await page.waitForLoadState('networkidle');
    expect(insights).toEqual(['/_vercel/insights/script.js']);
    await page.evaluate(() => document.addEventListener('click', e => e.preventDefault()));  // the mailto must not leave the page
    await page.locator('#contact a[href="#quote"]').click();
    expect(await page.evaluate(() => (window.vaq || []).map(a => [...a]))).toEqual([['event', { name: 'Quote link click' }]]);
  });

  test('the page never turns on cookies or identity in the analytics script', async ({ page }) => {
    for (const f of ['/index.html', '/script.js'])
      expect(await (await page.request.get(f)).text()).not.toMatch(/['"](enableCookie|identify|group)['"]\s*[,)]/);
  });
});
