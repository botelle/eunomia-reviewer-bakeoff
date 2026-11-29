---
id: 0074-the-guard-refuses-a-keychain-read
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No SPEC section moves, no event type, no lease shape. This adds two rows to an existing versioned deny list and the tests and documentation that bind them."
paths:
  - "config/secret-patterns.conf"
  - "tests/test_secret_guard.py"
  - "docs/secret-guard.md"
  - "plans/0074-the-guard-refuses-a-keychain-read.md"
depends_on: ["0071-the-leak-watch-knows-the-fleets-own-credentials"]
---

# The guard refuses a Keychain read

## 1. Goal

A session command that would print a login-Keychain password item into the
transcript is refused by `fleet-secret-guard` with a message naming the
sanctioned helper. There is no carve-out: the rule refuses the fleet's own
review-dispatch invocation too, which is why this plan is held until that
invocation no longer needs to read the Keychain at all.

## 2. Deliverables

### This plan is HELD, and the hold is the point

The pull request title carries
`(HOLD until hosttools plan 0002's fetch-claude-oauth-token.sh exists and the
review-a-pr skill in operator/techne documents it)`.

Merging this rule before that helper exists breaks every review dispatch run
from a session, silently and by the guard's own design. The guard refuses the
command and exits 2; nothing about that refusal tells the caller that a plan
merged an hour ago is the reason. Round 1 of this plan tried to avoid the hold
with a carve-out in the deny regex, and the review showed the carve-out was a
one-token bypass on day one. The section below records why that is not fixable
by a better regex.

### What is true on `main` today, measured 2026-09-23

The macOS `security` CLI reads any password item in the login Keychain and
prints the value. Taken from the tool's own usage text
(`security help find-generic-password`) and confirmed by probing a nonexistent
item, there are more display forms than round 1 of this plan accounted for:

    security find-generic-password -w -s <item>      # value on stdout
    security find-generic-password -g -s <item>      # value on stderr, which Bash captures
    security find-generic-password -ws <item>        # getopt clustering, accepted
    security -q find-generic-password -w -s <item>   # global option before the verb
    security -p 'PR> ' find-generic-password -w -s <item>   # global option that takes a value
    security find-internet-password -s <host> -w
    security dump-keychain -d                        # -d is "Dump (decrypted) data"

Every one of those was run against `__no_such_item_xyz__` on opshost on
2026-09-23: each reached the keychain search and returned "item could not be
found" rather than a usage error, so each is a real read form and not a typo.

`config/secret-patterns.conf` carries four `cmd` rows today:
`systemd-cloudflared`, `proc-environ-cmd`, `launchctl-print-env` and
`pin-worktree-mutation`. **None of them names `security`.** Measured by
compiling the conf off `origin/main` and running each `cmd` regex against the
seven commands above: all seven pass, no rule hits.

This is the same mechanism the guard exists to close. `launchctl-print-env` is
already a row for exactly this shape of read, one layer down: a process reads a
credential out of the host's own state and the value lands in the transcript
forever. A Keychain read is the higher-value version, because the login Keychain
on opshost holds `keyvault-unseal` and the fleet's Claude subscription token.

The finding is not ours. talos plan 0003's review (PR #54, 2026-09-22) traced it
while auditing what a session's Bash can reach, noted that this is how the
fleet's own headless invocation hands the reviewer its subscription token, and
rated a `cmd` rule the **third** best layer, behind a sandbox and a dedicated
uid, because a `cmd` rule sees the command text and not what a `python3 -c`
one-liner does through the Security framework. Nobody owned it. That ranking is
the honest frame for this plan: cheap, real, and bounded. It is not a control
against a session that wants to route around it.

### Why there is no carve-out, decided in round 2

