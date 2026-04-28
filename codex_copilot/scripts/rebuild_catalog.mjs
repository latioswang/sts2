import crypto from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const kbDir = path.join(rootDir, "kb");

function toPosix(filePath) {
  return filePath.split(path.sep).join("/");
}

function checksum(text) {
  return crypto.createHash("sha256").update(text).digest("hex");
}

function parseFrontmatter(text) {
  const match = text.match(/^---\n([\s\S]*?)\n---\n?/);
  if (!match) return {};

  const result = {};
  let currentKey = "";
  for (const line of match[1].split("\n")) {
    const keyValue = line.match(/^([A-Za-z0-9_-]+):\s*(.*)$/);
    if (keyValue) {
      currentKey = keyValue[1];
      const value = keyValue[2].trim();
      result[currentKey] = value === "" ? [] : value.replace(/^["']|["']$/g, "");
      continue;
    }

    const listItem = line.match(/^\s*-\s+(.*)$/);
    if (listItem && currentKey) {
      if (!Array.isArray(result[currentKey])) {
        result[currentKey] = result[currentKey] ? [result[currentKey]] : [];
      }
      result[currentKey].push(listItem[1].trim().replace(/^["']|["']$/g, ""));
    }
  }

  return result;
}

function titleFromMarkdown(text, fallback) {
  const match = text.match(/^#\s+(.+)$/m);
  return match ? match[1].trim() : fallback;
}

function headingsFromMarkdown(text) {
  return text
    .split("\n")
    .map((line) => line.match(/^(#{1,3})\s+(.+)$/))
    .filter(Boolean)
    .map((match) => ({ level: match[1].length, title: match[2].trim() }));
}

async function walkMarkdown(dir) {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walkMarkdown(fullPath)));
    } else if (entry.isFile() && entry.name.endsWith(".md")) {
      files.push(fullPath);
    }
  }
  return files;
}

function groupName(relativePath) {
  const parts = relativePath.split("/");
  return parts[0] === "kb" ? parts[1] || "root" : "other";
}

function renderIndex(documents) {
  const groups = new Map();
  for (const doc of documents) {
    const group = groupName(doc.path);
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(doc);
  }

  const lines = ["# KB Index", "", "Generated from local Markdown files.", "", "## Groups", ""];
  for (const [group, docs] of Array.from(groups.entries()).sort()) {
    lines.push("### " + group, "");
    for (const doc of docs.sort((left, right) => left.title.localeCompare(right.title))) {
      const type = doc.type || doc.content_type || "document";
      lines.push("- [" + doc.title + "](" + doc.path.replace(/^kb\//, "") + ") - " + type);
    }
    lines.push("");
  }
  return lines.join("\n").trimEnd() + "\n";
}

async function main() {
  const files = await walkMarkdown(kbDir);
  const documents = [];

  for (const filePath of files) {
    const text = await fs.readFile(filePath, "utf8");
    const relativePath = toPosix(path.relative(rootDir, filePath));
    if (relativePath === "kb/index.md") continue;

    const frontmatter = parseFrontmatter(text);
    const fallbackTitle = path.basename(filePath, ".md").replace(/[-_]+/g, " ");
    documents.push({
      path: relativePath,
      title: frontmatter.title || titleFromMarkdown(text, fallbackTitle),
      slug: frontmatter.slug || path.basename(filePath, ".md"),
      type: frontmatter.type || "",
      status: frontmatter.status || "",
      source: frontmatter.source || "",
      canonical_url: frontmatter.canonical_url || "",
      content_type: frontmatter.content_type || "",
      fetched_at: frontmatter.fetched_at || "",
      checksum: frontmatter.checksum || checksum(text),
      headings: headingsFromMarkdown(text),
    });
  }

  const catalog = {
    generated_at: new Date().toISOString(),
    root: "kb",
    documents: documents.sort((left, right) => left.path.localeCompare(right.path)),
  };

  await fs.writeFile(path.join(kbDir, "catalog.json"), JSON.stringify(catalog, null, 2) + "\n", "utf8");
  await fs.writeFile(path.join(kbDir, "index.md"), renderIndex(catalog.documents), "utf8");
  console.log("[rebuild_catalog] indexed " + catalog.documents.length + " documents");
}

main().catch((error) => {
  console.error("[rebuild_catalog] failed:", error.message);
  process.exitCode = 1;
});

