# How to use Spec Kit in a monorepo

A Spec Kit project is **directory-scoped**: the project is whichever directory
contains `.specify/`. A monorepo can hold several independent Spec Kit projects
under one repository root, each with its own `.specify/`, `specs/`, constitution,
and feature numbering.

Root resolution already prefers the **nearest** `.specify/` over the Git
toplevel, so commands run from inside a member project resolve to that project,
not the repo root.

Repository layout is separate from interface design. When projects interact,
use [Contract-Driven Development](contract-driven-development.md) to define
the agreement between them, with one authoritative owner per contract. Projects
in the same repository can reference that contract directly; projects in
separate repositories can consume a versioned artifact or synchronized copy.

A monorepo can also keep a single Spec Kit project at the repository root and
give each sub project its own **spec root**, the directory that holds its
feature directories. That keeps one agent install and one set of slash commands
at the root while specs live next to the code they describe. See
[One project with sub project spec roots](#one-project-with-sub-project-spec-roots).

## Layout

```text
my-monorepo/
├── .git/                     # one Git repository at the root
├── apps/
│   ├── web/
│   │   └── .specify/         # Spec Kit project "web"
│   │       └── memory/constitution.md
│   └── api/
│       └── .specify/         # Spec Kit project "api"
│           └── memory/constitution.md
└── packages/
    └── ui/
        └── .specify/         # Spec Kit project "ui"
```

Initialize each member project independently:

```bash
specify init apps/web --integration claude
specify init apps/api --integration claude
```

Each project keeps its own `specs/` directory and numbers features
independently (`apps/web/specs/001-…`, `apps/api/specs/001-…`).

## Working inside a member project

The default workflow is unchanged: change into the project directory and run the
slash commands. Root resolution finds the nearest `.specify/`.

```bash
cd apps/web
# then run /speckit.specify, /speckit.plan, … in your agent
```

## Targeting a member project from the repo root

For non-interactive or CI runs where you do not want to `cd`, set
**`SPECIFY_INIT_DIR`** to the member project root (the directory *containing*
`.specify/`). Relative paths resolve against the current directory.

```bash
# operate on apps/web from the monorepo root (no cd required)
export SPECIFY_INIT_DIR=apps/web
```

The path must exist and contain `.specify/`. If it does not, the command
**errors and does not fall back** to the current directory or the Git toplevel.
This is deliberate: a typo never writes specs into the wrong project. A
nonexistent path is reported as you typed it; a path that exists but is not a
Spec Kit project is reported as its resolved absolute path:

```text
# SPECIFY_INIT_DIR=apps/wbe  (typo: no such directory)
ERROR: SPECIFY_INIT_DIR does not point to an existing directory: apps/wbe

# SPECIFY_INIT_DIR=apps  (exists, but has no .specify/ of its own)
ERROR: SPECIFY_INIT_DIR is not a Spec Kit project (no .specify/ directory): /home/you/my-monorepo/apps
```

`SPECIFY_INIT_DIR` selects the **project**; `SPECIFY_FEATURE_DIRECTORY` selects
the **feature**. A relative feature path is joined to that project root
without a containment check, so a value like `../shared-feature` still
resolves outside it; an absolute path is used as-is and may likewise point
outside the project root. Either way, the selected feature directory is not
required to live inside it — the project root identifies the Spec Kit project
and its command/configuration context, not a containment boundary for feature
documents. They compose: set both to pick a project and a feature
non-interactively. See the
[`SPECIFY_INIT_DIR` reference](../overview/core.md#environment-variables) for
the full contract and the two-axes model.

The `specify` CLI's project-scoped subcommands honor the same variable, so they
target a member project from the root without `cd` too:

```bash
export SPECIFY_INIT_DIR=apps/web
specify workflow list          # lists apps/web's workflows
specify integration status     # reports apps/web's integration
```

The validation rules are the same: the path must exist and contain `.specify/`,
with no fallback to the current directory.

## One project with sub project spec roots

Initialize Spec Kit once at the repository root. Each sub project gets a spec
root under its own directory:

```text
my-monorepo/
├── .specify/
│   ├── memory/constitution.md    # project constitution, applies everywhere
│   └── spec-roots.yml            # lists the sub project spec roots
├── apps/
│   ├── web/
│   │   └── specs/
│   │       ├── constitution.md   # optional sub project constitution
│   │       └── 001-login/
│   └── api/
│       └── specs/
│           └── 001-rate-limits/
└── specs/                        # default spec root, for repo-wide features
```

Do not put a `.specify/` directory in a sub project in this layout. Root
resolution picks the nearest `.specify/`, so a nested one turns that sub project
back into a separate Spec Kit project.

### Listing spec roots

`.specify/spec-roots.yml` tells `/speckit.specify` which spec roots exist and
what each one covers:

```yaml
spec_roots:
  - path: apps/web/specs
    description: Next.js web frontend, pages, and client-side state
  - path: apps/api/specs
    description: REST API service, auth, and rate limiting
```

Paths are relative to the project root. `/speckit.specify` matches the feature
description against each `description` and uses that spec root. When more than
one entry fits, or none does, it asks you which to use. Features that belong to
no sub project go in `specs/`, which stays the default.

### Choosing a spec root explicitly

Name the spec root in the command arguments to skip the matching:

```text
/speckit.specify --spec-root apps/web/specs Add a password reset page
```

For scripted runs, set `SPECIFY_SPEC_ROOT` or pass `--spec-root` (PowerShell:
`-SpecRoot`) to the feature scripts:

```bash
export SPECIFY_SPEC_ROOT=apps/web/specs
.specify/scripts/bash/create-new-feature.sh --json --short-name reset "Add a password reset page"
```

The flag wins over the variable, and the variable wins over `spec-roots.yml`.
A relative spec root is joined to the project root, not the current directory.
The spec root may not exist yet, but its parent must. A typo such as
`apps/wbe/specs` errors instead of creating a new directory tree:

```text
ERROR: Spec root parent directory does not exist: apps/wbe/specs
```

Each spec root numbers its features on its own (`apps/web/specs/001-…` and
`apps/api/specs/001-…`). The Git extension honors the same flag and variable,
so branch numbers count the features already in the chosen spec root.

You only choose a spec root when creating a feature. `.specify/feature.json`
records the feature directory, for example `apps/web/specs/001-login`, and
`/speckit.plan`, `/speckit.tasks`, and the rest work from there.

### Sub project constitutions

A sub project can add `constitution.md` to its spec root. Every command that
reads the project constitution also reads the sub project constitution of the
current feature's spec root. The sub project constitution adds to the project
constitution, and where the two conflict, the sub project constitution wins
for features in that spec root.

Create or amend one by naming the spec root:

```text
/speckit.constitution --spec-root apps/web/specs Components MUST ship with Storybook stories
```

It writes only the principles that add to or change the project constitution,
and marks each change with an `Overrides: <project principle name>` line.

## How `SPECIFY_INIT_DIR` reaches your agent

`SPECIFY_INIT_DIR` is read by the shell scripts that the slash commands invoke
(`get_repo_root` in Bash, `Get-RepoRoot` in PowerShell). It takes effect only
when it is present in the environment of the shell that runs those scripts.

- **Scripted / CI runs:** export it in the same shell that drives the commands;
  it is reliable there.
- **Interactive agents:** whether an exported variable reaches the shell tool an
  agent uses is agent-specific. Export `SPECIFY_INIT_DIR` *before* launching the
  agent, and verify once (e.g. run `/speckit.specify` and confirm the new feature
  landed under the intended project's `specs/`).

## Git in a monorepo

> [!NOTE]
> Spec Kit project files are scoped to the **resolved project root**, but Git
> operations still run in the containing Git work tree. In a monorepo with a
> single Git repository at the root and projects in subdirectories, feature
> branch creation creates or switches branches in the shared root repository.
> Spec directories still live under the selected member project, while the Git
> branch namespace is shared by the whole monorepo. Manage branches and commits
> at the repository root, or initialize Git per member project if you want
> isolated per-project branch namespaces.

## Constitutions

Each member project has its own `.specify/memory/constitution.md` and
`/speckit.constitution` edits the local project's file. Separate member projects
do not inherit from each other, so duplicate or sync shared engineering rules per
project.

To layer rules instead, use one project at the root with sub project spec roots.
The root constitution applies everywhere, and each sub project can add its own on
top. See [Sub project constitutions](#sub-project-constitutions).
