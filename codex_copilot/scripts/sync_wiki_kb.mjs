import crypto from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const kbDir = path.join(rootDir, "kb");
const currentDir = path.join(kbDir, "wiki", "current");
const historyRoot = path.join(kbDir, "wiki", "history");
const apiUrl = "https://slaythespire.wiki.gg/api.php";

const corePages = [
  "Slay the Spire 2:Main",
  "Slay the Spire 2:Characters",
  "Slay the Spire 2:Cards",
  "Slay the Spire 2:Cards List",
  "Slay the Spire 2:Relics",
  "Slay the Spire 2:Potions",
  "Slay the Spire 2:Monsters",
  "Slay the Spire 2:Events",
  "Slay the Spire 2:Events List",
  "Slay the Spire 2:Keywords",
  "Slay the Spire 2:Map Locations",
  "Slay the Spire 2:Ironclad",
  "Slay the Spire 2:Silent",
  "Slay the Spire 2:Defect",
  "Slay the Spire 2:Necrobinder",
  "Slay the Spire 2:Regent",
];

function argValues(name) {
  const values = [];
  for (let index = 0; index < process.argv.length; index += 1) {
    if (process.argv[index] === "--" + name && index + 1 < process.argv.length) {
      values.push(process.argv[index + 1]);
    }
  }
  return values;
}

function hasFlag(name) {
  return process.argv.includes("--" + name);
}

