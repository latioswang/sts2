const http = require("node:http");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");

loadDotEnv(path.join(__dirname, ".env"));

const HOST = "127.0.0.1";
const PORT = Number(process.env.PORT || 4173);
const CODEX_COMMAND = process.env.CODEX_COMMAND || "codex";
const CODEX_MODEL = process.env.CODEX_MODEL || process.env.OPENAI_MODEL || "";
const CODEX_TIMEOUT_MS = Math.max(30_000, Number(process.env.CODEX_TIMEOUT_MS || 180_000));
const MAX_JSON_BODY_BYTES = 15_000_000;
const MAX_SCREENSHOTS = 3;
const JSON_KB_FILES = listJsonFiles(path.join(__dirname, "data"));
const CODEX_AVAILABILITY = detectCodexAvailability();

const STATIC_TYPES = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".md": "text/markdown; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
};

const ADVICE_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: [
    "headline",
    "recommendation",
    "why",
    "what_changes",
    "fallback",
    "alternatives",
    "follow_up_question",
    "confidence",
    "teaching_note",
    "grounding_notes",
    "state_update_summary",
    "state_conflicts",
    "state_update",
  ],
  properties: {
    headline: { type: "string" },
    recommendation: { type: "string" },
    why: {
      type: "array",
      items: { type: "string" },
    },
    what_changes: {
      type: "array",
      items: { type: "string" },
    },
    fallback: {
      type: "array",
      items: { type: "string" },
    },
    alternatives: {
      type: "array",
      items: { type: "string" },
    },
    follow_up_question: { type: "string" },
    confidence: { type: "number" },
    teaching_note: { type: "string" },
    grounding_notes: {
      type: "array",
      items: { type: "string" },
    },
    state_update_summary: {
      type: "array",
      items: { type: "string" },
    },
    state_conflicts: {
      type: "array",
      items: { type: "string" },
    },
    state_update: {
      type: "object",
      additionalProperties: false,
      required: [
        "character",
        "next_decision",
        "act",
        "floor",
        "gold",
        "hp_current",
        "hp_max",
        "boss",
        "choice_options",
        "deck",
        "relics",
        "potions",
        "map_branches",
      ],
      properties: {
        character: { type: ["string", "null"] },
        next_decision: { type: ["string", "null"] },
        act: { type: ["integer", "null"] },
        floor: { type: ["integer", "null"] },
        gold: { type: ["integer", "null"] },
        hp_current: { type: ["integer", "null"] },
        hp_max: { type: ["integer", "null"] },
        boss: { type: ["string", "null"] },
        choice_options: {
          type: ["array", "null"],
          items: { type: "string" },
        },
        deck: {
          type: ["array", "null"],
          items: { type: "string" },
        },
        relics: {
          type: ["array", "null"],
          items: { type: "string" },
        },
        potions: {
          type: ["array", "null"],
          items: { type: "string" },
        },
        map_branches: {
          type: ["array", "null"],
          items: { type: "string" },
        },
      },
    },
  },
};

const server = http.createServer(async function (request, response) {
  try {
    const url = new URL(request.url, "http://localhost");

    if (request.method === "GET" && url.pathname === "/api/health") {
      return sendJson(response, 200, {
        ok: true,
        configured: CODEX_AVAILABILITY.available,
        provider: "codex",
        model: CODEX_MODEL || CODEX_AVAILABILITY.model || "codex default",
        reasoningEffort: "agentic read-only",
        command: CODEX_COMMAND,
        version: CODEX_AVAILABILITY.version,
        kbFiles: JSON_KB_FILES.length,
        detail: CODEX_AVAILABILITY.detail,
      });
    }

    if (request.method === "POST" && url.pathname === "/api/advice") {
      return handleAdviceRequest(request, response);
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return sendJson(response, 405, {
        error: "Method not allowed",
      });
    }

    return serveStaticFile(url.pathname, response, request.method);
  } catch (error) {
    console.error("[spiremind] unhandled request error", error);
    return sendJson(response, 500, {
      error: "Unhandled server error",
      detail: error.message,
    });
  }
});

