---
id: 0018-fleet-bundle
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. SPEC.md §CLI surface lists PRs #2–#4 only and already omits fleet-watch, fleet-repo, fleet-plan and five others; adding one more unlisted CLI does not make it wrong. SPEC's binding constraint here is `All CLIs are bash or python3, stdlib only`, which §3 honours."
paths: ["bin/fleet-bundle", "tests/test_fleet_bundle.py", "plans/0018-fleet-bundle.md"]
depends_on: [external:adr-0006-blackbox-test-lanes]
---

# The contract, generated, with the prose left behind

## 1. Goal
`bin/fleet-bundle <repo>` emits the generated contract of ADR-0006 §2 — the
externally observable surface of a repository — as one JSON document, built by
reading declared structure and never by copying source. A black-box integration
tester who receives it, and nothing else, knows what to invoke and what to
observe.

## 2. Deliverables

**`bin/fleet-bundle`**, emitting six sections and a seventh that is the honest
part:

| section | source | how |
|---|---|---|
| `openapi` | spec files, or a discoverable app object | located, not synthesised |
| `clis` | the **declared argument surface**: subcommands, options, arguments, types, defaults, choices | the built parser object, introspected |
| `vocabularies` | declared event type names and other closed sets | module-level literal constants |
| `config_keys` | environment variable **names** | `os.environ` / `os.getenv` reads |
| `harness` | entry points to start and observe the thing under test | CI steps, test files, executables |
| `gaps` | what could not be extracted, per target, by name | every extractor reports its own failure |

**`gaps` is a deliverable, not diagnostics.** ADR-0006 §4 makes a spec gap an
output. The dangerous bundle is not the incomplete one, it is the one whose
incompleteness is invisible: a tester reading a `clis` list with seven entries
cannot tell that the repo has twelve. So a CLI with no discoverable parser
appears in `gaps` by path, and a repo with no OpenAPI says so rather than
omitting the key.

**The argument surface comes from the built parser, not from the file.**
`bin/fleet-repo:63` builds `enable` and `disable` in a `for` loop over a tuple
of `(name, fn)` pairs. A static AST walker matching `sub.add_parser("literal")`
finds `list` and `check` and silently drops half the command surface — and
drops it in the direction that produces a confident, wrong bundle. So the
builder imports the module, intercepts `parse_args`, and walks the real parser:
loops, helper functions and conditionals have already run.

**The prose is dropped by never being read.** Serialisation works from a fixed
field allowlist per action — `option_strings`, `dest`, `type`, `default`,
`choices`, `required`, `nargs`, `action` — so `help`, `description`, `epilog`
and `usage` are not filtered out, they are never fetched. ADR-0006 §2's
distinction, applied one level down: filtering means deciding what to remove
and being wrong once.

**`tests/test_fleet_bundle.py` asserts both halves structurally**, per the ADR's
Consequences. It parses each source file's AST to build the prose corpus —
every docstring and every `help=` / `description=` / `epilog=` literal — and the
body corpus — every statement inside every function — then asserts the bundle's
string values are disjoint from both. Neither corpus is typed into the test, so
neither can drift from what the sources actually say.

## 3. Boundaries

- **Config keys are names, never values.** `FLEET_TOKEN_CMD`'s default is
  `~/bin/fetch-forgejo-token.sh`, a fixed-path no-argument helper usable by any
  process running as the operator — ADR-0006 §6 names it as the escalation
  route, and the whole reason the ADR rejects raw `--help` is that
  `bin/fleet-watch`'s docstring prints it. The name is declared structure and a
  tester needs it; the value is a map to the credential. Emit the name.

- **Defaults are normalised before they are emitted, and this is not cosmetic.**
  Introspecting a built parser evaluates the default expression, so
  `probe/play.py`'s `--probe-bin` default is not the source text but
  `/Users/operator/dev/ares/EternalCore/.build/release/AresProbe`. The bundle
  goes to two cloud vendors. Any absolute path under `$HOME` or the repo root is
  rewritten to `~` or `<repo>`; a tester needs to know the option defaults to a
  path, and needs nothing about this host. Static extraction would have avoided
  this by accident — it is the price of the fidelity §2 chose, so it is paid
  deliberately.

- **Targets run in a subprocess, one per file.** Importing executes
  module-level code. eunomia's own suite already imports every one of these, so
  the risk here is not eunomia — it is the second repo, and the third. A
  subprocess contains an import-time `sys.exit`, a hang (bounded by timeout), a
  `sys.path` mutation and stray stdout, and turns each into one `gaps` entry
  instead of a dead builder.

- **No PyYAML.** SPEC.md §CLI surface: "All CLIs are bash or python3, stdlib
  only", and CI installs pytest and pytest-randomly and nothing else. The
  workflow reader is therefore a deliberately narrow indentation scanner over
  the keys actually wanted, not a YAML implementation. It drops comment lines by
  rule — which matters, because `.forgejo/workflows/ci.yml` is 40 lines of
  reasoning above 20 lines of steps, and a reader that copied the file would
  ship all of it.

- **The builder never writes to the repository it reads.** It is a read-only
  reporter over a path; it takes no token and opens nothing. `bin/test-lane`
  (plan 0016) is the credentialed wrapper, and keeping the generator innocent of
  credentials is what lets it be run against a repo before anyone decides to
  enrol it.

- **Do not wire this to dispatch.** ADR-0006 §1: the enrolment flag has no
  reader until plan 0013's second half lands, and §7's `zone: public` allowlist
  is not built. A bundle builder that can be run by hand discloses nothing; one
  wired to a gate that does not yet exist discloses on the first plan that
  reaches `main`. This plan ships the artifact and its test, and stops.

## 4. Definition of done
- `fleet-bundle` run against eunomia lists all four `fleet-repo` subcommands,
  including the two built in a loop — asserted, since that is the case that
  discriminates this implementation from the cheap one.
- The bundle's string values are disjoint from the AST-derived prose corpus and
  the AST-derived function-body corpus, both computed in the test from the
  sources rather than written down.
- No emitted string contains `$HOME` or the repo root as a literal prefix.
- Every Python file in the scanned directories appears exactly once: in `clis`
  with a parser, or in `gaps` with a reason.
- The run against a second repository (`~/dev/ares`) is recorded on the PR with
  its output, whether or not the output is good.

## 5. Handoff
The question this plan exists to answer is not "does the builder work" but
**"is a generated contract enough to write integration tests from"**. Record the
answer from the two runs, in the terms a tester would use: what they could
invoke, what they could assert, and what they would have had to guess. A finding
that the bundle is insufficient retires ADR-0006 §2's central assumption and is
worth more than the tool; it belongs on the PR and then in an ADR amendment, not
in a follow-up that quietly adds source back to the bundle.

## 6. Resources
- lease: the `paths` above. Touches no shared file — not `bin/fleetlib.py`, not
  `bin/fleet-watch` — so it does not sequence behind 0012/0013/0014/0015/0016.