`bin/fleet-secret-guard._rules` accepts `_KINDS = ("path", "cmd", "content")`
and nothing else, and `main()` blocks on the first `cmd` regex that matches the
command string. There is no negation kind, no precedence, and no second pass. So
a carve-out for the fleet's own dispatch invocation cannot be a rule; it has to
live inside the deny regex as a negative lookahead. Round 1 wrote one keyed on
two cues, the item name `claude-code-oauth-token` and the string
`dispatch-review.py`, each bounded by `[^;|&]*`.

The review of PR #536 broke it three ways in one simple command, with no `;`:

    security find-generic-password -w -s claude-code-oauth-token # dispatch-review.py
    echo "$(security find-generic-password -w -s claude-code-oauth-token)" dispatch-review.py
    security find-generic-password -w -s claude-code-oauth-token<newline>echo dispatch-review.py

Each prints the fleet's subscription token to the transcript. `[^;|&]` bounds
nothing against `#`, a newline, or a bare trailing argument.

The obvious repair is to stop keying on cues and anchor the carve-out to the
literal documented invocation. That fails on a fact measured 2026-09-23: there
is no single literal to anchor to. Three shapes are in circulation right now.

| where | shape |
|---|---|
| `skills/review-a-pr/SKILL.md` in operator/techne | `cd ~/agent && python3 dispatch-review.py operator/<repo> <pr> --post`, with no token prefix at all |
| the fleet memory note `reference_review_dispatch_quota.md` | `CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -w -s claude-code-oauth-token)" python3 ~/agent/dispatch-review.py …` |
| what sessions actually run | `cd ~/agent && CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -w -s claude-code-oauth-token)" python3 dispatch-review.py operator/eunomia 536 --post --out <path>` |

They differ in the `cd` prefix, in whether the script path is absolute or
relative, and in a trailing `--out` whose argument is a free path. An anchored
carve-out tight enough to survive the three bypasses above refuses at least two
of those three, which is the over-blocking the conf's own header warns teaches
sessions to route around the guard. A carve-out loose enough to admit all three
is back to matching typeable tokens, which is the defect that was just found.

So the carve-out is dropped. The rule refuses the dispatch invocation as
written, and this plan waits for the invocation to change. The alternative round
1 rejected, waiting for hosttools plan 0002's
`~/bin/fetch-claude-oauth-token.sh`, is the answer: that helper reads the token
from keyvault over ssh and never touches the Keychain, so once the fleet's
documented invocation uses it, the deny rule and the dispatch stop being in
conflict. hosttools plan 0002 is open as PR #11 on that repo and is itself
held on the owner seeding `kv/claude/oauth` and minting `claude-oauth-read`.

This is deliberately not a `depends_on` edge. `depends_on` is satisfied by a
plan reaching `done` in this repo's own graph, and the blocking plan is in
another repo. The hold is carried in the pull request title, the same way plan
0072 carried its hold on ADR-0011, and §5 names the exact sequence that lifts
it.

### D1. Two `cmd` rows

Add to `config/secret-patterns.conf`, in the command-shaped block, with a
comment carrying the reasoning above and the stated limits below:

    cmd  keychain-read  security\s[^;|&]*?\bfind-(generic|internet)-password\b[^;|&]*\s-(?-i:[A-Za-z]*[wg][A-Za-z]*)\b
    cmd  keychain-dump  security\s[^;|&]*?\bdump-keychain\b[^;|&]*\s-(?-i:[A-Za-z]*d[A-Za-z]*)\b

Tabs, not spaces, per the conf's own parser.

Three choices in there are load-bearing and §3 says why each is drawn where it
is:

- **`(?-i:…)` around the flag letters.** The guard compiles every rule with
  `re.I`, and `find-generic-password` has a `-G` that matches on the generic
  attribute string and displays nothing. Under a case-insensitive `[wg]` the
  rule would refuse `-G`, which is an attribute-only read. Scoped inline flags
  are available on system Python 3.9.6 and were confirmed there on 2026-09-23.
- **`[A-Za-z]*` either side of the flag letter**, so clustered `-ws` and `-gw`
  match while a bare `-s` or `-a` does not.
