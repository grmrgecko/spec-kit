---
description: Create or update the feature specification from a natural language feature description.
handoffs:
  - label: Build Technical Plan
    agent: speckit.plan
    prompt: Create a plan for the spec. I am building with...
  - label: Clarify Spec Requirements
    agent: speckit.clarify
    prompt: Clarify specification requirements
    send: true
scripts:
  sh: scripts/bash/resolve-template.sh spec-template --json
  ps: scripts/powershell/resolve-template.ps1 spec-template -Json
  py: scripts/python/resolve_template.py spec-template --json
---

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## Pre-Execution Checks

**Check for extension hooks (before specification)**:
- Check if `.specify/extensions.yml` exists in the project root.
- If it exists, read it and look for entries under the `hooks.before_specify` key
- If the YAML cannot be parsed or is invalid, do not skip silently: tell the user that `.specify/extensions.yml` could not be read (include the parser error) and that no hooks were checked, including any mandatory (`optional: false`) hooks registered there, then continue normally
- Filter out hooks where `enabled` is explicitly `false`. Treat hooks without an `enabled` field as enabled by default.
- For each remaining hook, do **not** attempt to interpret or evaluate hook `condition` expressions:
  - If the hook has no `condition` field, or it is null/empty, treat the hook as executable
  - If the hook defines a non-empty `condition`, skip the hook and leave condition evaluation to the HookExecutor implementation
- For each executable hook, output the following based on its `optional` flag:
  - **Optional hook** (`optional: true`):
    ```
    ## Extension Hooks

    **Optional Pre-Hook**: {extension}
    Command: `/{command}`
    Description: {description}

    Prompt: {prompt}
    To execute: `/{command}`
    ```
  - **Mandatory hook** (`optional: false`):
    ```
    ## Extension Hooks

    **Automatic Pre-Hook**: {extension}
    Executing: `/{command}`
    EXECUTE_COMMAND: {command}

    Wait for the result of the hook command before proceeding to the Outline.
    ```
    After emitting the block above you MUST actually invoke the hook and wait for it to finish before continuing. Run it the same way you would run the command yourself in this agent/session (the invocation may differ from the literal `{command}` id shown above, e.g. a skills-mode agent runs it as `/skill:speckit-...` or `$speckit-...`). Emitting the block alone does not run the hook.
- If no hooks are registered or `.specify/extensions.yml` does not exist, skip silently

## Outline

The text the user typed after `__SPECKIT_COMMAND_SPECIFY__` in the triggering message **is** the feature description. Assume you always have it available in this conversation even if `{ARGS}` appears literally below. Do not ask the user to repeat it unless they provided an empty command.

### Spec Root

The spec root is the directory that holds feature directories. It is `specs/` unless the project has sub projects that keep their own specs (for example `apps/web/specs`). Resolve it in this order:

1. If the user explicitly named a spec root (for example `--spec-root apps/web/specs` in the arguments), use it and remove the `--spec-root <dir>` token from the feature description. If the user explicitly provided `SPECIFY_FEATURE_DIRECTORY`, its parent directory is the spec root.
2. Otherwise, if the `SPECIFY_SPEC_ROOT` environment variable is set, use it.
3. Otherwise, if `.specify/spec-roots.yml` exists, read its `spec_roots` list. Each entry has a `path` and a `description`. Pick the entry whose description matches the feature description. If more than one entry fits, or none clearly does, ask the user which one to use and list each `path` with its description. If the file cannot be parsed, tell the user (include the parser error) and ask which spec root to use.
4. Otherwise, use `specs/`.

A relative spec root is relative to the project root (the directory that contains `.specify/`). The spec root's parent directory must already exist. If it does not, stop and tell the user instead of creating it, because the path is probably a typo. Create the spec root itself if it does not exist yet. Call the result `SPEC_ROOT` and name it in the completion report.

This choice depends only on the user input and the project files, so when a `before_specify` hook creates a git branch, resolve `SPEC_ROOT` before running that hook and pass `--spec-root SPEC_ROOT` (PowerShell: `-SpecRoot SPEC_ROOT`) to its script. Branch numbering then also counts the features already in `SPEC_ROOT`.

### Feature Scope

