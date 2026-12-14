const { test, expect } = require('@playwright/test');

// D79: the paid report is named once, as the lede under the footer logo, with one quote-request link; no price, no client name
test.describe('paid report line (D79)', () => {
  test('footer lede and one quote-request link, no price', async ({ page }) => {
    await page.goto('/index.html');
    await expect(page.locator('#contact .closing__links .span-6 > .footer__lede')).toHaveText('A paid report finds where your pages and PDFs disagree.');
    const quote = page.locator('a[href^="mailto:"]');
    await expect(quote).toHaveCount(1);
    await expect(page.locator('#contact .footer__col a[href="#quote"]')).toHaveText('Request a quote');
    await expect(quote).toHaveAttribute('href', /^mailto:[^@\s?]+@[^@\s?]+\?subject=Partcite%20report%20quote$/);
    await expect(page.locator('#contact')).not.toContainText(/colson|\$|price|month|subscri|checkout/i);
  });

  for (const [w, h] of [[1440, 900], [1280, 800], [1024, 768]]) {
    test(`the lede ends inside the link row at ${w}x${h}, so the footer does not grow`, async ({ page }) => {
      await page.setViewportSize({ width: w, height: h });
      await page.goto('/index.html');
      const m = await page.evaluate(() => ({
        lede: document.querySelector('#contact .footer__lede').getBoundingClientRect().bottom,
        cols: Math.max(...[...document.querySelectorAll('#contact .footer__col')].map(c => c.getBoundingClientRect().bottom)),
        footer: document.querySelector('#contact').getBoundingClientRect().height,
      }));
      expect(m.lede).toBeLessThanOrEqual(m.cols + 0.5);
      if (w === 1440) expect(m.footer).toBe(900);
    });
  }
});