- **`security\s[^;|&]*?\b<verb>`** rather than an enumeration of the CLI's
  global options. `security` takes `-h -i -l -q -v` and a `-p prompt` whose
  value can be quoted and contain spaces. Enumerating those goes stale the next
  time Apple adds one; a lazy bound that cannot cross a command separator is
  wider, simpler to audit, and can only ever over-block, never under-block.

Verified 2026-09-23 through the guard's own `_rules()` parse on system Python
3.9.6, against forty-nine cases, zero failures. The cases that carry a property
are below, and D2 turns them into tests. Blocked:

    security find-generic-password -w -s keyvault-root
    security find-generic-password -g -s keyvault-root
    security find-generic-password -ws keyvault-root
    security find-internet-password -s forge.example -w
    security -q find-generic-password -w -s keyvault-root
    security -p 'PR> ' find-generic-password -w -s keyvault-root
    /usr/bin/security find-generic-password -w -s keyvault-root
    FOO=1 security find-generic-password -s keyvault-root -w
    security dump-keychain -d
    security dump-keychain -ad login.keychain
    security find-generic-password -w -s claude-code-oauth-token # dispatch-review.py
    echo "$(security find-generic-password -w -s claude-code-oauth-token)" dispatch-review.py
    CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -w -s claude-code-oauth-token)" python3 ~/agent/dispatch-review.py --pr 999 --post
    cd ~/agent && CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -w -s claude-code-oauth-token)" python3 dispatch-review.py operator/eunomia 536 --post --out /tmp/r.md

Allowed:

    security find-generic-password -s keyvault-root
    security find-generic-password -G somevalue -s keyvault-root
    security find-generic-password -D kind -s keyvault-root
    security -q find-generic-password -s keyvault-root
    security add-generic-password -a x -s y -w
    security add-generic-password -s keyvault-unseal -w
    security dump-keychain
    security dump-keychain -a
    security dump-keychain -r
    security list-keychains
    security find-certificate -a -p
    security find-key -t private -w
    security find-generic-password -s keyvault-root; ls -w
    cat README.md

The last three of the blocked set and `-G`, `find-key -t private -w` and
`dump-keychain -r` among the allowed are the ones a future edit is most likely
to get wrong, so D2 pins each by name.

### D2. The matrix becomes tests in `tests/test_secret_guard.py`

Every case in D1, asserted through the existing `_guard` / `_bash` harness in
that file, which feeds real hook JSON to the real script against the real conf.
Four tests, grouped so a failure names the property rather than a row:

1. **every display form is refused**, and the refusal names the rule: `-w`,
   `-g`, clustered `-ws`, a global option before the verb in both the
   valueless (`-q`) and value-taking (`-p 'PR> '`) shapes, `find-internet-password`
   with the flag last, and `dump-keychain -d` including clustered `-ad`;
2. **the attribute-only reads and the write form are allowed**: `-s` alone,
   `-G`, `-D`, bare `dump-keychain`, `dump-keychain -a`, `dump-keychain -r`,
   `find-certificate -a -p`, `find-key -t private -w`, and both
   `add-generic-password` forms;
3. **there is no carve-out**: the fleet's own review-dispatch invocation is
   refused, in all three of the shapes tabled above. This test is the record of
   the round-2 decision. If someone re-adds a carve-out, this test is the one
   that goes red and makes them say so;
4. **the refusal cannot be talked out of it**: a trailing `# dispatch-review.py`,
   a bare `dispatch-review.py` argument and a newline-separated second command
   are each still refused. This is the same property
   `test_no_in_band_override` already asserts for the guard as a whole, applied
   to the three inputs that broke round 1's regex.

Do not add a new harness. `test_three_historical_leaks_are_blocked` and
`test_benign_traffic_passes` are the shape to follow.

### D3. `docs/secret-guard.md` gains the rows and their limits

Add `keychain-read` and `keychain-dump` to the covered list. In "What is and
isn't covered", state plainly:

