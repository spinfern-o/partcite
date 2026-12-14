const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');
const AxeBuilder = require('@axe-core/playwright').default;

// D86: the owner's inputs, written only here and in the two pages. null = not given yet: the pages must still show
// "[OWNER: <key>]". Before the deploy the owner gives each value; it goes here and in both pages, and no "[OWNER:" may remain.
const OWNER = { 'legal name': 'Ziheng Wang', state: 'Virginia', 'effective date': 'January 1, 2027' };
const PAGES = ['privacy.html', 'terms.html'];
const source = f => fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', f), 'utf8');

test.describe('privacy and terms pages (D86)', () => {
  test('the footer legal row links to both pages, and each opens', async ({ page }) => {
    await page.goto('/index.html');
    await expect(page.locator('#contact .footer__legal a')).toHaveText(['Privacy', 'Terms']);
    await page.locator('#contact .footer__legal a[href="privacy.html"]').click();
    await expect(page).toHaveURL(/\/privacy\.html$/);
    await expect(page.locator('h1')).toHaveText('Privacy');
    await page.goto('/index.html');
    await page.locator('#contact .footer__legal a[href="terms.html"]').click();
    await expect(page).toHaveURL(/\/terms\.html$/);
    await expect(page.locator('h1')).toHaveText('Terms of service');
  });

  for (const f of PAGES) {
    test(`${f}: each owner input is its marked placeholder until the owner gives it, then the value`, async () => {
      const html = source(f);
      const open = Object.keys(OWNER).filter(k => OWNER[k] === null).map(k => `[OWNER: ${k}]`);
      expect([...new Set(html.match(/\[OWNER: [^\]]*\]/g) || [])].sort()).toEqual(open.sort());
      for (const v of Object.values(OWNER)) if (v !== null) expect(html).toContain(v);
    });

    test(`${f} uses the home page's colour and font tokens`, async () => {
      const tokens = html => html.match(/<style>\n:root \{[\s\S]*?\}\n<\/style>/)[0];
      expect(tokens(source(f))).toBe(tokens(source('index.html')));
    });

    test(`${f} loads no script, sets nothing in the browser and asks nothing of another site`, async ({ page, baseURL }) => {
      const asked = [];
      page.on('request', r => asked.push(r.url()));
      await page.goto(`/${f}`);
      await page.waitForLoadState('networkidle');
      expect(asked.filter(u => !u.startsWith(baseURL))).toEqual([]);
      await expect(page.locator('script')).toHaveCount(0);
      expect(await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie])).toEqual([0, 0, '']);
    });

    test(`axe: ${f} has no serious or critical finding`, async ({ page }) => {
      await page.goto(`/${f}`);
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
      expect(violations.filter(v => ['serious', 'critical'].includes(v.impact)).map(v => v.id)).toEqual([]);
    });

    for (const [w, h] of [[1440, 900], [390, 844], [320, 700]]) {
      test(`${f} at ${w}x${h}: no sideways scroll, no text under 13px`, async ({ page }) => {
        await page.setViewportSize({ width: w, height: h });
        await page.goto(`/${f}`);
        const m = await page.evaluate(() => ({
          over: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          min: Math.min(...[...document.body.querySelectorAll('*')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
            .map(e => parseFloat(getComputedStyle(e).fontSize))),
        }));
        expect(m.over).toBe(0);
        expect(m.min).toBeGreaterThanOrEqual(13);
      });
    }
  }

  test('the logo goes back to the home page', async ({ page }) => {
    await page.goto('/privacy.html');
    await page.locator('header .nav__logo').click();
    await expect(page.locator('#hero-h')).toBeVisible();
  });

  test('privacy: what is kept, for how long, and the six services that handle it', async ({ page }) => {
    await page.goto('/privacy.html');
    const main = page.locator('main');
    for (const s of ['kept for 7 days', 'Audit results aren’t private.', 'anyone who audits the same site that day sees the same results', 'deleted within 2 days, and it is never stored with an audit or a quote request',
      'Nothing you type into the quote form goes to an AI.', 'Google uses it to improve its products, and people at Google may read it.',
      'keeps its copy of the email for 30 days', 'keeps its own copy for 90 days, then deletes it', 'counts visits to the home page without cookies',
      'a hash it drops after 24 hours', 'This page and the terms page count nothing.', 'commercial terms bar it from training models on what we send',
      'We never sell personal data or share it for advertising.', 'delete what we hold about you', 'not for children'])
      await expect(main).toContainText(s);
    await expect(page.locator('main li')).toHaveText([/^Vercel hosts the site/, /^Upstash stores/, /^Google, through the Gemini API/, /^Groq checks/, /^Resend emails quote requests/, /^Anthropic helps draft paid reports, and only those\.$/]);
  });

  test('terms: the free audit, fair use, no warranty, liability, paid reports and the governing law', async ({ page }) => {
    await page.goto('/terms.html');
    const main = page.locator('main');
    for (const s of ['reads up to 40 public pages of a website and follows its robots.txt', 'Audit a site only if it is yours or you have permission to test it.',
      'Results are a snapshot of one run on one day.', 'information, not professional advice', '“as is”', 'we are not liable for indirect, incidental or consequential losses',
      'set by the quote and order form you accept', 'the form governs', 'These terms are governed by the laws of the Commonwealth of Virginia, USA.', 'privacy page'])
      await expect(main).toContainText(s);
  });
});

// D86 L2: the IP section names Partcite's own use and Vercel's request hash; the home footer's legal links rest on an underline
test('privacy: the IP section names what Partcite does with it and what Vercel does (D86 L2)', async ({ page }) => {
  await page.goto('/privacy.html');
  await expect(page.locator('section[aria-labelledby="ip"] p')).toHaveText('Partcite’s own code uses your IP address only for the daily limits on audits and quote requests. It sits in a counter that is deleted within 2 days, and it is never stored with an audit or a quote request. Vercel, our host, also receives it with each request, and its visit counts tell visits apart by a hash of the request that is dropped after 24 hours.');
});

test('the home footer\'s Privacy and Terms links are underlined (D86 L2)', async ({ page }) => {
  await page.goto('/index.html');
  const links = page.locator('#contact .footer__legal a');
  await expect(links).toHaveCount(2);
  for (const a of await links.all()) expect(await a.evaluate(e => getComputedStyle(e).textDecorationLine)).toBe('underline');
});
