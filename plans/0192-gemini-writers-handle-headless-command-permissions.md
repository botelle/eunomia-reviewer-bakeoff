---
id: 0192-gemini-writers-handle-headless-command-permissions
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/orchestrator", "config/antigravity-writer.sb", "tests/test_writer_runners.py", "tests/test_gemini_writer_permissions.py", "docs/per-repo-models.md", "plans/0192-gemini-writers-handle-headless-command-permissions.md"]
depends_on: []
---

# Gemini writers handle headless command permissions

## 1. Goal
Gemini can finish normal coding work in its leased worktree in headless mode, and a denied action is reported as a permission stop.

## 2. Deliverables
- Reproduce the 0179 and 0184 empty SUCCESS responses with denied command actions. Make the writer classify that result before publication, preserving the vendor reason and leaving the plan ready. Cover exit zero with edits and a denied action, so partial work is not published as complete.
- Measure the installed Antigravity CLI's scoped settings and command matching on a disposable repository. Provide the smallest writer-only grant that allows normal inspection and targeted tests. Keep the existing sandbox and pin policy in orchestrator-owned configuration. If command matching alone permits arbitrary execution, enforce confinement at the process boundary or refuse that grant.
- Keep the docs-only tester launch separate. Document the writer/tester distinction and operator-visible failure. No routes or screens change.

## 3. Boundaries
- Never use global auto-approval, broad operator settings, or disabled sandboxing because commands can read credentials, write outside the lease or reach the forge.
- Preserve orchestrator-owned Git publication because the model has no authority to push or mark a plan complete.
- Fail closed when the measured CLI or grant cannot be established. Do not infer success from return code because these two real runs exited zero without a response or work.

## 4. Definition of done
Use sanitized stream fixtures to prove both denied responses stop with a useful reason. Run the actual writer CLI through the production launch path on a disposable repo, allowing normal inspection, an in-scope edit and a targeted test. Prove attempts to read credentials, write outside the lease, execute unapproved commands, or push are denied. Use synthetic markers and stub credentials. Demonstrate tests catch removal of the refusal. Preserve the existing writer question and tester confinement tests.

## 5. Handoff
Record CLI version, allowed and denied probes, deployment pin and the stopped leases requiring ordinary recovery after rollout.

## 6. Resources
Claim listed paths. Read ADR-0006, PR #1269 and the 0179/0184 writer transcripts. Existing overlapping orchestrator work must release its lease before this dispatch starts.