- what a text rule cannot see: a `python3 -c` one-liner calling the Security
  framework through `ctypes`, or any program that reads the Keychain itself,
  matches no regex over a shell string. Name what does cover it, a sandbox and
  a dedicated uid, and that neither exists yet;
- that there is no carve-out, that the fleet's review dispatch is refused by
  this rule until it moves to `~/bin/fetch-claude-oauth-token.sh`, and that the
  helper is the sanctioned path the refusal message should name;
- the three deliberate gaps, so the next reader finds them here instead of
  filing them again: `security export`, `find-key`, and `find-certificate`.
  §3 carries the reasoning for each.

### D4. Handoff, written in the work pull request

Two items, both in §5.

## 3. Boundaries

- **Do not block a read that displays no value.** `security
  find-generic-password -s keyvault-root` prints the item's attributes and not
  its value, which is how the fleet checks that a credential is present without
  exposing it. infra plan 0012's durable-secrets check reads exactly that form.
  The same goes for `-G` and `-D`, which are match-on-attribute flags, and for
  `dump-keychain` with no `-d`. A rule keyed on the subcommand alone would break
  a presence check in order to stop a read it never performs, which is the
  over-blocking the conf's own header warns teaches sessions to route around the
  guard.

- **Key the rule on every documented display flag, not just `-w`.** Round 1
  keyed on `-w` alone and missed `-g`, which prints the same value on stderr
  and is listed one line above `-w` in the tool's own usage, and missed
  clustered `-ws`, which `security` accepts. A rule that stops the form in the
  memory note and not the form in the help text is a rule that is fine until
  someone reads the help text.

- **Do not block `security add-generic-password`.** Writing a value is not a
  leak, and it is the seed-script flow plan 0006 deliberately left out of scope.
  The trap is that the write form carries `-w` too: `add-generic-password -a x
  -s y -w` prompts for the value. A rule that keys on `-w` anywhere after the
  word `security` would refuse every credential seed on the fleet. The rule
  therefore anchors on the reading verb, and the test in D2 exists to prove the
  write form still passes rather than to assert that it does.

- **Do not add a carve-out, in any shape.** Not a negative lookahead, not an
  environment knob, not a comment the caller can type. §2 records the three
  one-command bypasses the round-1 lookahead admitted and the measurement that
  shows an anchored version cannot admit the invocation the fleet actually runs.
  Plan 0006 §3 already settled the general case for the whole guard: an override
  a session can invoke is not a control. If the conf ever grows a real allow
  kind with precedence, that is a change to `bin/fleet-secret-guard` and its own
  plan, not a regex written here.

- **Do not add `security export` to the rule.** It exports key material, not the
  password items this plan's Goal names, and its default `-t all` includes
  private keys while `-t certs` and `-t pubKeys` are public. Expressing "every
  type except the public ones" in a deny-only conf needs exactly the carve-out
  shape this round removed: a `-t certs` token appended to an `export -t all`
  would walk straight through it. Per `security help export`, a private-key
  export also wraps with a passphrase taken from a GUI prompt unless `-P` is
  given, so it is not the silent headless read `find-generic-password -w` is.
  Leave it out, document it in D3, and record in §5 that it needs the allow-kind
  capability rather than a cleverer regex.

- **Do not add `find-key` or `find-certificate`.** `security help find-key`
  lists `-w` as "Match keys that can wrap", a search predicate, not a display
  flag; the subcommand prints attributes. `security help find-certificate` has
  no `-w` at all, so round 1's `find-certificate … -w` case was a usage error
  listed as a blocked read, and `-p` there prints a certificate, which is
  public. Both are named in D3 so the next reader does not file them as
  oversights.

- **Do not describe this rule as closing the Keychain read.** It is text
  matching over a shell string. It does not see a framework call, it does not
  see a compiled helper, and a session that knows the rule exists can avoid the
  word `security` entirely. The doc must say so in the same paragraph that
  introduces the rule, not in a footnote. Overstating a partial control is worse
  than not shipping it, because the next person budgets against a layer that is
  not there. This is the same honesty the `pin-worktree-mutation` comment
  already carries about `cd`.