server.listen(PORT, HOST, function () {
  console.log("[spiremind] server running at http://" + HOST + ":" + PORT);
  if (!CODEX_AVAILABILITY.available) {
    console.log("[spiremind] codex CLI is not available:", CODEX_AVAILABILITY.detail);
  } else {
    console.log(
      "[spiremind] codex live configured:",
      CODEX_MODEL || CODEX_AVAILABILITY.model || "default model"
    );
  }
});

async function handleAdviceRequest(request, response) {
  if (!CODEX_AVAILABILITY.available) {
    return sendJson(response, 503, {
      error: "codex CLI is not available on the server",
      detail: CODEX_AVAILABILITY.detail,
    });
  }

  let body;
  try {
    body = await readJsonBody(request);
  } catch (error) {
    return sendJson(response, 400, {
      error: "Request body must be valid JSON",
      detail: error.message,
    });
  }

  const promptPacket = body && body.promptPacket;
  const screenshots = normalizeScreenshots(body && body.screenshots);

  if (!promptPacket || typeof promptPacket !== "object") {
    return sendJson(response, 400, {
      error: "Missing promptPacket payload",
    });
  }

  response.writeHead(200, {
    "Cache-Control": "no-store",
    "Content-Type": "application/x-ndjson; charset=utf-8",
    "X-Accel-Buffering": "no",
  });
  if (typeof response.flushHeaders === "function") {
    response.flushHeaders();
  }

  try {
    await streamCodexAdvice(promptPacket, screenshots, response);
  } catch (error) {
    if (!response.writableEnded) {
      writeStreamEvent(response, "error", {
        error: error.message,
      });
      response.end();
    }
  }
}

