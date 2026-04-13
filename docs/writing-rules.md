# Writing rules

`claude-scored-memory` ships as a framework: the scoring engine, storage,
and hook wiring are done for you, but the rules that decide what counts as
a "bad response" are your job. This doc explains the YAML format and how
rules are evaluated.

## Where rules live

`~/.claude/scored-memory/compliance-rules.yaml`

The `install` command creates this file with an empty `rules: []` body.
You edit it; nothing else touches it. Restart Claude Code after editing —
rules are loaded fresh on every Stop hook invocation, but already-stored
violations live in SQLite and aren't affected by rule edits.

## File format

```yaml
rules:
  - id: behavior.no_pandering
    category: behavior
    severity: 2.0
    description: "Validating the user without action"
    detection_patterns:
      - "\\bi hear you\\b"
      - "\\byou'?re.*right\\b.*without.*(action|doing)"
    context_keywords:
      - "feedback"
      - "criticism"
```

### Fields

- **`id`** — unique identifier. Dotted namespaces (`category.name`) are a
  convention, not a requirement. Used as the violation primary key alongside
  the matched pattern string.
- **`category`** — free-form string. Groups rules in `stats` output and can
  be used to filter `list --category`.
- **`severity`** — float multiplier applied to the composite score.
  `1.0` is "normal," `2.0`+ is "critical." Use sparingly; severity is the
  only knob that can push a new violation above the `min_score` threshold
  on its first appearance.
- **`description`** — human-readable. Not used by the engine, but shown in
  `rules validate` output.
- **`detection_patterns`** — list of regex patterns. Matched case-insensitively
  against the assistant's response text. The **first** match per rule counts;
  the rest are ignored for that turn. One rule can fire at most once per turn,
  but can fire on many different turns with different patterns (each unique
  `(rule_id, pattern)` pair is a separate row in the violation table).
- **`context_keywords`** *(optional)* — reserved for future use; the current
  engine does not consult them. Safe to omit.

## Scoring

Every stored violation is scored each time it's considered for injection:

```
score = min(frequency, 10) / 10          # freq cap at 10
      * 2^(-days_since_last_seen / 7)    # 7-day half-life
      * severity                         # rule-declared multiplier
      * cosine(query_prompt, violation)  # semantic relevance tiebreaker
```

Only violations above `query.min_score` (default `0.05`) are returned.
The top `query.top_k` (default `5`) are formatted as an XML block and
injected into the next turn's system context.

**Implications for rule authors:**
- A rule that fires once, a week ago, at `severity=1.0` has a score of
  ~0.05 — right at the default floor. If you want a single occurrence
  to surface immediately, set `severity: 2.0` or higher.
- Rules that never fire on reality contribute nothing. Rules that
  fire constantly dominate injection until `frequency` saturates at 10.
- Old violations decay exponentially. After a month, a once-frequent
  violation is down to ~5% of its peak score. Use `claude-scored-memory
  archive --stale-days 30` to purge them.

## Regex notes

Patterns use Python's `re` module with `re.IGNORECASE`. Common gotchas:

- YAML swallows one backslash. Write `\\b` for a word boundary.
- Use `\\b` aggressively. Without word boundaries, `\\bi\\b` matches a
  standalone "i" but not the "i" in "fish".
- Don't anchor with `^` or `$` unless you really mean "start/end of the
  whole assistant message" — assistant turns are often thousands of chars.
- Test your patterns against real assistant output:
  ```bash
  claude-scored-memory tail   # watch matches fire in real time
  ```

## Examples

See `docs/example-rules/` in the package for copy-paste starting points:

- **`behavioral.yaml`** — pandering, empty promises, answering from memory
  without searching, overcorrection after feedback.
- **`security.yaml`** — committing secrets, running unquoted shell
  interpolation.
- **`unverified-claims.yaml`** — "should work", "probably fine", "I assume".
  Directly targets the rushed-answer failure mode.

These are examples only — the `install` command does not copy them into
your rules file. Read them, pick what fits, paste it into
`~/.claude/scored-memory/compliance-rules.yaml`, and edit to taste.

## Debugging

```bash
claude-scored-memory rules validate     # parse and list all loaded rules
claude-scored-memory query "text"       # dry-run the injection for a given prompt
claude-scored-memory list                # all stored violations
claude-scored-memory show <id>           # detail + current score for one violation
claude-scored-memory stats               # counts by category
claude-scored-memory tail                # live log of hook activity
```

If a rule never fires when you expect it to, the most common causes are:

1. The regex doesn't match — test it with `python -c "import re; print(re.search(r'pattern', 'text', re.IGNORECASE))"`.
2. The rule was edited but Claude Code wasn't restarted — rules are loaded
   on every Stop hook call, but if the hook never runs (no rules file,
   disabled, crash), no loading happens. Check `claude-scored-memory tail`.
3. The violation fired but was scored below `min_score`. Lower `query.min_score`
   in `config.toml`, or raise the rule's `severity`.
