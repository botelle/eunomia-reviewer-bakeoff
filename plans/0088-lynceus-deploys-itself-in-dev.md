---
id: 0088-lynceus-deploys-itself-in-dev
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "config/environments.conf"
  - "config/services.conf"
  - "launchd/org.eunomia.fleet-deploy.plist"
  - "plans/0088-lynceus-deploys-itself-in-dev.md"
depends_on:
  - "path:bin/fleet-deploy"
---

# lynceus is the first service that deploys itself in dev

## 1. Goal

`fleet-deploy` runs on opshost every five minutes, and lynceus is bound in `dev`.
A merge to lynceus `main` is live on opshost within about five minutes, or has
rolled back and paged.

## 2. Deliverables

- **D1. `config/services.conf` enrols `opshost:lynceus`**:
  `supervisor=launchd domain=gui primary=org.eunomia.lynceus also=- config=-`,
  with a comment in the file's style saying why it is enrolled: it is the first
  deployed service, and `fleet-deploy` restarts it only through the gate.
  Also enrol `opshost:fleet-deploy` for the new unit.
- **D2. `config/environments.conf`**, created with plan 0087's header
  comment, and one binding:
  `bind: dev:lynceus provider=homefleet repo=operator/lynceus service=opshost:lynceus pin=/Users/operator/.local/share/pins/lynceus base_url=http://192.0.2.5:8795`
- **D3. `launchd/org.eunomia.fleet-deploy.plist`.** `fleet-deploy run` from
  the eunomia **pin**, `StartInterval` 300, `KeepAlive` false, and logs at
  absolute paths under `/Users/operator/dev/.fleet/`, because launchd does not
  expand `~`. The header comment follows
  `org.eunomia.fleet-pin-advance.plist`: what it does, what it refuses, the
  install and reload commands, and why it holds no Forgejo token (the broker
  vouches for `main`).

## 3. Boundaries

- **Configuration only; no code.** *Why it matters:* this is a `deploy` change
  (ADR-0014). If `fleet-deploy` needs a fix to run, that is a plan against
  0087's paths, not an edit folded in here.
- **Do not bind anything but lynceus.** *Why it matters:* the first service
  proves the cycle, including one real rollback, before a second service
  depends on it.
- **Do not install the unit.** *Why it matters:* installing a LaunchAgent on
  opshost is the owner's step. Loading a scheduler that restarts services is not
  something a session should do unattended.

## 4. Definition of done

- `python3 bin/fleet-svc audit` reports the two new rows. The known
  exceptions are "not loaded" for the uninstalled unit, and a parse error for
  the installed `org.eunomia.lynceus.plist`: its comment contains `--`, which
  strict XML forbids, and the fix is a lynceus `deploy` pull request. Record
  both in the handoff. Any other inconsistency fails this plan.
- `python3 bin/fleet-deploy run --binding dev:lynceus --dry-run` (plan 0087)
  parses the binding and reports what it would do.
- The full test suite stays green.

## 5. Handoff

Give the owner the install commands from D3's header, in order. First confirm
that lynceus `main` carries `deploy/manifest.json` (lynceus plan 0022). Then
say to watch for the baseline `deploy-verified` on the first cycle.

## 6. Resources

- `plans/0087-a-merge-reaches-a-running-service.md` D2, D3
- `launchd/org.eunomia.fleet-pin-advance.plist`: the header to follow
- `config/services.conf`: the row format and enrolment comments
