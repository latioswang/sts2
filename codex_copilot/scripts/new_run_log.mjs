import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const logsDir = path.join(rootDir, "logs");

function argValue(name, fallback = "") {
  const index = process.argv.indexOf("--" + name);
  if (index < 0 || index + 1 >= process.argv.length) return fallback;
  return process.argv[index + 1];
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

async function nextLogPath(date) {
  await fs.mkdir(logsDir, { recursive: true });
  const entries = await fs.readdir(logsDir).catch(() => []);
  const existing = entries.filter((name) => name.startsWith(date + "-run-") && name.endsWith(".md"));
  const next = String(existing.length + 1).padStart(3, "0");
  return path.join(logsDir, date + "-run-" + next + ".md");
}

async function main() {
  const date = today();
  const character = argValue("character", "unknown");
  const notes = argValue("notes", "");
  const filePath = await nextLogPath(date);
  const relativePath = path.relative(rootDir, filePath).split(path.sep).join("/");
  const content = [
    "---",
    "title: Run Log " + path.basename(filePath, ".md"),
    "type: run_log",
    "status: active",
    "created_at: " + new Date().toISOString(),
    "character: " + character,
    "---",
    "",
    "# Run Log",
    "",
    "## Starting Context",
    "",
    "- Character: " + character,
    notes ? "- Notes: " + notes : "- Notes:",
    "",
    "## Decision Records",
    "",
    "## Ambiguities And Answers",
    "",
    "## Lessons To Draft",
    "",
  ].join("\n");

  await fs.writeFile(filePath, content, "utf8");
  console.log(relativePath);
}

main().catch((error) => {
  console.error("[new_run_log] failed:", error.message);
  process.exitCode = 1;
});

