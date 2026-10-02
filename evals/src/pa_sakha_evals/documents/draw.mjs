// Draws the documents suite's pages: reads jobs as JSON on stdin, writes one image per job.
// Playwright is the web app's dependency, so it is resolved from there (see CLAUDE.md).
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const web = resolve(here, "../../../../apps/web/package.json");
const { chromium } = createRequire(web)("playwright");

let input = "";
for await (const chunk of process.stdin) input += chunk;
const jobs = JSON.parse(input);

const browser = await chromium.launch();
const page = await browser.newPage();
for (const job of jobs) {
  await page.setViewportSize({ width: job.width, height: job.height });
  await page.setContent(job.html, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot(
    job.quality
      ? { path: job.out, type: "jpeg", quality: job.quality }
      : { path: job.out, type: "png" },
  );
}
await browser.close();
