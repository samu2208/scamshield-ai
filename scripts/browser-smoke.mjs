import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const base = new URL(process.env.SCAMSHIELD_BROWSER_URL ?? "http://127.0.0.1:5000");
assert(["127.0.0.1", "localhost"].includes(base.hostname), "Use a local ScamShield instance");
const screenshots = process.env.SCAMSHIELD_SCREENSHOTS;
if (screenshots) await mkdir(screenshots, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.SCAMSHIELD_CHROME || undefined });
const page = await browser.newPage({ viewport: { width: 1440, height: 1024 }, acceptDownloads: true });
page.setDefaultTimeout(9000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
page.on("console", (event) => {
  if (event.type() === "error") errors.push(event.text());
});

const name = "browser_" + randomBytes(5).toString("hex");
const email = name + "@example.org";
const password = "Temporary browser verification only";
const visit = (path) => page.goto(new URL(path, base).href);
const heading = (label) => page.getByRole("heading", { name: label, exact: true });
let signedIn = false;

async function capture(target, name) {
  if (screenshots) await target.screenshot({ path: resolve(screenshots, name), fullPage: name === "mobile-scanner.png" });
}

async function save(scanner, label, value) {
  await visit("/scan/" + scanner);
  await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByLabel("Save a redacted copy to my history").check();
  await page.getByRole("button", { name: "Analyse submission" }).click();
  await heading("Scan results").waitFor();
}

try {
  await visit("/");
  await heading("Think before you trust.").waitFor();
  await capture(page, "landing.png");

  await visit("/register");
  await page.getByLabel("Username").fill(name);
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await heading("No saved scans yet").waitFor();
  signedIn = true;

  await save("message", "Message", "Congratulations! Claim your prize now. Reply to confirm your password.");
  assert.match(await page.locator(".assessment").innerText(), /trained \+ rules/);
  assert.match(await heading("Model explanation").locator("..").innerText(), /raises signal|lowers signal/);
  await capture(page, "scan-result.png");
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download PDF" }).click();
  const pdf = await download;
  assert.match(pdf.suggestedFilename(), /^scamshield-.*\.pdf$/);
  assert.equal(await pdf.failure(), null);
  await page.getByLabel("Feedback", { exact: true }).selectOption("correct");
  await page.getByRole("button", { name: "Send feedback", exact: true }).click();
  await page.getByText("Feedback saved.", { exact: true }).waitFor();
  await save("message", "Message", "Meet at the library after class. I will bring the notebook.");
  await save("upi", "Payment request or message", "Approve this collect request immediately to receive your refund.");
  await save("job", "Job description", "A refundable training fee is due and you are offered direct joining.");

  await visit("/dashboard");
  await page.waitForFunction(() => [...document.querySelectorAll("[data-chart]")]
    .every((canvas) => window.Chart.getChart(canvas)?.data?.labels?.length));
  assert.equal(await page.locator("[data-chart]").count(), 3);
  assert.match(await page.locator(".stats").innerText(), /Saved scans\s+4/);
  await page.waitForTimeout(800);
  await capture(page, "dashboard.png");
  await page.getByRole("button", { name: "Switch to light theme" }).click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await visit("/history");
  assert.equal(await page.locator("tbody tr").count(), 4);

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await mobile.goto(new URL("/scan/upi", base).href);
  await mobile.getByRole("heading", { name: "UPI & payments", exact: true }).waitFor();
  assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  await capture(mobile, "mobile-scanner.png");
  await mobile.getByRole("button", { name: "Menu", exact: true }).click();
  await mobile.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Awareness" }).click();
  await mobile.getByRole("heading", { name: "Awareness centre" }).waitFor();
  assert.deepEqual(errors, []);
  console.log("Desktop and mobile browser workflows passed, including charts, PDF and theme switch.");
} finally {
  if (signedIn) {
    await visit("/profile");
    const box = page.locator("section").filter({ has: heading("Delete account") });
    await box.getByLabel("Type DELETE").fill("DELETE");
    await box.getByLabel("Current password").fill(password);
    await box.getByRole("button", { name: "Delete account", exact: true }).click();
    await heading("Sign in").waitFor();
  }
  await browser.close();
}
