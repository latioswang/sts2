(async function () {
  var knowledgePromise = window.STS2_KNOWLEDGE_PROMISE || Promise.resolve(window.STS2_KNOWLEDGE);
  var engine = window.STS2_ENGINE;
  var knowledge;

  if (!knowledgePromise || !engine) {
    throw new Error("Spiremind failed to initialize: missing knowledge loader or engine bundle.");
  }

  try {
    knowledge = await knowledgePromise;
  } catch (error) {
    document.body.innerHTML =
      '<main style="padding:24px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace">' +
      "<h1>Spiremind failed to load its knowledge files.</h1>" +
      "<p>" +
      String(error && error.message ? error.message : error) +
      "</p></main>";
    throw error;
  }

  var storageKeys = {
    runState: "spiremind.runState",
    noteStatuses: "spiremind.noteStatuses",
    patchJournal: "spiremind.patchJournal",
    showReasoning: "spiremind.showReasoning",
    liveMode: "spiremind.liveMode",
  };

  var elements = {
    runForm: document.getElementById("run-form"),
    snapshotVersion: document.getElementById("snapshot-version"),
    liveModelStatus: document.getElementById("live-model-status"),
    toggleLiveModel: document.getElementById("toggle-live-model"),
    sampleRun: document.getElementById("sample-run"),
    loadSample: document.getElementById("load-sample"),
    character: document.getElementById("character"),
    nextDecision: document.getElementById("next-decision"),
    act: document.getElementById("act"),
    floor: document.getElementById("floor"),
    gold: document.getElementById("gold"),
    hpCurrent: document.getElementById("hp-current"),
    hpMax: document.getElementById("hp-max"),
    boss: document.getElementById("boss"),
    bossSuggestions: document.getElementById("boss-suggestions"),
    choiceOptionsField: document.getElementById("choice-options-field"),
    choiceOptionsHint: document.getElementById("choice-options-hint"),
    choiceOptions: document.getElementById("choice-options"),
    deckField: document.getElementById("deck-field"),
    deck: document.getElementById("deck"),
    relicsField: document.getElementById("relics-field"),
    relics: document.getElementById("relics"),
    potionsField: document.getElementById("potions-field"),
    potions: document.getElementById("potions"),
    mapBranches: document.getElementById("map-branches"),
    notes: document.getElementById("notes"),
    screenshotInput: document.getElementById("screenshot-input"),
    screenshotPick: document.getElementById("pick-screenshots"),
    screenshotClear: document.getElementById("clear-screenshots"),
    screenshotDropzone: document.getElementById("screenshot-dropzone"),
    screenshotList: document.getElementById("screenshot-list"),
    liveTraceStatus: document.getElementById("live-trace-status"),
    liveTraceLog: document.getElementById("live-trace-log"),
    question: document.getElementById("question"),
    planMemory: document.getElementById("plan-memory"),
    chatLog: document.getElementById("chat-log"),
    confidenceBadge: document.getElementById("confidence-badge"),
    reasoningPanel: document.getElementById("reasoning-panel"),
    knowledgePanel: document.getElementById("knowledge-panel"),
    patchPanel: document.getElementById("patch-panel"),
    atomSearch: document.getElementById("atom-search"),
    atomFilterCharacter: document.getElementById("atom-filter-character"),
    atomFilterType: document.getElementById("atom-filter-type"),
    challengePanel: document.getElementById("challenge-panel"),
    challengeQuestions: document.getElementById("challenge-questions"),
    submitChallenge: document.getElementById("submit-challenge"),
    analyzeChoice: document.getElementById("analyze-choice"),
    planButton: document.getElementById("plan-button"),
    lookaheadButton: document.getElementById("lookahead-button"),
    challengeButton: document.getElementById("challenge-button"),
    saveSnapshot: document.getElementById("save-snapshot"),
    exportRun: document.getElementById("export-run"),
    resetRun: document.getElementById("reset-run"),
    toggleReasoning: document.getElementById("toggle-reasoning"),
    copyPacket: document.getElementById("copy-packet"),
    tabs: Array.from(document.querySelectorAll(".tab")),
    tabPanels: Array.from(document.querySelectorAll(".tab-panel")),
  };

  var appState = {
    noteStatuses: loadJson(storageKeys.noteStatuses, {}),
    patchJournal: localStorage.getItem(storageKeys.patchJournal) || "",
    showReasoning: localStorage.getItem(storageKeys.showReasoning) === "1",
    liveMode: localStorage.getItem(storageKeys.liveMode) !== "0",
    lastPacket: null,
    lastLiveAdvice: null,
    challengeQuestions: [],
    screenshots: [],
    apiHealth: {
      configured: false,
      provider: "codex",
      model: "",
      reasoningEffort: "",
    },
    liveTraceStatus: "Idle",
    liveTraceText: "No Codex run yet.",
    isBusy: false,
  };

  var tagCatalogs = null;
  var tagFields = {};
  var screenshotSerial = 0;
  var MAX_SCREENSHOTS = 3;
  var MAX_SCREENSHOT_EDGE = 1800;
  var MAX_SCREENSHOT_BYTES = 2_500_000;

  function loadJson(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function saveJson(key, value) {
    localStorage.setItem(key, JSON.stringify(value));
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function nl2br(value) {
    return escapeHtml(value).replace(/\n/g, "<br />");
  }

  function formatPercent(value) {
    return Math.round((value || 0) * 100) + "%";
  }

  function formatBytes(bytes) {
    var value = Number(bytes || 0);

    if (value < 1024) {
      return value + " B";
    }

    if (value < 1024 * 1024) {
      return (value / 1024).toFixed(1).replace(/\.0$/, "") + " KB";
    }

    return (value / (1024 * 1024)).toFixed(1).replace(/\.0$/, "") + " MB";
  }

  function estimateDataUrlBytes(dataUrl) {
    var base64 = String(dataUrl || "").split(",")[1] || "";
    var paddingMatch = base64.match(/=*$/);
    var padding = paddingMatch ? paddingMatch[0].length : 0;

    return Math.max(0, Math.floor((base64.length * 3) / 4) - padding);
  }

  function inferDataUrlMimeType(dataUrl) {
    var match = String(dataUrl || "").match(/^data:([^;,]+)[;,]/i);
    return match ? match[1].toLowerCase() : "image/png";
  }

  function readFileAsDataUrl(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        resolve(String(reader.result || ""));
      };
      reader.onerror = function () {
        reject(reader.error || new Error("Failed to read image file"));
      };
      reader.readAsDataURL(file);
    });
  }

  function loadImageElement(dataUrl) {
    return new Promise(function (resolve, reject) {
      var image = new Image();
      image.onload = function () {
        resolve(image);
      };
      image.onerror = function () {
        reject(new Error("Failed to decode screenshot image"));
      };
      image.src = dataUrl;
    });
  }

  function renderCanvasDataUrl(image, width, height, mimeType, quality) {
    var canvas = document.createElement("canvas");
    var context = canvas.getContext("2d");

    canvas.width = width;
    canvas.height = height;
    context.drawImage(image, 0, 0, width, height);

    return canvas.toDataURL(mimeType, quality);
  }

  async function normalizeScreenshotDataUrl(dataUrl) {
    var image = await loadImageElement(dataUrl);
    var width = image.naturalWidth || image.width;
    var height = image.naturalHeight || image.height;
    var bytes = estimateDataUrlBytes(dataUrl);
    var scale = Math.min(1, MAX_SCREENSHOT_EDGE / Math.max(width, height));
    var targetWidth = Math.max(1, Math.round(width * scale));
    var targetHeight = Math.max(1, Math.round(height * scale));
    var optimizedDataUrl = dataUrl;
    var optimizedBytes = bytes;
    var webpDataUrl;
    var jpegDataUrl;

    if (scale < 1 || bytes > MAX_SCREENSHOT_BYTES) {
      webpDataUrl = renderCanvasDataUrl(image, targetWidth, targetHeight, "image/webp", 0.92);
      if (/^data:image\/webp/i.test(webpDataUrl)) {
        optimizedDataUrl = webpDataUrl;
        optimizedBytes = estimateDataUrlBytes(webpDataUrl);
      } else {
        jpegDataUrl = renderCanvasDataUrl(image, targetWidth, targetHeight, "image/jpeg", 0.9);
        optimizedDataUrl = jpegDataUrl;
        optimizedBytes = estimateDataUrlBytes(jpegDataUrl);
      }
    }

    if (optimizedBytes > MAX_SCREENSHOT_BYTES && Math.max(targetWidth, targetHeight) > 1280) {
      scale = Math.min(scale, 1280 / Math.max(width, height));
      targetWidth = Math.max(1, Math.round(width * scale));
      targetHeight = Math.max(1, Math.round(height * scale));
      optimizedDataUrl = renderCanvasDataUrl(image, targetWidth, targetHeight, "image/webp", 0.84);
      if (!/^data:image\/webp/i.test(optimizedDataUrl)) {
        optimizedDataUrl = renderCanvasDataUrl(image, targetWidth, targetHeight, "image/jpeg", 0.82);
      }
      optimizedBytes = estimateDataUrlBytes(optimizedDataUrl);
    }

    if (scale === 1 && bytes <= MAX_SCREENSHOT_BYTES && optimizedBytes >= bytes) {
      return {
        dataUrl: dataUrl,
        mimeType: inferDataUrlMimeType(dataUrl),
        width: width,
        height: height,
        bytes: bytes,
      };
    }

    return {
      dataUrl: optimizedDataUrl,
      mimeType: inferDataUrlMimeType(optimizedDataUrl),
      width: targetWidth,
      height: targetHeight,
      bytes: optimizedBytes,
    };
  }

  function makeScreenshotName(file, fallbackIndex) {
    var extension = "png";

    if (file && file.name) {
      return file.name;
    }

    if (file && file.type) {
      extension = file.type.split("/")[1] || "png";
    }

    return "screenshot-" + fallbackIndex + "." + extension;
  }

  function getScreenshotSummaries() {
    return appState.screenshots.map(function (shot) {
      return {
        id: shot.id,
        name: shot.name,
        mimeType: shot.mimeType,
        width: shot.width,
        height: shot.height,
        bytes: shot.bytes,
        source: shot.source,
      };
    });
  }

  function openScreenshotPicker() {
    if (!appState.isBusy) {
      elements.screenshotInput.click();
    }
  }

  function uniqStrings(values) {
    return Array.from(
      new Set(
        (values || [])
          .map(function (value) {
            return String(value || "").trim();
          })
          .filter(Boolean)
      )
    );
  }

  function hasOwn(object, key) {
    return Boolean(object) && Object.prototype.hasOwnProperty.call(object, key);
  }

  function lineItems(input) {
    if (Array.isArray(input)) {
      return input
        .map(function (value) {
          return String(value || "").trim();
        })
        .filter(Boolean);
    }

    return String(input || "")
      .split(/\n+/)
      .map(function (value) {
        return value.trim();
      })
      .filter(Boolean);
  }

  function parseTagValue(rawValue) {
    var source = String(rawValue || "").trim();
    var match;

    if (!source) {
      return {
        raw: "",
        label: "",
        tags: [],
      };
    }

    match = source.match(/^(.*?)(?:\s*\[([^\]]+)\])?$/);

    return {
      raw: source,
      label: ((match && match[1]) || source).trim(),
      tags: match && match[2]
        ? match[2]
            .split(",")
            .map(function (tag) {
              return String(tag || "").trim();
            })
            .filter(Boolean)
        : [],
    };
  }

  function serializeTagValue(label, tags) {
    var cleanLabel = String(label || "").trim();
    var cleanTags = uniqStrings(tags || []);

    if (!cleanLabel) {
      return "";
    }

    return cleanTags.length ? cleanLabel + " [" + cleanTags.join(", ") + "]" : cleanLabel;
  }

  function createTagItem(rawValue) {
    var parsed = parseTagValue(rawValue);

    if (!parsed.label) {
      return null;
    }

    return {
      raw: serializeTagValue(parsed.label, parsed.tags),
      label: parsed.label,
    };
  }

  function upgradeRawValue(rawValue) {
    var parsed = parseTagValue(rawValue);

    if (!parsed.label || /\+$/.test(parsed.label)) {
      return serializeTagValue(parsed.label, parsed.tags);
    }

    return serializeTagValue(parsed.label + "+", parsed.tags);
  }

  function buildCatalogEntry(label, options) {
    var settings = options || {};
    var cleanLabel = String(label || "").trim();
    var tags = uniqStrings(settings.tags || []);

    if (!cleanLabel) {
      return null;
    }

    return {
      key: engine.normalizeName(cleanLabel),
      label: cleanLabel,
      rawValue:
        settings.rawValue ||
        (settings.serializeWithTags === false
          ? cleanLabel
          : serializeTagValue(cleanLabel, tags)),
      tags: tags,
      character: settings.character || "any",
      type: settings.type || "",
      note: settings.note || "",
      priority: Number(settings.priority || 0),
      intent: settings.intent || "",
      serializeWithTags: settings.serializeWithTags !== false,
      searchText: "",
    };
  }

  function refreshCatalogEntry(entry) {
    entry.tags = uniqStrings(entry.tags || []);
    entry.searchText = [
      entry.label,
      entry.character,
      entry.type,
      entry.tags.join(" "),
      entry.note,
      entry.intent,
    ]
      .join(" ")
      .toLowerCase();

    if (entry.serializeWithTags) {
      entry.rawValue = serializeTagValue(entry.label, entry.tags);
    } else if (!entry.rawValue) {
      entry.rawValue = entry.label;
    }

    return entry;
  }

  function addCatalogEntry(map, entry) {
    var current;

    if (!entry || !entry.key) {
      return;
    }

    current = map[entry.key];

    if (!current) {
      map[entry.key] = refreshCatalogEntry(entry);
      return;
    }

    current.tags = uniqStrings((current.tags || []).concat(entry.tags || []));
    current.character =
      current.character === "any" && entry.character && entry.character !== "any"
        ? entry.character
        : current.character;
    current.type = current.type || entry.type || "";
    current.note = current.note || entry.note || "";
    current.priority = Math.max(current.priority || 0, entry.priority || 0);
    current.intent = current.intent || entry.intent || "";
    current.serializeWithTags = current.serializeWithTags || entry.serializeWithTags;

    refreshCatalogEntry(current);
  }

  function buildEntryFromRaw(rawValue, options) {
    var parsed = parseTagValue(rawValue);
    var settings = Object.assign({}, options || {});

    if (!parsed.label) {
      return null;
    }

    settings.tags = uniqStrings((settings.tags || []).concat(parsed.tags));
    return buildCatalogEntry(parsed.label, settings);
  }

  function buildTagCatalogs() {
    var cardMap = {};
    var relicMap = {};
    var potionMap = {};
    var specialChoiceKeys = {
      skip: true,
      rest: true,
      smith: true,
      remove_card: true,
    };

    (knowledge.cards || []).forEach(function (card) {
      addCatalogEntry(
        cardMap,
        buildCatalogEntry(card.name, {
          tags: card.tags,
          character: card.character,
          type: card.type,
          note: card.note,
          priority: 6,
        })
      );
    });

    (knowledge.relics || []).forEach(function (relic) {
      addCatalogEntry(
        relicMap,
        buildCatalogEntry(relic.name, {
          tags: relic.tags,
          note: relic.note || "",
          priority: 5,
        })
      );
    });

    (knowledge.potions || []).forEach(function (potion) {
      addCatalogEntry(
        potionMap,
        buildCatalogEntry(potion.name, {
          tags: potion.tags,
          note: potion.note || "",
          priority: 5,
        })
      );
    });

    (knowledge.sampleRuns || []).forEach(function (sample) {
      lineItems(sample.state && sample.state.deck).forEach(function (rawValue) {
        addCatalogEntry(
          cardMap,
          buildEntryFromRaw(rawValue, {
            character: sample.state && sample.state.character,
            priority: 3,
          })
        );
      });

      lineItems(sample.state && sample.state.choiceOptions).forEach(function (rawValue) {
        var parsed = parseTagValue(rawValue);

        if (specialChoiceKeys[engine.normalizeName(parsed.label)]) {
          return;
        }

        addCatalogEntry(
          cardMap,
          buildEntryFromRaw(rawValue, {
            character: sample.state && sample.state.character,
            priority: 2,
          })
        );
      });

      lineItems(sample.state && sample.state.relics).forEach(function (rawValue) {
        addCatalogEntry(relicMap, buildEntryFromRaw(rawValue, { priority: 2 }));
      });

      lineItems(sample.state && sample.state.potions).forEach(function (rawValue) {
        addCatalogEntry(potionMap, buildEntryFromRaw(rawValue, { priority: 2 }));
      });
    });

    return {
      cards: Object.keys(cardMap)
        .map(function (key) {
          return cardMap[key];
        })
        .sort(function (left, right) {
          return left.label.localeCompare(right.label);
        }),
      relics: Object.keys(relicMap)
        .map(function (key) {
          return relicMap[key];
        })
        .sort(function (left, right) {
          return left.label.localeCompare(right.label);
        }),
      potions: Object.keys(potionMap)
        .map(function (key) {
          return potionMap[key];
        })
        .sort(function (left, right) {
          return left.label.localeCompare(right.label);
        }),
      specialChoices: [
        buildCatalogEntry("Skip", {
          rawValue: "Skip",
          tags: ["skip"],
          intent: "card_reward",
          serializeWithTags: false,
          priority: 10,
        }),
        buildCatalogEntry("Rest", {
          rawValue: "Rest",
          tags: ["recover"],
          intent: "rest_site",
          serializeWithTags: false,
          priority: 10,
        }),
        buildCatalogEntry("Smith", {
          rawValue: "Smith",
          tags: ["upgrade"],
          intent: "rest_site",
          serializeWithTags: false,
          priority: 10,
        }),
        buildCatalogEntry("Remove card", {
          rawValue: "Remove card",
          tags: ["remove", "deck_quality"],
          intent: "shop",
          serializeWithTags: false,
          priority: 9,
        }),
      ].map(refreshCatalogEntry),
    };
  }

  function rankCatalogEntries(entries, query, options) {
    var settings = options || {};
    var parsedQuery = parseTagValue(query);
    var queryLabel = parsedQuery.label;
    var queryKey = engine.normalizeName(queryLabel);
    var queryText = queryLabel.toLowerCase();
    var selectedCharacter = settings.character || elements.character.value;

    return (entries || [])
      .filter(function (entry) {
        if (!entry) {
          return false;
        }

        if (!queryKey) {
          return true;
        }

        return (
          entry.key.indexOf(queryKey) >= 0 ||
          entry.searchText.indexOf(queryText) >= 0
        );
      })
      .map(function (entry) {
        var score = entry.priority || 0;

        if (selectedCharacter && entry.character === selectedCharacter) {
          score += 4;
        } else if (entry.character === "any") {
          score += 2;
        }

        if (settings.intent && entry.intent === settings.intent) {
          score += 5;
        }

        if (queryKey) {
          if (entry.key === queryKey) {
            score += 12;
          } else if (entry.key.indexOf(queryKey) === 0) {
            score += 8;
          } else if (entry.searchText.indexOf(queryText) >= 0) {
            score += 4;
          }
        }

        return {
          entry: entry,
          score: score,
        };
      })
      .sort(function (left, right) {
        if (right.score !== left.score) {
          return right.score - left.score;
        }

        return left.entry.label.localeCompare(right.entry.label);
      })
      .slice(0, settings.limit || 10)
      .map(function (record) {
        return record.entry;
      });
  }

  function withCustomSuggestion(entries, query, options) {
    var parsed = parseTagValue(query);
    var queryLabel = parsed.label;
    var settings = options || {};
    var customEntry;

    if (!queryLabel) {
      return entries;
    }

    if (entries && entries.length) {
      return entries;
    }

    customEntry = buildCatalogEntry(queryLabel, {
      tags: parsed.tags,
      character: settings.character || "any",
      type: settings.type || "",
      note: settings.note || "Custom entry",
      priority: -1,
    });

    if (!customEntry) {
      return entries;
    }

    if (entries && entries.length) {
      return [customEntry].concat(entries);
    }

    return [customEntry];
  }

  function getCardSuggestions(query) {
    return withCustomSuggestion(
      rankCatalogEntries(tagCatalogs.cards, query, {
        character: elements.character.value,
        type: "Card",
        limit: query ? 10 : 12,
      }),
      query,
      {
        character: elements.character.value,
        type: "Card",
      }
    );
  }

  function getRelicSuggestions(query) {
    return withCustomSuggestion(
      rankCatalogEntries(tagCatalogs.relics, query, {
        limit: query ? 8 : 10,
      }),
      query,
      {
        type: "Relic",
      }
    );
  }

  function getPotionSuggestions(query) {
    return withCustomSuggestion(
      rankCatalogEntries(tagCatalogs.potions, query, {
        limit: query ? 8 : 10,
      }),
      query,
      {
        type: "Potion",
      }
    );
  }

  function getChoiceSuggestions(query) {
    var intent = elements.nextDecision.value;
    var pool;

    if (intent === "rest_site") {
      pool = tagCatalogs.specialChoices.filter(function (entry) {
        return entry.intent === "rest_site";
      });
    } else if (intent === "card_reward") {
      pool = tagCatalogs.specialChoices
        .filter(function (entry) {
          return entry.intent === "card_reward";
        })
        .concat(tagCatalogs.cards);
    } else if (intent === "shop") {
      pool = tagCatalogs.specialChoices
        .filter(function (entry) {
          return entry.intent === "shop";
        })
        .concat(tagCatalogs.relics)
        .concat(tagCatalogs.cards)
        .concat(tagCatalogs.potions);
    } else if (intent === "combat_plan" || intent === "current_plan" || intent === "lookahead" || intent === "boss_prep") {
      pool = tagCatalogs.cards
        .concat(tagCatalogs.relics)
        .concat(tagCatalogs.potions);
    } else {
      pool = tagCatalogs.cards
        .concat(tagCatalogs.relics)
        .concat(tagCatalogs.potions);
    }

    return withCustomSuggestion(
      rankCatalogEntries(pool, query, {
        character: elements.character.value,
        intent: intent,
        limit: query ? 10 : 12,
      }),
      query,
      {
        character: elements.character.value,
        type: "Option",
      }
    );
  }

  function renderChoiceOptionsHint() {
    var intent = elements.nextDecision.value;
    var html;

    if (intent === "card_reward") {
      html =
        'Search the synced Spire Codex card list for the reward screen. <code>Skip</code> is also available. Custom entries still work: <code>Arc Lattice [orb, focus, scaling]</code>.';
    } else if (intent === "rest_site") {
      html =
        'Rest-site mode suggests <code>Rest</code> and <code>Smith</code>. You can still add a custom option if the game presents something unusual.';
    } else if (intent === "shop") {
      html =
        'Shop mode suggests cards, relics, potions, and <code>Remove card</code> from the synced KB. Custom tagged options still work.';
    } else {
      html =
        'Search known cards, relics, or potions. Custom entries still work: <code>Arc Lattice [orb, focus, scaling]</code>.';
    }

    elements.choiceOptionsHint.innerHTML = html;
  }

  function buildSuggestionMeta(entry) {
    var bits = [];

    if (entry.character && entry.character !== "any") {
      bits.push(engine.titleCase(entry.character));
    }

    if (entry.type) {
      bits.push(entry.type);
    }

    if (entry.tags && entry.tags.length) {
      bits.push(entry.tags.slice(0, 4).join(", "));
    }

    return bits.join(" · ");
  }

  function createTagField(config) {
    var root = config.root;
    var hiddenInput = config.hiddenInput;
    var chipList = root.querySelector(".tag-chip-list");
    var input = root.querySelector(".tag-field-input");
    var suggestionPanel = root.querySelector(".tag-suggestions");
    var state = {
      items: [],
      suggestions: [],
      activeIndex: -1,
      explicitSelection: false,
    };

    function itemKey(item) {
      return engine.normalizeName(item.label);
    }

    function hasItem(entry) {
      return state.items.some(function (item) {
        return itemKey(item) === entry.key;
      });
    }

    function syncHidden(quiet) {
      hiddenInput.value = state.items
        .map(function (item) {
          return item.raw;
        })
        .join("\n");

      if (!quiet) {
        hiddenInput.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }

    function renderTags() {
      chipList.innerHTML = state.items
        .map(function (item, index) {
          return (
            '<span class="tag-chip" title="' +
            escapeHtml(item.raw) +
            '">' +
            '<span class="tag-chip-label">' +
            escapeHtml(item.label) +
            "</span>" +
            '<button class="tag-chip-remove" type="button" data-index="' +
            escapeHtml(String(index)) +
            '" aria-label="Remove ' +
            escapeHtml(item.label) +
            '">&times;</button></span>'
          );
        })
        .join("");

      Array.from(chipList.querySelectorAll(".tag-chip-remove")).forEach(function (button) {
        button.addEventListener("mousedown", function (event) {
          event.preventDefault();
        });
        button.addEventListener("click", function (event) {
          var index = Number(button.getAttribute("data-index"));
          event.stopPropagation();
          state.items.splice(index, 1);
          renderTags();
          syncHidden(false);
          refreshSuggestions();
          input.focus();
        });
      });
    }

    function renderSuggestions() {
      var shouldShow = document.activeElement === input && state.suggestions.length;

      root.classList.toggle("is-open", shouldShow);
      suggestionPanel.classList.toggle("hidden", !shouldShow);

      if (!shouldShow) {
        suggestionPanel.innerHTML = "";
        return;
      }

      suggestionPanel.innerHTML = state.suggestions
        .map(function (entry, index) {
          var meta = buildSuggestionMeta(entry);
          return (
            '<button class="tag-suggestion' +
            (index === state.activeIndex ? " active" : "") +
            '" type="button" data-index="' +
            escapeHtml(String(index)) +
            '">' +
            '<span class="tag-suggestion-label">' +
            escapeHtml(entry.label) +
            "</span>" +
            (meta ? '<span class="tag-suggestion-meta">' + escapeHtml(meta) + "</span>" : "") +
            "</button>"
          );
        })
        .join("");
    }

    function refreshSuggestions() {
      state.suggestions = config.getSuggestions(input.value).filter(function (entry) {
        return config.allowDuplicates || !hasItem(entry);
      });
      state.explicitSelection = false;
      if (!state.suggestions.length) {
        state.activeIndex = -1;
      } else if (state.activeIndex < 0 || state.activeIndex >= state.suggestions.length) {
        state.activeIndex = 0;
      }
      renderSuggestions();
    }

    function normalizeLiteral(value) {
      return String(value || "")
        .trim()
        .toLowerCase()
        .replace(/['’]/g, "'")
        .replace(/\s+/g, " ");
    }

    function shouldUseSuggestion(rawQuery, entry) {
      var parsed = parseTagValue(rawQuery);
      var rawLabel = parsed.label;
      var upgradedRawLabel;

      if (!entry || !rawLabel || parsed.tags.length) {
        return false;
      }

      if (normalizeLiteral(rawLabel) === normalizeLiteral(entry.label)) {
        return true;
      }

      if (config.allowUpgradeSuffix && /\+$/.test(rawLabel)) {
        upgradedRawLabel = rawLabel.replace(/\++$/, "");
        return normalizeLiteral(upgradedRawLabel) === normalizeLiteral(entry.label);
      }

      return false;
    }

    function addRawValue(rawValue, quiet) {
      var item = createTagItem(rawValue);
      var duplicate = !config.allowDuplicates && state.items.some(function (entry) {
        return itemKey(entry) === engine.normalizeName(item && item.label);
      });

      if (!item || duplicate) {
        input.value = "";
        refreshSuggestions();
        return false;
      }

      state.items.push(item);
      input.value = "";
      renderTags();
      syncHidden(Boolean(quiet));
      refreshSuggestions();
      return true;
    }

    function addSuggestion(entry, rawQuery) {
      var value = entry.rawValue;

      if (config.allowUpgradeSuffix && /\+$/.test(String(rawQuery || "").trim())) {
        value = upgradeRawValue(value);
      }

      addRawValue(value);
    }

    function commitExactMatch(forceRaw) {
      var rawQuery = input.value.trim();
      var parsed = parseTagValue(rawQuery);
      var exact;

      if (!rawQuery) {
        return false;
      }

      if (/\n/.test(rawQuery)) {
        lineItems(rawQuery).forEach(function (value) {
          addRawValue(value, true);
        });
        syncHidden(false);
        input.value = "";
        refreshSuggestions();
        return true;
      }

      if (forceRaw || parsed.tags.length) {
        return addRawValue(rawQuery);
      }

      exact = config.getSuggestions(parsed.label).find(function (entry) {
        return entry.key === engine.normalizeName(parsed.label);
      });

      if (exact && shouldUseSuggestion(rawQuery, exact)) {
        addSuggestion(exact, rawQuery);
        return true;
      }

      return false;
    }

    function setValue(value, quiet) {
      var seen = {};

      state.items = lineItems(value)
        .map(createTagItem)
        .filter(function (item) {
          var key;

          if (!item) {
            return false;
          }

          if (config.allowDuplicates) {
            return true;
          }

          key = itemKey(item);
          if (seen[key]) {
            return false;
          }

          seen[key] = true;
          return true;
        });

      input.value = "";
      renderTags();
      syncHidden(Boolean(quiet));
      refreshSuggestions();
    }

    root.addEventListener("click", function (event) {
      if (!event.target.closest(".tag-chip-remove")) {
        input.focus();
      }
    });

    suggestionPanel.addEventListener("mousedown", function (event) {
      if (event.target.closest(".tag-suggestion")) {
        event.preventDefault();
      }
    });

    suggestionPanel.addEventListener("click", function (event) {
      var button = event.target.closest(".tag-suggestion");
      var index;

      if (!button) {
        return;
      }

      index = Number(button.getAttribute("data-index"));
      if (!state.suggestions[index]) {
        return;
      }

      addSuggestion(state.suggestions[index], input.value);
      input.focus();
    });

    input.addEventListener("focus", refreshSuggestions);
    input.addEventListener("input", refreshSuggestions);
    input.addEventListener("blur", function () {
      window.requestAnimationFrame(function () {
        if (!root.contains(document.activeElement)) {
          state.suggestions = [];
          state.activeIndex = -1;
          renderSuggestions();
        }
      });
    });

    input.addEventListener("paste", function (event) {
      var clipboard = event.clipboardData || window.clipboardData;
      var text = clipboard && clipboard.getData ? clipboard.getData("text") : "";

      if (!/\n/.test(text || "")) {
        return;
      }

      event.preventDefault();
      lineItems(text).forEach(function (value) {
        addRawValue(value, true);
      });
      syncHidden(false);
      refreshSuggestions();
    });

    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" && state.suggestions.length) {
        event.preventDefault();
        state.activeIndex = Math.min(state.activeIndex + 1, state.suggestions.length - 1);
        state.explicitSelection = true;
        renderSuggestions();
        return;
      }

      if (event.key === "ArrowUp" && state.suggestions.length) {
        event.preventDefault();
        state.activeIndex = Math.max(state.activeIndex - 1, 0);
        state.explicitSelection = true;
        renderSuggestions();
        return;
      }

      if (event.key === "Escape") {
        state.suggestions = [];
        state.activeIndex = -1;
        renderSuggestions();
        return;
      }

      if (
        event.key === "Backspace" &&
        document.activeElement === input &&
        !input.value.trim() &&
        input.selectionStart === 0 &&
        input.selectionEnd === 0 &&
        state.items.length
      ) {
        state.items.pop();
        renderTags();
        syncHidden(false);
        refreshSuggestions();
        return;
      }

      if (event.key !== "Enter") {
        return;
      }

      event.preventDefault();

      if (state.suggestions.length && state.activeIndex >= 0 && state.explicitSelection) {
        addSuggestion(state.suggestions[state.activeIndex], input.value);
        return;
      }

      if (input.value.trim()) {
        addRawValue(input.value.trim());
      }
    });

    return {
      setValue: setValue,
      commitPending: function (forceRaw) {
        return commitExactMatch(forceRaw);
      },
      refreshSuggestions: refreshSuggestions,
      setDisabled: function (isDisabled) {
        input.disabled = Boolean(isDisabled);
      },
    };
  }

  function setupTagFields() {
    tagCatalogs = buildTagCatalogs();
    tagFields.choiceOptions = createTagField({
      root: elements.choiceOptionsField,
      hiddenInput: elements.choiceOptions,
      allowDuplicates: false,
      allowUpgradeSuffix: false,
      getSuggestions: getChoiceSuggestions,
    });
    tagFields.deck = createTagField({
      root: elements.deckField,
      hiddenInput: elements.deck,
      allowDuplicates: true,
      allowUpgradeSuffix: true,
      getSuggestions: getCardSuggestions,
    });
    tagFields.relics = createTagField({
      root: elements.relicsField,
      hiddenInput: elements.relics,
      allowDuplicates: false,
      allowUpgradeSuffix: false,
      getSuggestions: getRelicSuggestions,
    });
    tagFields.potions = createTagField({
      root: elements.potionsField,
      hiddenInput: elements.potions,
      allowDuplicates: false,
      allowUpgradeSuffix: false,
      getSuggestions: getPotionSuggestions,
    });
  }

  function refreshTagFieldSuggestions() {
    Object.keys(tagFields).forEach(function (key) {
      tagFields[key].refreshSuggestions();
    });
  }

  function flushTagFieldDrafts(forceRaw) {
    Object.keys(tagFields).forEach(function (key) {
      tagFields[key].commitPending(forceRaw);
    });
  }

  function isHttpMode() {
    return window.location.protocol === "http:" || window.location.protocol === "https:";
  }

  function setLiveStatus(mode, label) {
    elements.liveModelStatus.textContent = label;
    elements.liveModelStatus.setAttribute("data-live-status", mode);
  }

  function syncLiveStatus() {
    if (!isHttpMode()) {
      setLiveStatus("offline", "Serve over http");
      return;
    }

    if (!appState.liveMode) {
      setLiveStatus("fallback", "Local only");
      return;
    }

    if (!appState.apiHealth.configured) {
      setLiveStatus("offline", "Not configured");
      return;
    }

    setLiveStatus("connected", appState.apiHealth.model || "Connected");
  }

  function renderLiveModeToggle() {
    elements.toggleLiveModel.textContent = appState.liveMode ? "Codex live on" : "Codex live off";
  }

  function setBusy(isBusy) {
    appState.isBusy = isBusy;
    [
      elements.loadSample,
      elements.analyzeChoice,
      elements.planButton,
      elements.lookaheadButton,
      elements.challengeButton,
      elements.submitChallenge,
      elements.saveSnapshot,
      elements.exportRun,
      elements.resetRun,
      elements.copyPacket,
      elements.toggleLiveModel,
      elements.screenshotPick,
      elements.screenshotClear,
    ].forEach(function (button) {
      if (button) {
        button.disabled = isBusy;
      }
    });

    if (elements.screenshotInput) {
      elements.screenshotInput.disabled = isBusy;
    }

    if (elements.screenshotDropzone) {
      elements.screenshotDropzone.setAttribute("aria-disabled", isBusy ? "true" : "false");
    }

    Object.keys(tagFields).forEach(function (key) {
      tagFields[key].setDisabled(isBusy);
    });

    renderScreenshots();
  }

  function intentLabel(intent) {
    var labels = {
      card_reward: "Card reward",
      route: "Route",
      rest_site: "Rest site",
      shop: "Shop",
      combat_plan: "Combat plan",
      boss_prep: "Boss prep",
      current_plan: "Current plan",
      lookahead: "Look-ahead",
    };
    return labels[intent] || engine.titleCase(intent);
  }

  function populateStaticOptions() {
    elements.snapshotVersion.textContent = knowledge.meta.patch;

    var placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Choose sample…";
    elements.sampleRun.appendChild(placeholder);

    knowledge.characters.forEach(function (character) {
      var option = document.createElement("option");
      option.value = character.id;
      option.textContent = character.name;
      elements.character.appendChild(option);

      var atomFilterOption = document.createElement("option");
      atomFilterOption.value = character.id;
      atomFilterOption.textContent = character.name;
      elements.atomFilterCharacter.appendChild(atomFilterOption);
    });

    knowledge.noteTypes.forEach(function (type) {
      var option = document.createElement("option");
      option.value = type;
      option.textContent = engine.titleCase(type);
      elements.atomFilterType.appendChild(option);
    });

    knowledge.sampleRuns.forEach(function (sample) {
      var option = document.createElement("option");
      option.value = sample.id;
      option.textContent = sample.label;
      elements.sampleRun.appendChild(option);
    });

    if (elements.bossSuggestions) {
      elements.bossSuggestions.innerHTML = "";
      (knowledge.threats || []).slice(0, 400).forEach(function (threat) {
        var option = document.createElement("option");
        option.value = threat.name;
        elements.bossSuggestions.appendChild(option);
      });
    }
  }

  function getPersistedRunState() {
    return loadJson(storageKeys.runState, null);
  }

  function getFormState() {
    return {
      character: elements.character.value,
      nextDecision: elements.nextDecision.value,
      act: Number(elements.act.value),
      floor: Number(elements.floor.value),
      gold: Number(elements.gold.value),
      hpCurrent: elements.hpCurrent.value === "" ? "" : Number(elements.hpCurrent.value),
      hpMax: Number(elements.hpMax.value),
      boss: elements.boss.value,
      choiceOptions: elements.choiceOptions.value,
      deck: elements.deck.value,
      relics: elements.relics.value,
      potions: elements.potions.value,
      mapBranches: elements.mapBranches.value,
      notes: elements.notes.value,
      question: elements.question.value,
    };
  }

  function normalizeLiveStateUpdate(update) {
    var source = update && typeof update === "object" ? update : null;
    var normalized = {};

    if (!source) {
      return null;
    }

    function assignString(sourceKey, targetKey) {
      var value;

      if (!hasOwn(source, sourceKey)) {
        return;
      }

      value = String(source[sourceKey] || "").trim();
      if (!value) {
        return;
      }

      normalized[targetKey || sourceKey] = value;
    }

    function assignInteger(sourceKey, targetKey, min, max) {
      var value;

      if (!hasOwn(source, sourceKey)) {
        return;
      }

      value = Number(source[sourceKey]);
      if (!Number.isFinite(value)) {
        return;
      }

      value = Math.round(value);
      if (typeof min === "number" && value < min) {
        return;
      }
      if (typeof max === "number" && value > max) {
        return;
      }

      normalized[targetKey || sourceKey] = value;
    }

    function assignList(sourceKey, targetKey) {
      var values;

      if (!hasOwn(source, sourceKey)) {
        return;
      }

      values = lineItems(source[sourceKey]);
      if (!values.length) {
        return;
      }

      normalized[targetKey || sourceKey] = values;
    }

    assignString("character");
    assignString("next_decision", "nextDecision");
    assignInteger("act", "act", 1, 3);
    assignInteger("floor", "floor", 1);
    assignInteger("gold", "gold", 0);
    assignInteger("hp_current", "hpCurrent", 1);
    assignInteger("hp_max", "hpMax", 1);
    assignString("boss", "boss");
    assignList("choice_options", "choiceOptions");
    assignList("deck", "deck");
    assignList("relics", "relics");
    assignList("potions", "potions");
    assignList("map_branches", "mapBranches");

    return Object.keys(normalized).length ? normalized : null;
  }

  function summarizeFieldName(fieldName) {
    var labels = {
      character: "character",
      nextDecision: "intent",
      act: "act",
      floor: "floor",
      gold: "gold",
      hpCurrent: "HP current",
      hpMax: "HP max",
      boss: "boss / threat",
      choiceOptions: "choice options",
      deck: "deck",
      relics: "relics",
      potions: "potions",
      mapBranches: "map branches",
    };

    return labels[fieldName] || fieldName;
  }

  function buildScreenshotSyncLead(syncResult) {
    var parts = [];

    if (!syncResult) {
      return "";
    }

    if (syncResult.changedFields.length) {
      parts.push(
        "<p><strong>Screenshot sync:</strong> Updated " +
          escapeHtml(syncResult.changedFields.map(summarizeFieldName).join(", ")) +
          " from the attached screenshot" +
          (syncResult.changedFields.length > 1 ? "s" : "") +
          ".</p>"
      );
    }

    if (syncResult.summary.length) {
      parts.push(
        "<p><strong>Visible facts:</strong> " +
          escapeHtml(syncResult.summary.join(" · ")) +
          "</p>"
      );
    }

    if (syncResult.conflicts.length) {
      parts.push(
        "<p><strong>Screenshot conflicts:</strong> " +
          escapeHtml(syncResult.conflicts.join(" · ")) +
          "</p>"
      );
    }

    return parts.join("");
  }

  function applyLiveStateUpdate(liveAdvice) {
    var update = normalizeLiveStateUpdate(liveAdvice && liveAdvice.state_update);
    var summary = uniqStrings(lineItems(liveAdvice && liveAdvice.state_update_summary));
    var conflicts = uniqStrings(lineItems(liveAdvice && liveAdvice.state_conflicts));
    var current;
    var next;
    var changedFields = [];

    if (!update && !summary.length && !conflicts.length) {
      return null;
    }

    current = getFormState();
    next = Object.assign({}, current);

    function applyValue(fieldName, nextValue) {
      var currentValue = next[fieldName];
      var normalizedCurrent;
      var normalizedNext;

      if (Array.isArray(nextValue)) {
        normalizedCurrent = lineItems(currentValue).join("\n");
        normalizedNext = nextValue.join("\n");
      } else {
        normalizedCurrent = String(currentValue == null ? "" : currentValue).trim();
        normalizedNext = String(nextValue == null ? "" : nextValue).trim();
      }

      if (normalizedCurrent === normalizedNext) {
        return;
      }

      next[fieldName] = Array.isArray(nextValue) ? nextValue.join("\n") : nextValue;
      changedFields.push(fieldName);
    }

    if (update) {
      Object.keys(update).forEach(function (fieldName) {
        applyValue(fieldName, update[fieldName]);
      });
    }

    if (changedFields.length) {
      setFormState(next);
      persistRunState();
    }

    return {
      changedFields: changedFields,
      summary: summary,
      conflicts: conflicts,
    };
  }

  function setFormState(state) {
    var hydrated = engine.hydrateState(state, knowledge);
    var rawHpCurrent =
      state && state.hpCurrent !== undefined && state.hpCurrent !== null
        ? String(state.hpCurrent).trim()
        : "";
    elements.character.value = hydrated.character;
    elements.nextDecision.value = hydrated.nextDecision;
    elements.act.value = String(hydrated.act);
    elements.floor.value = String(hydrated.floor);
    elements.gold.value = String(hydrated.gold);
    elements.hpCurrent.value = rawHpCurrent ? String(hydrated.hpCurrent) : "";
    elements.hpMax.value = String(hydrated.hpMax);
    elements.boss.value = hydrated.boss;
    tagFields.choiceOptions.setValue(hydrated.choiceOptions, true);
    tagFields.deck.setValue(hydrated.deck, true);
    tagFields.relics.setValue(hydrated.relics, true);
    tagFields.potions.setValue(hydrated.potions, true);
    elements.mapBranches.value = hydrated.mapBranches;
    elements.notes.value = hydrated.notes;
    elements.question.value = String(state.question || "");
    renderChoiceOptionsHint();
    refreshTagFieldSuggestions();
  }

  function persistRunState() {
    saveJson(storageKeys.runState, getFormState());
  }

  function validateRunState() {
    return elements.runForm.reportValidity();
  }

  function renderScreenshots() {
    if (!appState.screenshots.length) {
      elements.screenshotList.innerHTML =
        '<div class="search-empty">No screenshots attached yet.</div>';
      elements.screenshotClear.disabled = true;
      return;
    }

    elements.screenshotList.innerHTML = appState.screenshots
      .map(function (shot) {
        return (
          '<article class="screenshot-card">' +
          '<img class="screenshot-thumb" src="' +
          escapeHtml(shot.dataUrl) +
          '" alt="' +
          escapeHtml(shot.name) +
          '" loading="lazy" />' +
          '<div class="screenshot-meta">' +
          "<strong>" +
          escapeHtml(shot.name) +
          "</strong>" +
          "<span>" +
          escapeHtml(shot.width + "×" + shot.height + " · " + formatBytes(shot.bytes)) +
          "</span>" +
          "<span>" +
          escapeHtml(shot.source === "paste" ? "Pasted screenshot" : "Picked image") +
          "</span>" +
          "</div>" +
          '<button class="ghost screenshot-remove" type="button" data-shot-id="' +
          escapeHtml(shot.id) +
          '"' +
          (appState.isBusy ? " disabled" : "") +
          ">Remove</button>" +
          "</article>"
        );
      })
      .join("");

    Array.from(elements.screenshotList.querySelectorAll(".screenshot-remove")).forEach(function (button) {
      button.addEventListener("click", function () {
        if (appState.isBusy) {
          return;
        }

        appState.screenshots = appState.screenshots.filter(function (shot) {
          return shot.id !== button.getAttribute("data-shot-id");
        });
        renderScreenshots();
      });
    });

    elements.screenshotClear.disabled = appState.isBusy;
  }

  function renderLiveTrace() {
    if (!elements.liveTraceStatus || !elements.liveTraceLog) {
      return;
    }

    elements.liveTraceStatus.textContent = appState.liveTraceStatus || "Idle";
    elements.liveTraceLog.textContent = appState.liveTraceText || "No Codex run yet.";
    elements.liveTraceLog.scrollTop = elements.liveTraceLog.scrollHeight;
  }

  function setLiveTraceStatus(status) {
    appState.liveTraceStatus = status || "Idle";
    renderLiveTrace();
  }

  function resetLiveTrace(message) {
    appState.liveTraceStatus = "Idle";
    appState.liveTraceText = message || "No Codex run yet.";
    renderLiveTrace();
  }

  function appendLiveTrace(source, text) {
    var prefix = source ? "[" + source + "] " : "";
    var next = prefix + String(text || "");

    if (!next) {
      return;
    }

    if (!/\n$/.test(next)) {
      next += "\n";
    }

    appState.liveTraceText = (appState.liveTraceText || "") + next;
    if (appState.liveTraceText.length > 24_000) {
      appState.liveTraceText = "…\n" + appState.liveTraceText.slice(appState.liveTraceText.length - 22_000);
    }
    renderLiveTrace();
  }

  function clearScreenshots(options) {
    var settings = options || {};

    elements.screenshotInput.value = "";
    if (!appState.screenshots.length) {
      renderScreenshots();
      return;
    }

    appState.screenshots = [];
    renderScreenshots();

    if (!settings.silent) {
      addMessage("system", "Screenshots cleared", "<p>Removed all attached screenshots.</p>");
    }
  }

  function extractImageFiles(dataTransfer) {
    if (!dataTransfer) {
      return [];
    }

    if (dataTransfer.items) {
      return Array.from(dataTransfer.items)
        .filter(function (item) {
          return item.kind === "file" && /^image\//i.test(item.type || "");
        })
        .map(function (item) {
          return item.getAsFile();
        })
        .filter(Boolean);
    }

    return Array.from(dataTransfer.files || []).filter(function (file) {
      return /^image\//i.test(file.type || "");
    });
  }

  async function buildScreenshotRecord(file, source) {
    var normalized = await normalizeScreenshotDataUrl(await readFileAsDataUrl(file));
    var index;

    screenshotSerial += 1;
    index = screenshotSerial;
    return {
      id: "shot-" + index,
      name: makeScreenshotName(file, index),
      mimeType: normalized.mimeType,
      width: normalized.width,
      height: normalized.height,
      bytes: normalized.bytes,
      dataUrl: normalized.dataUrl,
      source: source || "picker",
    };
  }

  async function addScreenshots(files, source) {
    var nextFiles = Array.from(files || []).filter(function (file) {
      return file && /^image\//i.test(file.type || "");
    });
    var capacity = Math.max(0, MAX_SCREENSHOTS - appState.screenshots.length);
    var prepared = [];
    var index;

    if (appState.isBusy || !nextFiles.length) {
      return;
    }

    if (!capacity) {
      addMessage(
        "system",
        "Screenshot limit reached",
        "<p>Remove an existing screenshot before attaching another one.</p>"
      );
      return;
    }

    if (nextFiles.length > capacity) {
      addMessage(
        "system",
        "Screenshot limit reached",
        "<p>Kept the first " +
          escapeHtml(String(capacity)) +
          " image(s). Remove one if you want to swap in another screenshot.</p>"
      );
      nextFiles = nextFiles.slice(0, capacity);
    }

    for (index = 0; index < nextFiles.length; index += 1) {
      try {
        prepared.push(await buildScreenshotRecord(nextFiles[index], source));
      } catch (error) {
        addMessage(
          "system",
          "Screenshot skipped",
          "<p>" + escapeHtml(error.message) + "</p>"
        );
      }
    }

    if (!prepared.length) {
      return;
    }

    appState.screenshots = appState.screenshots.concat(prepared);
    elements.screenshotInput.value = "";
    renderScreenshots();
  }

  function addMessage(role, heading, html, meta) {
    var wrapper = document.createElement("article");
    wrapper.className = "chat-message " + role;

    var timestamp = new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
    wrapper.innerHTML =
      '<div class="chat-meta">' +
      '<span class="chat-role">' +
      escapeHtml(role) +
      "</span>" +
      "<span class=\"muted\">" +
      escapeHtml(meta || timestamp) +
      "</span>" +
      "</div>" +
      '<div class="chat-content">' +
      (heading ? "<h3>" + escapeHtml(heading) + "</h3>" : "") +
      html +
      "</div>";

    elements.chatLog.prepend(wrapper);
  }

  function renderIntro() {
    elements.chatLog.innerHTML = "";
    addMessage(
      "system",
      "How to use this",
      "<p>Fill in your current run state on the left, then ask for a card pick, route, rest-site choice, or overall plan.</p>" +
        "<p><strong>Current HP starts blank on purpose</strong> so you can fill it manually or let a screenshot sync update it.</p>" +
        "<p>Cards, relics, potions, and options now autocomplete as tag chips. Press <strong>Enter</strong> to commit a pick.</p>" +
        "<p>The <strong>Boss / threat</strong> box now autocompletes against the synced Spire Codex monster and encounter database.</p>" +
        "<p>The <strong>Choices + screenshots</strong> block is the fast path: type the options, paste a screenshot, or do both before you analyze.</p>" +
        "<p>The KB is intentionally inspectable: the <strong>Reasoning</strong> tab shows the KB-first evidence flow, the <strong>KB atoms</strong> tab shows the hand-editable strategy notes, and the <strong>Patch desk</strong> tab tracks refresh status.</p>",
      "spire codex sync"
    );
  }

  function renderPlanMemory(packet) {
    var context = packet.context;
    var metrics = context.metrics;
    var tags = Array.from(context.tags).slice(0, 8);
    var priorityItems = context.plan.priorities
      .map(function (item) {
        return "<li>" + escapeHtml(item) + "</li>";
      })
      .join("");
    var metricCards = [
      { label: "Frontload", value: metrics.frontload },
      { label: "Block", value: metrics.block },
      { label: "AoE", value: metrics.aoe },
    ]
      .map(function (item) {
        return (
          '<div class="metric"><span>' +
          escapeHtml(item.label) +
          "</span><strong>" +
          escapeHtml(String(item.value)) +
          "</strong></div>"
        );
      })
      .join("");
    var tagRow = tags
      .map(function (tag) {
        return '<span class="pill">' + escapeHtml(engine.titleCase(tag)) + "</span>";
      })
      .join("");

    elements.planMemory.innerHTML =
      '<div class="plan-header">' +
      '<div><div class="plan-title">' +
      escapeHtml(context.plan.label) +
      "</div>" +
      '<div class="muted">Risk tolerance: ' +
      escapeHtml(context.plan.riskTolerance) +
      "</div></div>" +
      '<span class="status-pill active"><strong>' +
      escapeHtml(formatPercent(metrics.hpRatio)) +
      "</strong> HP band</span></div>" +
      '<div class="metric-grid">' +
      metricCards +
      "</div>" +
      '<div class="pill-row">' +
      tagRow +
      "</div>" +
      "<div><strong>Priorities</strong><ul>" +
      priorityItems +
      "</ul></div>";
  }

  function normalizeAdviceShape(advice, fallback) {
    var base = fallback || {};
    return {
      headline: advice && advice.headline ? advice.headline : base.headline,
      recommendation: advice && advice.recommendation ? advice.recommendation : base.recommendation,
      why: Array.isArray(advice && advice.why) ? advice.why : base.why || [],
      whatChanges: Array.isArray(advice && advice.whatChanges)
        ? advice.whatChanges
        : Array.isArray(advice && advice.what_changes)
          ? advice.what_changes
          : base.whatChanges || [],
      fallback: Array.isArray(advice && advice.fallback) ? advice.fallback : base.fallback || [],
      alternatives: Array.isArray(advice && advice.alternatives) ? advice.alternatives : base.alternatives || [],
      followUpQuestion:
        (advice && advice.followUpQuestion) ||
        (advice && advice.follow_up_question) ||
        base.followUpQuestion ||
        "",
      confidence:
        typeof (advice && advice.confidence) === "number"
          ? advice.confidence
          : typeof base.confidence === "number"
            ? base.confidence
            : 0,
      teachingNote: (advice && advice.teachingNote) || (advice && advice.teaching_note) || "",
      groundingNotes: Array.isArray(advice && advice.groundingNotes)
        ? advice.groundingNotes
        : Array.isArray(advice && advice.grounding_notes)
          ? advice.grounding_notes
          : [],
      scoredChoices: Array.isArray(advice && advice.scoredChoices) ? advice.scoredChoices : base.scoredChoices || [],
    };
  }

  function renderAdviceHtml(packet, advice, extraLead) {
    advice = normalizeAdviceShape(advice, packet.advice);
    var retrieval = packet.retrieval;
    var support = retrieval.notes
      .slice(0, 3)
      .map(function (entry) {
        return '<span class="tag">' + escapeHtml(entry.note.title) + "</span>";
      })
      .join("");
    var alternatives = advice.alternatives.length
      ? "<p><strong>Alternatives:</strong> " + escapeHtml(advice.alternatives.join(" · ")) + "</p>"
      : "";
    var followUp = advice.followUpQuestion
      ? "<p><strong>Follow-up:</strong> " + escapeHtml(advice.followUpQuestion) + "</p>"
      : "";
    var teachingNote = advice.teachingNote
      ? "<p><strong>Teaching note:</strong> " + escapeHtml(advice.teachingNote) + "</p>"
      : "";
    var groundingNotes = advice.groundingNotes.length
      ? "<p><strong>Grounding:</strong> " + escapeHtml(advice.groundingNotes.join(" · ")) + "</p>"
      : "";

    return (
      (extraLead || "") +
      "<p><strong>Best move now:</strong> " +
      escapeHtml(advice.recommendation) +
      "</p>" +
      "<p><strong>Why:</strong></p><ul>" +
      advice.why
        .map(function (item) {
          return "<li>" + escapeHtml(item) + "</li>";
        })
        .join("") +
      "</ul>" +
      (advice.whatChanges.length
        ? "<p><strong>What would change the answer:</strong></p><ul>" +
          advice.whatChanges
            .map(function (item) {
              return "<li>" + escapeHtml(item) + "</li>";
            })
            .join("") +
          "</ul>"
        : "") +
      (advice.fallback.length
        ? "<p><strong>Fallback:</strong></p><ul>" +
          advice.fallback
            .map(function (item) {
              return "<li>" + escapeHtml(item) + "</li>";
            })
            .join("") +
          "</ul>"
        : "") +
      alternatives +
      teachingNote +
      groundingNotes +
      (support ? '<div class="tag-list"><strong>Supporting rules:</strong> ' + support + "</div>" : "") +
      followUp
    );
  }

  function renderReasoning(packet) {
    var context = packet.context;
    var retrieval = packet.retrieval;
    var advice = normalizeAdviceShape(packet.advice, packet.advice);
    var packetJson = JSON.stringify(packet.promptPacket, null, 2);
    var screenshots = (packet.promptPacket && packet.promptPacket.screenshots) || [];
    var evidenceBundles = (packet.promptPacket && packet.promptPacket.evidenceBundles) || {};
    var solverTrace = (packet.promptPacket && packet.promptPacket.solverTrace) || [];
    var choiceScores = advice.scoredChoices.length
      ? advice.scoredChoices
          .map(function (entry) {
            return (
              '<span class="pill"><strong>' +
              escapeHtml(entry.name) +
              "</strong> " +
              escapeHtml(entry.score.toFixed(1)) +
              "</span>"
            );
          })
          .join("")
      : '<span class="muted">No explicit scored choices for this intent.</span>';
    var noteCards = retrieval.notes.length
      ? retrieval.notes
          .map(function (entry) {
            return (
              '<div class="reasoning-card"><h3>' +
              escapeHtml(entry.note.title) +
              "</h3>" +
              '<div class="note-meta"><span class="status-pill ' +
              escapeHtml(entry.note.status) +
              '">' +
              escapeHtml(entry.note.status.replace("_", " ")) +
              "</span>" +
              '<span class="pill">' +
              escapeHtml(entry.note.type) +
              "</span>" +
              '<span class="pill">score ' +
              escapeHtml(entry.score.toFixed(2)) +
              "</span></div>" +
              "<p>" +
              escapeHtml(entry.note.recommendation) +
              "</p>" +
              '<p class="muted">' +
              escapeHtml(entry.note.rationale) +
              "</p></div>"
            );
          })
          .join("")
      : '<div class="reasoning-card"><p class="muted">No KB rules matched strongly. The coach is leaning on generic heuristics.</p></div>';
    var liveAdviceCard = appState.lastLiveAdvice
      ? '<div class="reasoning-card"><h3>Codex run</h3><p><strong>Model:</strong> ' +
        escapeHtml(appState.lastLiveAdvice.model || "Configured model") +
        "</p>" +
        (appState.lastLiveAdvice.screenshotSync && appState.lastLiveAdvice.screenshotSync.changedFields.length
          ? "<p><strong>Screenshot sync:</strong> Updated " +
            escapeHtml(
              appState.lastLiveAdvice.screenshotSync.changedFields
                .map(summarizeFieldName)
                .join(", ")
            ) +
            ".</p>"
          : "") +
        (appState.lastLiveAdvice.screenshotSync && appState.lastLiveAdvice.screenshotSync.conflicts.length
          ? "<p><strong>Conflicts:</strong> " +
            escapeHtml(appState.lastLiveAdvice.screenshotSync.conflicts.join(" · ")) +
            "</p>"
          : "") +
        (appState.lastLiveAdvice.usage
          ? "<p><strong>Usage:</strong> " +
            escapeHtml(
              (appState.lastLiveAdvice.usage.input_tokens || 0) +
                " input · " +
                (appState.lastLiveAdvice.usage.output_tokens || 0) +
                " output"
            ) +
            "</p>"
          : "") +
        (appState.lastLiveAdvice.responseId
          ? "<p><strong>Response ID:</strong> " + escapeHtml(appState.lastLiveAdvice.responseId) + "</p>"
          : "") +
        "</div>"
      : "";
    var screenshotCard = screenshots.length
      ? '<div class="reasoning-card"><h3>Attached screenshots</h3><div class="choice-list">' +
        screenshots
          .map(function (shot) {
            return (
              '<span class="pill"><strong>' +
              escapeHtml(shot.name) +
              "</strong> " +
              escapeHtml(shot.width + "×" + shot.height) +
              "</span>"
            );
          })
          .join("") +
        "</div></div>"
      : "";
    var evidenceCard = '<div class="reasoning-card"><h3>KB-first evidence</h3>' +
      (evidenceBundles.character
        ? "<p><strong>Character:</strong> " +
          escapeHtml(evidenceBundles.character.name + " · " + evidenceBundles.character.summary) +
          "</p>"
        : "") +
      (evidenceBundles.threats && evidenceBundles.threats.length
        ? "<p><strong>Threats:</strong> " +
          escapeHtml(
            evidenceBundles.threats
              .map(function (threat) {
                return threat.name + (threat.roomType ? " (" + threat.roomType + ")" : "");
              })
              .join(" · ")
          ) +
          "</p>"
        : '<p class="muted">No threat facts were gathered for this query.</p>') +
      (evidenceBundles.deckCards && evidenceBundles.deckCards.length
        ? "<p><strong>Deck facts:</strong> " +
          escapeHtml(
            evidenceBundles.deckCards
              .slice(0, 6)
              .map(function (card) {
                return card.name;
              })
              .join(" · ")
          ) +
          "</p>"
        : "") +
      (evidenceBundles.relics && evidenceBundles.relics.length
        ? "<p><strong>Relics:</strong> " +
          escapeHtml(
            evidenceBundles.relics
              .slice(0, 4)
              .map(function (relic) {
                return relic.name;
              })
              .join(" · ")
          ) +
          "</p>"
        : "") +
      (evidenceBundles.potions && evidenceBundles.potions.length
        ? "<p><strong>Potions:</strong> " +
          escapeHtml(
            evidenceBundles.potions
              .slice(0, 4)
              .map(function (potion) {
                return potion.name;
              })
              .join(" · ")
          ) +
          "</p>"
        : "") +
      (evidenceBundles.offeredChoices && evidenceBundles.offeredChoices.length
        ? "<p><strong>Choices:</strong> " +
          escapeHtml(
            evidenceBundles.offeredChoices
              .map(function (choice) {
                return choice.name;
              })
              .join(" · ")
          ) +
          "</p>"
        : "") +
      "</div>";
    var solverTraceCard = '<div class="reasoning-card"><h3>Agentic flow</h3>' +
      (solverTrace.length
        ? "<ol>" +
          solverTrace
            .map(function (step) {
              return (
                "<li><strong>" +
                escapeHtml(step.step) +
                ":</strong> " +
                escapeHtml(JSON.stringify(step.result)) +
                "</li>"
              );
            })
            .join("") +
          "</ol>"
        : '<p class="muted">No solver trace available.</p>') +
      "</div>";

    elements.reasoningPanel.innerHTML =
      '<div class="knowledge-summary"><p><strong>State summary:</strong> ' +
      escapeHtml(packet.promptPacket.stateSummary) +
      "</p>" +
      '<div class="tag-list">' +
      Array.from(context.tags)
        .slice(0, 12)
        .map(function (tag) {
          return '<span class="tag">' + escapeHtml(engine.titleCase(tag)) + "</span>";
        })
        .join("") +
      "</div></div>" +
      '<div class="reasoning-card"><h3>Choice scores</h3><div class="choice-list">' +
      choiceScores +
      "</div></div>" +
      screenshotCard +
      evidenceCard +
      solverTraceCard +
      liveAdviceCard +
      noteCards +
      '<div class="reasoning-card"><h3>Retrieved mechanics</h3>' +
      (retrieval.mechanics.length
        ? "<ul>" +
          retrieval.mechanics
            .map(function (mechanic) {
              return (
                "<li><strong>" +
                escapeHtml(mechanic.name) +
                ":</strong> " +
                escapeHtml(mechanic.summary) +
                "</li>"
              );
            })
            .join("") +
          "</ul>"
        : '<p class="muted">No mechanics were especially load-bearing for this answer.</p>') +
      "</div>" +
      (appState.showReasoning
        ? '<div class="reasoning-card"><h3>Prompt packet</h3><pre>' +
          escapeHtml(packetJson) +
          "</pre></div>"
        : '<div class="reasoning-card"><h3>Prompt packet hidden</h3><p class="muted">Use “Show reasoning inputs” to inspect the exact context bundle that would be sent to Codex.</p></div>');
  }

  function mergedNoteStatus(note) {
    return appState.noteStatuses[note.id] || note.status || "active";
  }

  function renderKnowledgePanel() {
    var search = elements.atomSearch.value.trim().toLowerCase();
    var characterFilter = elements.atomFilterCharacter.value;
    var typeFilter = elements.atomFilterType.value;

    var summary =
      '<div class="knowledge-summary"><p><strong>Knowledge atoms:</strong> ' +
      knowledge.notes.length +
      " notes · " +
      knowledge.mechanics.length +
      " mechanics · " +
      knowledge.cards.length +
      " cards · " +
      (knowledge.threats || []).length +
      " threats</p>" +
      '<p class="muted">The fact layer is a synced Spire Codex snapshot. The editable layer here is the smaller local strategy overlay that ranks and explains decisions.</p></div>';

    var cards = knowledge.notes
      .filter(function (note) {
        var haystack = [
          note.title,
          note.type,
          note.recommendation,
          note.rationale,
          note.character,
        ]
          .join(" ")
          .toLowerCase();
        var matchesSearch = !search || haystack.indexOf(search) >= 0;
        var matchesCharacter = characterFilter === "all" || note.character === characterFilter || note.character === "any";
        var matchesType = typeFilter === "all" || note.type === typeFilter;
        return matchesSearch && matchesCharacter && matchesType;
      })
      .map(function (note) {
        var status = mergedNoteStatus(note);
        var sourceLinks = note.sources
          .map(function (source) {
            return (
              '<a href="' +
              escapeHtml(source.href) +
              '" target="_blank" rel="noreferrer">' +
              escapeHtml(source.label) +
              "</a>"
            );
          })
          .join("");

        return (
          '<article class="note-card">' +
          "<h3>" +
          escapeHtml(note.title) +
          "</h3>" +
          '<div class="note-meta">' +
          '<span class="status-pill ' +
          escapeHtml(status) +
          '">' +
          escapeHtml(status.replace("_", " ")) +
          "</span>" +
          '<span class="pill">' +
          escapeHtml(engine.titleCase(note.type)) +
          "</span>" +
          '<span class="pill">' +
          escapeHtml(note.character === "any" ? "All characters" : engine.titleCase(note.character)) +
          "</span>" +
          "</div>" +
          "<p><strong>Recommendation:</strong> " +
          escapeHtml(note.recommendation) +
          "</p>" +
          "<p><strong>Why:</strong> " +
          escapeHtml(note.rationale) +
          "</p>" +
          "<p><strong>Exceptions:</strong> " +
          escapeHtml(note.exceptions) +
          "</p>" +
          '<div class="source-links">' +
          sourceLinks +
          "</div>" +
          "</article>"
        );
      })
      .join("");

    elements.knowledgePanel.innerHTML = summary + (cards || '<div class="search-empty">No notes match the current filter.</div>');
  }

  function cycleStatus(current) {
    var order = ["active", "needs_review", "deprecated"];
    var index = order.indexOf(current);
    return order[(index + 1) % order.length];
  }

  function renderPatchPanel() {
    var counts = knowledge.notes.reduce(
      function (accumulator, note) {
        var status = mergedNoteStatus(note);
        accumulator[status] = (accumulator[status] || 0) + 1;
        return accumulator;
      },
      {
        active: 0,
        needs_review: 0,
        deprecated: 0,
      }
    );
    var noteRows = knowledge.notes
      .map(function (note) {
        var status = mergedNoteStatus(note);
        return (
          '<article class="patch-card">' +
          "<h3>" +
          escapeHtml(note.title) +
          "</h3>" +
          '<div class="patch-meta">' +
          '<span class="status-pill ' +
          escapeHtml(status) +
          '">' +
          escapeHtml(status.replace("_", " ")) +
          "</span>" +
          '<span class="pill">' +
          escapeHtml(note.patch) +
          "</span>" +
          '<span class="pill">' +
          escapeHtml(engine.titleCase(note.type)) +
          "</span></div>" +
          "<p>" +
          escapeHtml(note.recommendation) +
          "</p>" +
          '<button class="secondary patch-status-button" data-note-id="' +
          escapeHtml(note.id) +
          '" type="button">Cycle status</button></article>'
        );
      })
      .join("");

    elements.patchPanel.innerHTML =
      '<div class="patch-card"><h3>Refresh workflow</h3>' +
      "<p>1. Run <code>node scripts/sync-spire-codex.mjs</code> to refresh the ground-truth data files in <code>data/spire-codex/</code>.</p>" +
      "<p>2. Review or edit the strategy overlay in <code>data/strategy/</code>, then mark volatile notes as <strong>needs review</strong>.</p>" +
      "<p>3. Re-run sample scenarios and inspect the solver trace before shipping a new snapshot.</p>" +
      '<div class="tag-list">' +
      '<span class="status-pill active"><strong>' +
      escapeHtml(String(counts.active)) +
      "</strong> active</span>" +
      '<span class="status-pill needs_review"><strong>' +
      escapeHtml(String(counts.needs_review)) +
      "</strong> needs review</span>" +
      '<span class="status-pill deprecated"><strong>' +
      escapeHtml(String(counts.deprecated)) +
      "</strong> deprecated</span>" +
      "</div></div>" +
      '<div class="patch-card"><h3>Patch journal</h3>' +
      '<label for="patch-journal">Notes</label>' +
      '<textarea id="patch-journal" rows="5" placeholder="What changed in the last manual refresh?">' +
      escapeHtml(appState.patchJournal) +
      "</textarea>" +
      '<div class="utility-actions"><button class="secondary" id="save-patch-journal" type="button">Save journal</button>' +
      '<button class="ghost" id="export-note-statuses" type="button">Export note states</button></div></div>' +
      noteRows;

    Array.from(elements.patchPanel.querySelectorAll(".patch-status-button")).forEach(function (button) {
      button.addEventListener("click", function () {
        var noteId = button.getAttribute("data-note-id");
        var current = appState.noteStatuses[noteId] || knowledge.notes.find(function (note) {
          return note.id === noteId;
        }).status;
        appState.noteStatuses[noteId] = cycleStatus(current);
        saveJson(storageKeys.noteStatuses, appState.noteStatuses);
        renderKnowledgePanel();
        renderPatchPanel();
        if (appState.lastPacket) {
          renderReasoning(appState.lastPacket);
        }
      });
    });

    var savePatchJournalButton = document.getElementById("save-patch-journal");
    var patchJournalInput = document.getElementById("patch-journal");
    var exportStatusesButton = document.getElementById("export-note-statuses");

    savePatchJournalButton.addEventListener("click", function () {
      appState.patchJournal = patchJournalInput.value;
      localStorage.setItem(storageKeys.patchJournal, appState.patchJournal);
      addMessage("system", "Patch journal saved", "<p>Manual refresh notes were saved locally in this browser.</p>");
    });

    exportStatusesButton.addEventListener("click", function () {
      downloadJson("spiremind-note-statuses.json", {
        snapshot: knowledge.meta.patch,
        patchJournal: appState.patchJournal,
        noteStatuses: appState.noteStatuses,
      });
    });
  }

  function updateConfidenceBadge(confidence) {
    var label = "Confidence " + formatPercent(confidence || 0);
    elements.confidenceBadge.textContent = label;
  }

  function buildUserSummaryHtml(packet) {
    var screenshots = (packet.promptPacket && packet.promptPacket.screenshots) || [];
    var parts = ["<p>" + escapeHtml(packet.promptPacket.stateSummary) + "</p>"];
    if (packet.promptPacket.userQuestion) {
      parts.push("<p><strong>Ask:</strong> " + escapeHtml(packet.promptPacket.userQuestion) + "</p>");
    }
    if (screenshots.length) {
      parts.push(
        "<p><strong>Screenshots:</strong> " +
          escapeHtml(
            screenshots
              .map(function (shot) {
                return shot.name;
              })
              .join(" · ")
          ) +
          "</p>"
      );
    }
    if (packet.promptPacket.challengeAnswers && packet.promptPacket.challengeAnswers.length) {
      parts.push(
        "<p><strong>Challenge answers:</strong> " +
          escapeHtml(packet.promptPacket.challengeAnswers.join(" · ")) +
          "</p>"
      );
    }
    return parts.join("");
  }

  async function refreshApiHealth() {
    if (!isHttpMode()) {
      syncLiveStatus();
      return;
    }

    try {
      var response = await fetch("/api/health", {
        headers: {
          Accept: "application/json",
        },
      });
      var data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Proxy unavailable");
      }
      appState.apiHealth = data;
    } catch (error) {
      appState.apiHealth = {
        configured: false,
        provider: "codex",
        model: "",
        reasoningEffort: "",
        error: error.message,
      };
    }

    syncLiveStatus();
  }

  async function requestLiveAdvice(packet, onEvent) {
    var response = await fetch("/api/advice", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/x-ndjson, application/json",
      },
      body: JSON.stringify({
        promptPacket: packet.promptPacket,
        screenshots: appState.screenshots.map(function (shot) {
          return {
            name: shot.name,
            mimeType: shot.mimeType,
            width: shot.width,
            height: shot.height,
            dataUrl: shot.dataUrl,
          };
        }),
      }),
    });
    var contentType = String(response.headers.get("content-type") || "").toLowerCase();
    var reader;
    var decoder;
    var buffer = "";
    var finalData = null;
    var streamError = "";

    if (!response.ok) {
      var errorData = await response.json().catch(function () {
        return {};
      });
      throw new Error(errorData.error || "Codex request failed");
    }

    if (contentType.indexOf("application/x-ndjson") === -1) {
      return response.json();
    }

    if (!response.body || !response.body.getReader) {
      throw new Error("Streaming is not available in this browser");
    }

    reader = response.body.getReader();
    decoder = new TextDecoder();

    function emitEvent(event) {
      if (typeof onEvent === "function") {
        onEvent(event);
      }
    }

    function consumeLine(line) {
      var event;

      if (!line.trim()) {
        return;
      }

      try {
        event = JSON.parse(line);
      } catch (error) {
        emitEvent({
          type: "progress",
          source: "server",
          text: line,
        });
        return;
      }

      emitEvent(event);

      if (event.type === "final") {
        finalData = event.data || null;
      } else if (event.type === "error") {
        streamError = event.error || "Codex request failed";
      }
    }

    while (true) {
      var readResult = await reader.read();
      if (readResult.done) {
        break;
      }

      buffer += decoder.decode(readResult.value, { stream: true });
      buffer.split("\n").slice(0, -1).forEach(consumeLine);
      buffer = buffer.slice(buffer.lastIndexOf("\n") + 1);
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      consumeLine(buffer);
    }

    if (streamError) {
      throw new Error(streamError);
    }

    if (!finalData) {
      throw new Error("Codex stream ended without a final answer");
    }

    return finalData;
  }

  function shouldUseLiveModel() {
    return appState.liveMode && isHttpMode() && appState.apiHealth.configured;
  }

  async function analyze(intent, challengeAnswers) {
    if (appState.isBusy) {
      return;
    }

    flushTagFieldDrafts(true);
    if (!validateRunState()) {
      return;
    }

    persistRunState();
    var state = getFormState();
    var packet = engine.createAdvisorPacket(state, knowledge, {
      intent: intent || state.nextDecision,
      challengeAnswers: challengeAnswers || [],
      noteStatuses: appState.noteStatuses,
      question: state.question,
    });
    packet.promptPacket.screenshots = getScreenshotSummaries();

    appState.lastPacket = packet;
    appState.lastLiveAdvice = null;
    renderPlanMemory(packet);
    renderReasoning(packet);
    updateConfidenceBadge(packet.advice.confidence);

    addMessage(
      "user",
      intentLabel(packet.context.intent),
      buildUserSummaryHtml(packet),
      "current run"
    );

    var renderedAdvice = normalizeAdviceShape(packet.advice, packet.advice);
    var lead = "";
    var meta = "local heuristic";

    if (shouldUseLiveModel()) {
      resetLiveTrace("Waiting to start Codex…\n");
      setLiveTraceStatus("Preparing");
    } else {
      resetLiveTrace("Codex trace appears here when live advice is enabled.\n");
    }

    setBusy(true);

    if (shouldUseLiveModel()) {
      setLiveStatus("connected", "Codex running…");
      try {
        var liveResponse = await requestLiveAdvice(packet, function (event) {
          if (!event || !event.type) {
            return;
          }

          if (event.type === "status") {
            setLiveTraceStatus(event.message || "Running");
            appendLiveTrace("status", "[" + (event.phase || "status") + "] " + (event.message || ""));
            return;
          }

          if (event.type === "progress") {
            appendLiveTrace(event.source || "codex", event.text || "");
            return;
          }

          if (event.type === "error") {
            setLiveTraceStatus("Error");
            appendLiveTrace("error", event.error || "Codex failed");
            return;
          }

          if (event.type === "final") {
            setLiveTraceStatus("Done");
            appendLiveTrace("status", "[done] Final advice received.");
          }
        });
        appState.lastLiveAdvice = liveResponse;
        appState.lastLiveAdvice.screenshotSync = applyLiveStateUpdate(liveResponse.advice || {});
        if (appState.lastLiveAdvice.screenshotSync) {
          if (appState.lastLiveAdvice.screenshotSync.changedFields.length) {
            appendLiveTrace(
              "sync",
              "Updated fields from screenshot: " +
                appState.lastLiveAdvice.screenshotSync.changedFields
                  .map(summarizeFieldName)
                  .join(", ")
            );
          }
          if (appState.lastLiveAdvice.screenshotSync.conflicts.length) {
            appendLiveTrace(
              "sync",
              "Visible conflicts: " + appState.lastLiveAdvice.screenshotSync.conflicts.join(" · ")
            );
          }
          lead += buildScreenshotSyncLead(appState.lastLiveAdvice.screenshotSync);
        }
        renderedAdvice = normalizeAdviceShape(liveResponse.advice || {}, packet.advice);
        meta = (liveResponse.model || appState.apiHealth.model || "codex") + " live";
        updateConfidenceBadge(renderedAdvice.confidence);
      } catch (error) {
        setLiveTraceStatus("Error");
        appendLiveTrace("error", error.message);
        lead =
          "<p><strong>Codex unavailable:</strong> " +
          escapeHtml(error.message) +
          ". Using the local grounded heuristic answer instead.</p>";
        meta = "local fallback";
      }
    } else if (appState.liveMode && !isHttpMode()) {
      lead =
        "<p><strong>Codex unavailable:</strong> Open the app via <code>node server.js</code> instead of <code>file://</code> so the browser can reach the local proxy.</p>";
      meta = "local fallback";
    } else if (appState.liveMode && !appState.apiHealth.configured) {
      lead =
        "<p><strong>Codex unavailable:</strong> Start the local proxy in a terminal where the <code>codex</code> CLI is installed and authenticated.</p>";
      meta = "local fallback";
    }

    if (appState.screenshots.length && !shouldUseLiveModel()) {
      lead +=
        "<p><strong>Screenshot note:</strong> Attached screenshots are only visible to the live Codex run. The local fallback answer below cannot read them.</p>";
    }

    renderReasoning(packet);
    syncLiveStatus();
    setBusy(false);

    addMessage(
      "assistant",
      renderedAdvice.headline,
      renderAdviceHtml(packet, renderedAdvice, lead),
      meta
    );
  }

  function openChallengeMode() {
    flushTagFieldDrafts(true);
    if (!validateRunState()) {
      return;
    }

    persistRunState();
    var state = getFormState();
    var packet = engine.createAdvisorPacket(state, knowledge, {
      intent: state.nextDecision,
      noteStatuses: appState.noteStatuses,
    });

    appState.challengeQuestions = packet.challengeQuestions;
    if (!appState.challengeQuestions.length) {
      appState.challengeQuestions = ["What assumption are you making that might be wrong?"];
    }

    elements.challengeQuestions.innerHTML = appState.challengeQuestions
      .map(function (question, index) {
        return (
          '<div class="challenge-question"><label>' +
          "Question " +
          (index + 1) +
          '<textarea class="challenge-input" rows="2" data-index="' +
          escapeHtml(String(index)) +
          '" placeholder="' +
          escapeHtml(question) +
          '"></textarea></label><p class="muted">' +
          escapeHtml(question) +
          "</p></div>"
        );
      })
      .join("");
    elements.challengePanel.classList.remove("hidden");
    addMessage(
      "system",
      "Challenge mode armed",
      "<p>Answer the questions in the left panel, then click <strong>Lock challenged advice</strong> to force the coach to defend its recommendation.</p>",
      "challenge"
    );
  }

  function submitChallenge() {
    var answers = Array.from(document.querySelectorAll(".challenge-input"))
      .map(function (input) {
        return input.value.trim();
      })
      .filter(Boolean);

    analyze(getFormState().nextDecision, answers);
    elements.challengePanel.classList.add("hidden");
  }

  function downloadJson(filename, payload) {
    var blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function copyPacket() {
    if (!appState.lastPacket) {
      addMessage("system", "Nothing to copy yet", "<p>Run an analysis first to generate a prompt packet.</p>");
      return;
    }

    var text = JSON.stringify(appState.lastPacket.promptPacket, null, 2);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        addMessage("system", "Prompt packet copied", "<p>The structured advisor packet is now on your clipboard.</p>");
      });
      return;
    }

    downloadJson("spiremind-prompt-packet.json", appState.lastPacket.promptPacket);
  }

  function exportRun() {
    flushTagFieldDrafts(true);
    downloadJson("spiremind-run.json", getFormState());
  }

  function resetRun() {
    var state = engine.defaultRunState(knowledge);
    state.hpCurrent = "";
    clearScreenshots({ silent: true });
    setFormState(state);
    persistRunState();
    appState.lastPacket = null;
    elements.challengePanel.classList.add("hidden");
    renderIntro();
    elements.planMemory.innerHTML =
      '<div class="search-empty">Run memory appears after the first analysis.</div>';
    elements.reasoningPanel.innerHTML =
      '<div class="reasoning-card"><p class="muted">Run an analysis to inspect the retrieved rules and prompt packet.</p></div>';
    updateConfidenceBadge(0);
    resetLiveTrace("No Codex run yet.\n");
    addMessage("system", "Run state reset", "<p>The form has been reset to a baseline run.</p>");
  }

  function setActiveTab(tabName) {
    elements.tabs.forEach(function (button) {
      button.classList.toggle("active", button.getAttribute("data-tab") === tabName);
    });
    elements.tabPanels.forEach(function (panel) {
      panel.classList.toggle("active", panel.id === tabName + "-tab");
    });
  }

  function toggleReasoning() {
    appState.showReasoning = !appState.showReasoning;
    localStorage.setItem(storageKeys.showReasoning, appState.showReasoning ? "1" : "0");
    elements.toggleReasoning.textContent = appState.showReasoning
      ? "Hide reasoning inputs"
      : "Show reasoning inputs";
    if (appState.lastPacket) {
      renderReasoning(appState.lastPacket);
    }
  }

  function toggleLiveModel() {
    appState.liveMode = !appState.liveMode;
    localStorage.setItem(storageKeys.liveMode, appState.liveMode ? "1" : "0");
    renderLiveModeToggle();
    syncLiveStatus();
    addMessage(
      "system",
      appState.liveMode ? "Codex live enabled" : "Codex live disabled",
      appState.liveMode
        ? "<p>New analyses will call the local <code>codex</code> CLI when the proxy is running.</p>"
        : "<p>New analyses will stay fully local and use only the deterministic coach.</p>"
    );
  }

  function loadSample() {
    var sampleId = elements.sampleRun.value;
    var sample = knowledge.sampleRuns.find(function (entry) {
      return entry.id === sampleId;
    });
    if (!sample) {
      return;
    }

    clearScreenshots({ silent: true });
    setFormState(sample.state);
    persistRunState();
    addMessage(
      "system",
      "Sample loaded",
      "<p>Loaded <strong>" + escapeHtml(sample.label) + "</strong>.</p>",
      "sample"
    );
    analyze(sample.state.nextDecision);
  }

  async function handleScreenshotInputChange() {
    await addScreenshots(elements.screenshotInput.files, "picker");
  }

  async function handleImagePaste(event) {
    var files = extractImageFiles(event.clipboardData || window.clipboardData);

    if (!files.length) {
      return;
    }

    event.preventDefault();
    await addScreenshots(files, "paste");
  }

  function bindEvents() {
    elements.loadSample.addEventListener("click", loadSample);
    elements.analyzeChoice.addEventListener("click", function () {
      analyze(elements.nextDecision.value);
    });
    elements.planButton.addEventListener("click", function () {
      analyze("current_plan");
    });
    elements.lookaheadButton.addEventListener("click", function () {
      analyze("lookahead");
    });
    elements.challengeButton.addEventListener("click", openChallengeMode);
    elements.submitChallenge.addEventListener("click", submitChallenge);
    elements.saveSnapshot.addEventListener("click", function () {
      flushTagFieldDrafts(true);
      persistRunState();
      addMessage(
        "system",
        "Snapshot saved",
        "<p>The current run state was saved locally in this browser.</p>"
      );
    });
    elements.exportRun.addEventListener("click", exportRun);
    elements.resetRun.addEventListener("click", resetRun);
    elements.copyPacket.addEventListener("click", copyPacket);
    elements.toggleReasoning.addEventListener("click", toggleReasoning);
    elements.toggleLiveModel.addEventListener("click", toggleLiveModel);
    elements.screenshotPick.addEventListener("click", openScreenshotPicker);
    elements.screenshotClear.addEventListener("click", function () {
      clearScreenshots();
    });
    elements.screenshotInput.addEventListener("change", function () {
      handleScreenshotInputChange().catch(function (error) {
        addMessage(
          "system",
          "Screenshot import failed",
          "<p>" + escapeHtml(error.message) + "</p>"
        );
      });
    });
    elements.screenshotDropzone.addEventListener("click", function () {
      openScreenshotPicker();
    });
    elements.screenshotDropzone.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") {
        return;
      }

      event.preventDefault();
      openScreenshotPicker();
    });
    elements.atomSearch.addEventListener("input", renderKnowledgePanel);
    elements.atomFilterCharacter.addEventListener("change", renderKnowledgePanel);
    elements.atomFilterType.addEventListener("change", renderKnowledgePanel);
    elements.character.addEventListener("change", refreshTagFieldSuggestions);
    elements.nextDecision.addEventListener("change", function () {
      refreshTagFieldSuggestions();
      renderChoiceOptionsHint();
    });

    elements.tabs.forEach(function (button) {
      button.addEventListener("click", function () {
        setActiveTab(button.getAttribute("data-tab"));
      });
    });

    [
      elements.character,
      elements.nextDecision,
      elements.act,
      elements.floor,
      elements.gold,
      elements.hpCurrent,
      elements.hpMax,
      elements.boss,
      elements.choiceOptions,
      elements.deck,
      elements.relics,
      elements.potions,
      elements.mapBranches,
      elements.notes,
      elements.question,
    ].forEach(function (input) {
      input.addEventListener("change", persistRunState);
      input.addEventListener("blur", persistRunState);
    });

    document.addEventListener("paste", function (event) {
      handleImagePaste(event).catch(function (error) {
        addMessage(
          "system",
          "Screenshot paste failed",
          "<p>" + escapeHtml(error.message) + "</p>"
        );
      });
    });
  }

  function boot() {
    var initialState;

    populateStaticOptions();
    setupTagFields();

    initialState = Object.assign({}, getPersistedRunState() || engine.defaultRunState(knowledge), {
      hpCurrent: "",
    });
    setFormState(initialState);
    elements.sampleRun.value = "";
    renderIntro();
    renderKnowledgePanel();
    renderPatchPanel();
    renderScreenshots();
    renderLiveTrace();
    elements.planMemory.innerHTML =
      '<div class="search-empty">Run memory appears after the first analysis.</div>';
    elements.reasoningPanel.innerHTML =
      '<div class="reasoning-card"><p class="muted">Run an analysis to inspect the retrieved rules and prompt packet.</p></div>';
    renderLiveModeToggle();
    elements.toggleReasoning.textContent = appState.showReasoning
      ? "Hide reasoning inputs"
      : "Show reasoning inputs";
    renderChoiceOptionsHint();
    bindEvents();
    syncLiveStatus();
    refreshApiHealth().finally(function () {
      elements.hpCurrent.focus();
    });
  }

  boot();
})();
