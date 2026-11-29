---
id: 0124-the-unfreeze-ack-says-what-to-post
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: wording of two steward acks; no rule, event or lease change"
paths:
  - "bin/orchestrator"
  - "tests/test_orchestrator_steward.py"
  - "plans/0124-the-unfreeze-ack-says-what-to-post.md"
depends_on: []
---

# The steward's unfreeze messages say exactly what to post

## 1. Goal

When an instruction hits a frozen PR, and when a bare `unfreeze` arrives with
nothing to do, the steward's reply shows the comment to post as a copyable
example. It never uses a phrase that can be posted literally by mistake.

## 2. Deliverables

### What happened, 2026-10-07

On eunomia#693, the frozen-branch ack (`bin/orchestrator` ~3360) told the
owner to post "`unfreeze` on its own line **and the instruction repeated**".
The owner posted `Unfreeze` / `And the instructions repeated` / `Unfreeze`. The
steward then replied that the comment "names no change to make", and nothing
moved. Both messages were accurate, and neither told the owner what to type.

**D1. The frozen-branch ack shows an example.** Replace "and the instruction
repeated" with a fenced example built from the actual comment:

```
unfreeze
<the original instruction's text>
```

The ack also says in plain words that the text after `unfreeze` is the change
to make, and that `unfreeze` alone only permits a push. If the original text
is long, use its first 200 characters followed by `…`.

**D2. A bare grant explains itself.** When a comment is only `unfreeze`
(`_UNFREEZE_RE.sub("", text).strip()` is empty), keep the ack's
"`unfreeze` accepted …" wording. Add one sentence: "This grants a push but
names no change. To have me do something on the approved branch, post
`unfreeze` and the change together, for example `unfreeze` then
`rebase onto main and resolve the conflicts`."

**D3. Tests in `tests/test_orchestrator_steward.py`:**
- the frozen-branch ack contains a fenced block whose first line is
  `unfreeze` and whose next line is the instruction's text;
- the ack does not contain the phrase `instruction repeated`;
- a bare-grant ack contains the example sentence;
- the long-instruction case truncates at 200 characters.

## 3. Boundaries

- **Wording only. Do not change when a grant is taken, spent or forgotten.**
  *Why it matters:* the freeze is a condition, not a counter (plan 0032), and
  "never inferred from intent" (`is_unfreeze`) is the rule that keeps approval
  binding. This plan changes what the owner is told, not what the steward
  does.
- **Show the text, never ask the owner to "repeat" anything.** *Why it
  matters:* the 2026-10-07 failure was an instruction read literally. A
  concrete block cannot be.
- **The example's body is the owner's own text, so redact it.** *Why it
  matters:* acks pass through `post_comment`'s `redact()`. Keep using that
  path, so a pasted secret in the original comment is not re-posted
  unredacted.

## 4. Definition of done

1. D3's tests and the full suite pass.
2. **Prove the alarm:** restore the old "instruction repeated" wording, watch
   the phrase test fail, then restore the new wording. Record this in the PR
   body.
3. The PR body quotes both new messages, rendered from a test fixture.

## 5. Handoff

pr-proxy plan 0006 changes Minos's Unfreeze button to post the instruction
with the grant. Together they close the 2026-10-07 dead end.

## 6. Resources

- `bin/orchestrator` `_UNFREEZE_RE` (~2897), the steward loop (~3330–3380),
  `ack`, `post_comment`;
- plan 0032 (the post-approval freeze);
- eunomia#693 (the incident).

Note: `bin/orchestrator` and `tests/test_orchestrator_steward.py` are also
leased by plan 0123 (#797, in flight), so this plan runs after it.
