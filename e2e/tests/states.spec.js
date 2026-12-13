const { test, expect } = require('@playwright/test');
const { view } = require('./helpers');

const MSGS = {
  unreadable: "couldn't read this site",
  'no-skus': '0 SKUs found, not auditable',
  'no-questions': 'too few specs found, not auditable',
  limit: 'daily free limit reached, try tomorrow',
};

test.describe('review states (?state=...)', () => {
  test('no real API call is made', async ({ page }) => {
    const api = [];
    page.on('request', r => /\/api\//.test(r.url()) && api.push(r.url()));
    await page.goto('/index.html?state=unreadable');
    await expect(view(page, 'unreadable')).toBeVisible();
    expect(api).toEqual([]);
  });

  test('progress view appears first, on the Ask the AI step', async ({ page }) => {
    await page.goto('/index.html?state=progress');
    await expect(view(page, 'progress')).toBeVisible();
    await expect(page.locator('#audit-h')).toContainText('Auditing colson.example');
    await expect(page.locator('.step.is-done').first()).toBeVisible();
  });

  test('progress state holds on Ask the AI', async ({ page }) => {
    await page.goto('/index.html?state=progress');
    await expect(page.locator('.step__note').filter({ hasText: 'answers' })).toHaveText('6 of 24 answers');   // waits on a visible state: answers 1-6 done, the 4th question hangs
    await expect(view(page, 'progress')).toBeVisible();
    await expect(page.locator('.step.is-now .step__name')).toHaveText('Ask the AI');
  });

  for (const s of ['unreadable', 'no-skus', 'no-questions']) {
    test(`${s} view`, async ({ page }) => {
      await page.goto(`/index.html?state=${s}`);
      await expect(view(page, s)).toBeVisible();
      await expect(page.locator('#audit-h')).toHaveText(MSGS[s]);
      await expect(page.getByRole('button', { name: 'Try another address' })).toBeVisible();
    });
  }

  for (const s of ['no-skus', 'no-questions']) {
    test(`${s} view adds the JavaScript note and the skipped-PDF count (D40)`, async ({ page }) => {
      await page.goto(`/index.html?state=${s}`);
      await expect(view(page, s)).toBeVisible();
      await expect(page.locator('#audit')).toContainText("We don't run JavaScript");
      await expect(page.locator('#audit')).toContainText('1 PDF was skipped');
    });
  }

  test('limit view shows the sample report below it', async ({ page }) => {
    await page.goto('/index.html?state=limit');
    await expect(view(page, 'limit')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText(MSGS.limit);
    await expect(page.locator('#audit')).toContainText('You have used today');
    await expect(page.getByRole('link', { name: 'See the sample report' })).toBeVisible();
    const [a, r] = await Promise.all([page.locator('#audit').boundingBox(), page.locator('#report').boundingBox()]);
    expect(r.y).toBeGreaterThan(a.y);
    await expect(page.locator('#overview .app__site')).toHaveText('colsongroup.com');
    await expect(page.locator('#rows .qrow')).toHaveCount(12);
  });

  test('provider view: failure, answers kept, Retry finishes the audit', async ({ page }) => {
    await page.goto('/index.html?state=provider');
    await expect(view(page, 'provider')).toBeVisible();
    await expect(page.locator('#audit-h')).toHaveText('The AI provider failed');
    await expect(page.locator('#audit')).toContainText('answer provider unavailable');
    await expect(page.locator('.state__kept')).toContainText('answers kept');
    await page.getByRole('button', { name: 'Retry this step' }).click();
    await expect(page.locator('#report-h')).toContainText('Report for colsongroup.com', { timeout: 30000 });
  });

  test('done view renders the report and hides the audit panel', async ({ page }) => {
    await page.goto('/index.html?state=done');
    await expect(page.locator('#report-h')).toContainText('Report for colsongroup.com', { timeout: 30000 });
    await expect(page.locator('#audit')).toBeHidden();
    await expect(page.locator('#rows .qrow')).toHaveCount(12);
  });
});
