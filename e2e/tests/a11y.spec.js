const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

// Fails only on critical impact; serious (and lower) are listed in the report as annotations and attachments.
for (const [name, url] of [['landing', '/index.html'], ['done view', '/index.html?state=done']]) {
  test(`axe: ${name}`, async ({ page }, info) => {
    await page.goto(url);
    await expect(page.locator('#report-h')).toContainText(name === 'landing' ? 'Sample report' : 'Report for', { timeout: 30000 });
    await page.waitForTimeout(1000);
    const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    const rows = violations.filter(v => ['serious', 'critical'].includes(v.impact))
      .map(v => `${v.impact} ${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0].target.join(' ')}`);
    rows.forEach(r => { console.log(`[axe ${name}] ${r}`); info.annotations.push({ type: `axe ${name}`, description: r }); });
    const others = violations.filter(v => !['serious', 'critical'].includes(v.impact)).map(v => `${v.impact} ${v.id}`);
    if (others.length) console.log(`[axe ${name}] other: ${others.join(', ')}`);
    expect(violations.filter(v => v.impact === 'critical').map(v => v.id)).toEqual([]);
  });
}
