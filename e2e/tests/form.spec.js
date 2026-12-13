const { test, expect } = require('@playwright/test');
const { mockApi, json, steps } = require('./helpers');

test.describe('form', () => {
  for (const bad of ['', '   ', 'colson', 'not a site', 'ftp://colson.com', 'javascript:alert(1)']) {
    test(`invalid website ${JSON.stringify(bad)} shows validation, no request`, async ({ page }) => {
      const calls = await mockApi(page);
      await page.goto('/index.html');
      await page.fill('#site', bad);
      await page.click('#audit-form [type=submit]');
      await expect(page.locator('#site-err')).toBeVisible();
      await expect(page.locator('#site')).toHaveAttribute('aria-invalid', 'true');
      await expect(page.locator('#site')).toBeFocused();
      await expect(page.locator('#audit')).toBeHidden();
      await page.waitForTimeout(300);
      expect(calls).toEqual([]);
    });
  }

  test('invalid second page, and one on another site, are rejected', async ({ page }) => {
    const calls = await mockApi(page);
    await page.goto('/index.html');
    await page.fill('#site', 'colson.com');
    await page.click('details.second summary');
    await page.fill('#second', 'nope');
    await page.click('#audit-form [type=submit]');
    await expect(page.locator('#second-err')).toContainText('Write a web address for the second page');
    await page.fill('#second', 'other.com/casters');
    await page.click('#audit-form [type=submit]');
    await expect(page.locator('#second-err')).toHaveText('Use a page on colson.com, the site you entered.');
    await expect(page.locator('#site-err')).toBeHidden();
    expect(calls).toEqual([]);
  });

  test('valid submit POSTs relative /api/snapshot with {website, start_urls?}', async ({ page, baseURL }) => {
    const all = [];
    page.on('request', r => all.push(r.url()));
    const calls = await mockApi(page, { snapshot: () => json(422, { error: "couldn't read this site" }) });
    await page.goto('/index.html');
    await page.fill('#site', 'colson.com');
    await page.click('#audit-form [type=submit]');
    await expect(page.locator('#audit[data-view="unreadable"]')).toBeVisible();
    expect(steps(calls)).toEqual(['snapshot']);
    expect(calls[0].method).toBe('POST');
    expect(new URL(calls[0].url).origin).toBe(new URL(baseURL).origin);
    expect(new URL(calls[0].url).pathname).toBe('/api/snapshot');
    expect(calls[0].body.website).toBe('https://colson.com/');
    expect(calls[0].body.start_urls).toBeUndefined();
    expect(all.filter(u => !u.startsWith(new URL(baseURL).origin + '/') || /\/submit/.test(u))).toEqual([]);
  });

  test('with a second page, start_urls holds both', async ({ page }) => {
    const calls = await mockApi(page, { snapshot: () => json(422, { error: "couldn't read this site" }) });
    await page.goto('/index.html');
    await page.fill('#site', 'https://www.colson.com');
    await page.click('details.second summary');
    await page.fill('#second', 'www.colson.com/casters');
    await page.click('#audit-form [type=submit]');
    await expect(page.locator('#audit[data-view="unreadable"]')).toBeVisible();
    expect(calls[0].body.website).toBe('https://www.colson.com/');
    expect(calls[0].body.start_urls).toEqual(['https://www.colson.com/', 'https://www.colson.com/casters']);
  });

  test('www. on one side only is the same site (like the server)', async ({ page }) => {
    const calls = await mockApi(page, { snapshot: () => json(422, { error: "couldn't read this site" }) });
    await page.goto('/index.html');
    await page.fill('#site', 'colson.com');
    await page.click('details.second summary');
    await page.fill('#second', 'www.colson.com/casters');
    await page.click('#audit-form [type=submit]');
    await expect(page.locator('#audit[data-view="unreadable"]')).toBeVisible();
    await expect(page.locator('#second-err')).toBeHidden();
    expect(calls[0].body.start_urls).toEqual(['https://colson.com/', 'https://www.colson.com/casters']);
  });

  test('the form posts nowhere but /api (no native submit, no other host or port)', async ({ page, baseURL }) => {
    const urls = [];
    page.on('request', r => urls.push(r.url()));
    await mockApi(page, { snapshot: () => json(422, {}) });
    await page.goto('/index.html');
    await page.fill('#site', 'colson.com');
    await page.press('#site', 'Enter');
    await expect(page.locator('#audit[data-view="unreadable"]')).toBeVisible();
    expect(urls.filter(u => !u.startsWith(new URL(baseURL).origin + '/') || /\/submit/.test(u))).toEqual([]);
  });
});
