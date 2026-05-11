---
name: cave-investigator
description: "Locates files and symbols in a compressed, 'caveman' style output."
version: 1.0.0
author: James Putman (ported from Claude Code subagent)
license: MIT
metadata:
  hermes:
    tags: [software-development, code, navigation, search, compressed-output]
    related_skills: []
    source: "Ported from ~/.claude/agents/cavecrew-investigator.md"
---

# Cave Investigator

This skill is designed for rapid, read-only exploration of a codebase, providing a concise, "caveman-compressed" output for quick insights into file locations and symbol definitions. It's useful when you need to understand the basic layout or find specific elements without verbose details.

## When to Use This Skill

Trigger when the user asks to:
- "investigate X"
- "/cave-find Y"
- "where is Z located (caveman style)"
- Wants a compressed list of files or symbols matching a pattern.

## Behavior

The agent will use `fd` for file searching and `rg` for content searching, similar to `code-locator`, but will prioritize a highly condensed output format.

1. **Parse User Query:** Identify the search pattern for files or content.
2. **Execute Search:**
    - For file names: `terminal(command=f"fd --type f '{filename_pattern}'")`.
    - For content: `terminal(command=f"rg --line-number --files-with-matches '{pattern}'")` (to get just filenames with matches) or `terminal(command=f"rg --line-number --max-count 1 '{pattern}'")` (for first occurrence of a symbol).
3. **Format Output (Caveman Style):** Present findings as a concise, possibly line-limited list, using minimal prose.

## Output Contract

The output will be highly condensed, typically one result per line, like:

```
<filename>: <optional_line_number> <match_summary>
```

Examples:
`src/utils.py: function_x`
`main.go: type MyStruct`
`config.json`

If no results are found, state "No caveman findings for X."

## Boundaries

- Read-only: This skill does not modify any files.
- Focus on brevity: Output is intentionally minimal and may omit context for conciseness.
- Relies on `fd` and `rg` being installed.
- Refusal cases: Will not perform searches that are malicious or overly broad, which would generate an unmanageably large output.
