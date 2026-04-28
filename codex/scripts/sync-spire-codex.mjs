import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const outputDir = path.join(rootDir, "data", "spire-codex");

const baseUrl = (process.env.SPIRE_CODEX_BASE_URL || "https://spire-codex.com").replace(/\/+$/, "");
const language = process.env.SPIRE_CODEX_LANG || "eng";

const endpoints = [
  { name: "cards", path: "/api/cards" },
  { name: "characters", path: "/api/characters" },
  { name: "relics", path: "/api/relics" },
  { name: "potions", path: "/api/potions" },
  { name: "monsters", path: "/api/monsters" },
  { name: "encounters", path: "/api/encounters" },
  { name: "events", path: "/api/events" },
  { name: "keywords", path: "/api/keywords" },
  { name: "orbs", path: "/api/orbs" },
  { name: "intents", path: "/api/intents" },
  { name: "acts", path: "/api/acts" },
  { name: "powers", path: "/api/powers" },
  { name: "stats", path: "/api/stats" },
  { name: "versions", path: "/api/versions" },
];

async function fetchJson(endpoint) {
  const url = new URL(endpoint.path, baseUrl);
  url.searchParams.set("lang", language);

  const response = await fetch(url, {
    headers: {
      Accept: "application/json",
      "User-Agent": "Spiremind sync script",
    },
  });

  if (!response.ok) {
    throw new Error(endpoint.name + " request failed with " + response.status + " " + response.statusText);
  }

  return response.json();
}

async function main() {
  await fs.mkdir(outputDir, {
    recursive: true,
  });

  const fetchedAt = new Date().toISOString();
  const results = {};
  const counts = {};

  for (const endpoint of endpoints) {
    const payload = await fetchJson(endpoint);
    results[endpoint.name] = payload;
    counts[endpoint.name] = Array.isArray(payload) ? payload.length : 1;
    await fs.writeFile(
      path.join(outputDir, endpoint.name + ".json"),
      JSON.stringify(payload, null, 2) + "\n",
      "utf8"
    );
    console.log("[sync-spire-codex] wrote", endpoint.name + ".json");
  }

  const stats = results.stats && typeof results.stats === "object" ? results.stats : {};
  const versions = Array.isArray(results.versions) ? results.versions : [];
  const latestVersion =
    (versions[0] && (versions[0].tag || versions[0].version || versions[0].name)) ||
    stats.game_version ||
    stats.version ||
    "";

  const manifest = {
    title: "Spiremind Ground Truth Snapshot",
    source: {
      repo: "https://github.com/ptrlrd/spire-codex",
      apiBase: baseUrl,
      language: language,
    },
    fetchedAt: fetchedAt,
    latestVersion: latestVersion,
    files: counts,
  };

  await fs.writeFile(
    path.join(outputDir, "manifest.json"),
    JSON.stringify(manifest, null, 2) + "\n",
    "utf8"
  );

  console.log("[sync-spire-codex] wrote manifest.json");
}

main().catch(function (error) {
  console.error("[sync-spire-codex] failed:", error.message);
  process.exitCode = 1;
});
