// Dev-only: regenerate docs/img/exec-summary.png from a demo report.
//   roi demo --out roi-demo-output
//   node scripts/screenshot.cjs roi-demo-output/report.html docs/img/exec-summary.png
// Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).
const { chromium } = require("playwright");
const path = require("node:path");

(async () => {
  const [input, output] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1100, height: 900 }, deviceScaleFactor: 2 });
  await page.goto("file://" + path.resolve(input));
  const box = await page.locator("#summary").boundingBox();
  await page.screenshot({
    path: output,
    clip: { x: 0, y: 0, width: 1100, height: Math.ceil(box.y + box.height + 24) },
  });
  await browser.close();
})();
