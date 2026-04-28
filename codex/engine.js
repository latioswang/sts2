(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.STS2_ENGINE = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }

  function uniq(values) {
    return Array.from(new Set(values.filter(Boolean)));
  }

  function normalizeName(value) {
    return String(value || "")
      .trim()
      .toLowerCase()
      .replace(/\+/g, "")
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
  }

  function titleCase(value) {
    return String(value || "")
      .split(/[_\s-]+/)
      .filter(Boolean)
      .map(function (word) {
        return word.charAt(0).toUpperCase() + word.slice(1);
      })
      .join(" ");
  }

  function asText(input) {
    if (Array.isArray(input)) {
      return input.join("\n");
    }

    return String(input || "");
  }

  function splitEntries(input) {
    return asText(input)
      .split(/\n+/)
      .map(function (value) {
        return value.trim();
      })
      .filter(Boolean);
  }

  function buildLookup(entries) {
    return (entries || []).reduce(function (accumulator, entry) {
      accumulator[normalizeName(entry.name)] = entry;
      return accumulator;
    }, {});
  }

  function parseTaggedEntry(raw, lookup) {
    var source = String(raw || "").trim();
    if (!source) {
      return null;
    }

    var match = source.match(/^(.*?)(?:\s*\[([^\]]+)\])?$/);
    var rawName = (match && match[1]) || source;
    var tags =
      (match && match[2]
        ? match[2]
            .split(",")
            .map(function (tag) {
              return normalizeName(tag);
            })
            .filter(Boolean)
        : []);
    var upgraded = /\+$/.test(rawName.trim());
    var name = rawName.trim().replace(/\++$/, "");
    var key = normalizeName(name);
    var known = lookup ? lookup[key] : null;

    return {
      raw: source,
      name: name,
      key: key,
      upgraded: upgraded,
      explicitTags: tags,
      known: Boolean(known),
      fact: known || null,
      character: known ? known.character : "any",
      type: known ? known.type : "",
      tags: uniq([].concat(known ? known.tags || [] : [], tags)),
      note: known ? known.note : "",
      cost: known && typeof known.cost === "number" ? known.cost : null,
    };
  }

  function parseTaggedList(input, lookup) {
    return splitEntries(input)
      .map(function (line) {
        return parseTaggedEntry(line, lookup);
      })
      .filter(Boolean);
  }

  function tokenizeBranchNode(rawNode) {
    var normalized = normalizeName(rawNode);

    if (!normalized) {
      return "";
    }

    if (/(elite|elites)/.test(normalized)) {
      return "elite";
    }
    if (/(rest|camp|campfire|bonfire|smith)/.test(normalized)) {
      return "rest";
    }
    if (/(shop|merchant|store)/.test(normalized)) {
      return "shop";
    }
    if (/(question|event|\?)/.test(normalized)) {
      return "event";
    }
    if (/(chest|treasure)/.test(normalized)) {
      return "chest";
    }
    if (/(boss)/.test(normalized)) {
      return "boss";
    }
    if (/(hall|normal|fight|monster)/.test(normalized)) {
      return "hallway";
    }

    return normalized;
  }

  function parseMapBranches(input) {
    return splitEntries(input).map(function (line, index) {
      var pair = line.split(":");
      var label = pair.length > 1 ? pair.shift().trim() : "Branch " + (index + 1);
      var body = pair.length > 0 ? pair.join(":") : line;
      var nodes = body
        .split(/,|->/g)
        .map(function (node) {
          return tokenizeBranchNode(node);
        })
        .filter(Boolean);
      var counts = nodes.reduce(
        function (accumulator, node) {
          accumulator[node] = (accumulator[node] || 0) + 1;
          return accumulator;
        },
        {
          elite: 0,
          rest: 0,
          shop: 0,
          event: 0,
          hallway: 0,
          chest: 0,
          boss: 0,
        }
      );
      var tags = [];

      if (counts.rest > 0) {
        tags.push("campfire_available");
      }
      if (counts.shop > 0) {
        tags.push("shop_route");
      }
      if (counts.event > counts.elite) {
        tags.push("event_route");
      }
      if (counts.elite >= 2) {
        tags.push("elite_heavy");
      }
      if (counts.elite === 0) {
        tags.push("low_combat_branch");
      }

      return {
        label: label,
        raw: line,
        nodes: nodes,
        counts: counts,
        tags: tags,
      };
    });
  }

  function defaultRunState(knowledge) {
    return {
      character: (knowledge.characters[0] && knowledge.characters[0].id) || "ironclad",
      nextDecision: "card_reward",
      act: 1,
      floor: 1,
      gold: 99,
      hpCurrent: 60,
      hpMax: 72,
      boss: "",
      choiceOptions: "",
      deck: "Strike\nStrike\nStrike\nStrike\nStrike\nDefend\nDefend\nDefend\nDefend",
      relics: "",
      potions: "",
      mapBranches: "",
      notes: "",
    };
  }

  function hydrateState(raw, knowledge) {
    var fallback = defaultRunState(knowledge);
    var merged = Object.assign({}, fallback, raw || {});

    return {
      character: normalizeName(merged.character) || fallback.character,
      nextDecision: normalizeName(merged.nextDecision) || fallback.nextDecision,
      act: clamp(Number(merged.act) || fallback.act, 1, 3),
      floor: Math.max(1, Number(merged.floor) || fallback.floor),
      gold: Math.max(0, Number(merged.gold) || fallback.gold),
      hpCurrent: Math.max(1, Number(merged.hpCurrent) || fallback.hpCurrent),
      hpMax: Math.max(1, Number(merged.hpMax) || fallback.hpMax),
      boss: String(merged.boss || ""),
      choiceOptions: asText(merged.choiceOptions),
      deck: asText(merged.deck),
      relics: asText(merged.relics),
      potions: asText(merged.potions),
      mapBranches: asText(merged.mapBranches),
      notes: String(merged.notes || ""),
    };
  }

  function countTaggedValues(items) {
    return items.reduce(function (accumulator, item) {
      item.tags.forEach(function (tag) {
        accumulator[tag] = (accumulator[tag] || 0) + 1;
      });
      return accumulator;
    }, {});
  }

  function getCount(counts, tag) {
    return counts[tag] || 0;
  }

  function collectKeywordTags(text) {
    var source = normalizeName(text).replace(/_/g, " ");
    var pairs = [
      ["frontload", /\b(frontload|burst|damage|tempo)\b/],
      ["block", /\b(block|defense|stall|survival)\b/],
      ["aoe", /\b(aoe|multi target|swarm|crowd)\b/],
      ["scaling", /\b(scaling|late game|long fight)\b/],
      ["strength", /\b(strength)\b/],
      ["exhaust", /\b(exhaust)\b/],
      ["discard", /\b(discard)\b/],
      ["sly", /\b(sly)\b/],
      ["poison", /\b(poison)\b/],
      ["orbs", /\b(orb|orbs)\b/],
      ["focus", /\b(focus)\b/],
      ["doom", /\b(doom)\b/],
      ["osty", /\b(osty|summon|minion)\b/],
      ["souls", /\b(soul|souls)\b/],
      ["forge", /\b(forge)\b/],
      ["stars", /\b(star|stars)\b/],
      ["elite_pressure", /\b(elite)\b/],
      ["low_hp", /\b(low hp|dying|fragile)\b/],
      ["rich", /\b(shop|remove|gold)\b/],
    ];

    return pairs
      .filter(function (pair) {
        return pair[1].test(source);
      })
      .map(function (pair) {
        return pair[0];
      });
  }

  function inferUpgradeTargets(deckItems) {
    var weighted = deckItems
      .filter(function (item) {
        return !item.upgraded;
      })
      .map(function (item) {
        var score = 0;

        if (item.tags.indexOf("frontload") >= 0) {
          score += 2;
        }
        if (item.tags.indexOf("block") >= 0 || item.tags.indexOf("stability") >= 0) {
          score += 1.9;
        }
        if (item.tags.indexOf("aoe") >= 0) {
          score += 1.7;
        }
        if (item.tags.indexOf("scaling") >= 0 || item.tags.indexOf("payoff") >= 0) {
          score += 1.4;
        }
        if (item.tags.indexOf("starter") >= 0) {
          score -= 0.4;
        }

        return {
          name: item.name,
          score: score,
        };
      })
      .filter(function (entry) {
        return entry.score > 0.7;
      })
      .sort(function (left, right) {
        return right.score - left.score;
      });

    return weighted.map(function (entry) {
      return entry.name;
    });
  }

  function inferPlan(runState, metrics, tagCounts, characterRecord) {
    var synergyTags = [
      "strength",
      "exhaust",
      "discard",
      "sly",
      "poison",
      "orbs",
      "focus",
      "doom",
      "osty",
      "souls",
      "stars",
      "forge",
      "summon",
    ];
    var ranked = synergyTags
      .map(function (tag) {
        return {
          tag: tag,
          score: getCount(tagCounts, tag),
        };
      })
      .filter(function (entry) {
        return entry.score > 0;
      })
      .sort(function (left, right) {
        return right.score - left.score;
      });
    var primary = ranked[0] ? ranked[0].tag : "";
    var secondary = ranked[1] ? ranked[1].tag : "";
    var labelParts = [];

    if (primary) {
      labelParts.push(titleCase(primary));
    }
    if (secondary && secondary !== primary) {
      labelParts.push(titleCase(secondary));
    }
    if (!labelParts.length && characterRecord) {
      labelParts.push(characterRecord.name);
      labelParts.push("baseline");
    }

    var priorities = [];
    if (runState.act === 1 && metrics.frontload < 4) {
      priorities.push("Find one premium frontload card before taking more setup.");
    }
    if (metrics.block < 4) {
      priorities.push("Add one efficient defensive card so the deck stops bleeding HP.");
    }
    if (metrics.aoe < 1 && runState.act >= 2) {
      priorities.push("Pick up one reliable AoE answer before swarm fights tax the run.");
    }
    if (metrics.starter >= 7 && runState.act >= 1) {
      priorities.push("Value a clean remove or skip over medium filler.");
    }
    if (metrics.greedy >= 2 && metrics.block < 5) {
      priorities.push("Stop stacking greed until stability catches up.");
    }
    if (!priorities.length) {
      priorities.push("Keep reinforcing the current shell instead of adding side quests.");
    }

    var riskTolerance = "Medium";
    if (metrics.hpRatio < 0.45) {
      riskTolerance = "Low";
    } else if (metrics.hpRatio > 0.72 && metrics.frontload >= 4 && metrics.block >= 4) {
      riskTolerance = "High";
    }

    return {
      primaryTag: primary,
      secondaryTag: secondary,
      label: labelParts.join(" + "),
      priorities: priorities.slice(0, 3),
      riskTolerance: riskTolerance,
    };
  }

  function deriveState(runState, knowledge, options) {
    var cardLookup = buildLookup(knowledge.cards || []);
    var relicLookup = buildLookup(knowledge.relics || []);
    var potionLookup = buildLookup(knowledge.potions || []);
    var threatLookup = buildLookup(knowledge.threats || []);
    var choiceLookup = buildLookup([]
      .concat(knowledge.cards || [])
      .concat(knowledge.relics || [])
      .concat(knowledge.potions || []));
    var deckItems = parseTaggedList(runState.deck, cardLookup);
    var relicItems = parseTaggedList(runState.relics, relicLookup);
    var potionItems = parseTaggedList(runState.potions, potionLookup);
    var optionItems = parseTaggedList(runState.choiceOptions, choiceLookup);
    var threatItems = parseTaggedList(runState.boss, threatLookup);
    var mapBranches = parseMapBranches(runState.mapBranches);
    var noteKeywordTags = collectKeywordTags(runState.notes);
    var challengeAnswers = Array.isArray(options && options.challengeAnswers)
      ? options.challengeAnswers.filter(Boolean)
      : [];
    var challengeTags = collectKeywordTags(challengeAnswers.join(" "));
    var tagCounts = countTaggedValues(deckItems.concat(relicItems, potionItems, optionItems));
    var threatTagCounts = countTaggedValues(threatItems);
    var hpRatio = clamp(runState.hpCurrent / Math.max(1, runState.hpMax), 0, 1.3);
    var starterFrontload = deckItems.filter(function (item) {
      return item.tags.indexOf("starter") >= 0 && item.tags.indexOf("frontload") >= 0;
    }).length;
    var starterBlock = deckItems.filter(function (item) {
      return item.tags.indexOf("starter") >= 0 && (item.tags.indexOf("block") >= 0 || item.tags.indexOf("stability") >= 0);
    }).length;
    var metrics = {
      hpRatio: hpRatio,
      deckSize: deckItems.length,
      frontload: Math.max(0, getCount(tagCounts, "frontload") - starterFrontload * 0.45),
      block: Math.max(
        0,
        getCount(tagCounts, "block") + getCount(tagCounts, "stability") - starterBlock * 0.35
      ),
      scaling:
        getCount(tagCounts, "scaling") +
        getCount(tagCounts, "engine") +
        getCount(tagCounts, "payoff"),
      aoe: getCount(tagCounts, "aoe"),
      greedy: getCount(tagCounts, "greedy") + getCount(tagCounts, "setup"),
      starter: getCount(tagCounts, "starter"),
      gold: runState.gold,
      knownThreats: threatItems.filter(function (item) {
        return item.known;
      }).length,
      eliteCountOnMap: mapBranches.reduce(function (sum, branch) {
        return sum + (branch.counts.elite || 0);
      }, 0),
    };
    var characterRecord = (knowledge.characters || []).find(function (entry) {
      return entry.id === runState.character;
    });
    var tags = [];

    if (metrics.hpRatio < 0.45) {
      tags.push("low_hp");
    } else if (metrics.hpRatio > 0.75) {
      tags.push("healthy");
    }
    if (runState.act === 1 && metrics.frontload < 4) {
      tags.push("needs_frontload_damage");
    }
    if (metrics.block < 4) {
      tags.push("needs_reliable_block");
    }
    if (metrics.aoe < 1 && runState.act >= 2) {
      tags.push("aoe_gap");
    }
    if (metrics.starter >= 7 || (metrics.deckSize >= 17 && runState.act === 1)) {
      tags.push("remove_priority_high");
    }
    if (mapBranches.some(function (branch) {
      return branch.counts.rest > 0;
    })) {
      tags.push("campfire_available");
    }
    if (mapBranches.some(function (branch) {
      return branch.counts.event > branch.counts.elite;
    })) {
      tags.push("event_route");
    }
    if (mapBranches.some(function (branch) {
      return branch.counts.elite >= 2;
    })) {
      tags.push("elite_pressure");
    }
    if (runState.gold >= 120) {
      tags.push("rich");
    }
    if (optionItems.some(function (item) {
      return !item.known && item.tags.length === 0 && normalizeName(item.name) !== "skip";
    })) {
      tags.push("unknown_choice_data");
    }
    if (threatItems.some(function (item) {
      return item.fact && /boss/i.test(item.fact.roomType || "");
    })) {
      tags.push("boss_check");
    }
    if (threatItems.some(function (item) {
      return item.fact && /elite/i.test(item.fact.roomType || "");
    })) {
      tags.push("elite_check");
    }
    if (
      threatItems.some(function (item) {
        return item.tags.indexOf("multi_enemy") >= 0 || (item.fact && item.fact.monsters && item.fact.monsters.length > 1);
      })
    ) {
      tags.push("multi_enemy");
    }
    if (
      threatItems.some(function (item) {
        return item.tags.indexOf("single_enemy") >= 0;
      })
    ) {
      tags.push("single_enemy");
    }
    if (
      threatItems.some(function (item) {
        return item.tags.indexOf("attack") >= 0 || item.tags.indexOf("aggressive") >= 0;
      })
    ) {
      tags.push("attack_heavy_enemy");
    }
    if (getCount(threatTagCounts, "aoe") > 0 || getCount(threatTagCounts, "multi_enemy") > 0) {
      tags.push("aoe_threat");
    }
    if (
      threatItems.some(function (item) {
        return item.tags.indexOf("scaling") >= 0 || item.tags.indexOf("engine") >= 0;
      })
    ) {
      tags.push("scaling_enemy");
    }

    uniq(noteKeywordTags.concat(challengeTags)).forEach(function (tag) {
      tags.push(tag);
    });

    threatItems.forEach(function (item) {
      item.tags.forEach(function (tag) {
        tags.push(tag);
      });
    });

    if (characterRecord) {
      characterRecord.mechanicFocus.forEach(function (focus) {
        var focusTag = normalizeName(focus).split("_")[0];
        if (focusTag) {
          tags.push(focusTag);
        }
      });
    }

    var upgradeTargets = inferUpgradeTargets(deckItems);
    if (upgradeTargets.length) {
      tags.push("upgrade_target_present");
    }

    var plan = inferPlan(runState, metrics, tagCounts, characterRecord);

    if (plan.primaryTag) {
      tags.push(plan.primaryTag);
    }
    if (plan.secondaryTag) {
      tags.push(plan.secondaryTag);
    }

    var missingInfo = [];
    var intent = (options && options.intent) || runState.nextDecision;
    if ((intent === "card_reward" || intent === "shop") && optionItems.length === 0) {
      missingInfo.push("choice options");
    }
    if (intent === "route" && mapBranches.length === 0) {
      missingInfo.push("map branches");
    }
    if (
      (intent === "boss_prep" || intent === "current_plan" || intent === "combat_plan") &&
      !runState.boss.trim()
    ) {
      missingInfo.push("next boss or elite check");
    }

    return {
      runState: runState,
      intent: intent,
      deckItems: deckItems,
      relicItems: relicItems,
      potionItems: potionItems,
      optionItems: optionItems,
      threatItems: threatItems,
      mapBranches: mapBranches,
      metrics: metrics,
      tags: new Set(uniq(tags)),
      tagCounts: tagCounts,
      threatTagCounts: threatTagCounts,
      plan: plan,
      upgradeTargets: upgradeTargets,
      missingInfo: missingInfo,
      challengeAnswers: challengeAnswers,
      character: characterRecord,
    };
  }

  function scoreNote(note, context, noteStatuses) {
    var status = (noteStatuses && noteStatuses[note.id]) || note.status || "active";
    if (status === "deprecated") {
      return -Infinity;
    }

    if (note.character && note.character !== "any" && note.character !== context.runState.character) {
      return -Infinity;
    }

    if (
      Array.isArray(note.decisionTypes) &&
      note.decisionTypes.length &&
      note.decisionTypes.indexOf(context.intent) === -1
    ) {
      return -Infinity;
    }

    if (Array.isArray(note.acts) && note.acts.length && note.acts.indexOf(context.runState.act) === -1) {
      return -Infinity;
    }

    if (
      Array.isArray(note.requiredTags) &&
      !note.requiredTags.every(function (tag) {
        return context.tags.has(tag);
      })
    ) {
      return -Infinity;
    }

    if (
      Array.isArray(note.forbiddenTags) &&
      note.forbiddenTags.some(function (tag) {
        return context.tags.has(tag);
      })
    ) {
      return -Infinity;
    }

    var score = note.confidence || 0.5;

    if (Array.isArray(note.preferredTags)) {
      note.preferredTags.forEach(function (tag) {
        if (context.tags.has(tag)) {
          score += 0.25;
        }
      });
    }

    if (Array.isArray(note.preferredPlanTags)) {
      note.preferredPlanTags.forEach(function (tag) {
        if (tag === context.plan.primaryTag || tag === context.plan.secondaryTag) {
          score += 0.45;
        }
      });
    }

    var choiceTags = new Set(
      context.optionItems.reduce(function (allTags, item) {
        return allTags.concat(item.tags);
      }, [])
    );
    if (Array.isArray(note.preferredChoiceTags)) {
      note.preferredChoiceTags.forEach(function (tag) {
        if (choiceTags.has(tag)) {
          score += 0.2;
        }
      });
    }

    if (status === "needs_review") {
      score -= 0.12;
    }

    return score;
  }

  function retrieveKnowledge(context, knowledge, noteStatuses) {
    function uniqueFacts(items) {
      var seen = {};
      return items
        .filter(function (item) {
          return item && item.fact && !seen[item.key];
        })
        .map(function (item) {
          seen[item.key] = true;
          return item.fact;
        });
    }

    var exactCards = uniqueFacts(context.deckItems.concat(context.optionItems));
    var exactRelics = uniqueFacts(context.relicItems);
    var exactPotions = uniqueFacts(context.potionItems);
    var exactThreats = uniqueFacts(context.threatItems);

    var relevantMechanics = (knowledge.mechanics || [])
      .map(function (mechanic) {
        var score = 0;
        if (context.tags.has(normalizeName(mechanic.name))) {
          score += 2;
        }
        mechanic.tags.forEach(function (tag) {
          if (context.tags.has(tag)) {
            score += 0.7;
          }
        });
        if (mechanic.character === context.runState.character) {
          score += 0.4;
        }

        return {
          mechanic: mechanic,
          score: score,
        };
      })
      .filter(function (entry) {
        return entry.score > 0.5;
      })
      .sort(function (left, right) {
        return right.score - left.score;
      })
      .slice(0, 5)
      .map(function (entry) {
        return entry.mechanic;
      });

    var notes = (knowledge.notes || [])
      .map(function (note) {
        var score = scoreNote(note, context, noteStatuses);
        return {
          note: Object.assign({}, note, {
            status: (noteStatuses && noteStatuses[note.id]) || note.status || "active",
          }),
          score: score,
        };
      })
      .filter(function (entry) {
        return entry.score > 0;
      })
      .sort(function (left, right) {
        return right.score - left.score;
      })
      .slice(0, 6);

    return {
      character: context.character,
      exactCards: exactCards,
      exactRelics: exactRelics,
      exactPotions: exactPotions,
      exactThreats: exactThreats,
      mechanics: relevantMechanics,
      notes: notes,
      bundles: {
        character: context.character
          ? {
              name: context.character.name,
              summary: context.character.summary,
              mechanicFocus: context.character.mechanicFocus,
              starterPriorities: context.character.starterPriorities,
            }
          : null,
        choices: context.optionItems.map(function (item) {
          return {
            name: item.name,
            known: item.known,
            tags: item.tags,
            note: item.note,
            type: item.type,
          };
        }),
        threats: exactThreats.map(function (threat) {
          return {
            name: threat.name,
            type: threat.type,
            roomType: threat.roomType || "",
            act: threat.act || "",
            summary: threat.summary || threat.note || "",
            tags: threat.tags || [],
          };
        }),
      },
    };
  }

  function evaluateOption(option, context, retrieval) {
    var isSkip = normalizeName(option.name) === "skip";
    var score = isSkip ? -0.15 : 0;
    var reasons = [];
    var tags = new Set(option.tags);

    if (isSkip) {
      if (context.tags.has("remove_priority_high")) {
        score += 1.2;
        reasons.push("The deck is already thick enough that a skip is defensible.");
      }
      if (context.tags.has("unknown_choice_data")) {
        score += 0.35;
      }
    } else {
      if (tags.has("frontload") && context.tags.has("needs_frontload_damage")) {
        score += 2.2;
        reasons.push("It patches the deck's immediate damage check.");
      }
      if ((tags.has("block") || tags.has("stability")) && context.tags.has("needs_reliable_block")) {
        score += 2;
        reasons.push("It raises the defensive floor right away.");
      }
      if (tags.has("aoe") && context.tags.has("aoe_gap")) {
        score += 1.7;
        reasons.push("You still need one clean AoE answer.");
      }
      if (tags.has("aoe") && context.tags.has("aoe_threat")) {
        score += 1.1;
        reasons.push("The known next threat rewards reliable multi-target damage.");
      }
      if ((tags.has("block") || tags.has("stability")) && context.tags.has("attack_heavy_enemy")) {
        score += 0.75;
        reasons.push("The known threat punishes weak immediate defense.");
      }
      if (tags.has("scaling") || tags.has("engine") || tags.has("payoff")) {
        if (context.runState.act >= 2 || context.metrics.frontload >= 4) {
          score += 1.1;
          reasons.push("The run can afford a scaling pickup now.");
        } else {
          score -= 0.4;
        }
        if (context.tags.has("boss_check") || context.tags.has("scaling_enemy")) {
          score += 0.5;
          reasons.push("The known boss or scaling check makes long-fight value matter more.");
        }
      }
      if (tags.has("greedy") || tags.has("setup")) {
        if (context.tags.has("low_hp") || context.tags.has("needs_frontload_damage")) {
          score -= 1.25;
          reasons.push("The deck is not stable enough for another slow piece.");
        }
      }
      if (tags.has(context.plan.primaryTag) || tags.has(context.plan.secondaryTag)) {
        score += 0.95;
        reasons.push("It reinforces the current shell instead of starting a side quest.");
      }
      if (!option.known && option.tags.length === 0) {
        score -= 0.55;
        reasons.push("The system has almost no structured information about this option.");
      }
    }

    retrieval.notes.forEach(function (entry) {
      if (Array.isArray(entry.note.preferredChoiceTags)) {
        entry.note.preferredChoiceTags.forEach(function (tag) {
          if (tags.has(tag)) {
            score += 0.18;
          }
        });
      }
      if (Array.isArray(entry.note.discouragedChoiceTags)) {
        entry.note.discouragedChoiceTags.forEach(function (tag) {
          if (tags.has(tag)) {
            score -= 0.18;
          }
        });
      }
    });

    return {
      option: option,
      score: score,
      reasons: uniq(reasons),
    };
  }

  function adviseCardOrShop(context, retrieval) {
    var options = context.optionItems.length
      ? context.optionItems.slice()
      : [{ name: "Skip", tags: [], known: false, key: "skip" }];

    if (context.intent === "shop" && context.runState.gold >= 75) {
      options.push({
        name: "Card Remove",
        key: "card_remove",
        tags: ["remove", "deck_quality"],
        known: false,
      });
    }

    var ranked = options
      .map(function (option) {
        return evaluateOption(option, context, retrieval);
      })
      .sort(function (left, right) {
        return right.score - left.score;
      });

    var best = ranked[0];
    var confidence = clamp(0.48 + best.score / 6, 0.18, 0.96);
    var why = best.reasons.slice();

    if (retrieval.notes[0]) {
      why.push(retrieval.notes[0].note.recommendation);
    }

    var whatChanges = [];
    if (context.tags.has("low_hp")) {
      whatChanges.push("If your HP buffer improves, slower setup options gain value.");
    }
    if (context.runState.act === 1 && context.tags.has("needs_frontload_damage")) {
      whatChanges.push("If you already solve hallway and elite damage, engine cards become easier to justify.");
    }
    if (context.tags.has("unknown_choice_data")) {
      whatChanges.push("If you add tags for unknown cards, the recommendation can become more confident.");
    }

    var fallback = [];
    if (ranked[1]) {
      fallback.push("Second-best line: " + ranked[1].option.name + ".");
    } else {
      fallback.push("Fallback: skip the reward if the offered card does not solve a concrete weakness.");
    }
    if (context.intent === "shop" && context.tags.has("remove_priority_high")) {
      fallback.push("Fallback shop rule: remove a weak starter before buying medium filler.");
    }

    return {
      headline: best.option.name === "Card Remove" ? "Take the remove." : "Take " + best.option.name + ".",
      recommendation:
        best.option.name === "Card Remove"
          ? "Spend the gold on a remove to clean the deck's draw quality."
          : "Take " + best.option.name + " as the current best pickup.",
      why: uniq(why).slice(0, 4),
      whatChanges: uniq(whatChanges).slice(0, 3),
      fallback: fallback.slice(0, 2),
      alternatives: ranked.slice(1, 3).map(function (entry) {
        return entry.option.name + " (" + entry.score.toFixed(1) + ")";
      }),
      confidence: confidence,
      scoredChoices: ranked.map(function (entry) {
        return {
          name: entry.option.name,
          score: entry.score,
          tags: entry.option.tags,
        };
      }),
      followUpQuestion:
        context.tags.has("unknown_choice_data")
          ? "Can you tag the unknown option with its role, such as [frontload], [block], [aoe], or [scaling]?"
          : "",
    };
  }

  function evaluateBranch(branch, context) {
    var score = 0;
    var reasons = [];

    if (branch.counts.elite > 0) {
      if (context.tags.has("low_hp")) {
        score -= branch.counts.elite * 1.8;
        reasons.push("Multiple elites are too punishing from this HP total.");
      } else if (context.tags.has("needs_frontload_damage") || context.tags.has("needs_reliable_block")) {
        score -= branch.counts.elite * 0.9;
        reasons.push("The deck still has an unresolved Act 1 combat check.");
      } else {
        score += branch.counts.elite * 1.1;
        reasons.push("The deck can afford at least one high-value elite reward.");
      }
    }

    if (branch.counts.rest > 0) {
      score += context.tags.has("low_hp") ? branch.counts.rest * 1.4 : branch.counts.rest * 0.35;
      reasons.push("The path offers a clean recovery or upgrade pivot.");
    }

    if (branch.counts.shop > 0) {
      score += context.tags.has("rich") || context.tags.has("remove_priority_high") ? branch.counts.shop * 0.9 : branch.counts.shop * 0.2;
      reasons.push("A shop matters because your gold or remove need is real.");
    }

    if (branch.counts.event > 0) {
      score += context.tags.has("low_hp") ? branch.counts.event * 0.55 : branch.counts.event * 0.18;
    }

    if (branch.counts.hallway > 0 && context.tags.has("needs_frontload_damage")) {
      score += branch.counts.hallway * 0.25;
      reasons.push("Hallway fights are still useful reps for a weak damage floor.");
    }

    if (branch.counts.elite >= 2 && branch.counts.rest === 0) {
      score -= 1.2;
      reasons.push("Double elite with no rest is an avoidable spike.");
    }

    return {
      branch: branch,
      score: score,
      reasons: uniq(reasons),
    };
  }

  function adviseRoute(context, retrieval) {
    if (!context.mapBranches.length) {
      return {
        headline: "Need the actual branch options first.",
        recommendation: "Paste each map branch on its own line so the route evaluator can compare them.",
        why: ["Route advice depends on elite density, rests, shops, and event access."],
        whatChanges: [],
        fallback: ["Fallback: when HP is low, default toward the path with one recovery point and fewer elites."],
        alternatives: [],
        confidence: 0.18,
        scoredChoices: [],
        followUpQuestion: "Which path has the fewest elites before the first rest or shop?",
      };
    }

    var ranked = context.mapBranches
      .map(function (branch) {
        return evaluateBranch(branch, context);
      })
      .sort(function (left, right) {
        return right.score - left.score;
      });

    var best = ranked[0];
    var confidence = clamp(0.54 + best.score / 7, 0.22, 0.94);
    var why = best.reasons.slice();
    if (retrieval.notes[0]) {
      why.push(retrieval.notes[0].note.recommendation);
    }

    var whatChanges = [];
    if (!context.tags.has("low_hp")) {
      whatChanges.push("If you lose more HP before the split, the safer path becomes more attractive.");
    }
    if (context.tags.has("needs_frontload_damage")) {
      whatChanges.push("If the deck picks up cleaner damage first, an extra elite becomes more defensible.");
    }

    return {
      headline: "Take the " + best.branch.label + " branch.",
      recommendation:
        "Route into " +
        best.branch.label +
        " because it best matches the deck's current risk tolerance and reward needs.",
      why: uniq(why).slice(0, 4),
      whatChanges: whatChanges,
      fallback: ranked[1]
        ? ["Fallback branch: " + ranked[1].branch.label + " if the map or rewards shift."]
        : ["Fallback: bias toward one rest or shop when the run is fragile."],
      alternatives: ranked.slice(1, 3).map(function (entry) {
        return entry.branch.label + " (" + entry.score.toFixed(1) + ")";
      }),
      confidence: confidence,
      scoredChoices: ranked.map(function (entry) {
        return {
          name: entry.branch.label,
          score: entry.score,
          tags: entry.branch.tags,
        };
      }),
      followUpQuestion: "",
    };
  }

  function adviseRestSite(context, retrieval) {
    var nextDanger = normalizeName(context.runState.notes + " " + context.runState.boss);
    var smithScore = context.tags.has("upgrade_target_present") ? 1.2 : 0;
    var restScore = context.tags.has("low_hp") ? 1.5 : 0.3;
    var knownThreat = retrieval.exactThreats[0];

    if (context.tags.has("healthy")) {
      smithScore += 0.6;
    }
    if (/elite|boss/.test(nextDanger) && context.metrics.hpRatio < 0.58) {
      restScore += 0.55;
    }
    if (knownThreat && /boss|elite/i.test(knownThreat.roomType || "")) {
      restScore += 0.3;
    }
    if (context.tags.has("needs_reliable_block")) {
      restScore += 0.2;
    }

    var chooseRest = restScore > smithScore;
    var target = context.upgradeTargets[0] || "";
    var confidence = clamp(0.58 + Math.abs(restScore - smithScore) / 3, 0.25, 0.93);
    var why = [];

    if (chooseRest) {
      why.push("HP is the real bottleneck right now.");
    } else {
      why.push("The run has enough buffer to convert a campfire into power.");
    }
    if (target && !chooseRest) {
      why.push("The best upgrade target is " + target + ".");
    }
    if (knownThreat) {
      why.push("Known next threat: " + knownThreat.name + ".");
    }
    if (retrieval.notes[0]) {
      why.push(retrieval.notes[0].note.recommendation);
    }

    return {
      headline: chooseRest ? "Rest here." : "Smith here.",
      recommendation: chooseRest
        ? "Take the rest so the next dangerous fight is not decided by one bad draw."
        : "Take the smith and upgrade " + (target || "your best breakpoint card") + ".",
      why: uniq(why).slice(0, 4),
      whatChanges: chooseRest
        ? ["If you gain more HP buffer or find a potion, the smith line gets better."]
        : ["If the next elite or boss is more dangerous than expected, resting becomes correct."],
      fallback: chooseRest
        ? target
          ? ["Fallback: smith " + target + " only if you are certain the upgrade flips the next fight."]
          : ["Fallback: smith only if one upgrade clearly fixes the next fight."]
        : ["Fallback: rest if you take unexpected damage before the next real fight."],
      alternatives: target ? [chooseRest ? "Smith " + target : "Rest"] : [chooseRest ? "Smith" : "Rest"],
      confidence: confidence,
      scoredChoices: [
        { name: "Rest", score: restScore, tags: ["survival"] },
        { name: "Smith", score: smithScore, tags: target ? ["upgrade_target_present"] : [] },
      ],
      followUpQuestion: chooseRest || target ? "" : "What card would you upgrade if you smith here?",
    };
  }

  function adviseCurrentPlan(context, retrieval, mode) {
    var why = [];
    var knownThreat = retrieval.exactThreats[0];
    if (context.plan.primaryTag) {
      why.push("Your strongest current shell is " + titleCase(context.plan.primaryTag) + ".");
    } else {
      why.push("The deck is still mostly baseline and should solve immediate weaknesses first.");
    }
    if (knownThreat) {
      why.push("Current threat check: " + knownThreat.name + " (" + (knownThreat.roomType || knownThreat.type) + ").");
    }
    retrieval.notes.slice(0, 2).forEach(function (entry) {
      why.push(entry.note.recommendation);
    });

    var priorities = context.plan.priorities.slice();
    var headline =
      mode === "lookahead"
        ? "Next pickups: " + priorities[0]
        : "Current plan: " + context.plan.label + ".";

    var recommendation =
      mode === "lookahead"
        ? "Priority order: " +
          priorities
            .map(function (item, index) {
              return index === 0 ? item : item.charAt(0).toLowerCase() + item.slice(1);
            })
            .join(" Then ")
        : "Keep the run centered on " +
          context.plan.label +
          " while protecting HP and avoiding side-quest drafts." +
          (knownThreat ? " Bias toward answers that matter into " + knownThreat.name + "." : "");

    var whatChanges = [];
    if (context.metrics.hpRatio < 0.5) {
      whatChanges.push("If HP drops further, every plan should downshift toward survival first.");
    }
    if (context.runState.boss.trim()) {
      whatChanges.push("If the boss or next elite demands a specific answer, override the general plan to solve that check.");
    } else {
      whatChanges.push("Name the next boss or elite check to sharpen the plan further.");
    }

    return {
      headline: headline,
      recommendation: recommendation,
      why: uniq(why).slice(0, 4),
      whatChanges: whatChanges.slice(0, 3),
      fallback: [
        "Fallback: take the card, relic, or route option that best increases your weakest axis right now.",
      ],
      alternatives: priorities.slice(0, 3),
      confidence: clamp(0.5 + (context.plan.primaryTag ? 0.22 : 0.05), 0.24, 0.9),
      scoredChoices: [],
      followUpQuestion: context.runState.boss.trim()
        ? ""
        : "What is the next boss or elite likely to punish: burst damage, block, scaling, or AoE?",
    };
  }

  function adviseCombatPlan(context, retrieval) {
    var recommendation = [];
    var why = [];
    var knownThreat = retrieval.exactThreats[0];

    if (context.tags.has("low_hp")) {
      recommendation.push("Spend potion or HP-saving resources earlier than usual.");
      why.push("Your margin for a greedy line is low.");
    }
    if (knownThreat) {
      recommendation.push("Anchor the turn order around " + knownThreat.name + " rather than generic hallway heuristics.");
      why.push("The KB already knows the concrete enemy or encounter you named.");
    }
    if (context.tags.has("aoe_threat")) {
      recommendation.push("Prioritize lines that preserve or deploy AoE because the fight contains multiple relevant targets.");
      why.push("Multi-enemy pressure changes which cards matter first.");
    }
    if (context.plan.primaryTag === "doom") {
      recommendation.push("Play for time first so Doom can resolve; take safe block lines over low-value poke damage.");
      why.push("Doom decks win delayed fights, not race fights.");
    }
    if (context.plan.primaryTag === "osty" || context.plan.secondaryTag === "osty") {
      recommendation.push("Treat Osty as a deliberate resource and decide whether this fight wants block, attack, or sacrifice value.");
      why.push("Necrobinder gets paid when Osty decisions are explicit.");
    }
    if (!recommendation.length) {
      recommendation.push("Use the first cycle of draws to stabilize, then lean into your strongest payoff axis.");
      why.push("The run already has enough structure that generic discipline matters more than a fancy line.");
    }
    retrieval.notes.slice(0, 2).forEach(function (entry) {
      why.push(entry.note.recommendation);
    });

    return {
      headline: "Fight plan for this state",
      recommendation: recommendation.join(" "),
      why: uniq(why).slice(0, 4),
      whatChanges: [
        "If the enemy is fast burst instead of slow scaling, shift even harder toward immediate block and potion use.",
      ],
      fallback: ["Fallback: protect HP first and avoid low-impact setup turns."],
      alternatives: [],
      confidence: 0.71,
      scoredChoices: [],
      followUpQuestion: context.runState.notes.trim()
        ? ""
        : "What enemy or elite are you about to fight?",
    };
  }

  function createAdvice(context, retrieval) {
    switch (context.intent) {
      case "card_reward":
      case "shop":
        return adviseCardOrShop(context, retrieval);
      case "route":
        return adviseRoute(context, retrieval);
      case "rest_site":
        return adviseRestSite(context, retrieval);
      case "combat_plan":
        return adviseCombatPlan(context, retrieval);
      case "boss_prep":
        return adviseCurrentPlan(context, retrieval, "boss");
      case "lookahead":
        return adviseCurrentPlan(context, retrieval, "lookahead");
      case "current_plan":
      default:
        return adviseCurrentPlan(context, retrieval, "plan");
    }
  }

  function summarizeFactItems(items, formatter) {
    return (items || [])
      .slice(0, 6)
      .map(function (item) {
        return formatter(item);
      })
      .filter(Boolean);
  }

  function buildEvidenceBundles(context, retrieval) {
    return {
      character: retrieval.bundles.character,
      threats: retrieval.bundles.threats,
      offeredChoices: retrieval.bundles.choices,
      deckCards: summarizeFactItems(retrieval.exactCards, function (card) {
        return {
          name: card.name,
          tags: card.tags,
          note: card.note,
        };
      }),
      relics: summarizeFactItems(retrieval.exactRelics, function (relic) {
        return {
          name: relic.name,
          tags: relic.tags,
          note: relic.note,
        };
      }),
      potions: summarizeFactItems(retrieval.exactPotions, function (potion) {
        return {
          name: potion.name,
          tags: potion.tags,
          note: potion.note,
        };
      }),
      mechanics: retrieval.mechanics.map(function (mechanic) {
        return {
          name: mechanic.name,
          summary: mechanic.summary,
          tags: mechanic.tags,
        };
      }),
      rules: retrieval.notes.map(function (entry) {
        return {
          id: entry.note.id,
          title: entry.note.title,
          recommendation: entry.note.recommendation,
          rationale: entry.note.rationale,
          score: Number(entry.score.toFixed(2)),
        };
      }),
    };
  }

  function buildSolverTrace(context, retrieval, advice) {
    return [
      {
        step: "observe_state",
        result: {
          intent: context.intent,
          hp: context.runState.hpCurrent + "/" + context.runState.hpMax,
          act: context.runState.act,
          floor: context.runState.floor,
          rawThreatInput: context.runState.boss,
        },
      },
      {
        step: "resolve_entities",
        result: {
          character: context.character ? context.character.name : "",
          deckHits: context.deckItems.filter(function (item) {
            return item.known;
          }).length,
          relicHits: context.relicItems.filter(function (item) {
            return item.known;
          }).length,
          potionHits: context.potionItems.filter(function (item) {
            return item.known;
          }).length,
          choiceHits: context.optionItems.filter(function (item) {
            return item.known;
          }).length,
          threatHits: context.threatItems.filter(function (item) {
            return item.known;
          }).length,
        },
      },
      {
        step: "gather_kb_facts",
        result: {
          cardFacts: retrieval.exactCards.length,
          relicFacts: retrieval.exactRelics.length,
          potionFacts: retrieval.exactPotions.length,
          threatFacts: retrieval.exactThreats.length,
          mechanicFacts: retrieval.mechanics.length,
          strategyRules: retrieval.notes.length,
        },
      },
      {
        step: "local_decision",
        result: {
          headline: advice.headline,
          recommendation: advice.recommendation,
          confidence: advice.confidence,
          scoredChoices: advice.scoredChoices || [],
        },
      },
    ];
  }

  function buildStateSummary(context) {
    var bits = [];
    bits.push(titleCase(context.runState.character));
    bits.push("Act " + context.runState.act + ", floor " + context.runState.floor);
    bits.push(context.runState.hpCurrent + "/" + context.runState.hpMax + " HP");
    bits.push(context.runState.gold + " gold");

    if (context.plan.primaryTag) {
      bits.push("leaning " + titleCase(context.plan.primaryTag));
    }
    if (context.threatItems.length) {
      bits.push(
        "threat " +
          context.threatItems
            .slice(0, 2)
            .map(function (item) {
              return item.name;
            })
            .join(", ")
      );
    }

    return bits.join(" · ");
  }

  function buildPromptPacket(context, retrieval, advice, knowledge, options) {
    var userQuestion = String((options && options.question) || "").trim();
    var challengeAnswers = Array.isArray(options && options.challengeAnswers)
      ? options.challengeAnswers.filter(Boolean)
      : [];

    return {
      systemPrompt:
        "You are Spiremind, a Slay the Spire 2 run coach. Use only the provided state, gathered KB facts, local strategy rules, and solver trace. Follow the pipeline order: observe, resolve entities, gather facts, decide locally, then synthesize. Reply with: best move now, why, what changes the answer, fallback if uncertain, and one follow-up question only if critical information is missing.",
      userIntent: context.intent,
      userQuestion: userQuestion,
      challengeAnswers: challengeAnswers,
      runState: context.runState,
      stateSummary: buildStateSummary(context),
      planMemory: context.plan,
      derivedTags: Array.from(context.tags),
      keyMetrics: context.metrics,
      evidenceBundles: buildEvidenceBundles(context, retrieval),
      solverTrace: buildSolverTrace(context, retrieval, advice),
      retrievedNotes: retrieval.notes.map(function (entry) {
        return {
          id: entry.note.id,
          title: entry.note.title,
          type: entry.note.type,
          status: entry.note.status,
          recommendation: entry.note.recommendation,
          rationale: entry.note.rationale,
          score: Number(entry.score.toFixed(2)),
        };
      }),
      retrievedCards: retrieval.exactCards.map(function (card) {
        return {
          name: card.name,
          tags: card.tags,
          note: card.note,
        };
      }),
      retrievedRelics: retrieval.exactRelics.map(function (relic) {
        return {
          name: relic.name,
          tags: relic.tags,
          note: relic.note,
        };
      }),
      retrievedPotions: retrieval.exactPotions.map(function (potion) {
        return {
          name: potion.name,
          tags: potion.tags,
          note: potion.note,
        };
      }),
      retrievedThreats: retrieval.exactThreats.map(function (threat) {
        return {
          name: threat.name,
          type: threat.type,
          roomType: threat.roomType || "",
          act: threat.act || "",
          summary: threat.summary || threat.note || "",
          tags: threat.tags || [],
        };
      }),
      retrievedMechanics: retrieval.mechanics.map(function (mechanic) {
        return {
          name: mechanic.name,
          summary: mechanic.summary,
          tags: mechanic.tags,
        };
      }),
      outputContract: [
        "Best move now",
        "Why",
        "What would change the answer",
        "Fallback if uncertain",
        "Optional follow-up question only if critical information is missing",
      ],
      draftedAnswer: advice,
      knowledgeSnapshot: {
        patch: knowledge.meta.patch,
        date: knowledge.meta.snapshotDate,
        refreshMode: knowledge.meta.refreshMode,
      },
    };
  }

  function generateChallengeQuestions(context) {
    var questions = [];

    if (context.intent === "route" && !context.mapBranches.length) {
      questions.push("Which branch has the fewest elites before the first rest or shop?");
    }
    if ((context.intent === "card_reward" || context.intent === "shop") && context.tags.has("unknown_choice_data")) {
      questions.push("What role does each unknown option play: frontload, block, AoE, scaling, or payoff?");
    }
    if (
      (context.intent === "boss_prep" || context.intent === "current_plan" || context.intent === "lookahead" || context.intent === "combat_plan") &&
      !context.runState.boss.trim()
    ) {
      questions.push("What boss or elite check are you most worried about next?");
    }
    if (context.tags.has("low_hp")) {
      questions.push("Are you willing to spend a potion to protect HP over the next two fights?");
    }
    if (!questions.length && context.upgradeTargets.length) {
      questions.push("Which card would you most want upgraded if the next campfire were free?");
    }
    if (!questions.length) {
      questions.push("What is the deck currently missing most: frontload, block, AoE, or scaling?");
    }

    return uniq(questions).slice(0, 2);
  }

  function createAdvisorPacket(rawState, knowledge, options) {
    var state = hydrateState(rawState, knowledge);
    var context = deriveState(state, knowledge, options || {});
    var retrieval = retrieveKnowledge(context, knowledge, options && options.noteStatuses);
    var advice = createAdvice(context, retrieval);

    return {
      context: context,
      retrieval: retrieval,
      advice: advice,
      promptPacket: buildPromptPacket(context, retrieval, advice, knowledge, options),
      challengeQuestions: generateChallengeQuestions(context),
    };
  }

  return {
    normalizeName: normalizeName,
    titleCase: titleCase,
    defaultRunState: defaultRunState,
    hydrateState: hydrateState,
    createAdvisorPacket: createAdvisorPacket,
  };
});
