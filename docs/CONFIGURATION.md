# Configuration and advanced use

Lockkeeper works out of the box. This page covers the options for when you want more
control.

## Commands at a glance

| Command | What it does |
|---|---|
| `lockkeeper rebuild` | Index every capability installed across your agents. |
| `lockkeeper route "<task>"` | Pick a small, complementary set of capabilities for a task (up to 10 by default). |
| `lockkeeper search "<keywords>"` | Rank capabilities by keywords. |
| `lockkeeper audit <path>` | Scan a skill, plugin or config for prompt injection ([details](FIREWALL.md)). |
| `lockkeeper hooks install claude` | Route every Claude Code prompt automatically. |
| `lockkeeper library move --apply` | Move skills out of the folder an agent loads into every session; they stay routable ([details](#library-mode)). |
| `lockkeeper mcp` | Serve `route`, `search` and `audit` to any MCP client. |
| `lockkeeper doctor` | Show detected agents, index size and freshness. |
| `lockkeeper check` | Verify the index against what's on disk. |
| `lockkeeper snapshot-runtimes` | Refresh MCP, plugin and tool inventories from your agents. |
| `lockkeeper telemetry` | Opt-in anonymous usage counts; `init` and `hooks install` ask once ([details](TELEMETRY.md)). |

Add `--json` to `route`, `search` and `audit` for machine-readable output, and
`--runtime claude|codex|hermes|jcode|shared` to route from a specific agent's point of
view.

## Bundle size

A route returns up to **10** capabilities by default. The roles are filled first
(primary methods, context, integrations, execution, verification). The remaining
slots go to the next-best matches, but only while they score at least half as well as
the best match, so a narrow task still gets a short list.

Pick any size from 3 to 20. The first of these that is set wins:

| Where | Example | Applies to |
|---|---|---|
| `--max` on `route` or `route-hook`, or `max` in the MCP `route` tool | `lockkeeper route --max 6 "fix the login bug"` | that call |
| `LOCKKEEPER_BUNDLE_SIZE` environment variable | `export LOCKKEEPER_BUNDLE_SIZE=12` | your shell, or an MCP server's `env` block |
| `bundle_size` in a config file | `bundle_size = 12` in `config/local.toml`, `config/<project>.toml`, or the file named by `CAPABILITY_ROUTER_CONFIG` | every route on this machine, or in that project |

Smaller bundles use less context. Larger ones carry more of what a multi-step task
needs: on the public benchmark, going from the old behavior (about 4.5 capabilities
per route) to the default of up to 10 raised the share of needed skills delivered from
44.7% to 57.7% on 26,000 skills ([details](BENCHMARK.md#bundle-size)). Changing the
size never triggers a re-index.

## Projects and policy packs

Structural paths come from `config/default.toml`. Add per-project overlays as
`config/<name>.toml` and select them with `--project <name>`. Machine-local bindings
(created by `./install.sh` or `lockkeeper init`) live in `config/local.toml`, which is
git-ignored; an installed copy has no checkout, so `init` writes them to the user
`config.toml` described below.

Project routing policy lives in declarative policy packs: deny lists and required
lanes. See [policies/example.json](../policies/example.json).

### Your own settings (pip and pipx installs)

An installed Lockkeeper has no checkout to edit, so personal settings live in a user
config directory: `$LOCKKEEPER_CONFIG_DIR` if set, else `$XDG_CONFIG_HOME/lockkeeper`,
else `~/.config/lockkeeper`.

```
~/.config/lockkeeper/
  config.toml            # same keys as config/local.toml; wins over it
  projects/<name>.toml   # project overlays; wins over config/<name>.toml
  policies/<name>.json   # policy packs; wins over policies/<name>.json
```

Relative paths in these files resolve against the file's own directory. Editing any
of them re-indexes on the next query, like the checkout's config files.

### Choosing a project by working directory

Instead of passing `--project` or setting one `default_project` for everything, map
directories to projects in any config layer:

```toml
[project_roots]
lab = "~/work/lab"
notebooks = ["~/work/lab/notebooks", "~/scratch/notebooks"]
```

`--project` wins when given. Otherwise the project whose deepest root contains the
current directory is used (for the prompt hook, the directory the agent runs in), and
outside every root `default_project` applies. A root that names a project with no
overlay file is a configuration error. The selected project also picks its policy
pack, including one chosen by `default_project`.

Runtime inventory is written to a machine-local state directory
(`~/.local/state/cap/`), never into your clone. The copies under `data/snapshots/` are
read-only seeds used before the first `snapshot-runtimes` run.

## Keeping the index fresh

You rarely need to run `rebuild` by hand. Every `route` and `search` checks the few
hundred directories that contain capability folders (well under a millisecond for 26k
skills) and a fingerprint of the settings that define capabilities: MCP servers,
plugin enablement, and Lockkeeper's own config.

- Installing, removing, moving or updating a skill, agent, command or plugin
  re-indexes on the next query.
- Session state that agents rewrite on their own (project entries, trust prompts,
  model choices) is ignored.
- Real MCP or plugin changes re-capture agent snapshots under a 12-second budget. If an
  agent's CLI is slow or broken, the query rebuilds from config and the last snapshots
  and says so on stderr.
- Editing the text of an existing `SKILL.md` is picked up by `lockkeeper check` and
  `lockkeeper rebuild`.

At rebuild, Lockkeeper keeps the 24 most distinctive words of each skill's body (by
tf-idf across your library) so routing can match what a skill covers, not just its
one-line description.

## Long prompts

Pass a whole user prompt with `--stdin`. Lockkeeper routes on its first 16,384
characters and 256 distinct terms, and notes on stderr when it clipped.

## Route every prompt automatically

```sh
lockkeeper hooks install claude            # ~/.claude/settings.json
lockkeeper hooks install claude --scope project
lockkeeper hooks show claude               # print the settings entry, change nothing
lockkeeper hooks remove claude
```

The hook (`lockkeeper route-hook`) adds a short list of fitting capabilities to each
prompt. It never blocks a prompt, skips slash commands and short replies, and never
waits on a re-index: it uses the last readable registry and rechecks source trust for
selected paths. Use `lockkeeper check`, `lockkeeper rebuild`, or `lockkeeper reindex`
outside the hook to validate, rebuild, or refresh the optional semantic vectors.

### Hook formats and provider wiring

`lockkeeper route-hook --runtime RUNTIME --format FORMAT` reads one prompt from stdin.
The runtime selects the registry view, while the format selects the stdout protocol.
Pi and Antigravity use the `shared` registry view, not a provider-specific inventory.
The formats do not register hooks or MCP servers. Use an absolute executable path
if the provider does not inherit your shell's `PATH`.

| Provider / tested interface | Native entry point | Lockkeeper command |
|---|---|---|
| Claude Code 2.1.332 | `UserPromptSubmit`, installed by the command above or by the Claude plugin | `lockkeeper route-hook --runtime claude --format claude` (defaults) |
| Codex CLI 0.172.0 | `UserPromptSubmit` in `~/.codex/hooks.json` | `lockkeeper route-hook --runtime codex --format codex` |
| Pi 1.7.0 | Optional `before_agent_start` extension | `lockkeeper route-hook --runtime pi --format text` |
| Antigravity CLI 1.5.19 | `PreInvocation` in `~/.gemini/config/hooks.json` | `lockkeeper route-hook --runtime antigravity --format antigravity` |
| Jcode | MCP `route` or manual CLI; no equivalent native pre-prompt context hook verified | `lockkeeper mcp` or `lockkeeper route --runtime jcode "<task>"` |

These are tested native interfaces, not minimum supported versions. The checked CLI
builds can differ from the provider binaries and settings used by a desktop wrapper.
Reopen the affected provider session after changing its hook configuration.

Claude and Codex accept `prompt` or `user_prompt` and receive
`hookSpecificOutput.additionalContext` with event `UserPromptSubmit`. In Codex, add
this entry to your existing `hooks` map, preserving other hooks and following the
runtime's normal review and trust workflow. Use Codex's `/hooks` review after
adding or editing a command. An enabled hook may still be reported as `untrusted`
or `modified` and not run. A successful ordinary model turn is not proof of hook
invocation. Do not bypass hook trust to verify integration:

```json
{"hooks":{"UserPromptSubmit":[{"hooks":[{"type":"command","command":"lockkeeper route-hook --runtime codex --format codex","timeout":15}]}]}}
```

Antigravity supplies `lastUserInput`. The adapter skips `invocationNum > 1` and
outputs `injectSteps` with a nested `systemMessage`. No match returns `{}`. Merge
this named hook into the existing file rather than replacing it:

```json
{"lockkeeper-route":{"PreInvocation":[{"type":"command","command":"lockkeeper route-hook --runtime antigravity --format antigravity","timeout":10}]}}
```

For Pi, use an extension to send `event.prompt` to the command in `before_agent_start`
for user messages, and return a custom message with `display: false` when stdout is
nonempty. Skip slash commands and fail open. The extension is user configuration;
Lockkeeper does not install it. The plain-text format is also useful for manual probes:

```sh
printf '%s\n' 'Debug a Python traceback in parser.py' |
  lockkeeper route-hook --runtime shared --format text
```

MCP is separate: registering `lockkeeper mcp` makes `route`, `search`, and `audit`
callable but does not automatically invoke them. Hook output carries suggestions, not
skill contents or authorization. The provider still decides whether to load a path or
call a server, and its approvals and tool permissions still apply. See [Firewall](FIREWALL.md)
for installation screening and the optional Claude tool gate.

## Library mode

Agents load the name and description of every skill in their own skills folder into
every session (Claude Code: `~/.claude/skills`). Routing can't remove that list, so
with hundreds of skills it costs thousands of tokens before any work starts. Library
mode moves skills from that folder to `~/.agents/library/<agent>/`, which Lockkeeper
indexes and routes but no agent loads on its own.

```sh
lockkeeper library status                    # per agent: skills loaded, their token cost, library size
lockkeeper library move                      # the plan (nothing changes)
lockkeeper library move --apply              # move them; --keep NAME leaves a skill in place
lockkeeper library restore --apply           # move them all back
lockkeeper library restore pdf-tables --apply
```

- `move` and `restore` only print a plan until you add `--apply`.
- For Claude Code, `move --apply` requires the routing hook (`lockkeeper hooks install
  claude`), because without it the moved skills would be out of reach. For `--agent
  codex|jcode|hermes`, make sure the agent routes through the MCP server or the
  capability-router skill, then add `--force`.
- The capability-router skill and anything named `lockkeeper…` always stay.
- Each move is recorded in `~/.agents/library/.lockkeeper-library.json`. `restore`
  never overwrites a skill that was installed again in the meantime; it leaves that
  one in the library and says so.
- Linked skill folders move as links; their targets are never touched.
- The index is rebuilt after every `--apply`, so the hook routes to the new
  locations immediately.

## MCP server

`lockkeeper mcp [--runtime claude]` serves `route`, `search` and `audit` over MCP
(stdio). The registry stays loaded between calls and is re-validated at most every 30
seconds, so routes inside a session are fast even for large libraries.

## Semantic sidecar (optional)

The embedding sidecar in `embedder/` adds semantic re-ranking on top of lexical
scoring. It runs in its own virtual environment, and everything works without it. See
[embedder/README.md](../embedder/README.md).

## Decision providers (optional)

A decision model can judge the top 24 candidates ("would this capability help with
this task?"). Lockkeeper keeps deny rules, eligibility, required lanes and the
portfolio cap; the model can only reorder its shortlist. It's off by default and starts
in shadow mode:

```toml
# config/local.toml
[extensions.decision]
provider = "systemone"
endpoint = "http://127.0.0.1:8000/v1/systemone"   # laya-serve on this machine
mode = "shadow"                                    # "rerank" once measured
```

On the public benchmark, rerankers added 4–8 points and cost seconds per route on a
CPU. Measure on your own tasks with `scripts/eval_decision.py`. See
[decision/README.md](../decision/README.md).

## Resource corpora

A large reference collection (statutes, API pages, case law) can route as one
capability instead of thousands:

```toml
[[extensions.resource_corpora]]
name = "german-law"
root = "~/.agents/skills/german-law"
description = "German statutes and case law: BGB, HGB, GmbHG, StGB, ZPO."
```

A routed corpus lists its best-matching entries as `resources`, and
`lockkeeper search --corpus german-law "Widerruf Fernabsatz"` searches inside it.

## Deployment vocabulary

Names and paths that differ per machine go under `[extensions]` in any config layer,
so you never need to edit the router to fit your library:

```toml
[extensions]
# Plugin-shaped skill bundles whose entry document is <plugin>/<plugin><suffix>.
entrypoint_suffixes = ["-guide.md"]
# Folders the skill walk never enters (fnmatch on the full path), minus kept names.
# Use it for leaf collections far too large to index one by one.
skip_skill_dirs = ["*/statutes/*/skills/*"]
skip_skill_keep = ["contract-review"]
# Symlinked skills that `link` must keep in place besides the router's own.
auto_discovery_keep = ["graph-builder"]
# Every Hermes profile must declare these MCP servers (`check` reports a gap).
required_memory_mcp = ["notes", "lessons"]

# Exact-name choices for these skills accept only this SKILL.md (no shadow copies).
[extensions.pinned_skill_paths]
voice-pass = "~/.agents/skills/voice-pass/SKILL.md"

# Descriptions for MCP servers that ship none; they feed ranking.
[extensions.mcp_descriptions]
notes = "Team decision log and project context."
```

A policy-pack `prefer` rule with `"first": true` keeps only the first choice that is
added, which lets a rule name a capability and its fallback (an MCP server that only
one agent has, then web search).

## Windows

macOS, Linux and Windows are all covered by CI. See [windows.md](windows.md) for the
symlink-versus-junction notes.
