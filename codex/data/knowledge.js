(function (root) {
  function normalizeName(value) {
    return String(value || "")
      .trim()
      .toLowerCase()
      .replace(/\+/g, "")
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
  }

  function uniq(values) {
    return Array.from(
      new Set(
        (values || []).filter(function (value) {
          return Boolean(value);
        })
      )
    );
  }

  function stripMarkup(value) {
    return String(value || "")
      .replace(/\[[^\]]+\]/g, "")
      .replace(/<[^>]+>/g, "")
      .replace(/\{[^}]+\}/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function fetchJson(path) {
    return fetch(path, {
      cache: "no-store",
      headers: {
        Accept: "application/json",
      },
    }).then(function (response) {
      if (!response.ok) {
        throw new Error("Failed to load " + path + " (" + response.status + ")");
      }
      return response.json();
    });
  }

  function mapCharacterId(value) {
    var key = normalizeName(value);

    if (!key) {
      return "any";
    }
    if (key === "red" || key === "ironclad") {
      return "ironclad";
    }
    if (key === "green" || key === "silent") {
      return "silent";
    }
    if (key === "blue" || key === "defect") {
      return "defect";
    }
    if (key === "purple" || key === "necrobinder") {
      return "necrobinder";
    }
    if (key === "orange" || key === "regent") {
      return "regent";
    }
    if (key === "shared" || key === "colorless" || key === "any") {
      return "any";
    }

    return key;
  }

  function buildTextBlob(parts) {
    return normalizeName(
      parts
        .filter(Boolean)
        .join(" ")
        .replace(/_/g, " ")
    );
  }

  function hasText(blob, pattern) {
    return pattern.test(blob.replace(/_/g, " "));
  }

  function deriveTagsFromText(blob, baseTags) {
    var tags = [].concat(baseTags || []);

    if (hasText(blob, /\ball enemies\b|\beach enemy\b|\bevery enemy\b|\bto all enemies\b|\bsummon\b.*\ball\b/)) {
      tags.push("aoe");
    }
    if (hasText(blob, /\bgain\b.*\bblock\b|\bblock\b/)) {
      tags.push("block", "defense");
    }
    if (hasText(blob, /\bdeal\b.*\bdamage\b|\battack\b|\bvigor\b/)) {
      tags.push("frontload", "damage");
    }
    if (hasText(blob, /\bdraw\b|\bdiscard\b.*\bdraw\b/)) {
      tags.push("draw", "consistency");
    }
    if (hasText(blob, /\bgain\b.*\benergy\b|\benergy\b/)) {
      tags.push("energy", "burst");
    }
    if (hasText(blob, /\bstrength\b/)) {
      tags.push("strength", "scaling");
    }
    if (hasText(blob, /\bdexterity\b|\bweak\b|\bfrail\b|\bartifact\b|\bplated armor\b/)) {
      tags.push("stability");
    }
    if (hasText(blob, /\bvulnerable\b|\bweak\b/)) {
      tags.push("debuff");
    }
    if (hasText(blob, /\bexhaust\b/)) {
      tags.push("exhaust", "engine");
    }
    if (hasText(blob, /\bpoison\b/)) {
      tags.push("poison", "scaling");
    }
    if (hasText(blob, /\bdiscard\b/)) {
      tags.push("discard", "tempo");
    }
    if (hasText(blob, /\bsly\b/)) {
      tags.push("sly", "tempo");
    }
    if (hasText(blob, /\borb\b|\blightning\b|\bfrost\b|\bdark\b|\bplasma\b/)) {
      tags.push("orbs", "engine");
    }
    if (hasText(blob, /\bfocus\b/)) {
      tags.push("focus", "scaling");
    }
    if (hasText(blob, /\bdoom\b/)) {
      tags.push("doom", "scaling", "setup");
    }
    if (hasText(blob, /\bosty\b/)) {
      tags.push("osty", "summon", "resource");
    }
    if (hasText(blob, /\bsoul\b|\bsouls\b/)) {
      tags.push("souls", "resource", "tempo");
    }
    if (hasText(blob, /\bsummon\b/)) {
      tags.push("summon", "setup");
    }
    if (hasText(blob, /\bstar\b|\bstars\b/)) {
      tags.push("stars", "resource", "engine");
    }
    if (hasText(blob, /\bforge\b/)) {
      tags.push("forge", "setup", "payoff");
    }
    if (hasText(blob, /\bpower\b/)) {
      tags.push("setup", "scaling");
    }
    if (hasText(blob, /\bupgrade\b|\benchant\b|\btransform\b/)) {
      tags.push("upgrade");
    }
    if (hasText(blob, /\bremove\b|\bremove card\b/)) {
      tags.push("remove", "deck_quality");
    }
    if (hasText(blob, /\brandom\b|\bdelayed\b|\bnext turn\b/)) {
      tags.push("setup");
    }
    if (hasText(blob, /\bwhenever\b|\bat the start of each\b/)) {
      tags.push("engine");
    }

    return uniq(tags);
  }

  function buildCardTags(card) {
    var tags = [];
    var blob = buildTextBlob([
      card.name,
      card.description,
      card.type,
      card.rarity,
      asArray(card.keywords).join(" "),
    ]);

    if (card.damage || card.hit_count) {
      tags.push("frontload", "attack");
    }
    if (card.block) {
      tags.push("block", "stability");
    }
    if (card.cards_draw) {
      tags.push("draw", "consistency");
    }
    if (card.energy_gain) {
      tags.push("energy", "burst");
    }
    if (card.hp_loss) {
      tags.push("self_damage");
    }
    if (card.type_key === "Power" || card.type === "Power") {
      tags.push("setup", "scaling");
    }
    if (card.upgrade && Object.prototype.hasOwnProperty.call(card.upgrade, "cost")) {
      tags.push("upgrade_target");
    }

    return deriveTagsFromText(blob, tags);
  }

  function buildRelicTags(relic) {
    return deriveTagsFromText(
      buildTextBlob([relic.name, relic.description, relic.rarity, relic.pool]),
      relic.pool && relic.pool !== "shared" ? [mapCharacterId(relic.pool)] : []
    );
  }

  function buildPotionTags(potion) {
    return deriveTagsFromText(
      buildTextBlob([potion.name, potion.description, potion.pool]),
      potion.pool && potion.pool !== "shared" ? [mapCharacterId(potion.pool)] : []
    );
  }

  function titleizeCharacterName(value) {
    return String(value || "").replace(/^The\s+/i, "").trim();
  }

  function buildCharacterIndex(cards, relics) {
    var cardById = cards.reduce(function (accumulator, card) {
      accumulator[card.id] = card.name;
      if (card.sourceId) {
        accumulator[card.sourceId] = card.name;
        accumulator[normalizeName(card.sourceId)] = card.name;
      }
      return accumulator;
    }, {});
    var relicById = relics.reduce(function (accumulator, relic) {
      accumulator[relic.id] = relic.name;
      if (relic.sourceId) {
        accumulator[relic.sourceId] = relic.name;
        accumulator[normalizeName(relic.sourceId)] = relic.name;
      }
      return accumulator;
    }, {});

    return {
      cardById: cardById,
      relicById: relicById,
    };
  }

  function buildCharacterRecord(character, overlay, entityIndex) {
    var id = mapCharacterId(character.id || character.color);

    return {
      id: id,
      name: titleizeCharacterName(character.name),
      rosterRole: overlay && overlay.rosterRole ? overlay.rosterRole : stripMarkup(character.description),
      mechanicFocus:
        overlay && overlay.mechanicFocus && overlay.mechanicFocus.length
          ? overlay.mechanicFocus
          : [],
      summary: overlay && overlay.summary ? overlay.summary : stripMarkup(character.description),
      starterPriorities:
        overlay && overlay.starterPriorities && overlay.starterPriorities.length
          ? overlay.starterPriorities
          : [],
      startingHp: character.starting_hp || 0,
      startingGold: character.starting_gold || 0,
      maxEnergy: character.max_energy || 0,
      startingDeck: asArray(character.starting_deck).map(function (cardId) {
        return entityIndex.cardById[cardId] || cardId;
      }),
      startingRelics: asArray(character.starting_relics).map(function (relicId) {
        return entityIndex.relicById[relicId] || relicId;
      }),
    };
  }

  function buildMechanics(mechanicOverlays, keywords, orbs) {
    var records = [];
    var seen = {};

    asArray(mechanicOverlays).forEach(function (entry) {
      var id = normalizeName(entry.id || entry.name);
      if (!id || seen[id]) {
        return;
      }
      seen[id] = true;
      records.push({
        id: id,
        name: entry.name,
        character: entry.character || "any",
        summary: entry.summary,
        tags: uniq(entry.tags || []),
        source: "overlay",
      });
    });

    asArray(keywords).forEach(function (entry) {
      var id = normalizeName(entry.id || entry.name);
      if (!id || seen[id]) {
        return;
      }
      seen[id] = true;
      records.push({
        id: id,
        name: entry.name,
        character: "any",
        summary: stripMarkup(entry.description),
        tags: deriveTagsFromText(buildTextBlob([entry.name, entry.description]), []),
        source: "spire_codex_keyword",
      });
    });

    asArray(orbs).forEach(function (entry) {
      var id = normalizeName(entry.id || entry.name);
      if (!id || seen[id]) {
        return;
      }
      seen[id] = true;
      records.push({
        id: id,
        name: entry.name,
        character: "defect",
        summary: stripMarkup(entry.description),
        tags: deriveTagsFromText(buildTextBlob([entry.name, entry.description, "orb"]), ["orbs"]),
        source: "spire_codex_orb",
      });
    });

    return records;
  }

  function buildThreatRecords(monsters, encounters) {
    var threatMap = {};

    asArray(monsters).forEach(function (monster) {
      var monsterEncounters = asArray(monster.encounters);
      var encounterTags = asArray(monster.encounters).map(function (encounter) {
        return encounter.room_type ? normalizeName(encounter.room_type) : "";
      });
      var intentTags = asArray(monster.moves).map(function (move) {
        return move.intent ? normalizeName(move.intent) : "";
      });
      var tags = deriveTagsFromText(
        buildTextBlob([
          monster.name,
          monster.type,
          encounterTags.join(" "),
          intentTags.join(" "),
          asArray(monster.moves)
            .map(function (move) {
              return [move.name, move.intent].join(" ");
            })
            .join(" "),
        ]),
        [normalizeName(monster.type), "monster"]
      );

      threatMap[normalizeName(monster.name)] = {
        id: monster.id,
        kind: "monster",
        key: normalizeName(monster.name),
        name: monster.name,
        character: "any",
        type: "Monster",
        roomType:
          (monsterEncounters[0] && monsterEncounters[0].room_type) ||
          monster.type ||
          "",
        act:
          (monsterEncounters[0] && monsterEncounters[0].act) ||
          "",
        tags: tags,
        summary:
          "HP " +
          [monster.min_hp, monster.max_hp]
            .filter(function (value) {
              return value != null;
            })
            .join("-") +
          (monster.moves && monster.moves.length
            ? " · " +
              monster.moves
                .slice(0, 3)
                .map(function (move) {
                  return move.name + (move.intent ? " (" + move.intent + ")" : "");
                })
                .join(", ")
            : ""),
        note:
          "HP " +
          [monster.min_hp, monster.max_hp]
            .filter(function (value) {
              return value != null;
            })
            .join("-") +
          (monster.moves && monster.moves.length
            ? " · " +
              monster.moves
                .slice(0, 2)
                .map(function (move) {
                  return move.name + (move.intent ? " (" + move.intent + ")" : "");
                })
                .join(", ")
            : ""),
        intents: asArray(monster.moves)
          .map(function (move) {
            return move.intent;
          })
          .filter(Boolean),
        moves: asArray(monster.moves).slice(0, 6),
        encounters: monsterEncounters,
      };
    });

    asArray(encounters).forEach(function (encounter) {
      var monsterNames = asArray(encounter.monsters).map(function (monster) {
        return monster.name;
      });
      threatMap[normalizeName(encounter.name)] = {
        id: encounter.id,
        kind: "encounter",
        key: normalizeName(encounter.name),
        name: encounter.name,
        character: "any",
        type: "Encounter",
        roomType: encounter.room_type || "",
        act: encounter.act || "",
        tags: deriveTagsFromText(
          buildTextBlob([
            encounter.name,
            encounter.room_type,
            encounter.act,
            monsterNames.join(" "),
            asArray(encounter.tags).join(" "),
          ]),
          [
            normalizeName(encounter.room_type || "encounter"),
            monsterNames.length > 1 ? "multi_enemy" : "single_enemy",
            "encounter",
          ]
        ),
        summary:
          (encounter.room_type || "Encounter") +
          (encounter.act ? " · " + encounter.act : "") +
          (monsterNames.length ? " · " + monsterNames.join(", ") : ""),
        note:
          (encounter.room_type || "Encounter") +
          (monsterNames.length ? " · " + monsterNames.join(", ") : ""),
        monsters: monsterNames,
        isWeak: Boolean(encounter.is_weak),
      };
    });

    return Object.keys(threatMap)
      .map(function (key) {
        return threatMap[key];
      })
      .sort(function (left, right) {
        return left.name.localeCompare(right.name);
      });
  }

  function buildPatchLabel(manifest) {
    var date = String((manifest && manifest.fetchedAt) || "").slice(0, 10);
    return "Spire Codex sync" + (date ? " · " + date : "");
  }

  function buildKnowledge(payload) {
    var manifest = payload.manifest || {};
    var strategyMeta = payload.strategyMeta || {};
    var characterOverlays = (payload.characterOverlays || []).reduce(function (accumulator, entry) {
      accumulator[normalizeName(entry.id || entry.name)] = entry;
      return accumulator;
    }, {});
    var factCards = asArray(payload.cards).map(function (card) {
      return {
        id: normalizeName(card.id || card.name),
        sourceId: card.id,
        name: card.name,
        character: mapCharacterId(card.color),
        type: card.type || card.type_key || "",
        cost:
          typeof card.cost === "number"
            ? card.cost
            : card.is_x_cost
              ? -1
              : card.is_x_star_cost
                ? -2
                : null,
        rarity: card.rarity_key || card.rarity || "",
        tags: buildCardTags(card),
        note: stripMarkup(card.description || card.upgrade_description || ""),
        description: stripMarkup(card.description || ""),
        upgradeDescription: stripMarkup(card.upgrade_description || ""),
        keywords: asArray(card.keywords),
        damage: card.damage,
        block: card.block,
        draw: card.cards_draw,
        energyGain: card.energy_gain,
      };
    });
    var factRelics = asArray(payload.relics).map(function (relic) {
      return {
        id: normalizeName(relic.id || relic.name),
        sourceId: relic.id,
        name: relic.name,
        character: mapCharacterId(relic.pool),
        type: "Relic",
        rarity: relic.rarity_key || relic.rarity || "",
        tags: buildRelicTags(relic),
        note: stripMarkup(relic.description || ""),
        description: stripMarkup(relic.description || ""),
        pool: relic.pool || "shared",
      };
    });
    var factPotions = asArray(payload.potions).map(function (potion) {
      return {
        id: normalizeName(potion.id || potion.name),
        sourceId: potion.id,
        name: potion.name,
        character: mapCharacterId(potion.pool),
        type: "Potion",
        rarity: potion.rarity_key || potion.rarity || "",
        tags: buildPotionTags(potion),
        note: stripMarkup(potion.description || ""),
        description: stripMarkup(potion.description || ""),
        pool: potion.pool || "shared",
      };
    });
    var entityIndex = buildCharacterIndex(factCards, factRelics);
    var characters = asArray(payload.characters).map(function (character) {
      return buildCharacterRecord(
        character,
        characterOverlays[mapCharacterId(character.id || character.color)],
        entityIndex
      );
    });
    var mechanics = buildMechanics(payload.mechanicOverlays, payload.keywords, payload.orbs);
    var notes = asArray(payload.rules).map(function (note) {
      return Object.assign({}, note, {
        patch: buildPatchLabel(manifest),
      });
    });
    var threats = buildThreatRecords(payload.monsters, payload.encounters);

    return {
      meta: {
        title: strategyMeta.title || "Spiremind",
        patch: buildPatchLabel(manifest),
        snapshotDate: String((manifest && manifest.fetchedAt) || "").slice(0, 10),
        refreshMode: "spire_codex_sync",
        description:
          strategyMeta.description ||
          "A local Slay the Spire 2 coaching workspace grounded in a synced Spire Codex fact snapshot plus a small local strategy layer.",
        sources: [
          {
            label: "Spire Codex GitHub",
            href: "https://github.com/ptrlrd/spire-codex",
          },
          {
            label: "Spire Codex API",
            href: "https://spire-codex.com/developers",
          },
        ],
        groundTruth: {
          provider: "spire_codex",
          fetchedAt: manifest.fetchedAt || "",
          fileCounts: manifest.files || {},
        },
      },
      noteTypes: asArray(strategyMeta.noteTypes),
      characters: characters,
      mechanics: mechanics,
      cards: factCards,
      relics: factRelics,
      potions: factPotions,
      monsters: asArray(payload.monsters),
      encounters: asArray(payload.encounters),
      threats: threats,
      keywords: asArray(payload.keywords),
      orbs: asArray(payload.orbs),
      intents: asArray(payload.intents),
      acts: asArray(payload.acts),
      powers: asArray(payload.powers),
      notes: notes,
      sampleRuns: asArray(payload.sampleRuns),
    };
  }

  function loadKnowledge() {
    return Promise.all([
      fetchJson("./data/spire-codex/manifest.json"),
      fetchJson("./data/strategy/meta.json"),
      fetchJson("./data/strategy/character-overlays.json"),
      fetchJson("./data/strategy/mechanic-overlays.json"),
      fetchJson("./data/strategy/rules.json"),
      fetchJson("./data/strategy/sample-runs.json"),
      fetchJson("./data/spire-codex/cards.json"),
      fetchJson("./data/spire-codex/characters.json"),
      fetchJson("./data/spire-codex/relics.json"),
      fetchJson("./data/spire-codex/potions.json"),
      fetchJson("./data/spire-codex/monsters.json"),
      fetchJson("./data/spire-codex/encounters.json"),
      fetchJson("./data/spire-codex/keywords.json"),
      fetchJson("./data/spire-codex/orbs.json"),
      fetchJson("./data/spire-codex/intents.json"),
      fetchJson("./data/spire-codex/acts.json"),
      fetchJson("./data/spire-codex/powers.json"),
    ]).then(function (parts) {
      var knowledge = buildKnowledge({
        manifest: parts[0],
        strategyMeta: parts[1],
        characterOverlays: parts[2],
        mechanicOverlays: parts[3],
        rules: parts[4],
        sampleRuns: parts[5],
        cards: parts[6],
        characters: parts[7],
        relics: parts[8],
        potions: parts[9],
        monsters: parts[10],
        encounters: parts[11],
        keywords: parts[12],
        orbs: parts[13],
        intents: parts[14],
        acts: parts[15],
        powers: parts[16],
      });

      root.STS2_KNOWLEDGE = knowledge;
      return knowledge;
    });
  }

  root.STS2_KNOWLEDGE_PROMISE = loadKnowledge();
})(typeof globalThis !== "undefined" ? globalThis : this);
