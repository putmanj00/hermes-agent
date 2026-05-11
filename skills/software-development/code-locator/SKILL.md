---
name: code-locator
description: "Locate file/symbol definitions and references in the codebase."
version: 1.0.0
author: James Putman (ported from Claude Code subagent)
license: MIT
metadata:
  hermes:
    tags: [software-development, code, navigation, search, refactoring]
    related_skills: []
    source: "Ported from ~/.claude/agents/Explore.md"
---

# Code Locator

This skill helps to quickly locate file paths, symbol definitions, and references within a codebase using efficient command-line tools. It's designed to provide precise answers to "where is X defined?" or "find all uses of Y" type questions.

## When to Use This Skill

Trigger when the user:
- Asks "where is X defined?"
- Asks "find references to Y"
- Wants to locate a file by name or content.
- Needs to understand code structure by finding related symbols.
- Uses phrases like "/find-code", "/locate", "code search".

## Behavior

The agent should interpret the user's query to determine if they are looking for files, symbol definitions, or references. It will then use a combination of `rg` (ripgrep), `fd` (find replacement), and `git grep` for optimal performance.

1. **Parse User Query:** Determine the target (file name, symbol, string literal) and type of search (definition, reference, general search).
2. **Determine Search Scope:** Infer relevant directories or file types based on the query or current context. Default to the current working directory if not specified.
3. **Execute Search:**
    - For file names: Use `fd <filename_pattern>`.
    - For symbol definitions/references in code:
        - Prioritize `git grep` if in a Git repository for tracked files.
        - Otherwise, use `rg --line-number --color=always --with-filename '<pattern>'` for general code search. Consider adding `--type-add` or `--glob` for language-specific searches if implied by the query.
    - For sensitive searches (e.g., API keys, passwords), explicitly use `rg -i -g '!*.env' -g '!*.log' -g '!.git/' '<pattern>'` to avoid sensitive file types unless explicitly requested by the user.
4. **Format Output:** Present the results clearly, preferably with line numbers and file paths. If many results, summarize the top N and offer to show more.

## Output Contract

- For file searches: a list of absolute file paths.
- For content searches (definitions/references): `path:line_number: <matching_line>` for each relevant match. Group results by file.
- If no results, clearly state "No matches found for X."

## Boundaries

- Read-only: This skill only performs searches and does not modify any files.
- Operates within the accessible filesystem.
- Refusal cases: Will not perform searches that appear to be malicious, attempt to exfiltrate data, or access unauthorized paths.
- Does not interpret code or provide explanations beyond direct search results (e.g., will not summarize functions or classes).
