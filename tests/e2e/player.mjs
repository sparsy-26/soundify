// Test de bout en bout du lecteur (Playwright, Chromium) : node tests/e2e/player.mjs [BASE_URL] [slug]
// Vérifie : lecture au clavier en un geste, progression de la waveform, copie du lien, aucune erreur CSP/console.
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const base = process.argv[2] || "http://localhost:8000";
const slug = process.argv[3] || "trombone-triste-wah-wah-wah-1";
const out = process.env.SHOTS || "docs/screenshots";
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ channel: "chromium", args: ["--autoplay-policy=no-user-gesture-required"] });
const ctx = await browser.newContext({ viewport: { width: 1100, height: 800 }, permissions: ["clipboard-read", "clipboard-write"] });
const page = await ctx.newPage();
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));

let failures = 0;
const check = (ok, label) => { console.log(`${ok ? "OK  " : "FAIL"} ${label}`); if (!ok) failures++; };

await page.goto(`${base}/`);
await page.screenshot({ path: `${out}/home.png`, fullPage: false });
check((await page.locator(".card").count()) > 0, "l'accueil liste des sons");

await page.goto(`${base}/?q=airhorn`);
check((await page.locator(".card").count()) > 0, "la recherche « airhorn » renvoie des résultats");

await page.goto(`${base}/s/${slug}`);
check(await page.locator(".rights").isVisible(), "licence et auteur visibles sans clic");

// Clavier uniquement : Tab jusqu'au bouton Lire, puis Entrée
let reached = false;
for (let i = 0; i < 10; i++) {
  await page.keyboard.press("Tab");
  if (await page.evaluate(() => document.activeElement?.hasAttribute("data-play"))) { reached = true; break; }
}
check(reached, "le bouton Lire est atteignable au clavier");
await page.evaluate(() => new Promise((ok) => { const a = document.querySelector("audio"); a.readyState >= 1 ? ok() : a.addEventListener("loadedmetadata", ok, { once: true }); }));
await page.keyboard.press("Enter");
await page.waitForTimeout(900);
const state = await page.evaluate(() => { const a = document.querySelector("audio"); return { paused: a.paused, t: a.currentTime, focus: document.activeElement?.className }; });
const playing = !state.paused && state.t > 0;
if (!playing) console.log("état du lecteur :", JSON.stringify(state));
check(playing, "lecture lancée en un geste (Entrée)");
const width = await page.evaluate(() => parseFloat(document.querySelector(".progress").getAttribute("width")));
check(width > 0, "la waveform suit la lecture");
await page.screenshot({ path: `${out}/sound-playing.png` });

await page.keyboard.press("Tab");                       // focus sur la piste (slider)
await page.keyboard.press("Home");
const now = await page.evaluate(() => document.querySelector("[data-seek]").getAttribute("aria-valuenow"));
check(now === "0.0", "la piste se contrôle au clavier (Début)");

await page.click("[data-copy]");
await page.waitForTimeout(200);
const status = await page.locator("[data-copied]").textContent();
const clip = await page.evaluate(() => navigator.clipboard.readText().catch(() => ""));
check(status.includes("copié") && clip.replace(/\/$/, "").endsWith(`/s/${slug}`), "bouton Copier le lien");

const mp3 = await page.request.get(`${base}/s/${slug}.mp3`);
check(mp3.status() === 200 && /^audio\/(mpeg|mp3)$/.test(mp3.headers()["content-type"]), "fichier MP3 direct servi");

check(errors.length === 0, `aucune erreur console/CSP ${errors.length ? JSON.stringify(errors) : ""}`);
await browser.close();
console.log(failures ? `${failures} échec(s)` : "Tous les contrôles e2e sont passés");
process.exit(failures ? 1 : 0);