One spec describes one capability. A request such as "build this app", "rebuild the GUI", or "match everything the old version does" names a product, and a product holds several capabilities. Do this check before the steps below, so that each capability is matched on its own.

- If `SPEC_ROOT/roadmap.md` exists, read it. If the user named one of its entries (for example `R3`) or asked for the next one, that entry is the feature description. For "next", take the first `planned` entry whose dependencies are all `done`. If no entry is ready, tell the user what each remaining entry is waiting for and stop.
- If the user explicitly asked for a single spec, or named the feature directory or the existing spec to use, follow that instruction and do not split.
- Otherwise, list the capabilities in the request. When it refers to an existing app, document, or codebase for its scope, read enough of that source to list what it covers. Two parts are separate capabilities when each has its own user stories and success criteria, and each could be built, tested, and later changed without rewriting the other's requirements.
- **Keep it as one feature** when the parts only make sense together. Do not split by technical layer (UI, API, storage), by single action (create, edit, delete), or by user story. Several user stories in one spec are normal.
- **Split it** when there are two or more separate capabilities. Then:
  1. Draw up one entry per capability, ordered so that dependencies come first. Give each a scope boundary that says what is in and which entry owns what is left out. Put a requirement that several entries share in the entry that owns the behavior, and have the others refer to it. The first entry must still deliver something that can be demonstrated.
  2. Show the user the proposed entries and ask them to confirm, change, or decline the split before writing anything. If they decline, continue with one spec. If nobody can answer (a non-interactive run), use the proposed split and say so in the completion report.
  3. Write the entries to `SPEC_ROOT/roadmap.md`, creating `SPEC_ROOT` if needed. If the file exists, add rows to it and continue its numbering. Never renumber or reuse an ID.

     ```markdown
     # Roadmap

     **Status legend**: planned, in-progress, done

     | ID | Feature | Intent | Scope boundary | Depends on | Status | Spec |
     |----|---------|--------|----------------|------------|--------|------|
     | R1 | [name] | [one line] | [what is in; what belongs to another entry] | - | planned | - |
     ```

  4. Specify only the first entry in this run. From here on, that entry is the feature description. Leave the other entries `planned`; each gets its own `__SPECKIT_COMMAND_SPECIFY__` run.

When the feature comes from a roadmap entry, start the spec's `Input` line with `Roadmap entry R1.` (using the real ID), keep the spec inside the entry's scope boundary, and after writing the spec set the entry's `Spec` column to the feature directory and its `Status` to `in-progress`.

### Steps

Given that feature description, do this:

1. **Decide whether this change belongs in an existing spec**:

   Specs are organized by logical feature area, not by request. Before creating anything, check whether an existing spec already owns the behavior the user is describing.

   - If the user explicitly asked for a new spec, or explicitly named the spec to update, follow that instruction and skip the rest of this step.
   - Otherwise, list the directories under `SPEC_ROOT` and read the title, overview, user stories, and functional requirements of each `spec.md`. Stop reading as soon as the decision is clear.
   - **Update an existing spec** when the description modifies, extends, refines, or fixes behavior that spec already describes, or adds something that only makes sense as part of that feature. Examples: a new option on an existing command, a changed validation rule, a newly discovered edge case, a bug fix in existing behavior, a follow-up ask about the same feature.
   - **Create a new spec** when the description introduces a capability that stands on its own, with its own user stories and success criteria, even if it touches the same code as an existing spec.
   - A spec that covers a whole product does not own every later request about that product. If the description is a capability of its own, create a new spec for it, and tell the user in the completion report that the broad spec could be split.
   - If two or more existing specs are equally plausible owners, or it is genuinely unclear whether the change is a refinement or a new capability, ask the user which spec to use before writing anything. List the candidates with one line each on why they fit, plus the option to create a new spec.

   Record the decision (`CREATE` or `UPDATE <existing directory>`) and the reason for the completion report.

   **When updating an existing spec**:
   - Set `SPECIFY_FEATURE_DIRECTORY` to the existing directory and `SPEC_FILE` to its `spec.md`.
   - Skip the short name in step 2 and the directory and file creation in step 4. Do not copy the template over the existing spec. Still persist `.specify/feature.json` as described in step 4.
   - If a `before_specify` hook already created a branch, keep it. The branch and the spec directory are independent.
   - In steps 7 and 8, integrate the change into the existing spec in place. Add or edit user stories, requirements, success criteria, edge cases, and assumptions so the spec reads as one coherent description of how the feature should now behave. Do not append a "changes" section or a second copy of any section. Keep existing IDs stable and continue the numbering for new ones. Append the new description to the `Input` line.
   - If the directory already holds `plan.md`, `tasks.md`, or other downstream artifacts, leave them alone here and say in the completion report that they predate this change and need refreshing with `__SPECKIT_COMMAND_PLAN__` and `__SPECKIT_COMMAND_TASKS__`.