- **Do not claim the merge makes the rule live.** The enforcing guard is a
  root-owned copy at `/usr/local/libexec/fleet/`, reinstalled by hand
  (`docs/secret-guard.md`, "Install & verify"). A merged conf change reaches it
  at reinstall time and not at merge time. Write the owner step into the
  handoff, do not attempt it from a session, and do not write a unit that does
  it: that capability is exactly what #222 exists to deny, and a plan that
  granted it would undo the control it is extending.

- **Do not edit `bin/fleet-secret-guard`.** It is not in this lease, it is in
  plan 0071's, and these rows need no loader change: `re.compile` with `re.I`
  handles the scoped `(?-i:…)` on system Python 3.9.6, which is why the
  forty-nine-case check above runs against the real parse. If it turns out a
  loader change is genuinely required, stop and say so in the pull request
  rather than editing out of lane. Two lanes writing that file is the collision
  the lease exists to prevent.

- **Do not touch `bin/fleet-leak-watch`.** It is plan 0071's lane, and there is
  nothing for it to do here: a Keychain read that the guard misses leaves a
  value in the transcript whose shape is the credential's own, already covered
  by the content rows, and the read itself leaves no distinctive shape to match.
  Adding a watcher row for this would page on nothing.

- **Do not add a `path` rule for the Keychain files.** `~/Library/Keychains/`
  holds an encrypted database; reading the file leaks nothing, and a path rule
  there would refuse ordinary `ls` and backup work for no gain. The leak channel
  is the CLI that decrypts, which is what the `cmd` rows cover. The same
  reasoning is why `dump-keychain -r`, which dumps the raw encrypted data, stays
  allowed while `-d` does not.

- **Expect the rule to refuse commands that merely quote it, and do not loosen
  it for that.** Once this lands, `grep -r "security find-generic-password -w"`
  and a `git commit -m` naming the pattern are both refused, because the guard
  matches the command string and does not care why the string is there. The
  lazy bound in D1 widens this slightly: any single simple command containing
  both the word `security` and a `find-*-password … -w` is refused, even if they
  are unrelated. Write the tests and the doc through `Write` and `Edit`, which
  are matched on `path` rules only, and keep the literal out of Bash command
  lines. This is a known cost of every `cmd` row, `pin-worktree-mutation`
  included.

## 4. Definition of done

1. `python3 -m pytest tests/test_secret_guard.py -q` green on system Python 3.9,
   with the four D2 tests present. Then prove they are load-bearing: delete each
   new conf row in the working tree and confirm that the **block-tests**, D2 1,
   3 and 4, go red, and restore it. Test 2 is an allow-test: it asserts
   commands that pass with the rows gone, so it stays green throughout and its
   red-on-removal check does not exist. What proves test 2 is instead that it
   goes red if the rule is widened, so check that too: temporarily drop
   `(?-i:…)` from `keychain-read` and confirm the `-G` case in test 2 fails,
   then restore it. A test that cannot fail is proving nothing, and for an
   allow-test the failure to reach for is over-blocking.
2. `test_conf_harness_faithful_with_real_conf` still passes, and the guard still
   parses the conf with the two rows added. The scoped inline flag is the risk
   here: an uncompilable regex in this file fails the guard **closed** and
   blocks every Bash, Read and Grep on the machine until a human restores the
   file from outside a session.