async function streamCodexAdvice(promptPacket, screenshots, response) {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "spiremind-codex-"));
  const schemaPath = path.join(tempDir, "advice-schema.json");
  const outputPath = path.join(tempDir, "advice-output.json");
  const prompt = buildCodexPrompt(promptPacket, screenshots);
  let child = null;
  let closed = false;
  let timedOut = false;
  let stdoutBuffer = "";
  let stderrBuffer = "";
  let killedForDisconnect = false;

  writeStreamEvent(response, "status", {
    phase: "preparing",
    message: "Preparing Codex request and JSON KB hints…",
  });

  fs.writeFileSync(schemaPath, JSON.stringify(ADVICE_SCHEMA, null, 2));
  const screenshotFiles = writeScreenshotFiles(tempDir, screenshots);

  const args = [
    "exec",
    "--sandbox",
    "read-only",
    "--cd",
    __dirname,
    "--ephemeral",
    "--skip-git-repo-check",
    "--color",
    "never",
    "--output-schema",
    schemaPath,
    "--output-last-message",
    outputPath,
  ];

  if (CODEX_MODEL) {
    args.push("--model", CODEX_MODEL);
  }

  screenshotFiles.forEach(function (filePath) {
    args.push("--image", filePath);
  });

  args.push("-");

  writeStreamEvent(response, "status", {
    phase: "launching",
    message: "Launching local Codex…",
  });

  child = spawn(CODEX_COMMAND, args, {
    cwd: __dirname,
    env: process.env,
    stdio: ["pipe", "pipe", "pipe"],
  });

  response.on("close", function () {
    if (!closed && child && !child.killed) {
      killedForDisconnect = true;
      child.kill("SIGTERM");
    }
  });

  child.stdout.on("data", function (chunk) {
    var text = String(chunk || "");
    stdoutBuffer += text;
    writeStreamEvent(response, "progress", {
      source: "stdout",
      text: text,
    });
  });

  child.stderr.on("data", function (chunk) {
    var text = String(chunk || "");
    stderrBuffer += text;
    writeStreamEvent(response, "progress", {
      source: "stderr",
      text: text,
    });
  });

  child.stdin.end(prompt);

  const timeout = setTimeout(function () {
    timedOut = true;
    writeStreamEvent(response, "status", {
      phase: "timeout",
      message: "Codex hit the server timeout. Terminating the process…",
    });
    if (child && !child.killed) {
      child.kill("SIGTERM");
      setTimeout(function () {
        if (child && !child.killed) {
          child.kill("SIGKILL");
        }
      }, 2_000);
    }
  }, CODEX_TIMEOUT_MS);

  let result;
  try {
    result = await new Promise(function (resolve, reject) {
      child.on("error", reject);
      child.on("close", function (code, signal) {
        resolve({
          code: code,
          signal: signal,
        });
      });
    });
  } finally {
    clearTimeout(timeout);
    closed = true;
  }

  if (killedForDisconnect) {
    cleanupTempDir(tempDir);
    return;
  }

  const meta = extractCodexMeta(stdoutBuffer + "\n" + stderrBuffer);

  if (timedOut || result.code !== 0) {
    writeStreamEvent(response, "error", {
      error: buildCodexFailureMessage(result, timedOut, stdoutBuffer, stderrBuffer),
      model: meta.model || CODEX_MODEL || "",
      responseId: meta.responseId || "",
    });
    response.end();
    cleanupTempDir(tempDir);
    return;
  }

  if (!fs.existsSync(outputPath)) {
    writeStreamEvent(response, "error", {
      error: "Codex finished without writing a final response file.",
      model: meta.model || CODEX_MODEL || "",
      responseId: meta.responseId || "",
    });
    response.end();
    cleanupTempDir(tempDir);
    return;
  }

  let parsedAdvice;
  try {
    parsedAdvice = JSON.parse(fs.readFileSync(outputPath, "utf8"));
  } catch (error) {
    writeStreamEvent(response, "error", {
      error: "Codex final response was not valid JSON: " + error.message,
      model: meta.model || CODEX_MODEL || "",
      responseId: meta.responseId || "",
    });
    response.end();
    cleanupTempDir(tempDir);
    return;
  }

  writeStreamEvent(response, "final", {
    data: {
      ok: true,
      model: meta.model || CODEX_MODEL || "codex",
      responseId: meta.responseId || "",
      usage: null,
      advice: parsedAdvice,
    },
  });
  response.end();
  cleanupTempDir(tempDir);
}