2. **Generate a concise short name** (2-4 words) for the feature:
   - Analyze the feature description and extract the most meaningful keywords
   - Create a 2-4 word short name that captures the essence of the feature
   - Use action-noun format when possible (e.g., "add-user-auth", "fix-payment-bug")
   - Preserve technical terms and acronyms (OAuth2, API, JWT, etc.)
   - Keep it concise but descriptive enough to understand the feature at a glance
   - Examples:
     - "I want to add user authentication" → "user-auth"
     - "Implement OAuth2 integration for the API" → "oauth2-api-integration"
     - "Create a dashboard for analytics" → "analytics-dashboard"
     - "Fix payment processing timeout bug" → "fix-payment-timeout"

3. **Branch creation** (optional, via hook):

   If a `before_specify` hook ran successfully in the Pre-Execution Checks above, it will have created/switched to a git branch and output JSON containing `BRANCH_NAME` and `FEATURE_NUM`. Note these values for reference, but the branch name does **not** dictate the spec directory name.

   If the user explicitly provided `GIT_BRANCH_NAME`, pass it through to the hook so the branch script uses the exact value as the branch name (bypassing all prefix/suffix generation).

4. **Create the spec feature directory**:

   If step 1 decided to update an existing spec, skip the directory and file creation below. Only persist `.specify/feature.json` with the existing directory.

   Specs live under `SPEC_ROOT` (chosen in the Spec Root section) unless the user explicitly provides `SPECIFY_FEATURE_DIRECTORY`.

   **Resolution order for `SPECIFY_FEATURE_DIRECTORY`**:
   1. If the user explicitly provided `SPECIFY_FEATURE_DIRECTORY` (e.g., via environment variable, argument, or configuration), use it as-is
   2. Otherwise, auto-generate it under `SPEC_ROOT`:
      - Check `.specify/init-options.json` for `feature_numbering` (preferred) or `branch_numbering` (deprecated, migration only — will be removed in a future release)
      - If `"timestamp"`: prefix is `YYYYMMDD-HHMMSS` (current timestamp)
      - If `"sequential"` or absent: prefix is `NNN` (next available 3-digit number after scanning existing directories in `SPEC_ROOT`; each spec root numbers its features independently)
      - Construct the directory name: `<prefix>-<short-name>` (e.g., `003-user-auth` or `20260319-143022-user-auth`)
      - Set `SPECIFY_FEATURE_DIRECTORY` to `SPEC_ROOT/<directory-name>` (e.g., `specs/003-user-auth` or `apps/web/specs/003-user-auth`)
      - If `branch_numbering` was used (and `feature_numbering` was absent), emit a one-line warning: "⚠️ `branch_numbering` in init-options.json is deprecated. Rename to `feature_numbering`."

   **Create the directory and spec file**:
   - Run `{SCRIPT}` from the repository root and parse `TEMPLATE_CONTENT` as the active `spec-template`. The shared resolver composes project overrides, preset layers, and extension layers over the core template, including `append`, `prepend`, and `wrap` strategies. If it fails, stop and report the resolution error; do not continue with only one contributing template layer.
   - `mkdir -p SPECIFY_FEATURE_DIRECTORY`
   - Write `TEMPLATE_CONTENT` to `SPECIFY_FEATURE_DIRECTORY/spec.md` as the starting point. Do not copy a template file from disk instead: when a preset composes `spec-template`, no single file holds the full template.
   - Set `SPEC_FILE` to `SPECIFY_FEATURE_DIRECTORY/spec.md`
   - Persist the resolved path to `.specify/feature.json`:
     ```json
     {
       "feature_directory": "<resolved feature dir>"
     }
     ```
     Write the actual resolved directory path value, relative to the project root (for example, `specs/003-user-auth` or `apps/web/specs/003-user-auth`), not the literal string `SPECIFY_FEATURE_DIRECTORY`.
     This allows downstream commands (`__SPECKIT_COMMAND_PLAN__`, `__SPECKIT_COMMAND_TASKS__`, etc.) to locate the feature directory without relying on git branch name conventions.

   **IMPORTANT**:
   - You must only create one feature per `__SPECKIT_COMMAND_SPECIFY__` invocation
   - The spec directory name and the git branch name are independent — they may be the same but that is the user's choice
   - The spec directory and file are always created by this command, never by the hook

