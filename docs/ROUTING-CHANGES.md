# Routing and provider integration change report

## Scope

Capability matching used to give incidental domain words too much influence, and
some bundles filled slots with low-relevance specialists. The prompt hook also
only emitted Claude JSON or plain text. The changes below make ranking depend
more on the requested deliverables and expose provider-compatible context
formats without taking over task execution.

| Change | Problem addressed | Implementation / component | Verification | Status |
|---|---|---|---|---|
| Intent-aware ranking | Terms in pasted text or the topic could outrank the requested work | `scripts/intent_ranking.py` and `scripts/capability_registry.py`: directive/payload weighting, role and stack alignment, specialist damping, and guarded automatic bundle fill | `tests/test_intent_ranking.py`: standalone and mixed writing, advisory, research, coding and data cases | Implemented |
| Optional specialization | Installing a domain workflow must not be a prerequisite for routing | Existing canonical discovery and policy preferences; no special skill names or writing dependencies in the engine | Temporary roots with no personalized skills: discovery, deduplication, verified technical routing and an audit verdict, then optional registration and selection of a different specialist | Verified |
| Hook output contracts | One hook output could not be consumed by all runtimes | `scripts/route_hook.py`, `pyproject.toml`: Claude and Codex `UserPromptSubmit` JSON, Antigravity `injectSteps`, plain text; packaged intent helper | `tests/test_route_hook.py`: formats, empty/no-op and error handling, repeat invocation, source trust; native CLI probes | Implemented |
| Snapshot recovery | A slow provider inventory command could stall ordinary queries | `scripts/capability_registry.py`: cap automatic snapshot refresh at 12 seconds and use the last snapshots when it times out; rebuild itself is outside this budget | `tests/test_registry_freshness.py`: subsecond remaining deadline and existing freshness/fallback tests | Implemented separately |
| Ranking latency | Long lists of topic terms triggered separate ranking passes | Skip extra passes for fragments in a single recognized task, reuse metadata classification within the route, and resolve each selected source path once for provenance | Separate same-role commands and cross-role requests stay covered; incidental fragments trigger one ranking | Verified locally against the unchanged gate |
| Provider setup | Valid stdout does not prove a provider ran a hook or used a skill | [Configuration](CONFIGURATION.md#hook-formats-and-provider-wiring): optional native setup, registry scope, MCP fallback | Native Claude hook delivered context; Codex output contract and ordinary execution checked separately; Pi CLI emitted a hidden route; Antigravity accepted a system-message step and read a skill with scoped access; Jcode MCP routing checked | Live Codex inventory reported the edited hook as `modified`; Pi inference was blocked by OAuth refresh. Skill reads and MCP calls still require provider permission. |
| Security boundary | Discovering a source must not authorize it | Existing trusted-root and policy checks on emitted paths, external-source warnings, separate [audit and tool gate](FIREWALL.md) | Source-path trust, audit, policy deny and quarantine suites | Existing boundary preserved |

## Compatibility and limits

Default hook output remains Claude JSON. Existing `--format text` calls and
configuration schemas remain valid. Add provider hooks only where supported by
the installed runtime; they are not prerequisites for CLI or MCP routing.
Discovery roots, canonical deduplication and semantic index rebuild commands did
not change. Rankings can intentionally change. The intent vocabulary is
heuristic and incomplete; suggestions may contain noise, and a provider may
choose not to load a suggested skill. Domain-specific execution, writing
validation, and personal provider configuration do not belong in this repository.

## Checks and measurement

```sh
python -m unittest discover -s tests -p 'test_*.py' -t .
python scripts/bench_route_latency.py --records 26000 --tasks 5 --max-p50 4.0
```

The isolated macOS Python 3.14 run passed 437 tests. The original PR head measured
**3.900 s p50 / 4.374 s max** locally but **6.652 s p50 / 7.818 s max** on the
GitHub Linux runner, which failed the gate. After the correction, the local run
measured **1.854 s p50 / 1.953 s max** across five 180-word routes on 26,000
records. The gate checks p50 (4.0 s), not max. These are environment-specific
synthetic routing measurements, not network or inference benchmarks or a service
guarantee.

The route's `savings` count subtracts the number of selected bundle items from
the number of runtime-eligible, non-denied registry rows (resource shards are
counted separately). A hook can omit additional lanes, so the header describes
the underlying bundle count, not how many entries the provider read. Optional
body-token estimates use local file sizes divided by four, with non-body
connectors excluded. Neither measure reports actual inference tokens, cache
behavior, harness preloads, or financial savings.

## Change history

The publication branch separates the snapshot deadline correction (`3dab2ce`)
from the intent and hook implementation (`72393f3`). Follow-ups use only the
directive to seed mixed tasks (`fe79941`), normalize hyphenated email requests
against English catalogs (`b38392f`), and batch the same normalized queries
used for ranking (`94b6352`). No package version change is needed.
