import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const catalogPath = path.join(rootDir, "kb", "catalog.json");

function normalize(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function tokens(value) {
  return normalize(value).split(/\s+/).filter(Boolean);
}

function scoreDocument(doc, queryTokens) {
  const title = normalize(doc.title);
  const slug = normalize(doc.slug);
  const pathText = normalize(doc.path);
  const headingText = normalize((doc.headings || []).map((heading) => heading.title).join(" "));
  const bodyText = normalize(doc.body || "");
  let score = 0;

  for (const token of queryTokens) {
    if (title === token || slug === token) score += 20;
    if (title.includes(token)) score += 10;
    if (slug.includes(token)) score += 8;
    if (pathText.includes(token)) score += 4;
    if (headingText.includes(token)) score += 2;
    if (bodyText.includes(token)) score += 1;
  }

  return score;
}

async function main() {
  const includeHistory = process.argv.includes("--include-history");
  const query = process.argv
    .slice(2)
    .filter((arg) => arg !== "--include-history")
    .join(" ")
    .trim();
  if (!query) {
    console.error("Usage: node scripts/find_kb.mjs <query>");
    process.exitCode = 2;
    return;
  }

  const catalog = JSON.parse(await fs.readFile(catalogPath, "utf8"));
  const queryTokens = tokens(query);
  const searchableDocs = (catalog.documents || []).filter((doc) => {
    return includeHistory || !String(doc.path || "").startsWith("kb/wiki/history/");
  });

  const docsWithBodies = await Promise.all(
    searchableDocs.map(async (doc) => {
      try {
        const body = await fs.readFile(path.join(rootDir, doc.path), "utf8");
        return { ...doc, body };
      } catch {
        return doc;
      }
    })
  );

  const matches = docsWithBodies
    .map((doc) => ({ doc, score: scoreDocument(doc, queryTokens) }))
    .filter((entry) => entry.score > 0)
    .sort((left, right) => right.score - left.score)
    .slice(0, 10);

  if (!matches.length) {
    console.log("No KB matches for: " + query);
    return;
  }

  for (const match of matches) {
    const doc = match.doc;
    console.log(match.score + "\t" + doc.path + "\t" + doc.title);
  }
}

main().catch((error) => {
  console.error("[find_kb] failed:", error.message);
  process.exitCode = 1;
});
