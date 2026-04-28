# Knowledge Base

This KB is Markdown-first. It is built for an agent that needs fast, targeted reads while playing Slay the Spire 2.

## Read Order

1. `manual/` for stable play policy.
2. `lessons/applied/` for learned user preferences and scenario rules.
3. `wiki/current/` for game facts, interactions, and update history.
4. `logs/` only for active-run context.

`lessons/pending/` is review space. Pending lessons should not guide future runs until accepted.

## Maintenance

```bash
node scripts/sync_wiki_kb.mjs
node scripts/rebuild_catalog.mjs
node scripts/find_kb.mjs "card or relic name"
```

All wiki pages should include frontmatter with title, slug, source URL, fetched date, and checksum.