function buildCodexPrompt(promptPacket, screenshots) {
  const screenshotSummary = screenshots.length
    ? screenshots
        .map(function (shot, index) {
          return (
            (index + 1) +
            ". " +
            String(shot.name || "Screenshot " + (index + 1)) +
            " (" +
            String(shot.width || "?") +
            "x" +
            String(shot.height || "?") +
            ")"
          );
        })
        .join("\n")
    : "None";
  const relevantFiles = suggestJsonFiles(promptPacket);
  const relevantEntities = collectRelevantEntities(promptPacket);

  return [
    "You are Spiremind's live Codex advisor.",
    "You are running inside the repository root with read-only access.",
    "Answer the active Slay the Spire 2 decision using the packet plus the local JSON KB under data/.",
    "Before trusting the draftedAnswer or solverTrace, inspect data/*.json as needed.",
    "",
    "Priority order:",
    "1. Direct screenshot evidence for visible facts.",
    "2. The typed run state in Packet JSON.",
    "3. data/strategy/*.json for coaching heuristics, overlays, and patch-sensitive notes.",
    "4. data/spire-codex/*.json for cards, relics, potions, monsters, encounters, and other fact lookups.",
    "5. solverTrace and draftedAnswer are only a baseline; override them when the packet plus JSON KB support a better line.",
    "",
    "Operating rules:",
    "- Do not edit files.",
    "- Do not run write commands.",
    "- Keep file reads targeted to the current decision.",
    "- If you need card, relic, potion, or enemy facts, inspect the JSON KB instead of answering from memory.",
    "- If screenshots conflict with typed state for visible facts, say so briefly and favor what is visible.",
    "- When screenshots are attached, also extract directly visible run-state into state_update.",
    "- Always return state_update_summary, state_conflicts, and state_update.",
    "- Use null inside state_update for any field that is not clearly visible.",
    "- For list fields such as choice_options, deck, relics, potions, or map_branches, use null unless the visible list is complete enough to replace the UI field.",
    "- Preserve in-game names exactly, including + on upgraded cards when visible.",
    "- Use state_update_summary for short notes about what was read from screenshots, and state_conflicts for visible-vs-typed mismatches. Use empty arrays when there are none.",
    "- Return JSON only matching the supplied schema.",
    "",
    "JSON KB files under data/:",
    JSON_KB_FILES.map(function (filePath) {
      return "- " + filePath;
    }).join("\n"),
    "",
    "Suggested first reads:",
    relevantFiles.map(function (filePath) {
      return "- " + filePath;
    }).join("\n"),
    "",
    relevantEntities.length
      ? "Likely relevant entities:\n" +
        relevantEntities
          .map(function (entry) {
            return "- " + entry;
          })
          .join("\n")
      : "Likely relevant entities:\n- None highlighted from the packet.",
    "",
    "Attached screenshots:",
    screenshotSummary,
    "",
    "Packet system prompt:",
    String(promptPacket.systemPrompt || ""),
    "",
    "Packet JSON:",
    JSON.stringify(promptPacket, null, 2),
  ].join("\n");
}

function suggestJsonFiles(promptPacket) {
  const evidenceBundles = (promptPacket && promptPacket.evidenceBundles) || {};
  const files = [
    "data/strategy/rules.json",
    "data/strategy/character-overlays.json",
    "data/strategy/mechanic-overlays.json",
  ];
  const threats = Array.isArray(evidenceBundles.threats) ? evidenceBundles.threats : [];
  const relics = Array.isArray(evidenceBundles.relics) ? evidenceBundles.relics : [];
  const potions = Array.isArray(evidenceBundles.potions) ? evidenceBundles.potions : [];
  const deckCards = Array.isArray(evidenceBundles.deckCards) ? evidenceBundles.deckCards : [];
  const offeredChoices = Array.isArray(evidenceBundles.offeredChoices)
    ? evidenceBundles.offeredChoices
    : [];

  if (deckCards.length || offeredChoices.length) {
    files.push("data/spire-codex/cards.json");
  }
  if (relics.length) {
    files.push("data/spire-codex/relics.json");
  }
  if (potions.length) {
    files.push("data/spire-codex/potions.json");
  }
  if (threats.length) {
    files.push("data/spire-codex/monsters.json", "data/spire-codex/encounters.json");
  }

  return Array.from(new Set(files)).filter(function (filePath) {
    return JSON_KB_FILES.indexOf(filePath) >= 0;
  });
}

function collectRelevantEntities(promptPacket) {
  const entities = [];
  const evidenceBundles = (promptPacket && promptPacket.evidenceBundles) || {};

  if (evidenceBundles.character && evidenceBundles.character.name) {
    entities.push("character: " + evidenceBundles.character.name);
  }

  (Array.isArray(evidenceBundles.deckCards) ? evidenceBundles.deckCards : []).slice(0, 20).forEach(
    function (card) {
      if (card && card.name) {
        entities.push("deck card: " + card.name);
      }
    }
  );

  (Array.isArray(evidenceBundles.offeredChoices) ? evidenceBundles.offeredChoices : []).forEach(
    function (choice) {
      if (choice && choice.name) {
        entities.push("choice: " + choice.name);
      }
    }
  );

  (Array.isArray(evidenceBundles.relics) ? evidenceBundles.relics : []).forEach(function (relic) {
    if (relic && relic.name) {
      entities.push("relic: " + relic.name);
    }
  });

  (Array.isArray(evidenceBundles.potions) ? evidenceBundles.potions : []).forEach(function (potion) {
    if (potion && potion.name) {
      entities.push("potion: " + potion.name);
    }
  });

  (Array.isArray(evidenceBundles.threats) ? evidenceBundles.threats : []).forEach(function (threat) {
    if (threat && threat.name) {
      entities.push("threat: " + threat.name);
    }
  });

  if (promptPacket && promptPacket.userQuestion) {
    entities.push("user ask: " + String(promptPacket.userQuestion).trim());
  }

  return Array.from(new Set(entities)).slice(0, 32);
}