5. Use `TEMPLATE_CONTENT` to understand required sections.

6. **IF EXISTS**: Load `/memory/constitution.md` for project principles and governance constraints. **IF EXISTS**: Also load `constitution.md` in `SPEC_ROOT`, the sub project constitution. It adds to the project constitution, and where the two conflict, the sub project constitution wins for this feature.

7. Follow this execution flow:
    1. Parse user description from arguments
       If empty: ERROR "No feature description provided"
    2. Extract key concepts from description
       Identify: actors, actions, data, constraints
    3. For unclear aspects:
       - Make informed guesses based on context and industry standards
       - Only mark with [NEEDS CLARIFICATION: specific question] if:
         - The choice significantly impacts feature scope or user experience
         - Multiple reasonable interpretations exist with different implications
         - No reasonable default exists
       - **LIMIT: Maximum 3 [NEEDS CLARIFICATION] markers total**
       - Prioritize clarifications by impact: scope > security/privacy > user experience > technical details
    4. Fill User Scenarios & Testing section
       If no clear user flow: ERROR "Cannot determine user scenarios"
    5. Generate Functional Requirements
       Each requirement must be testable
       Use reasonable defaults for unspecified details (document assumptions in Assumptions section)
    6. Define Success Criteria
       Create measurable, technology-agnostic outcomes
       Include both quantitative metrics (time, performance, volume) and qualitative measures (user satisfaction, task completion)
       Each criterion must be verifiable without implementation details
    7. Identify Key Entities (if data involved)
    8. Return: SUCCESS (spec ready for planning)

8. Write the specification to SPEC_FILE using the template structure, replacing placeholders with concrete details derived from the feature description (arguments) while preserving section order and headings.

