// Vercel build step: copy the static site to dist/ and write config.js with
// the backend URL from the QUERYPILOT_API_BASE environment variable.
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dist = join(here, "dist");
const apiBase = (process.env.QUERYPILOT_API_BASE || "").trim().replace(/\/+$/, "");

if (!/^https:\/\/[a-z0-9.-]+(:\d+)?$/i.test(apiBase)) {
  console.error("QUERYPILOT_API_BASE must be an https origin such as https://querypilot-api.onrender.com");
  process.exit(1);
}

mkdirSync(dist, { recursive: true });
copyFileSync(join(here, "index.html"), join(dist, "index.html"));
writeFileSync(join(dist, "config.js"), `window.QUERYPILOT_API_BASE = ${JSON.stringify(apiBase)};\n`);
console.log(`Built dist/ for API ${apiBase}`);