function writeScreenshotFiles(tempDir, screenshots) {
  return screenshots.map(function (shot, index) {
    const match = String(shot.imageUrl || "").match(/^data:(image\/[a-z0-9.+-]+);base64,(.+)$/i);
    const mimeType = match ? match[1].toLowerCase() : "image/png";
    const encoded = match ? match[2] : "";
    const extension = extensionForMimeType(mimeType);
    const filePath = path.join(tempDir, "screenshot-" + (index + 1) + extension);

    fs.writeFileSync(filePath, Buffer.from(encoded, "base64"));
    return filePath;
  });
}

function extensionForMimeType(mimeType) {
  if (mimeType === "image/jpeg") {
    return ".jpg";
  }
  if (mimeType === "image/webp") {
    return ".webp";
  }
  if (mimeType === "image/gif") {
    return ".gif";
  }
  return ".png";
}

function extractCodexMeta(output) {
  const modelMatch = String(output || "").match(/^\s*model:\s*(.+)$/im);
  const sessionMatch = String(output || "").match(/^\s*session id:\s*(.+)$/im);
  const versionMatch = String(output || "").match(/^OpenAI Codex\s+(.+)$/im);

  return {
    model: modelMatch ? modelMatch[1].trim() : CODEX_MODEL || "",
    responseId: sessionMatch ? sessionMatch[1].trim() : "",
    version: versionMatch ? versionMatch[1].trim() : "",
  };
}

function buildCodexFailureMessage(result, timedOut, stdoutBuffer, stderrBuffer) {
  const parts = [];

  if (timedOut) {
    parts.push("Codex hit the server timeout.");
  } else if (result && result.signal) {
    parts.push("Codex exited from signal " + result.signal + ".");
  } else if (result && typeof result.code === "number") {
    parts.push("Codex exited with code " + result.code + ".");
  } else {
    parts.push("Codex failed before producing a final answer.");
  }

  const tail = tailText(stderrBuffer || stdoutBuffer, 1800);
  if (tail) {
    parts.push("Codex output tail:\n" + tail);
  }

  return parts.join("\n\n");
}

function tailText(input, maxLength) {
  const text = String(input || "").trim();
  if (!text) {
    return "";
  }
  if (text.length <= maxLength) {
    return text;
  }
  return "…" + text.slice(text.length - maxLength);
}

function writeStreamEvent(response, type, payload) {
  if (response.writableEnded) {
    return;
  }
  response.write(
    JSON.stringify(
      Object.assign(
        {
          type: type,
        },
        payload || {}
      )
    ) + "\n"
  );
}

function detectCodexAvailability() {
  try {
    const result = spawnSync(CODEX_COMMAND, ["--version"], {
      encoding: "utf8",
    });
    const detail = [result.stdout, result.stderr].filter(Boolean).join("\n").trim();

    if (result.error) {
      return {
        available: false,
        detail: result.error.message,
        version: "",
        model: "",
      };
    }

    if (result.status !== 0) {
      return {
        available: false,
        detail: detail || "codex --version failed",
        version: "",
        model: "",
      };
    }

    return {
      available: true,
      detail: detail || "codex available",
      version: detail || "",
      model: "",
    };
  } catch (error) {
    return {
      available: false,
      detail: error.message,
      version: "",
      model: "",
    };
  }
}

