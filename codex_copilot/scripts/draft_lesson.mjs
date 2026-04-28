import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const pendingDir = path.join(rootDir, "kb", "lessons", "pending");

function argValue(name, fallback = "") {
  const index = process.argv.indexOf("--" + name);
  if (index < 0 || index + 1 >= process.argv.length) return fallback;
  return process.argv[index + 1];
}

function slugify(value) {
  return (
    String(value || "lesson")
      .toLowerCase()
      .replace(/['"]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 90) || "lesson"
  );
}

function splitList(value) {
  return String(value || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function renderYamlList(key, values) {
  if (!values.length) return [key + ": []"];
  return [key + ":", ...values.map((value) => "  - " + value)];
}

async function main() {
  const title = argValue("title");
  const question = argValue("question");
  const answer = argValue("answer");

  if (!title || !question || !answer) {
    console.error("Usage: node scripts/draft_lesson.mjs --title <title> --question <question> --answer <answer> [--situation <text>] [--rule <text>] [--example <text>] [--source <path>]");
    process.exitCode = 2;
    return;
  }

  await fs.mkdir(pendingDir, { recursive: true });
  const createdAt = new Date().toISOString();
  const slug = slugify(title);
  const filePath = path.join(pendingDir, slug + ".md");
  const situation = argValue("situation", "User resolved an ambiguity during play.");
  const rule = argValue("rule", answer);
  const example = argValue("example", "");
  const source = argValue("source", "");
  const screenTypes = splitList(argValue("screen-types", ""));
  const entities = splitList(argValue("entities", ""));
  const confidence = argValue("confidence", "medium");

  const content = [
    "---",
    "title: " + title,
    "type: lesson",
    "status: pending",
    "created_at: " + createdAt,
    "source: " + source,
    "confidence: " + confidence,
    ...renderYamlList("screen_types", screenTypes),
    ...renderYamlList("entities", entities),
    "---",
    "",
    "# " + title,
    "",
    "## Situation",
    "",
    situation,
    "",
    "## User Question",
    "",
    question,
    "",
    "## User Answer",
    "",
    answer,
    "",
    "## Reusable Rule",
    "",
    rule,
    "",
    "## Example",
    "",
    example || "Add a concrete example when reviewing this lesson.",
    "",
  ].join("\n");

  await fs.writeFile(filePath, content, "utf8");
  console.log(path.relative(rootDir, filePath).split(path.sep).join("/"));
}

main().catch((error) => {
  console.error("[draft_lesson] failed:", error.message);
  process.exitCode = 1;
});

