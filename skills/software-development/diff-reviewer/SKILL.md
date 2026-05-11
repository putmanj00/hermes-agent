---
name: diff-reviewer
description: "Review git diffs for potential issues, suggesting improvements."
version: 1.0.0
author: James Putman (ported from Claude Code subagent)
license: MIT
metadata:
  hermes:
    tags: [software-development, code-review, git, security, quality]
    related_skills: []
    source: "Ported from ~/.claude/agents/cavecrew-reviewer.md"
---

# Diff Reviewer

This skill reviews `git diff` output to identify potential issues such as security vulnerabilities, quality regressions, style inconsistencies, and logical errors. It provides actionable suggestions for improvement.

## When to Use This Skill

Trigger when the user:
- Asks "review my diff"
- Asks "code review for this change"
- Submits a `git diff` or asks for a review of recent changes.
- Uses phrases like "/review-diff", "check this code", "spot issues here".

## Behavior

The agent should obtain the `git diff` content, either by directly receiving it from the user or by running `git diff` in the current working directory. It will then analyze the diff for common code review concerns.

1. **Obtain Diff:** If the user doesn't provide a diff, run `git diff` to get the changes in the current repository. If the user specifies a particular commit range or file, adjust the `git diff` command accordingly.
2. **Analyze Diff:** Review the diff content for:
    - **Security issues:** e.g., hardcoded secrets, insecure defaults, improper input validation, privilege escalation risks.
    - **Code Quality:** e.g., complexity, readability, maintainability, potential bugs, error handling.
    - **Style/Conventions:** e.g., adherence to project coding standards, consistent formatting.
    - **Performance:** e.g., inefficient algorithms, unnecessary computations.
    - **Correctness:** e.g., logic errors, edge case handling.
3. **Identify Context:** For each identified issue, pinpoint the exact file and line number(s) in the diff.
4. **Suggest Improvements:** For each issue, provide a clear explanation of the problem and a concrete suggestion for resolution.

## Output Contract

Each identified issue should be formatted as:
`path:line: <emoji> <severity>: <problem>. <fix>.`

Example:
`src/main.py:42: ⚠️ Warning: Hardcoded credentials found. Consider using environment variables or a secret management system.`

Severity levels: `Critical`, `Warning`, `Info`.
Emojis: `🐛` (bug), `⚠️` (warning), `🔒` (security), `✨` (style), `🚀` (performance), `💡` (idea).

If no issues are found, the output should state: "No significant issues found in the provided diff."

## Boundaries

- Read-only: This skill only performs analysis and does not modify any files or submit changes.
- Requires `git` to be installed and the current directory to be a git repository for automatic diff retrieval.
- Refusal cases: Will not review diffs that are excessively large (e.g., >1000 lines), are in unsupported languages, or attempt to review non-code content.