9. **Specification Quality Validation**: After writing the initial spec, validate it against quality criteria:

   a. **Create Spec Quality Checklist**: Generate a checklist file at `SPECIFY_FEATURE_DIRECTORY/checklists/requirements.md` using the checklist template structure with these validation items. If the file already exists from an earlier run, replace it; the checklist validates the spec as it stands now:

      ```markdown
      # Specification Quality Checklist: [FEATURE NAME]

      **Purpose**: Validate specification completeness and quality before proceeding to planning
      **Created**: [DATE]
      **Feature**: [Link to spec.md]

      ## Content Quality

      - [ ] No implementation details (languages, frameworks, APIs)
      - [ ] Focused on user value and business needs
      - [ ] Written for non-technical stakeholders
      - [ ] All mandatory sections completed

      ## Requirement Completeness

      - [ ] No [NEEDS CLARIFICATION] markers remain
      - [ ] Requirements are testable and unambiguous
      - [ ] Success criteria are measurable
      - [ ] Success criteria are technology-agnostic (no implementation details)
      - [ ] All acceptance scenarios are defined
      - [ ] Edge cases are identified
      - [ ] Scope is clearly bounded
      - [ ] Dependencies and assumptions identified

      ## Feature Readiness

      - [ ] All functional requirements have clear acceptance criteria
      - [ ] User scenarios cover primary flows
      - [ ] Feature meets measurable outcomes defined in Success Criteria
      - [ ] No implementation details leak into specification

      ## Notes

      - Items marked incomplete require spec updates before `__SPECKIT_COMMAND_CLARIFY__` or `__SPECKIT_COMMAND_PLAN__`
      ```

   b. **Run Validation Check**: Review the spec against each checklist item:
      - For each item, determine if it passes or fails
      - Document specific issues found (quote relevant spec sections)

   c. **Handle Validation Results**:

      - **If all items pass**: Mark checklist complete and proceed to the Mandatory Post-Execution Hooks section

      - **If items fail (excluding [NEEDS CLARIFICATION])**:
        1. List the failing items and specific issues
        2. Update the spec to address each issue
        3. Re-run validation until all items pass (max 3 iterations)
        4. If still failing after 3 iterations, document remaining issues in checklist notes and warn user

      - **If [NEEDS CLARIFICATION] markers remain**:
        1. Extract all [NEEDS CLARIFICATION: ...] markers from the spec
        2. **LIMIT CHECK**: If more than 3 markers exist, keep only the 3 most critical (by scope/security/UX impact) and make informed guesses for the rest
        3. For each clarification needed (max 3), present options to user in this format:

           ```markdown
           ## Question [N]: [Topic]

           **Context**: [Quote relevant spec section]

           **What we need to know**: [Specific question from NEEDS CLARIFICATION marker]

           **Suggested Answers**:

           | Option | Answer | Implications |
           |--------|--------|--------------|
           | A      | [First suggested answer] | [What this means for the feature] |
           | B      | [Second suggested answer] | [What this means for the feature] |
           | C      | [Third suggested answer] | [What this means for the feature] |
           | Custom | Provide your own answer | [Explain how to provide custom input] |

           **Your choice**: _[Wait for user response]_
           ```

        4. **CRITICAL - Table Formatting**: Ensure markdown tables are properly formatted:
           - Use consistent spacing with pipes aligned
           - Each cell should have spaces around content: `| Content |` not `|Content|`
           - Header separator must have at least 3 dashes: `|--------|`
           - Test that the table renders correctly in markdown preview
        5. Number questions sequentially (Q1, Q2, Q3 - max 3 total)
        6. Present all questions together before waiting for responses
        7. Wait for user to respond with their choices for all questions (e.g., "Q1: A, Q2: Custom - [details], Q3: B")
        8. Update the spec by replacing each [NEEDS CLARIFICATION] marker with the user's selected or provided answer
        9. Re-run validation after all clarifications are resolved

   d. **Update Checklist**: After each validation iteration, update the checklist file with current pass/fail status

## Mandatory Post-Execution Hooks

**You MUST complete this section before reporting completion to the user.**

Check if `.specify/extensions.yml` exists in the project root.
- If it does not exist, or no hooks are registered under `hooks.after_specify`, skip to the Completion Report.
- If it exists, read it and look for entries under the `hooks.after_specify` key.
- If the YAML cannot be parsed or is invalid, do not skip silently: tell the user that `.specify/extensions.yml` could not be read (include the parser error) and that no hooks were checked, including any mandatory (`optional: false`) hooks registered there, then continue to the Completion Report.
- Filter out hooks where `enabled` is explicitly `false`. Treat hooks without an `enabled` field as enabled by default.
- For each remaining hook, do **not** attempt to interpret or evaluate hook `condition` expressions:
  - If the hook has no `condition` field, or it is null/empty, treat the hook as executable
  - If the hook defines a non-empty `condition`, skip the hook and leave condition evaluation to the HookExecutor implementation
- For each executable hook, output the following based on its `optional` flag:
  - **Mandatory hook** (`optional: false`) — **You MUST emit `EXECUTE_COMMAND:` for each mandatory hook**:
    ```
    ## Extension Hooks

    **Automatic Hook**: {extension}
    Executing: `/{command}`
    EXECUTE_COMMAND: {command}
    ```
    After emitting the block above you MUST actually invoke the hook and wait for it to finish before continuing. Run it the same way you would run the command yourself in this agent/session (the invocation may differ from the literal `{command}` id shown above, e.g. a skills-mode agent runs it as `/skill:speckit-...` or `$speckit-...`). Emitting the block alone does not run the hook.
  - **Optional hook** (`optional: true`):
    ```
    ## Extension Hooks

    **Optional Hook**: {extension}
    Command: `/{command}`
    Description: {description}

    Prompt: {prompt}
    To execute: `/{command}`
    ```

## Completion Report