function listJsonFiles(rootDir) {
  const results = [];

  if (!fs.existsSync(rootDir)) {
    return results;
  }

  walk(rootDir);
  return results.sort();

  function walk(currentDir) {
    fs.readdirSync(currentDir, { withFileTypes: true }).forEach(function (entry) {
      const resolved = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        walk(resolved);
        return;
      }
      if (path.extname(entry.name).toLowerCase() === ".json") {
        results.push(path.relative(__dirname, resolved).replace(/\\/g, "/"));
      }
    });
  }
}

function serveStaticFile(urlPath, response, method) {
  const pathname = urlPath === "/" ? "/index.html" : urlPath;
  const resolvedPath = path.resolve(__dirname, "." + pathname);
  const relativePath = path.relative(__dirname, resolvedPath);

  if (relativePath.startsWith("..") || path.isAbsolute(relativePath)) {
    return sendJson(response, 403, {
      error: "Forbidden path",
    });
  }

  fs.readFile(resolvedPath, function (error, data) {
    if (error) {
      if (error.code === "ENOENT") {
        return sendJson(response, 404, {
          error: "Not found",
        });
      }
      return sendJson(response, 500, {
        error: "Failed to read file",
        detail: error.message,
      });
    }

    const extension = path.extname(resolvedPath);
    response.writeHead(200, {
      "Cache-Control": "no-store",
      "Content-Type": STATIC_TYPES[extension] || "application/octet-stream",
    });
    if (method === "HEAD") {
      return response.end();
    }
    response.end(data);
  });
}

function readJsonBody(request) {
  return new Promise(function (resolve, reject) {
    let raw = "";
    request.on("data", function (chunk) {
      raw += chunk;
      if (raw.length > MAX_JSON_BODY_BYTES) {
        reject(new Error("Request body too large"));
        request.destroy();
      }
    });
    request.on("end", function () {
      if (!raw.trim()) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(raw));
      } catch (error) {
        reject(error);
      }
    });
    request.on("error", reject);
  });
}

function normalizeScreenshots(input) {
  return (Array.isArray(input) ? input : [])
    .slice(0, MAX_SCREENSHOTS)
    .map(function (entry, index) {
      const imageUrl = String((entry && (entry.dataUrl || entry.imageUrl)) || "").trim();

      if (!/^data:image\/(png|jpe?g|webp|gif);base64,/i.test(imageUrl)) {
        return null;
      }

      return {
        name: String((entry && entry.name) || "Screenshot " + (index + 1)).trim(),
        imageUrl: imageUrl,
        width: Number((entry && entry.width) || 0) || 0,
        height: Number((entry && entry.height) || 0) || 0,
      };
    })
    .filter(Boolean);
}

function sendJson(response, statusCode, payload) {
  response.writeHead(statusCode, {
    "Cache-Control": "no-store",
    "Content-Type": "application/json; charset=utf-8",
  });
  response.end(JSON.stringify(payload, null, 2));
}

function cleanupTempDir(tempDir) {
  try {
    fs.rmSync(tempDir, {
      recursive: true,
      force: true,
    });
  } catch (error) {
    console.warn("[spiremind] failed to clean temp dir", tempDir, error.message);
  }
}

function loadDotEnv(dotEnvPath) {
  if (!fs.existsSync(dotEnvPath)) {
    return;
  }

  const content = fs.readFileSync(dotEnvPath, "utf8");
  content.split(/\r?\n/).forEach(function (line) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) {
      return;
    }

    const separatorIndex = trimmed.indexOf("=");
    if (separatorIndex === -1) {
      return;
    }

    const key = trimmed.slice(0, separatorIndex).trim();
    const value = trimmed.slice(separatorIndex + 1).trim().replace(/^['"]|['"]$/g, "");

    if (!process.env[key]) {
      process.env[key] = value;
    }
  });
}