function slugify(value) {
  return (
    String(value || "page")
      .toLowerCase()
      .replace(/['"]/g, "")
      .replace(/&/g, " and ")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 100) || "page"
  );
}

function checksum(text) {
  return crypto.createHash("sha256").update(text).digest("hex");
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

function decodeHtml(value) {
  return String(value || "")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, "\"")
    .replace(/&#039;/g, "'")
    .replace(/&#39;/g, "'")
    .replace(/&#x27;/g, "'");
}

function stripTags(value) {
  return decodeHtml(String(value || "").replace(/<[^>]+>/g, ""));
}

function htmlToMarkdown(html) {
  let text = String(html || "");
  text = text
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/<script[\s\S]*?<\/script>/gi, "")
    .replace(/<style[\s\S]*?<\/style>/gi, "")
    .replace(/<sup[^>]*class="[^"]*reference[^"]*"[\s\S]*?<\/sup>/gi, "")
    .replace(/<span[^>]*class="mw-editsection"[\s\S]*?<\/span>/gi, "");

  text = text.replace(/<h1[^>]*>([\s\S]*?)<\/h1>/gi, "\n# $1\n");
  text = text.replace(/<h2[^>]*>([\s\S]*?)<\/h2>/gi, "\n## $1\n");
  text = text.replace(/<h3[^>]*>([\s\S]*?)<\/h3>/gi, "\n### $1\n");
  text = text.replace(/<h4[^>]*>([\s\S]*?)<\/h4>/gi, "\n#### $1\n");
  text = text.replace(/<br\s*\/?>/gi, "\n");
  text = text.replace(/<\/p>/gi, "\n\n");
  text = text.replace(/<li[^>]*>([\s\S]*?)<\/li>/gi, "\n- $1");
  text = text.replace(/<\/tr>/gi, "\n");
  text = text.replace(/<\/t[dh]>/gi, " | ");
  text = text.replace(/<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi, (_match, href, label) => {
    const cleanLabel = stripTags(label).trim();
    const cleanHref = href.startsWith("http") ? href : "https://slaythespire.wiki.gg" + href;
    return cleanLabel ? "[" + cleanLabel + "](" + cleanHref + ")" : cleanHref;
  });
  text = stripTags(text);
  text = text
    .split("\n")
    .map((line) => line.replace(/[ \t]+/g, " ").trimEnd())
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();

  return text || "No readable content extracted.";
}

async function fetchJson(params) {
  const url = new URL(apiUrl);
  for (const [key, value] of Object.entries(params)) {
    url.searchParams.set(key, value);
  }
  url.searchParams.set("format", "json");

  const response = await fetch(url, {
    headers: {
      Accept: "application/json",
      "User-Agent": "codex-copilot-kb-sync",
    },
  });

  if (!response.ok) {
    throw new Error("wiki request failed: " + response.status + " " + response.statusText);
  }

  return response.json();
}

async function resolveTitle(query) {
  const payload = await fetchJson({
    action: "opensearch",
    search: query,
    limit: "1",
    namespace: "0",
  });
  const titles = Array.isArray(payload) && Array.isArray(payload[1]) ? payload[1] : [];
  return titles[0] || query;
}

async function fetchRevision(title) {
  const payload = await fetchJson({
    action: "query",
    prop: "revisions",
    titles: title,
    rvprop: "ids|timestamp",
    redirects: "1",
  });
  const pages = payload.query && payload.query.pages ? Object.values(payload.query.pages) : [];
  const page = pages[0] || {};
  const revision = Array.isArray(page.revisions) ? revisionOrEmpty(page.revisions[0]) : {};

  return {
    title: page.title || title,
    revision_id: revision.revid || "",
    wiki_last_edited: revision.timestamp || "",
  };
}

function revisionOrEmpty(revision) {
  return revision || {};
}

async function fetchPage(title) {
  const revision = await fetchRevision(title);
  const payload = await fetchJson({
    action: "parse",
    page: revision.title,
    prop: "text|displaytitle",
    redirects: "1",
  });

  if (payload.error) {
    throw new Error(payload.error.info || "parse failed for " + title);
  }

  const parse = payload.parse || {};
  return {
    title: stripTags(parse.displaytitle || parse.title || revision.title),
    canonicalTitle: parse.title || revision.title,
    revision_id: revision.revision_id,
    wiki_last_edited: revision.wiki_last_edited,
    html: parse.text && parse.text["*"] ? parse.text["*"] : "",
  };
}

function classifyPage(title) {
  const normalized = title.toLowerCase();
  if (/card/.test(normalized)) return "cards";
  if (/relic/.test(normalized)) return "relics";
  if (/potion/.test(normalized)) return "potions";
  if (/monster|enemy/.test(normalized)) return "monsters";
  if (/event/.test(normalized)) return "events";
  if (/character|ironclad|silent|defect|necrobinder|regent/.test(normalized)) return "characters";
  if (/act|map|overgrowth|underdocks|hive|glory/.test(normalized)) return "acts";
  if (/update|patch|version/.test(normalized)) return "updates";
  if (/keyword|mechanic/.test(normalized)) return "mechanics";
  return "wiki";
}

async function readExistingChecksum(filePath) {
  try {
    const text = await fs.readFile(filePath, "utf8");
    const match = text.match(/^---\n[\s\S]*?checksum:\s*([a-f0-9]+)[\s\S]*?\n---/);
    return match ? match[1] : "";
  } catch {
    return "";
  }
}

function renderPage(page, markdown, contentChecksum) {
  const fetchedAt = new Date().toISOString();
  const canonicalUrl = "https://slaythespire.wiki.gg/wiki/" + encodeURIComponent(page.canonicalTitle.replace(/ /g, "_"));
  const slug = slugify(page.canonicalTitle);

  return [
    "---",
    "title: " + page.title,
    "slug: " + slug,
    "type: wiki_page",
    "status: current",
    "source: wiki.gg",
    "canonical_url: " + canonicalUrl,
    "content_type: " + classifyPage(page.canonicalTitle),
    "fetched_at: " + fetchedAt,
    "wiki_last_edited: " + page.wiki_last_edited,
    "revision_id: " + page.revision_id,
    "checksum: " + contentChecksum,
    "---",
    "",
    "# " + page.title,
    "",
    markdown,
    "",
  ].join("\n");
}

async function syncOne(query, exactTitle = false) {
  const title = exactTitle ? query : await resolveTitle(query);
  const page = await fetchPage(title);
  const markdown = htmlToMarkdown(page.html);
  const contentChecksum = checksum(markdown);
  const slug = slugify(page.canonicalTitle);
  const currentPath = path.join(currentDir, slug + ".md");
  const existingChecksum = await readExistingChecksum(currentPath);
  const rendered = renderPage(page, markdown, contentChecksum);

  await fs.mkdir(currentDir, { recursive: true });
  await fs.writeFile(currentPath, rendered, "utf8");

  if (existingChecksum !== contentChecksum) {
    const historyDir = path.join(historyRoot, today());
    await fs.mkdir(historyDir, { recursive: true });
    await fs.writeFile(path.join(historyDir, slug + ".md"), rendered, "utf8");
    console.log("[sync_wiki_kb] updated " + page.canonicalTitle + " -> kb/wiki/current/" + slug + ".md");
  } else {
    console.log("[sync_wiki_kb] unchanged " + page.canonicalTitle);
  }
}

async function main() {
  const pageArgs = argValues("page");
  const queryArgs = argValues("query");
  const targets = [
    ...pageArgs.map((value) => ({ value, exact: true })),
    ...queryArgs.map((value) => ({ value, exact: false })),
  ];

  if (!targets.length && !hasFlag("no-core")) {
    targets.push(...corePages.map((value) => ({ value, exact: true })));
  }

  if (!targets.length) {
    console.error("Usage: node scripts/sync_wiki_kb.mjs [--page <title>] [--query <search>] [--no-core]");
    process.exitCode = 2;
    return;
  }

  const seen = new Set();
  for (const target of targets) {
    const key = target.exact + ":" + target.value.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    await syncOne(target.value, target.exact);
  }

  const rebuild = spawnSync(process.execPath, [path.join("scripts", "rebuild_catalog.mjs")], {
    cwd: rootDir,
    stdio: "inherit",
  });
  if (rebuild.status !== 0) {
    process.exitCode = rebuild.status || 1;
  }
}

main().catch((error) => {
  console.error("[sync_wiki_kb] failed:", error.message);
  process.exitCode = 1;
});