Report completion to the user with:
- `SPEC_ROOT`: the spec root the feature lives under
- `SPECIFY_FEATURE_DIRECTORY` — the feature directory path
- `SPEC_FILE` — the spec file path
- Whether a new spec was created or an existing spec was updated, and why
- When the request was split or came from a roadmap: the path of `roadmap.md`, the entry specified in this run, and the `planned` entries that remain, with the `__SPECKIT_COMMAND_SPECIFY__` invocation for the next one
- When an existing spec was updated: any downstream artifacts in that directory (`plan.md`, `tasks.md`, ...) that now need refreshing
- Checklist results summary
- Readiness for the next phase (`__SPECKIT_COMMAND_CLARIFY__` or `__SPECKIT_COMMAND_PLAN__`)

**NOTE:** Branch creation is handled by the `before_specify` hook (git extension). Spec directory and file creation are always handled by this core command.

## Quick Guidelines

- Organize specs by logical feature area. One spec describes one coherent capability and grows as that capability changes. Do not create a spec per request, and do not put a whole product in one spec.
- Focus on **WHAT** users need and **WHY**.
- Avoid HOW to implement (no tech stack, APIs, code structure).
- Written for business stakeholders, not developers.
- DO NOT create any checklists that are embedded in the spec. That will be a separate command.

### Section Requirements

- **Mandatory sections**: Must be completed for every feature
- **Optional sections**: Include only when relevant to the feature
- When a section doesn't apply, remove it entirely (don't leave as "N/A")

### For AI Generation

When creating this spec from a user prompt:

1. **Make informed guesses**: Use context, industry standards, and common patterns to fill gaps
2. **Document assumptions**: Record reasonable defaults in the Assumptions section
3. **Limit clarifications**: Maximum 3 [NEEDS CLARIFICATION] markers - use only for critical decisions that:
   - Significantly impact feature scope or user experience
   - Have multiple reasonable interpretations with different implications
   - Lack any reasonable default
4. **Prioritize clarifications**: scope > security/privacy > user experience > technical details
5. **Think like a tester**: Every vague requirement should fail the "testable and unambiguous" checklist item
6. **Common areas needing clarification** (only if no reasonable default exists):
   - Feature scope and boundaries (include/exclude specific use cases)
   - User types and permissions (if multiple conflicting interpretations possible)
   - Security/compliance requirements (when legally/financially significant)

**Examples of reasonable defaults** (don't ask about these):

- Data retention: Industry-standard practices for the domain
- Performance targets: Standard web/mobile app expectations unless specified
- Error handling: User-friendly messages with appropriate fallbacks
- Authentication method: Standard session-based or OAuth2 for web apps
- Integration patterns: Use project-appropriate patterns (REST/GraphQL for web services, function calls for libraries, CLI args for tools, etc.)

### Success Criteria Guidelines

Success criteria must be:

1. **Measurable**: Include specific metrics (time, percentage, count, rate)
2. **Technology-agnostic**: No mention of frameworks, languages, databases, or tools
3. **User-focused**: Describe outcomes from user/business perspective, not system internals
4. **Verifiable**: Can be tested/validated without knowing implementation details
5. **Proportionate to verify**: Checkable with a test that finishes in minutes, using the smallest duration, data set, or load that would expose a failure. Do not set endurance windows (hours or days of uptime, soak runs) unless the user asked for that specific duration.

**Good examples**:

- "Users can complete checkout in under 3 minutes"
- "System supports 10,000 concurrent users"
- "95% of searches return results in under 1 second"
- "Task completion rate improves by 40%"

**Bad examples** (implementation-focused):

- "API response time is under 200ms" (too technical, use "Users see results instantly")
- "Database can handle 1000 TPS" (implementation detail, use user-facing metric)
- "React components render efficiently" (framework-specific)
- "Redis cache hit rate above 80%" (technology-specific)
- "System runs for 24 hours without a crash" (endurance window nobody asked for; use "No errors or resource growth across 1,000 consecutive operations")

## Done When

- [ ] Request checked for separate capabilities; split confirmed and recorded in `roadmap.md` when there are several
- [ ] Existing specs checked before creating a new one; create/update decision reported
- [ ] Specification written to `SPEC_FILE` and validated against quality checklist
- [ ] Extension hooks dispatched or skipped according to the rules in Mandatory Post-Execution Hooks above
- [ ] Completion reported to user with feature directory, spec file path, and checklist results
