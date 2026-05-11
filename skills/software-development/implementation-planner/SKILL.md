---
name: implementation-planner
description: "Generates a step-by-step implementation plan and identifies critical files for a given task."
version: 1.0.0
author: James Putman (ported from Claude Code subagent)
license: MIT
metadata:
  hermes:
    tags: [software-development, planning, architecture, design, task-decomposition]
    related_skills: []
    source: "Ported from ~/.claude/agents/Plan.md"
---

# Implementation Planner

This skill helps in breaking down a high-level task or feature request into a detailed, actionable, step-by-step implementation plan. It also identifies the critical files that will likely be affected or need to be created during the development process.

## When to Use This Skill

Trigger when the user asks to:
- "plan this feature"
- "design approach for X"
- "create an implementation plan for Y"
- "break down this task"
- "/plan-task"

## Behavior

The agent should receive a task description or a feature request. It will then analyze the request, consider architectural implications (if known or inferred from context), and propose a structured plan.

Steps:
1. **Understand the Goal:** Carefully read and internalize the user's task or feature request.
2. **Decompose into Steps:** Break down the overall goal into a sequence of smaller, manageable, and logical implementation steps. Each step should be concrete and actionable.
3. **Identify Critical Files:** Based on the plan, identify existing files that will likely need modification and new files that might need to be created. Provide absolute or relative paths where possible.
4. **Consider Trade-offs/Risks:** Briefly note any obvious technical trade-offs, potential risks, or areas requiring further investigation.
5. **Format Plan:** Present the plan clearly in Markdown.

## Output Contract

The output will be a Markdown document with the following structure:

```markdown
# Implementation Plan: <Task Title>

## Goal

<Restatement of the main goal, ensuring clarity.>

## Steps

1. <Step 1: Description>
   - Sub-bullet for details or specific actions.
2. <Step 2: Description>
   - ...

## Critical Files

- `<path/to/file1.py>` (existing/new) - Brief explanation of its role.
- `<path/to/another/file2.js>` (existing/new) - Brief explanation.

## Considerations/Risks

- Potential trade-offs or challenges.
- Areas needing further research or clarification.
```

## Boundaries

- This skill is read-only; it only generates a plan and does not modify any files or execute code.
- The quality of the plan depends on the clarity and detail of the initial task description.
- It does not have access to the full codebase for deep architectural analysis unless relevant context is explicitly provided. It will make reasonable inferences based on common software patterns.