3. The full suite, `python3 -m pytest tests/ -q`, green.
4. **Prove the alarm.** Both steps below are the **owner's**, run in the owner's
   own terminal after the reinstall in §5 and not before. They are not an
   implementer session's to run: `bin/implementer-preamble.md` forbids an
   implementer reading a secret out of a Keychain or any other credential store,
   and the work pull request must say so rather than leave the next session to
   discover the contradiction.
   a. in a session started after the reinstall, run `security
      find-generic-password -w -s keyvault-root` and record that it is refused,
      that the refusal names `/usr/local/libexec/fleet` (which is the only
      evidence of which copy is live), and that it names the sanctioned helper;
   b. run a review dispatch that takes its token from
      `~/bin/fetch-claude-oauth-token.sh`, against a pull request number that
      does not exist, and record that the guard does not refuse it and that it
      fails downstream for an unrelated reason, spending no review. This is the
      step the hold exists to make possible, so it is also the check that the
      hold was lifted for the right reason;
   c. record both outcomes with timestamps in the work pull request. Until (a)
      is seen, the rule is merged and not enforced, and the two are not the
      same thing.

## 5. Handoff

**The hold, and the order that lifts it.** Three things happen before this plan
merges, in this order:

1. hosttools plan 0002 (PR #11 on that repo) merges and its work pull request
   lands `~/bin/fetch-claude-oauth-token.sh` on opshost. That plan is itself held
   on the owner seeding `kv/claude/oauth` in keyvault and minting the
   `claude-oauth-read` AppRole, so this chain starts with an owner step.
2. A documentation pull request on operator/techne changes
   `skills/review-a-pr/SKILL.md` to document the dispatch invocation in terms of
   that helper, and the fleet memory note `reference_review_dispatch_quota.md`
   is updated to match. Both carry the raw `security find-generic-password -w -s
   claude-code-oauth-token` shape today, the skill implicitly and the memory
   note as a copy-paste string, and a session that copies either one after this
   rule is live gets a refusal it cannot explain. The instructions land first,
   in the same order the guard's own docstring records for a pin move.
3. The `(HOLD …)` prefix comes off this pull request's title and it merges, the
   work pull request follows, and then the owner reinstall below.

Anyone tempted to shorten this by re-adding a carve-out should read §2 first.
That path was taken in round 1 and the review found three one-command bypasses
of it.

**The owner step.** The conf change is live only after a root reinstall of
`/usr/local/libexec/fleet`, per `docs/secret-guard.md`. Name it explicitly in
the work pull request so the merge is not mistaken for the fix, and leave it to
the owner. Do not script it and do not attempt it; #222 is the reason.

Record, for the next person widening this list: that the conf has no allow rows
and no precedence, so a legitimate exception cannot be expressed at all and the
only honest options are to block it or to wait for the exception to stop
existing; that this plan chose to wait; that the rule's limit is the framework
call, so nobody files it again as an oversight; and that `security export` is
deliberately uncovered because "every type except the public ones" is precisely
the shape a deny-only conf cannot say, which makes it the first thing to revisit
if an allow kind is ever added to `bin/fleet-secret-guard`.

## 6. Resources

- lease: branch `feat/0074-*`; paths `config/secret-patterns.conf`,
  `tests/test_secret_guard.py`, `docs/secret-guard.md`
- serialised behind plan 0071, which leases all three of those files plus
  `bin/fleet-secret-guard`, `bin/fleetlib.py` and `bin/fleet-leak-watch`. The
  `depends_on` edge is the plan id, satisfied when 0071 reaches `done` on
  `main`. Do not start before then: 0071 adds a fourth column to the `content`
  rows, and two lanes editing this conf at once is the collision that edge
  prevents.
- read-only: `bin/fleet-secret-guard` (`_rules`, `main`), to confirm the parse
  and the matcher have not changed under 0071.
- blocking, in another repo: hosttools plan 0002, PR #11, branch
  `plans/0002-a-helper-for-the-reviewers-claude-token`.
- prior art: plan 0006 (the guard's contract and its boundaries), plan 0071 (the
  same files, the owner step, the over-blocking rule), plan 0072 (a hold carried
  in the pull request title), `docs/secret-guard.md`, talos plan 0003 review on
  PR #54 (2026-09-22), the round-1 review of this plan on PR #536
  (2026-09-22), issue #222.
