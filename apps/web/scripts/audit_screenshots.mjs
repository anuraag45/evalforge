// UI audit screenshots. Usage (stack + web server must be running):
//   node scripts/audit_screenshots.mjs <before|after> [outDir]
// Default outDir is apps/web/.audit-screenshots (git-ignored). Screenshots are not stored in the repo.
// Reads EVALFORGE_WEB_URL (default http://localhost:13000). Run from apps/web so
// that @playwright/test resolves: cd apps/web && node scripts/audit_screenshots.mjs before
import {chromium} from '@playwright/test';
import {mkdirSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';

const phase = process.argv[2] || 'before';
const out = resolve(process.argv[3] || '.audit-screenshots');
const base = process.env.EVALFORGE_WEB_URL || 'http://localhost:13000';
const widths = [375, 768, 1440];
const sections = ['Overview', 'Projects', 'Datasets', 'Models', 'Prompts', 'Experiments', 'Comparisons', 'RAG Evaluation', 'Agent Traces', 'Regressions', 'Settings'];
const slug = (s) => s.toLowerCase().replaceAll(' ', '-');
mkdirSync(out, {recursive: true});
const report = [];

const browser = await chromium.launch();
async function shot(page, width, name) {
  await page.waitForTimeout(700);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  report.push({width, screen: name, horizontalOverflowPx: overflow});
  await page.screenshot({path: `${out}/${phase}-${width}-${name}.png`, fullPage: true});
}
async function login(page, email, password) {
  await page.goto(base + '/');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', {name: 'Sign in'}).click();
  await page.getByRole('heading', {name: 'Overview', level: 1}).waitFor();
}

for (const width of widths) {
  const ctx = await browser.newContext({viewport: {width, height: width === 1440 ? 900 : 800}});
  const page = await ctx.newPage();
  await page.goto(base + '/');
  await shot(page, width, 'login');
  await page.getByLabel('Email address').fill('demo@evalforge.local');
  await page.getByLabel('Password').fill('wrong-password-123');
  await page.getByRole('button', {name: 'Sign in'}).click();
  await page.getByRole('alert').waitFor();
  await shot(page, width, 'login-error');
  await login(page, 'demo@evalforge.local', 'EvalForge-demo-local-2026');
  await page.getByLabel('Project', {exact: true}).selectOption({label: 'Evaluation lab'});
  for (const section of sections) {
    await page.getByRole('navigation').getByRole('button', {name: section, exact: true}).click();
    await page.getByRole('heading', {name: section, exact: true, level: 1}).waitFor();
    await shot(page, width, slug(section));
  }
  // detail states
  await page.getByRole('navigation').getByRole('button', {name: 'Experiments', exact: true}).click();
  const firstRun = page.locator('.table-wrap tbody tr button').first();
  if (await firstRun.count()) {
    await firstRun.click();
    await shot(page, width, 'experiment-detail');
  }
  await page.getByRole('navigation').getByRole('button', {name: 'Overview', exact: true}).click();
  await page.getByRole('button', {name: 'New experiment'}).click();
  await shot(page, width, 'new-experiment-dialog');
  await page.keyboard.press('Escape');
  await ctx.close();

  // Empty state: a brand-new account has no projects or runs.
  const ectx = await browser.newContext({viewport: {width, height: 800}});
  const epage = await ectx.newPage();
  await epage.goto(base + '/');
  await epage.getByLabel('Email address').fill(`audit-empty-${phase}-${width}-${Date.now()}@example.test`);
  await epage.getByLabel('Password').fill('Audit-empty-password-2026');
  await epage.getByRole('button', {name: 'Create account'}).click();
  await epage.getByRole('heading', {name: 'Overview', level: 1}).waitFor();
  await shot(epage, width, 'empty-overview');
  for (const section of ['Datasets', 'Experiments']) {
    await epage.getByRole('navigation').getByRole('button', {name: section, exact: true}).click();
    await shot(epage, width, 'empty-' + slug(section));
  }
  await ectx.close();
}
await browser.close();
writeFileSync(`${out}/${phase}-overflow.json`, JSON.stringify(report, null, 1));
console.log(report.filter((r) => r.horizontalOverflowPx > 0));
