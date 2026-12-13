const { test, expect } = require('@playwright/test');

// D70e: the sourced "Why Partcite was built" section between #audit and #how

const SOURCES = [
  ['94%', 'Forrester, January 2026', 'https://www.forrester.com/blogs/b2b_buyers_make_zero_click_buying_number_one/'],
  ['45%', 'EBU and BBC, October 2025', 'https://www.ebu.ch/news/2025/10/ai-s-systemic-distortion-of-news-is-consistent-across-languages-and-territories-international-study-by-public-service-broadcaste'],
  ['don’t run JavaScript', 'Vercel, December 2024', 'https://vercel.com/blog/the-rise-of-the-ai-crawler'],
];
const FORBIDDEN = /colson|86%|106 MB|caster maker|299 pages|67 PDFs|12\.9/i;

test('why sits between #audit and #how', async ({ page }) => {
  await page.goto('/index.html');
  const ids = await page.evaluate(() => [
    document.querySelector('#audit').nextElementSibling?.id,
    document.querySelector('#why')?.nextElementSibling?.id,
  ]);
  expect(ids).toEqual(['why', 'how']);
});

test('why: heading, three sourced facts, links open in a new tab', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.locator('#why-h')).toHaveText('Why Partcite was built');
  const items = page.locator('#why .why > li');
  await expect(items).toHaveCount(3);
  for (const [i, [fact, text, href]] of SOURCES.entries()) {
    const li = items.nth(i);
    await expect(li).toContainText(fact);
    const a = li.locator('.why__src a');
    await expect(a).toHaveCount(1);
    await expect(a).toHaveText(text);
    await expect(a).toHaveAttribute('href', href);
    await expect(a).toHaveAttribute('target', '_blank');
    await expect(a).toHaveAttribute('rel', /noopener/);
  }
  await expect(items.nth(1)).toContainText('about the news');
});

test('why names no real maker and no paid-report stat', async ({ page }) => {
  await page.goto('/index.html');
  const t = await page.evaluate(() => [
    document.querySelector('#why').innerText,
    document.querySelector('#why [role="img"]')?.getAttribute('aria-label') || '',
  ]);
  expect(t[0]).not.toMatch(FORBIDDEN);
  expect(t[1]).not.toMatch(FORBIDDEN);
});

for (const [w, h] of [[1440, 900], [1024, 768], [768, 1024], [390, 844]]) {
  test(`why: one labelled made-up illustration, visible at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    const img = page.locator('#why [role="img"]');
    await expect(img).toHaveCount(1);
    expect(await img.getAttribute('aria-label')).toMatch(/^Illustration with made-up data/);
    await expect(img).toContainText('made-up');
    await img.scrollIntoViewIfNeeded();
    await expect(img).toBeVisible();
    const b = await img.boundingBox();
    expect(b.width).toBeGreaterThanOrEqual(120);
    expect(b.height).toBeGreaterThanOrEqual(80);
  });
}

for (const [w, h] of [[1440, 900], [1280, 720], [1288, 700], [1024, 600], [1024, 768], [820, 1180], [768, 1024], [390, 844], [320, 700]]) {
  test(`why content stays inside #why and above #how-h at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      content: Math.max(...[...document.querySelectorAll('#why .grid > *')].map(c => c.getBoundingClientRect().bottom)),
      why: document.querySelector('#why').getBoundingClientRect().bottom,
      next: document.querySelector('#how-h').getBoundingClientRect().top,
    }));
    expect(m.content).toBeLessThanOrEqual(m.why);
    expect(m.content).toBeLessThanOrEqual(m.next);
  });
}

for (const [w, h] of [[900, 700], [1024, 600], [1024, 700], [1200, 700], [1279, 600], [1288, 700], [1280, 720], [1440, 900], [390, 844]]) {
  test(`hero content ends above #why-h at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      content: Math.max(...[...document.querySelectorAll('.hero__grid > *')].map(c => c.getBoundingClientRect().bottom)),
      hero: document.querySelector('.hero').getBoundingClientRect().bottom,
      next: document.querySelector('#why-h').getBoundingClientRect().top,
    }));
    expect(m.content).toBeLessThanOrEqual(m.hero);
    expect(m.content).toBeLessThanOrEqual(m.next);
  });
}

test('why is one screen at 1440x900', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/index.html');
  await page.waitForTimeout(900);
  const h = await page.evaluate(() => document.querySelector('#why').getBoundingClientRect().height);
  expect(Math.abs(h - 900)).toBeLessThanOrEqual(1.5);
});

test('why is at most two screens at 390x844', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/index.html');
  await page.waitForTimeout(900);
  const h = await page.evaluate(() => document.querySelector('#why').getBoundingClientRect().height);
  expect(h).toBeLessThanOrEqual(2 * 844 + 1.5);
});

for (const [w, h] of [[320, 700], [390, 844]]) {
  test(`no sideways scroll with #why at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, inner: innerWidth }));
    expect(m.doc).toBeLessThanOrEqual(m.inner);
    expect(m.body).toBeLessThanOrEqual(m.inner);
  });
}

// D71: one screen at the upright tablet; the frame sits 48px under the words and keeps its panes
for (const [w, h] of [[768, 1024], [820, 1180]]) {
  test(`why is one screen with the frame 48px under the words at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => {
      const why = document.querySelector('#why').getBoundingClientRect();
      return {
        top: why.top,
        height: why.height,
        inner: innerHeight,
        words: document.querySelector('#why .span-5').getBoundingClientRect().bottom,
        frame: document.querySelector('#why .frame').getBoundingClientRect(),
      };
    });
    expect(Math.abs(m.height - m.inner)).toBeLessThanOrEqual(1.5);
    expect(m.frame.top - m.words).toBeGreaterThanOrEqual(47.5);
    expect(m.frame.bottom).toBeLessThanOrEqual(m.top + m.inner);
  });
}

for (const [w, h] of [[640, 960], [768, 1024], [820, 1180], [1000, 800], [1440, 900], [390, 844]]) {
  test(`why panes sit inside the frame at ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/index.html');
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => ({
      panes: document.querySelector('#why .why__panes').getBoundingClientRect(),
      frame: document.querySelector('#why .frame').getBoundingClientRect(),
    }));
    expect(m.panes.top).toBeGreaterThanOrEqual(m.frame.top - 0.5);
    expect(m.panes.bottom).toBeLessThanOrEqual(m.frame.bottom + 0.5);
  });
}
