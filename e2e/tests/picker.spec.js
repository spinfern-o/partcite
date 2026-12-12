const { test, expect } = require('@playwright/test');

const btn = p => p.locator('#q-pick'), list = p => p.locator('#q-list');
const open = async p => { await btn(p).scrollIntoViewIfNeeded(); await btn(p).click(); await expect(list(p)).toBeVisible(); };
const placeButtonAt = (p, y) => p.evaluate(y => { const r = document.querySelector('#q-pick').getBoundingClientRect(); scrollBy(0, r.top - y); }, y);
const box = async p => { const b = await list(p).boundingBox(); return { ...b, bottom: b.y + b.height, vh: p.viewportSize().height }; };

test.describe('evidence picker (custom listbox)', () => {
  test.beforeEach(async ({ page }) => { await page.goto('/index.html'); await expect(page.locator('#rows .qrow')).toHaveCount(12); });

  test('is a listbox button, 12 options, opens at Q1 scrolled to the top with the current item marked', async ({ page }) => {
    await expect(btn(page)).toHaveAttribute('aria-haspopup', 'listbox');
    await expect(btn(page)).toHaveAttribute('aria-expanded', 'false');
    await expect(list(page)).toBeHidden();
    const current = (await btn(page).innerText()).match(/^Q(\d+)\./)[1];
    await open(page);
    await expect(btn(page)).toHaveAttribute('aria-expanded', 'true');
    await expect(list(page)).toBeFocused();
    await expect(list(page).getByRole('option')).toHaveCount(12);
    expect(await list(page).evaluate(l => l.scrollTop)).toBe(0);
    const first = list(page).getByRole('option').first();
    await expect(first).toContainText('Q1.');
    const [lb, fb] = await Promise.all([list(page).boundingBox(), first.boundingBox()]);
    expect(fb.y).toBeGreaterThanOrEqual(lb.y - 1);
    const sel = list(page).locator('[aria-selected="true"]');
    await expect(sel).toHaveCount(1);
    await expect(sel).toContainText(`Q${current}.`);
    await expect(list(page).locator('.is-active')).toContainText(`Q${current}.`);
    // scroll the list down, close, reopen: back at the top
    await list(page).evaluate(l => { l.scrollTop = 9999; });
    await page.keyboard.press('Escape');
    await open(page);
    expect(await list(page).evaluate(l => l.scrollTop)).toBe(0);
  });

  test('popup stays inside the viewport with the button near the bottom (flips up)', async ({ page }) => {
    await placeButtonAt(page, page.viewportSize().height - 70);
    await btn(page).click();
    await expect(list(page)).toBeVisible();
    const b = await box(page), r = await btn(page).boundingBox();
    expect(b.y).toBeGreaterThanOrEqual(0);
    expect(b.bottom).toBeLessThanOrEqual(b.vh);
    expect(b.bottom).toBeLessThanOrEqual(r.y + 1);   // opened upward
  });

  test('popup stays inside the viewport with the button near the top', async ({ page }) => {
    await placeButtonAt(page, 120);
    await btn(page).click();
    await expect(list(page)).toBeVisible();
    const b = await box(page), r = await btn(page).boundingBox();
    expect(b.y).toBeGreaterThanOrEqual(0);
    expect(b.bottom).toBeLessThanOrEqual(b.vh);
    expect(b.y).toBeGreaterThanOrEqual(r.y + r.height - 1);   // opened downward
  });

  test('popup stays inside a short viewport', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 400 });
    await placeButtonAt(page, 200);
    await btn(page).click();
    await expect(list(page)).toBeVisible();
    const b = await box(page);
    expect(b.y).toBeGreaterThanOrEqual(0);
    expect(b.bottom).toBeLessThanOrEqual(b.vh);
  });

  test('keyboard: ArrowDown opens, arrows, Home/End, Enter selects, Esc closes and returns focus', async ({ page }) => {
    await btn(page).scrollIntoViewIfNeeded();
    await btn(page).focus();
    await page.keyboard.press('ArrowDown');
    await expect(list(page)).toBeVisible();
    await page.keyboard.press('Home');
    await expect(list(page).locator('.is-active')).toContainText('Q1.');
    await page.keyboard.press('ArrowDown');
    await expect(list(page).locator('.is-active')).toContainText('Q2.');
    await page.keyboard.press('ArrowUp');
    await page.keyboard.press('ArrowUp');   // clamps at the first option
    await expect(list(page).locator('.is-active')).toContainText('Q1.');
    await page.keyboard.press('End');
    await expect(list(page).locator('.is-active')).toContainText('Q12.');
    await page.keyboard.press('ArrowDown');
    await expect(list(page).locator('.is-active')).toContainText('Q12.');
    await expect(list(page)).toHaveAttribute('aria-activedescendant', 'qo-11');
    await page.keyboard.press('Escape');
    await expect(list(page)).toBeHidden();
    await expect(btn(page)).toBeFocused();
    await expect(btn(page)).toHaveAttribute('aria-expanded', 'false');
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('End');
    await page.keyboard.press('Enter');
    await expect(list(page)).toBeHidden();
    await expect(btn(page)).toBeFocused();
    await expect(btn(page)).toContainText('Q12.');
    await expect(list(page).locator('[aria-selected="true"]')).toContainText('Q12.');
  });

  test('selecting a question re-renders the evidence', async ({ page }) => {
    const before = await page.locator('#evidence-body').innerText();
    await open(page);
    await list(page).getByRole('option', { name: /^Q3\./ }).click();   // a clarify question
    await expect(list(page)).toBeHidden();
    await expect(btn(page)).toContainText('Q3.');
    await expect(page.locator('#evidence-body .ev__expect')).toContainText('asks a clarifying question');
    expect(await page.locator('#evidence-body').innerText()).not.toBe(before);
    await expect(page.locator('#evidence-body .ev__col')).toHaveCount(2);
  });

  test('clicking outside closes it; Tab closes it', async ({ page }) => {
    await open(page);
    await page.mouse.click(5, 5);
    await expect(list(page)).toBeHidden();
    await open(page);
    await page.keyboard.press('Tab');
    await expect(list(page)).toBeHidden();
  });

  test('a report row link opens that question in the evidence view', async ({ page }) => {
    await page.locator('#rows a[data-q="q_9"]').click();
    await expect(btn(page)).toContainText('Q9.');
    await expect(list(page)).toBeHidden();
    await expect(page.locator('#evidence-body')).toContainText('Acceptable SKUs');
    await expect(page.locator('#evidence-body .claims').first()).toBeVisible();
    await page.locator('#rows a[data-q="q_4"]').click();
    await expect(btn(page)).toContainText('Q4.');
    await expect(page.locator('#evidence-body .ev__expect')).toContainText('says no part matches');
  });
});
