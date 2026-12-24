// Browser-level check of the NEXUS frontend against a running backend.
//
// Usage (puppeteer-core is not a project dependency; install it anywhere):
//   npm i --no-save puppeteer-core
//   node eval/ui_check.mjs --backend http://127.0.0.1:8765 --frontend http://127.0.0.1:4174 \
//        --chrome /usr/bin/google-chrome --out eval/results
//
// It creates a throw-away account through the real signup API, opens the
// built frontend in headless Chrome, types each sentence into the composer
// and checks that the text rendered in the chat equals the backend's
// /api/transliterate output for the same input. Screenshots and a JSON report
// are written to --out.

import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const args = Object.fromEntries(
  process.argv.slice(2).reduce((pairs, value, index, all) => {
    if (value.startsWith("--")) pairs.push([value.slice(2), all[index + 1]]);
    return pairs;
  }, [])
);
const backend = args.backend || "http://127.0.0.1:8000";
const frontend = args.frontend || "http://127.0.0.1:4173";
const chrome = args.chrome || "/usr/bin/google-chrome";
const outDir = args.out || "eval/results";
const require = createRequire(path.join(process.cwd(), "noop.js"));
const puppeteer = require(args.puppeteer || "puppeteer-core");

const inputs = [
  "Priya opened her laptop in Bengaluru.",
  "machine learning",
  "Visit https://example.com, then email me at a@b.co!",
  "DNA and BJP",
];

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const email = `ui_check_${Date.now()}@example.invalid`;
  const signup = await fetch(`${backend}/api/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username: `ui${Date.now()}`, email, password: "UiCheck!12345", confirm_password: "UiCheck!12345" }),
  }).then((r) => r.json());
  if (!signup.token) throw new Error(`signup failed: ${JSON.stringify(signup)}`);

  const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1400, height: 900 });
  const consoleErrors = [];
  page.on("console", (message) => message.type() === "error" && consoleErrors.push(message.text()));
  await page.goto(frontend, { waitUntil: "networkidle0" });
  await page.evaluate((token, user) => {
    localStorage.setItem("nexus_auth_token", token);
    localStorage.setItem("nexus_user", JSON.stringify(user));
  }, signup.token, signup.user);
  await page.reload({ waitUntil: "networkidle0" });
  const composer = 'textarea[placeholder^="Type English text"]';
  await page.waitForSelector(composer, { timeout: 20000 });

  const results = [];
  for (const [index, text] of inputs.entries()) {
    const expected = await fetch(`${backend}/api/transliterate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }).then((r) => r.json());
    await page.click(composer);
    await page.type(composer, text);
    await page.keyboard.press("Enter");
    let shown = false;
    try {
      await page.waitForFunction(
        (needle) => document.body.innerText.includes(needle),
        { timeout: 90000 },
        expected.primary_output
      );
      shown = true;
    } catch {
      shown = false;
    }
    const shot = path.join(outDir, `ui_check_${index + 1}.png`);
    await page.screenshot({ path: shot, fullPage: false });
    results.push({ input: text, backend_output: expected.primary_output, displayed: shown, screenshot: shot });
    console.log(`${shown ? "OK  " : "FAIL"} ${text} -> ${expected.primary_output}`);
  }
  await browser.close();
  const report = { backend, frontend, results, console_errors: consoleErrors, passed: results.every((r) => r.displayed) };
  fs.writeFileSync(path.join(outDir, "ui_check.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(report.passed ? "UI CHECK PASSED" : "UI CHECK FAILED", consoleErrors.length ? `(${consoleErrors.length} console errors)` : "");
  process.exit(report.passed ? 0 : 1);
}

main().catch((error) => {
  console.error(error);
  process.exit(2);
});
