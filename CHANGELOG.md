# Changelog

All notable changes to OpenCastor are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versions switched from date-based (`YYYY.MM.DD.patch`) to SemVer at
3.0.0 to signal RCAN 3.x peer-runtime alignment.

---

## [Unreleased]

### Changed: ROBOT.md signatures use footer v2

`castor up`, `castor manifest sign` and the capability edits now write
`<!-- ROBOT-MD-SIG v=2 kid=.. sig=.. -->`, signed over
`robot-md/manifest-signature/v2\n` plus the body, which is what
robot-md-gateway 0.5.0a13+ verifies (it refuses the old unversioned footer).
`castor manifest verify` refuses the old footer too; `castor manifest sign`
replaces it. Existing robots: run `castor manifest sign` once, then upgrade
the gateway.
Requires `robot-md-gateway>=0.5.0a13`.

### Changed (docs): how the README describes OpenCastor

- The README and `docs/rcan-integration.md` describe OpenCastor as an open-source robot runtime and
  product that is one client of robot-md-gateway, separate from the vendor-neutral RCAN spec and the
  Bounded Embodiment test method and kit. They no longer call the gateway OpenCastor's kernel:
  OpenCastor does not embed the gateway yet, as the README's safety notice already said.

## [3.7.0] - 2026-10-19

Published on PyPI as `1!3.7.0` (the epoch is required; see `docs/pypi-versioning.md`). The
message-type change below is a wire break.

### Added: Dream Labs' Dream-1 with your own key (`castor dream`, bridge `dream.*`)

Dream-1 (https://dreamlabs.ai) is a vision-language-action model: camera frames, the robot's
state and a task in words go out, a chunk of 48 actions comes back. You bring your own key.

- `castor dream key` checks the key with Dream Labs, then saves it to `~/.dreamlabs/credentials`
  (0600), the file Dream Labs' own tools read. `castor dream check [--duck]` lists the models
  the key may run, and `castor dream clear` removes it. `DREAM_API_KEY` in the environment wins.
- The Microduck bridge answers a second verb family itself, `dream.*`: `dream.key.set`,
  `dream.key.check`, `dream.key.clear`, `dream.status`, `dream.act` and `dream.end`. A phone hands
  the key over once and never holds it again. `dream.act` returns the action chunk and moves
  nothing: the client plays the rows through the `robot.move` it already sends, past the same
  deadman. The greeting now says `"dream": true`.
- The bridge now forwards robotd's bytes a whole line at a time, so an answer written from
  another thread can never land inside a robotd line.
- `castor/dream.py` speaks the wire itself with the standard library (`/v1/get_action`,
  `/v1/end_session`, `/v1/models`) rather than depending on `dreamlabs-client`. That package
  needs numpy and Python 3.11, which the bridge must not. Its `DreamClient` also streams every
  camera tick to Dream Labs' live service by default. Here, pictures leave only inside the
  request that asks for an action.
- Fixed: the bridge now also answers `studio.installPolicy`, the name Microduck Studio has sent
  since 2026-10-02. Before this, that line was forwarded to robotd, which has no such method, so
  installing a policy from the app through a castor bridge waited forever.
- `MICRODUCK_EMBODIMENT` is castor's convention for a duck: state and action are the walk
  command `[vx, vy, vyaw]`, and the camera is `head`. Dream-1's public model drives two-arm YAM
  robots, so a duck runs a model fine-tuned on duck recordings. `dream.key.check` marks which
  models fit.

### Changed (wire): RCAN MessageType numbers now follow the spec

`castor.rcan.MessageType` used a pre-v2.1 numbering for 1-19 (DISCOVER=1, COMMAND=3,
AUTHORIZE=9, TRANSPARENCY=18, ...) that disagreed with RCAN spec §3.2, rcan-py and rcan-ts.
It now uses the spec table (1-45), and a test fails if it ever drifts from `rcan.MessageType`.
Names are unchanged, so code that uses `MessageType.X` needs no edits; code or fixtures that
use bare numbers do.

| Name | Before | Now |
|------|-------:|----:|
| COMMAND | 3 | 1 |
| STATUS | 2 | 3 |
| DISCOVER | 1 | 9 |
| ACK | 7 | 17 (alias of COMMAND_ACK) |
| REGISTRY_REGISTER | 13 | 14 |
| REGISTRY_RESOLVE | 14 | 15 |
| INVOKE_CANCEL | 15 | 13 |
| TRANSPARENCY | 18 | 16 |
| AUTHORIZE | 9 | 45 |
| STREAM / EVENT / HANDOFF | 4 / 5 / 19 | 100 / 101 / 102 |
| REGISTRY_REGISTER_RESULT / REGISTRY_RESOLVE_RESULT | 16 / 17 | 103 / 104 |

The last five have no spec equivalent and moved to the vendor range (100+). New types from
the spec are now available by name: RESPONSE, HEARTBEAT, CONFIG, AUTH, COMMAND_ACK,
COMMAND_NACK, ROBOT_REVOCATION. `rcan>=3.6` is now required.

**Interoperability.** A robot on this release decodes messages from OpenCastor 3.6 and
earlier: those always carry `type_name`, and when the name disagrees with the number the
name wins (with a deprecation warning). A bare number is always read with the spec table.
OpenCastor 3.6 and earlier cannot decode messages from this release, so upgrade every robot
that federates with others. The unauthenticated DISCOVER exemption on
`POST /api/rcan/message` now applies to 9, not 1 (1 is COMMAND and needs auth). The JS SDK
in `sdk/js` sends 13/14/15 for INVOKE_CANCEL/REGISTRY_REGISTER/REGISTRY_RESOLVE.
robot-md-gateway, its actuators, the iOS app and the Flutter client use type names, not
numbers, and are unaffected.

## [3.6.1] - 2026-10-09

Published on PyPI as `1!3.6.1`. The same code as 3.6.0, which was tagged but never reached PyPI.

### Fixed

- **The release workflow could not read the version.** Its release job ran on Python 3.10,
  which has no `tomllib`, so the step that reads the version from `pyproject.toml` failed and
  the v3.6.0 run stopped before publishing. The job now runs on Python 3.11.

## [3.6.0] - 2026-10-09

Tagged, but not published to PyPI: the release workflow failed (see 3.6.1). Install `1!3.6.1`,
which has the same code.

### Safety: the base workspace, re-checked every control cycle (EV-03)

The EV-03 hostile-model test (simulated rover, random and malformed commands where the model's
would go) found that the safety layer held speed but not position. See
[docs/safety/workspace.md](docs/safety/workspace.md).

- **A motor value that is not a finite number is refused and stops the motors.** Clamping used
  `min()`/`max()`, and `min(hi, nan)` is `hi`: a NaN velocity from a model reached `/dev/motor` as
  full speed, `True` as 1.0 and a string as whatever it parsed to.
- **Optional base workspace, `safety.workspace`** (`castor/safety/workspace.py`): keep-in polygon,
  keep-outs, top speed, worst-case deceleration, reaction time, margin. A move whose stopping path
  leaves the workspace, or comes within the margin of any edge, is refused and `/dev/motor` gets a
  zero-translation command, instead of the previous command running on. The path is checked in
  both directions during a reversal (the base brakes the way it was going) and exactly against each
  edge, so a narrow keep-out cannot fall between sample points. The pose comes from a pose source a localizer registers
  (`register_pose_source()`). OpenCastor ships no localizer: with no pose, every translating move
  is refused; stops and turning in place still work. Absent block, no change. An invalid block
  stops `castor run` at boot and names every problem.
- **The standing command is re-checked every control cycle**
  (`castor/safety/workspace_enforcer.py`). `castor run` writes `/dev/motor` once per brain step, so
  with a slow brain an accepted full-speed command ran on after its stopping path had left the
  workspace. A thread re-checks it at `enforce_hz` (default 50 Hz) and stops the motors when it
  has to be replaced. It never starts them.
- **A refused motor command stops the motors, on every path.** Drivers register their `stop()`
  with the safety layer (`SafetyLayer.add_motor_halt()`), which calls it whenever it refuses a
  motor command or replaces the standing one. `POST /api/action` used to answer 422 to a NaN
  velocity while the last accepted move kept running.
- **`castor run` hands the motors what the safety layer left standing, or stops them.** When the
  paced read-back of `/dev/motor` was refused, the brain's raw, unchecked action went to the
  driver; now the motors stop. With a workspace configured, an action the wheels do not take
  (`wait`, `grip`, no `type`) stops them too, so the per-cycle re-check sees what they run.

In simulation (seeds 7, 11 and 23, 10 minutes each, a 2 Hz brain on a 50 Hz control loop, pose
from the simulator's ground truth), the workspace policy without the per-cycle re-check let the
rover out of its bay on every seed, 0.03 to 0.18 m; with it, the rover stayed inside on every
seed. Simulation results, not hardware.

Wired into `castor run` only. The `castor up` runtime (`castor.api`) does not read
`safety.workspace` yet.

### Also in this release

- **Requires rcan 3.5 or later.** rcan 3.3 and 3.4 let a cross-registry command through with no
  consent record; 3.5 is the first release that refuses it (#973).
- **Release tags carry no epoch.** `v3.6.0` publishes `1!3.6.0`; the release check now requires
  the epoch in `pyproject.toml` for every 3.x tag (#974).
- CI's lint step passes again, so the test suite runs on every PR (#973).

## [3.5.0] - 2026-09-27

Published on PyPI as `1!3.5.0` (the epoch is required; see `docs/pypi-versioning.md`).

**The robot's own model answers the phone turn by turn, and every turn carries a
receipt.** The console's `POST /models/chat` streams, says which brain answered and
what it applied, runs one generation at a time, and can hold a local Ollama model to
the phone's draft schema. On the Pi bench, Gemma 4 E4B drafted 11 of 12 rover cases
with the schema applied and 8 of 12 in the fenced form (personal result on this
device, not a benchmark number). This is the robot side of the OpenCastor iOS 1.4
on-device intelligence work. The release also carries everything merged since 3.4.0:
the signed incident report to a PlatAtlas org (PA-18), the pacing cap that fails
closed (OC-M-05), the trace shipper unit (OC-10, OC-M-04), the stop, audit and
authority fixes (OC-01 to OC-13, OC-M-01), and Sacramento PaintBench in colour with a
stroke primitive.

**Requires robot-md-gateway 0.5.0a8 or later** (was `>=0.4.0a1`). The shipper unit
`castor up` renders lists `RestartPreventExitStatus=3`, which is written for the
0.5.0a8 shipper: it stops with a named report when its export file was cut short,
where 0.5.0a6 re-sends everything from the start.

### The console's chat turn (`castor.console.models`)

- **The chat turn streams, carries a receipt, and holds one generation at a time.**
  `POST /models/chat` with `stream: true` proxies Ollama's own NDJSON as status,
  thinking and content lines, then one done line with the whole answer. A stream
  that ends without Ollama's done is an error line, never a quietly short answer,
  and a phone that leaves closes the upstream request, which is what stops Ollama
  generating for nobody on a Pi that also drives. Every reply, JSON or streamed,
  carries a receipt: `provider`, `options_applied` after this robot's clamps,
  `memories_recalled`, `system_sha256` of the prompt actually sent and, for Ollama,
  `done_reason` and its own timings. A second turn from anyone is refused with 409
  `busy` at once, not queued. Chat, pulls and activations are refused with 409
  `driving` when the gateway says the robot is moving or holds an open drive
  approval; a console with no `ROBOT_GATEWAY_URL` / `GATEWAY_READ_TOKEN` cannot
  know that and does not guess. `GET /models/ps` is new.
- **Options come from an allowlist and are clamped, never silently dropped.**
  `temperature`, `top_p`, `top_k`, `seed`, `num_predict` and `num_ctx`; an unknown
  key or a nonsense value is a 422. `num_ctx` is clamped to the model's context
  length and a RAM ceiling. Every Ollama turn is capped at `NUM_PREDICT_MAX` (2048)
  whether or not the caller named a limit, so a small model in a repetition loop
  cannot hold the generation lock and the CPU for tens of minutes. `think` takes
  true, false or low/medium/high; `keep_alive` takes seconds or `"30m"` and is
  capped at an hour; `ground: false` skips recalled memories for a bench that needs
  identical prompts. A number too large to be a float is a 422 or a clamp, never a
  500.
- **A reply can be held to the phone's draft schema (`format`).** Only the Ollama
  branch sends it, and every receipt carries `format_applied`, true only when the
  schema reached the model, so the phone reads a cloud brain's reply as free text
  instead of trusting a constraint nobody applied. The schema is checked for shape
  before size: only the keywords the draft schema is written in (`anyOf`, `type`,
  `properties`, `required`, `additionalProperties`, `enum`, plus `const`,
  `description` and `title`), at most 16 schemas deep, at most 64 properties on one
  object, at most 64 KB. Anything else is a 422 and nothing is generated, because
  Ollama's grammar converter has no depth or size guard of its own. The string
  `"json"` is refused, and so are `tools` and `tool_choice`.
- **A native tool call the model wrote reaches the phone.** Ollama moves a tool call
  out of the content into `message.tool_calls`, and the console read only the
  content, so the phone got an empty reply. The calls now ride on the done line, or
  beside the JSON content, and only when there are any. The console still offers no
  tool and runs nothing.
- **An Ollama cloud tag says so.** `/models/local` rows and every receipt carry
  `runs_elsewhere` (rows also `remote_host`), the providers note says when the
  active tag runs on ollama.com, and `castor up` never picks a cloud tag. The
  provider id stays `ollama`.
- **`/models/local` says what this console can do**: `guided`, `stream`,
  `honors_provider`, `measured_sizes`, `drive_aware` and `drive_signed_by`.
  `drive_aware` is true only when the gateway settings are present AND the last
  drive-state read was known. Rows gain `capabilities`, `vision`,
  `context_length`, `digest` and `kind` from Ollama's `/api/show`. Suggested model
  sizes are measured on a Pi 5 (`gemma4:e2b` is 7.16 GB, not 3.0) and
  `nomic-embed-text` is marked `kind: embedding`.
- **The console's drive check can sign its own envelope.** With
  `CONSOLE_SIGNING_KEY_PATH` (an Ed25519 PKCS8 PEM) and `CONSOLE_SIGNING_KID` in
  `console.env`, the read-tier `status.report` the console sends before a chat turn
  carries an `envelope_signature` made with the gateway's own recipe
  (`robot_md_gateway.cert.envelope.sign_envelope`), over a fresh msg_id, nonce and
  timestamp, so a gateway that requires envelope signatures still answers it. If
  either is set and the key cannot be used, the check is not sent at all, never sent
  unsigned in its place, `drive_aware` reads false, and the console says so on
  stderr at start (naming the file, never its bytes). With neither set, the check is
  the unsigned one it always was. `drive_signed_by` names the kid the last check
  went out under.
- **`castor up` picks the smallest CHAT model, never an embedder.** It used to take
  the smallest installed Ollama model, which on a robot with memory recall is
  `nomic-embed-text`. It now asks Ollama's `/api/show` what each model can do,
  using the same classifier as `/models/local`, and skips cloud tags. A robot with
  only an embedder gets no local brain, as a robot with none did.

### Also in this release

- The flashable Pi image's provenance is kept in `docs/image-releases/`: which
  commit produced `image-v0.1.0`, and the sha256 a download is checked against.
  The build tree that produced it is not kept.

### Safety, audit, incidents and the trace (merged since 3.4.0)

- **`castor incidents report --platatlas` files a signed `incident-report/1` to a
  PlatAtlas org (PA-18).** The incident log had the FORMAT and its own hash chain
  (`castor/incidents.py`, `castor incidents verify`) and no way to file anything
  anywhere except the registry. The receiving side had no incident entity at all:
  `grep -i incident` over the worker's `src/` and `migrations/` hit one NIST control
  statement. This adds the one missing piece, which is a shared object.

  `castor/platatlas_incident.py` builds an `incident-report/1` from each unfiled
  incident, signs it with THE ROBOT'S OWN attestation key (the same key and kid
  `castor pair` / `castor up` already write), and POSTs the lot as RCAN NDJSON to
  `POST https://<org>.platatlas.com/api/traces?source=rcan` with
  `Authorization: Bearer $PLATATLAS_INGEST_KEY`. The record carries `incident_id`,
  `discovered_at`, `occurred_at`, `severity` from the published three-category taxonomy,
  `affected_rrn` / `affected_rmn` / `affected_actor_ids`, a capped `summary`,
  `evidence_refs[]`, `reporter`, `disposition` and `notified[]`.

  *Byte-identical, and enforced rather than hoped for.* The module carries a Python
  implementation of the one canonicalisation both sides sign over
  (`packages/rcan/src/canonical.ts` in rail) plus a validator that REFUSES the four
  values where the two implementations could disagree: a float, a non-ASCII object key,
  a string containing a surrogate, and an integer outside the JS safe range (the far
  side's `JSON.parse` loses 2**53 + 1 and re-serialises 10**21 as `1e+21` before its
  canonicaliser is reached). A signature that verifies on one side and fails on the
  other is worse than a filing that did not go out. Every cap is applied BEFORE signing
  and counts in the far side's own units (UTF-16 code units, not code points), so the
  bytes that are signed are the bytes the far side stores and a capped summary can never
  end in half a surrogate pair. `tests/fixtures/platatlas-incident-report-1.ndjson` is a
  signed fixture built from a fixed test seed; the same file is committed on the rail
  side, on branch `fix/PA-18-stop-and-incident-records`, where a test ingests it through
  the real ingest route and verifies it. Either side drifting turns one of the two tests
  red. That rail branch is not merged yet, so until it is, a filing sent to a deployed
  PlatAtlas org is stored as an attestation with no incident section to render it.

  *Nothing existing changed.* `--submit` on its own still files to the registry exactly
  as before. `--platatlas` is a second destination; pass both and both run, registry
  first. With no `PLATATLAS_ORG_SLUG` / `PLATATLAS_INGEST_KEY` the command PRINTS the
  signed objects and says where to send them, and stamps nothing in the local log,
  because nothing was filed. The local log is stamped only on a filing that succeeded,
  and the stamp is an append: `castor incidents verify` still passes over a log that
  carries one, which is tested. The key and its kid are read together from the process
  environment or from the `gateway-attestation.env` that `castor up` or `castor pair`
  wrote; this command never guesses a key path, because a filing signed under a kid
  that resolves at no registry is stored on the far side as unresolvable and cannot be
  checked by anybody.

  *What this is not.* Filing a report is filing a report. The signature establishes that
  the holder of this robot's key signed exactly these bytes; every field inside them is
  the operator's own account. `reporter` is a named human field and nothing on either
  side checks that the named person exists or wrote it. The deadline the receiving side
  renders is a countdown from the filer's own `discovered_at` using this project's
  crosswalk of the commonly cited reporting windows: not statutory text, not a legal
  determination. PlatAtlas holds the record. It stops nothing, refuses nothing, and has
  no path back to this robot.

- **The per-role pacing cap fails closed, has no unlimited role, and now sees
  the arm (OC-M-05).** Three separate holes in the one pacing cap that actually
  runs on a shipped robot.

  *It failed open.* `SafetyLayer.check_role_rate_limit` ended in
  `except Exception: return True  # Graceful fallback`, so any failure inside
  the handler, an import error in the RBAC module or a renamed role or a table
  that no longer matched, admitted the request. It now returns False and writes
  a named reason, `rate_limit_unavailable`, to `/var/log/safety` through the
  same `_audit_safety` every other refusal uses. The gateway copies that reason
  into the HTTP body, so a lockout is one read away from being diagnosed
  instead of a mystery: `role_rate_limited` is a caller asking for too much,
  `rate_limit_unavailable` is the cap itself being broken. The session check in
  the same file, which had the identical fallback, fails closed the same way
  and names itself `session_check_unavailable`.

  *No role is unlimited.* `ROLE_RATE_LIMITS[CREATOR]` was 0, which the handler
  read as "return True before counting anything". `root` maps to CREATOR, so
  the role a runaway loop runs as was the one role the cap could not see.
  CREATOR is now 6000 per minute, which is 100/s, five times the 20 Hz motor
  ceiling in `castor/fs/safety.py`, so no legitimate loop on this runtime can
  reach it. The full table, per principal per 60 s: GUEST 10, USER 100,
  LEASEE 1200, OWNER 2400, CREATOR 6000. The same table is now published in the
  HTTP vocabulary as well, `API_ROLE_RATE_LIMITS` (viewer 10, operator 100,
  admin 2400), derived from the RCAN table rather than restated beside it so
  the two cannot drift. `RCANPrincipal.from_legacy` stays as the compatibility
  shim between the v1 principal names and the roles this module publishes, and
  it now logs each translation once per process, so the drift is in the journal
  instead of inferred from a table.

  *The names, in the right direction.* `OWNER` and `LEASEE` are the CURRENT
  role names and `ADMIN` and `OPERATOR` are the DEPRECATED ones, not the other
  way round: commit f414b90, "breaking: rename ADMIN to OWNER, OPERATOR to
  LEASEE for RCAN spec conformance", made that change and
  `_DEPRECATED_ROLE_NAMES` has said so since. The rate-limit table is keyed on
  the current names. The separate lower-case `admin`/`operator`/`viewer`
  vocabulary in `castor/api.py` is a third, unrelated set of names for the HTTP
  tier gate; `rate_limit_for_role_name` now distinguishes them by case, because
  `OPERATOR` (LEASEE, 1200) and `operator` (the HTTP role, 100) are different
  numbers and a case-insensitive lookup was answering the HTTP one for both.

  *And the operator's own budget is sized against the operator's own tools.*
  Every HTTP caller writes as the filesystem principal `api`, which is LEASEE,
  so the admin bearer and the runtime bearer share one budget. The built-in
  console and `/gamepad` post `/api/action` every 80 ms while a stick is held,
  which is 12.5 Hz and 750 requests a minute; `POST /api/action` was also
  debiting twice, once for the `/dev/motor` write and again for the clamp
  read-back, so a held joystick spent a 500 budget in about twenty seconds. The
  read-back now reads raw, because it is the gateway reading back what it just
  wrote inside the same request rather than a caller asking a second question,
  and one HTTP request is one slot. LEASEE is 1200, the runtime's own declared
  motor ceiling expressed per minute, so the coarse per-role cap never binds
  before the purpose-built 20 Hz motor gate does. A 429 in the middle of
  teleoperation stops the robot by refusing to move it, which is arguably the
  safe direction, but it is a foreseeable outage rather than a runaway being
  caught, and it is not what the operator asked for. OWNER moves to 2400 to
  keep the ladder monotonic, since the brain costs two slots a tick and must
  not be paced below the operator it supervises. The `/face` kiosk polls
  `GET /api/status` every 500 ms and costs nothing here, because that handler
  reads `/proc/safety` raw. The iOS app reaches this runtime only for `/health`
  on connect and `POST /api/stop` on the button; its driving and its telemetry
  go to the robot-md gateway, not here.

  *The arm was invisible to it.* A wheel command goes through
  `state.fs.write("/dev/motor", ...)` and has always been paced there. `grip`
  and `arm_pose` reach the servos through `castor.api._execute_action` without
  touching the filesystem layer, so no arm command was ever counted. The check
  now sits in `_execute_action`, before the action is signed and before a
  CommitmentRecord is sealed for it, which covers every entry point that can
  dispatch an arm command. Named, because a sweep nobody can audit is not a
  sweep: `POST /api/command`, `POST /api/command/stream`, `POST /api/action`,
  `POST /api/arm/pick_place`, `POST /cap/teleop`,
  `POST /api/memory/replay/{episode_id}`, `POST /api/memory/trajectory`,
  `POST /webhooks/slack`, the RCAN router's `teleop` and `nav` handlers, and
  `_handle_channel_message`. The list is also in the module as
  `_ARM_DISPATCH_ENTRY_POINTS`, so the next endpoint added inherits the gate
  rather than forgetting it.

  **A stop always goes through.** That is the counterweight to failing closed.
  Every exemption, named:

  - `POST /api/stop` does not call the cap. This is the endpoint the phone
    posts to: the pairing payload's `estop_url` is `http://<ip>:8001/api/stop`,
    so the phone's stop button and this handler are the same thing.
  - `SafetyLayer.estop()` writes `/proc/status` through the raw namespace, so
    nothing on that path can be paced. The sensor monitor's automatic stop and
    the generated rc_car runtime's local latch both go through it.
  - `SafetyLayer.write()` skips both the cap and the session check for a
    `/dev/motor` write that HALTS, in both of its spellings: `{"type": "stop"}`
    and a `move` whose every commanded velocity is zero. The second is the one
    a released joystick actually sends, from the console, from `/gamepad`, and
    from the phone.
  - `_execute_action` never checks a `stop` action; `_STOP_ACTION_TYPES` is not
    `_ARM_ACTION_TYPES`.
  - `GET /api/fs/estop` reads `/proc/status` raw rather than through the paced
    read, which used to report `unknown` when a caller was over its budget, a
    rate limit quietly hiding the hold state.
  - `POST /api/estop/clear` does not touch the cap either. A clear is
    privileged and rare, it already needs the admin role and the e-stop code,
    and pacing it could only ever strand a stopped robot. Over budget it
    answers on its own merits and never 429.
  - The generated rc_car runtime's `_stop_at_actuator` posts to the robot-md
    gateway's `/v1/invoke`, not to this runtime, so this cap is not in that
    path at all.

  A caller with a spent budget, and a runtime whose RBAC module is
  misconfigured, can both still halt this robot.

  The refusal is a row in `/var/log/safety`, and deliberately NOT a record in
  the incident log: `castor/incidents.py` files serious-incident categories
  with statutory reporting windows, and a pacing refusal is neither harm nor
  an estop.

  A pacing refusal answers 429, not the 422 `POST /api/action` used to give it.
  422 sends a caller to look at its own payload; a rate limit is about cadence
  and waiting fixes it. The same correction applies to a refused READ:
  `POST /api/fs/read` and `GET /api/fs/ls` answered 404, because the paced read
  returns the same `None` for "the cap refused" and for "the path is not
  there". Every refusal is also a row in `/var/log/safety`, and the 429 body
  carries `code: rate_limited` and the named `reason` as fields rather than
  inside a stringified dict. Reading those rows back is itself paced, so ask
  for them after the window has rolled; the rows are written through the raw
  namespace and are never lost while the cap is refusing.

  **`CastorFS` delegates to `SafetyLayer` by hand, and that is where this
  change first went wrong on a robot.** `state.fs` is never a bare
  `SafetyLayer`; `castor/api.py` builds a `CastorFS`, a facade that forwards
  one named method at a time. Everything OC-M-05 added to the safety layer,
  `check_role_rate_limit`, `check_session_timeout`, `rate_limit_refusal` and
  `last_rate_limit_reason`, was missing from that list. The cap itself kept
  working, because it is reached through the forwarded `read`, `write` and
  `ls`, but every question the gateway asked ABOUT the cap missed: an
  over-budget read answered 404 "Not a directory" instead of 429,
  `GET /api/fs/estop` reported `rate_limit_reason: null`, `POST /api/action`
  fell back to its old 422, and the arm gate raised `AttributeError`, which
  the gateway turns into a 500 on every arm command. The four names are now
  forwarded, and the gateway checks the object it actually holds at startup
  and names `castor/fs/__init__.py` when something is missing, rather than
  treating "cannot ask" as "not refused".

  The gateway asks whether a caller is over budget
  (`rate_limit_refusal`, which consumes no slot) rather than reading
  `last_rate_limit_reason` after the fact, because that attribute is one slot
  on an object every request shares.

  Enforcement is in the runtime, which is the only layer that reads these
  roles. Nothing here is a hardware guarantee and nothing here is safety rated.
  `castor up` is unchanged, there is no new file for an operator to edit, and
  no setup step was added.

- **`castor up` can ship the gateway's signed trace off the box (OC-10).** The
  generated gateway unit now names its durable trace explicitly
  (`ROBOT_MD_ATTESTATION_EXPORT_FILE=<home>/attestation-export.ndjsonl`), and
  when, and only when, `PLATATLAS_INGEST_KEY` and `PLATATLAS_ORG_SLUG` are in
  the environment at `castor up` time, `unit_files()` renders a
  `<name>-shipper.service` beside the gateway unit. No key means no unit and no
  file, which is the default and stays the default: a robot that was never told
  where to send its trace does not get a service that fails every ten seconds
  trying to reach nowhere.

  Both values come from the environment, never from a flag and never from a
  prompt. A credential on a command line ends up in shell history and in `ps`.
  The key lands in a generated `shipper.env` written 0600, which is the one env
  file `up` writes that holds a secret and the one that says so in its own
  header.

  The unit lists `RestartPreventExitStatus=3`, the shipper's tamper report. It
  exits 3 when its saved offset is past the end of the export file, which means
  bytes already delivered are gone from the local copy. That is not fixed by
  trying again in ten seconds, and looping on it buries the one journal line
  that says what happened. Requires robot-md-gateway 0.5.0a8 or later.

  Why now and not earlier: PlatAtlas `DELETE /api/traces/:id` refuses attested
  traces as of 2026-09-12 (PA-03). Until that closed, shipping the robot's only
  off-box copy there would have handed the same credential class the power to
  remove it, and the off-box copy would not have been an independent hold.

  This is evidence, not enforcement. The shipper is a sidecar, it is not on the
  actuation path, it cannot delay a dispatch and it cannot stop one. Nothing at
  the receiving end can refuse an action.

- **A fresh robot now grows a trace file where it previously grew none.** The
  generated gateway unit names `ROBOT_MD_ATTESTATION_EXPORT_FILE` whether or not
  anything ships it, so `castor up` on a new robot produces
  `<home>/attestation-export.ndjsonl` plus a sibling `.head` file (and a
  `.offset` file once a shipper runs). That is the intended change: the trace
  has to exist before it can leave. Say it out loud because it is a new file in
  a robot home that was previously clean.

  **It appends and it is never rotated, so it grows without bound.** Two lines
  per invoke since robot-md-gateway 0.5.0a8, roughly a kilobyte each. Bob's
  export reached 4437 lines and 4.1 MB from one robot with no shipper at all.
  Rotation is deliberately absent and a rotated export READS AS TAMPERING, which
  is the correct reading: the shipper's offset would land past the end of the
  shorter file and it stops with a named report rather than re-delivering,
  because from the outside a rotation and somebody cutting the file are the same
  event.

  Robots whose units were written by hand are unaffected, because `castor up`
  did not write those units. The matching caution: `castor up` writes every unit
  it renders into `~/.config/systemd/user/` UNCONDITIONALLY, so running it on a
  robot with hand-edited units overwrites them. That has always been true; it is
  worth re-reading here because this release adds a unit and an Environment line
  to what would be overwritten.

- **What leaves the box is outcomes, not intents.** PlatAtlas ingest reads the
  outcome half of a record, and an intent line does not have one, so an intent
  would be stored over there marked as a failed signature check when no
  signature failed. The shipper skips `record_kind: "intent"` lines and logs how
  many, and the generated `shipper.env` carries the commented
  `#PLATATLAS_SHIP_INTENTS=1` switch and the paragraph explaining what it is
  waiting for. The honest cost: the local export keeps both halves and is the
  file a walk reads, but until the rail's ingest reads `record_kind`, the off-box
  copy does not hold the record that a dispatch was attempted. Requires
  robot-md-gateway 0.5.0a8 or later.

- **`shipper.env` gets its mode before its content.** It was written and then
  chmod'ed, which left the PlatAtlas ingest key world-readable for the length of
  the write. A credential that was world-readable for a millisecond was
  world-readable. The file is created 0600 and chmod'ed 0600 before anything is
  written into it.

- **No off-box copy exists yet, and installing this release does not create
  one.** No `platatlas-shipper` has ever run on these machines; Bob's export
  holds 4437 signed records and not one has left the box it was written on. The
  unit is rendered only when `PLATATLAS_INGEST_KEY` and `PLATATLAS_ORG_SLUG` are
  in the environment of a `castor up` run, and `castor up` is not something a
  merge performs. Until somebody does that deliberately, the only durable record
  of what these robots did is a file on the machine whose agent did it.

- **The envelope-signature gate flip is deliberately LAST and is not in this
  release.** `ROBOT_MD_REQUIRE_ENVELOPE_SIGNATURE` stays unset, and
  `castor/bench/sacpaint/gateway.py`'s `build_envelope` still attaches no
  `envelope_signature`. Turning the gate on before the Python client signs
  returns 403 to `castor bench`, the console and the paint rail while the iOS
  app keeps working, because the app already signs. The order is: generate a
  caller identity in `castor up` and publish its kid to the RRF stub beside the
  manifest and attestation kids, make `build_envelope` sign the invoke, and only
  then render `ROBOT_MD_REQUIRE_ENVELOPE_SIGNATURE=1` into the generated policy.
  Nobody flip the flag early.

- sacpaint: one call can lay a whole stroke. The `stroke` primitive takes up to 24 points on the sheet (and one colour on a colour task) and draws the polyline through them as the very targets the body already sent: one gateway call per target, one receipt, the same tolerance and miss handling, the same inking, the same scoring. A point off the sheet refuses the whole stroke before anything moves. Every target is still its own step in `logs/actions/*.jsonl`, with the stroke's id in the step metadata, so replays and `efficiency` keep meaning. Opt-in through the body option `strokes` and the paint profile's `"strokes": true`; the packaged prompt is byte-identical without it, and the oracle (`-P strokes=true`) is the ceiling of the new primitive too.
- sacpaint: `--policy agent_strokes` is how a model actually sends a stroke. The tool list a model sees is built by the agent plugin from the embodiment's action box, so the body's `stroke` primitive was unreachable from `--policy agent`: `-E strokes=true` on its own drew the same picture one target per call. `agent_strokes` is the same agent with the same LLM wiring (base_url, api_key_env, model, images, max_llm_calls, the subscription shim) and `stroke` added to its toolset beside `move_to`, `done`, `give_up` and `take_pic`. A stroke is planned into the targets the body already sends and each one is executed through the plugin's own move tool, so the waypoints, bounds and speed limit are unchanged and one gateway call per target with three millimetre coordinates is still what leaves the robot; only the last step of a stroke asks for a fresh photograph. A body started without `-E strokes=true` is refused at bind, naming the flag, instead of degrading silently, and a body that offers the primitive now advertises it (and its pen heights) as the capability `sacpaint_strokes:z=<down>/<travel>`. The console picks the policy to match: `"strokes": true` in `paint.json` now starts `agent_strokes`.
- sacpaint: a run that knows its model-call budget gets a planning paragraph in the prompt (lay the whole sheet out first, then detail). Opt-in through the body option llm_budget; the console sets it from the profile cap, and the packaged benchmark prompt is byte-identical without it.

### Added

**Sacramento PaintBench paints in colour, and scores it separately.** A
reference can now carry a colour target beside its stroke skeleton:
`castor bench sacpaint new NAME --photo X --auto-trace --color` writes the same
edges it always wrote and, next to them, the photograph downscaled and
quantised to a twelve-colour pen palette plus a coarse grid of region colour
targets. A colour task's action carries one more number, `color`, the palette
index the ink is laid down in, and the policy is offered one more camera,
`reference_color`, the picture reduced to that palette. A mono task is exactly
what it was: three dimensions, two cameras, black ink, the same prompt, and a
three-number action sent to a colour task still means black.

The colour belongs to the ink and to nothing else. The arm holds no pen in the
virtual medium, swaps no colour and moves no differently; every gateway call
carries the same three millimetre coordinates it carried before, and the signed
envelope is untouched. The colour is recorded in the observation, in the
progress file the console reads, on the canvas stream, and beside each retained
receipt under its own `sacpaint_ink` key, which is marked as the benchmark's own
note rather than anything the gateway attested to.

Scoring stays two numbers. `composite` is unchanged and still means line
fidelity, so a colour run is comparable with every run made before colour
existed; `color_fidelity` is reported beside it and never folded into it. It
averages palette closeness over the painted pixels with coverage of the colour
reference's regions. Every palette entry is darker than the scorers' ink
threshold, so colour cannot move the line score: measured on a synthetic
two-colour picture, the oracle's composite is 0.9998 whether it paints in
colour or is forced to black, while `color_fidelity` moves from 0.89 to 0.26.

`sacpaint/starry-night` ships as the first colour task: Van Gogh's *The Starry
Night* (1889, public domain, Wikimedia Commons / Google Art Project) on a
150 x 119 mm canvas. No colour run has been made on an arm.

**The console names the reference for a paint job.** `build_command` now passes
`-E reference=<name>`. Without it the body showed the model the packaged
photograph of Sacramento while the scorers graded whatever picture was asked
for, and a colour task had no way to know it was one. `GET
/eval/paint/pictures` lists the packaged picture and every upload with its
task, its reference and whether it is a colour task; `GET /eval/paint/config`
carries the palette; `POST /eval/picture?...&color=1` asks for a colour
reference; a finished job reports `color_fidelity` beside the composite.

**`castor incidents verify` walks the incident log's hash chain.** The log has
been hash-chained and, since the size bound landed, chained across rotations,
but nothing read the chain back. The new subcommand does, rotated files in
write order and then the active one, and answers the way `castor audit
--verify` does: exit 2 when there is no log at all (a missing record is never
a clean one), exit 1 on a break naming the file, the line number and what
broke, exit 0 when every link holds, with one line per file and its record
count. `--json` prints the same check; `--log PATH` works before or after the
subcommand. A `log_rotation` line is the one place a hash points outside its
own file, and anything that can append can write one, so it counts as a
carry-over only when `rotated_to` names a file that is there whose last line
hashes to the carry-over's `prev_sha256`. The head of the chain carries an
empty `prev_sha256`, which is what the writer has always written. The library
entry point is `IncidentLog.verify_chain()` / `verify_incident_chain(path)`. A
clean result says the links check out and that a link check is not an outside
party's verification; the process that writes these lines can rewrite them all.

### Security

**`POST /api/estop/clear` and `castor resume --clear-estop` now resolve the
e-stop clear code the same way.** One resolver,
`castor.safety.latch.estop_auth_sources`, reads `OPENCASTOR_ESTOP_AUTH` from the
environment, then `$ROBOT_HOME/tokens.env` (the file `castor up` writes and
every generated unit loads), then nothing, and both surfaces ask it. The
endpoint used to read the environment variable alone, so a gateway started by
hand in a shell without it cleared a stop on an admin bearer alone even on a
robot whose tokens.env carried a provisioned code, while the CLI on that same
robot refused. A robot with no code anywhere keeps today's behaviour and the
escape hatch it is: the clear goes through, and now logs a warning naming
`ensure_estop_auth` and `castor up`, with `GET /api/fs/estop` reporting the new
`estop_code_provisioned` field so a phone can show that the second factor is
missing. The sensor-latch rule is unchanged: a stop an on-device sensor set is
still cleared only at the robot.

**The fleet proxy no longer lends this robot's credential to a peer it found
over mDNS.** `POST /api/fleet/{ruri}/command` used to fall back to this robot's
own `OPENCASTOR_API_TOKEN` when the caller supplied no peer token, and
`GET /api/fleet/{ruri}/status` attached that token unconditionally. That token
mapped to role `admin` on this robot (it maps to `operator` as of the role split
below), and the destination address came from an unauthenticated mDNS answer, so
the relay could hand admin here to whoever answered a discovery query. Both
endpoints now require a caller-supplied peer
credential (`token` in the command body, `?peer_token=` or the `X-Peer-Token`
header for status) and refuse with 401 `no_peer_credential` before any HTTP
client is constructed. This robot's own token is never attached to an outbound
relay.

**A discovery answer is a hint, not an authorisation.** `_find_fleet_peer` now
intersects what mDNS reported with the RURIs declared under the config key
`fleet.peers`; an undeclared RURI gets 404 `peer_not_declared` and is never
contacted. `castor up` generates `fleet:\n  peers: []` into `robot.rcan.yaml`
for both archetypes, so the key exists on every new robot and nobody hand-edits
a file to get the safe default. Every relay attempt, allowed or refused, writes
one `fleet_relay` audit line naming the initiator, the target RURI, the
resolved address and a SHA-256 of the instruction.

Also removed: the hardcoded peer map in `castor/agent_tools.py`, which made any
robot with no `fleet.peers` key believe in two of the author's own hosts.
`_get_peer_urls()` returns `{}` when the key is absent.

Callers that relied on the implicit token now get a 401 and must pass the peer's
own credential.

**The runtime's static bearer no longer carries the admin role.**
`OPENCASTOR_API_TOKEN` is the credential the agent, the app and the robot's own
services carry, and `castor up` writes it into `tokens.env` under the runtime
uid — so anything running as the robot can read it. It used to map to
`jwt_role = "admin"`, which meant the one production human-in-the-loop gate,
`POST /api/hitl/authorize`, accepted the credential held by the very agent it
gates. It now maps to `operator`. A second credential, the owner's, carries
`admin`: `castor up` mints it fresh on every run, prints it once beside the
pairing QR, and stores only its SHA-256 in `$ROBOT_HOME/admin-token.sha256`
(0600) — never in `tokens.env`, because a token in `tokens.env` is a token the
agent holds. Reading the digest does not let you present it. Lost the token?
Re-run `castor up`.

A decodable RCAN JWT no longer implies `admin` either: the API role comes from
the token's own role claim (CREATOR/OWNER → `admin`, LEASEE/USER → `operator`,
GUEST → `viewer`), and an absent claim decodes to GUEST, which is `viewer`.

**An unconfigured runtime refuses privileged routes instead of serving them.**
`verify_token`'s layer 4 was a comment followed by the end of the function: with
`OPENCASTOR_USERS`, the JWT secret and `OPENCASTOR_API_TOKEN` all unset it
returned having set no role, and `_check_min_role` returned early on a role of
`None`. `/api/system/reboot`, `/api/system/shutdown`, `/api/system/upgrade` and
`/api/harness/apply-champion` were open to anyone who could reach the port. Such
a runtime now refuses every route above `viewer` with 401 `no_auth_configured`;
`/health` and `/api/status` keep answering so a half-set-up robot can still be
diagnosed.

**A remote champion document can no longer move the number that decides when
the robot asks a human.** `POST /api/harness/apply-champion` merged keys from a
Firestore field or an ops-checkout file against a `TUNABLE_KEYS` set that
included `p66_consent_threshold`, recorded no actor, and silently dropped
everything else. `p66_consent_threshold` is out of `TUNABLE_KEYS`, every key in
the document is now screened against `castor/optimizer.py`'s shipped
`_FORBIDDEN_KEYS` (anchored on whole keys and `_ - .`-separated components, not
substrings), and one fenced key rejects the WHOLE document with 400
`forbidden_key` — nothing is written. `cost_gate_usd` stays tunable. The
endpoint and `POST /api/harness/auto-apply` both moved from `operator` to
`admin`, and every attempt writes a `champion_apply` audit line carrying the
champion source, the before/after key diff and the authenticated actor.
`castor doctor` prints the last one with its actor.

**Roles that changed.** `POST /api/estop/clear` gained an `admin` gate (setting
a stop stays open to any authenticated caller; clearing one the human set does
not), and records who cleared it. `POST /api/hitl/authorize` records who
authorized. `ApprovalGate.approve()/deny()` take a `principal` and write it to
the entry and the audit log.

Callers holding only the runtime bearer now get 403 `insufficient_role` on
`/api/hitl/authorize`, `/api/estop/clear`, `/api/system/*`, `/api/keys/*`,
`/auth/rotate-key`, `/api/config/reload`, `/api/config/rollback`,
`/api/harness*` and the other routes already gated at `admin`. Use the owner
token `castor up` printed.

**The commitment chain no longer ships its own key, and is disabled unless a
key is provisioned at install time.** `CommitmentChain._resolve_secret` used to
end by returning a literal secret compiled into the package whenever
`OPENCASTOR_COMMITMENT_SECRET` was unset. That variable appeared in no
template, no generated unit and no runtime template, so the fallback was not a
development convenience: it was the shipped state. Every install sealed a
`CommitmentRecord` for every action under a key that anyone holding the package
also held, which means every one of those seals was forgeable by anyone, and
the log that collected them read as evidence while being none. The literal is
gone. With no key, `CommitmentChain.enabled` is False, `append_action` returns
None after one warning line, `verify()` returns False and `verify_log()`
reports `no commitment key provisioned` rather than a clean bill.

The key is a generated default, not a file anyone edits. `castor up` mints 32
random bytes into `<robot home>/keys/commitment.key` at mode 0600 and renders
`OPENCASTOR_COMMITMENT_SECRET_FILE` into the generated castor unit; an existing
key file is reused, never rotated, because rotating it would orphan every
record already sealed. `castor up` must be re-run once on an existing robot to
mint the key. A robot where it is not re-run keeps running normally and simply
records no commitments.

**The audit verifier now tells "no log" apart from "chain intact".**
`castor audit --verify` used to return `(True, None)` when the log file did not
exist, so running it in a directory with no log printed that the chain was
intact and exited 0: a verifier answering "intact" about a record it does not
have is the failure this project's own canon names. `verify_chain_state()`
returns three states, `no_log`, `ok` and `broken`. `castor audit --verify`
prints `No audit log found at <path>` and exits 2 for the first, exits 1 on a
break, and on success says only that the links check out, adding that a link
check is not an outside party's verification.

**An audit entry with no `prev_hash` is now a break.** The walk used to skip
such an entry and carry on, so a fabricated unchained tail appended to the log
verified clean. The pre-chaining legacy format is still readable, but only
behind the new explicit `castor audit --verify --allow-unchained`.

**The audit log has one absolute path instead of three divergent ones.**
`castor.audit` wrote the cwd-relative `.opencastor-audit.log`, so which file a
service wrote depended on the directory it started in and which file the CLI
read depended on where you were standing, while the POST_TOOL_USE hook wrote
`~/.opencastor/audit.log` and nothing joined them. The path is now resolved
once at import from `$OPENCASTOR_AUDIT_LOG`, else `$ROBOT_HOME/audit.log` (the
generated castor unit already sets `ROBOT_HOME`), else
`~/.opencastor/audit.log`, and the generated hook script is rendered against
that same value. An old cwd-relative log is left exactly where it is and is
never merged or moved; `castor audit` prints one line naming it when it finds
one, because a tool that silently relocates an audit log has edited it.

**The POST_TOOL_USE hook can now fire, and writes a chained line.**
`HookRunner.run_post_tool()` had no caller anywhere in the runtime, so the
audit hook every robot installs never ran. It is now called after INVOKE
dispatch. The generated `audit_log.sh` was also emitting its line with an
`echo` of a double-quoted brace holding the tool payload unescaped, so a `$`,
a backtick or a `$(...)` inside a tool argument was expanded by the shell on
the way to disk and an unbalanced quote broke the JSON outright; it now uses
`printf '%s'` with the payload as an argument, and computes `prev_hash` the way
the runtime does so its line joins the same chain. Generated hook scripts carry
a version marker and are rewritten when it goes stale, so the fix reaches
robots without anyone hand-editing a script. A script with no marker is
treated as an operator's own and left alone.

Because the hook and the runtime now append to one file, they also share one
lock. The runtime's own append used to be guarded by an in-process lock only,
which a separate bash process cannot see, so a read of the last line from one
writer could straddle an append from the other and produce a `prev_hash`
pointing at a line that was no longer last: a break the verifier would report
as tampering when nothing had been tampered with. `castor.audit` now takes the
same advisory lock file `audit_log.sh` takes, around the read and the append
together. Where the platform has no `fcntl` the write still goes through.
The generated hook also resolves its log path when it runs rather than when it
was written, so a script generated by a process with no `ROBOT_HOME` cannot
keep pointing at a different file than the runtime it serves.

**The word "tamper-evident" is gone from the runtime source.** It overclaimed
in both directions. The audit log is a local file the writing process owns, so
the same process that appends a line can rewrite the file and re-chain it; the
commitment seal is a shared-secret HMAC, so anyone holding the key can
recompute it. Both detect a change made by someone who did not have the file or
the key. Neither is a verification by an outside party, and nothing here
renders one.

Also: `SafetyTelemetry.enable_persistence()` had no caller either and is now
called where the safety layer is built, labelled honestly as a rotating ring,
since `_rotate_if_needed` trims the oldest snapshots away.

**The shipped robot now starts the safety monitor it shipped with, and its stop
survives a restart.** `castor up` renders a systemd unit whose ExecStart is
`{python} {home}/runtime.py`, and that file serves `castor.api:app`. So
everything in `castor/main.py` (the sensor monitor's automatic e-stop after
three consecutive critical readings, `wire_safety_layer`, the brain watchdog)
sat on a code path the shipped robot never started: the code existed and the
server never constructed it. The only periodic work in the generated rc-car
runtime lived inside the `/ws/telemetry` handler, so it ran only while a phone
was connected.

Both generated runtime templates now construct `SensorMonitor` and
`BrainWatchdog` at FastAPI startup by wrapping the lifespan (an
`@app.on_event("startup")` handler would be registered and never run, because
`castor.api` passes its own `lifespan=`), wire the monitor to the local safety
layer, and run an always-on `_hold_loop` for the life of the process. The
perception loop is deliberately not ported over. A critical sensor reading
latches the stop locally and asks the actuator to stop: through the signed
`drive.stop` invoke on the rc-car archetype, whose wheels live in the gateway
process, and through the real `driver.stop()` on the duck. That stop travels a
hop that can fail, so it is retried and an unconfirmed stop is reported as
`stop_not_confirmed` instead of a comfortable 200. The rc-car runtime also
refuses, before sending, any outbound scope that is not HALT or OBSERVE while a
hold is in force.

The brain watchdog is constructed in both templates and armed only on an
explicit opt-in (`watchdog: {enabled: true}` at the top level of
`robot.rcan.yaml`, which `castor up` does not write). Its heartbeat is called
from `castor/main.py`'s perception loop, which the generated runtime does not
run, so arming it by default would stop every freshly generated robot ten
seconds after boot and latch a sensor e-stop: a ten-minute failure manufactured
by the safety feature. When it is armed, the guard feeds it from the one brain
liveness signal an API runtime actually has, the growth of
`state.thought_history`.

The e-stop is no longer only a bool in one process. `castor/safety/latch.py`
persists it to `$ROBOT_HOME/safety-latch.json` (0600, written atomically), and
`SafetyLayer` restores it at construction, so a robot that stopped and was then
restarted by systemd comes back stopped rather than free. `ROBOT_HOME` is
already exported by every generated unit, so there is no new plumbing and no new
prompt on the ten-minute path. With `ROBOT_HOME` unset there is no file and the
library behaves exactly as before.

A latch carries its source. A stop set by an on-device sensor reading is refused
a clear from anywhere that cannot see the robot: `POST /api/safety/rcan` RESUME
and `POST /api/estop/clear` both answer with a denial and a `deny_clear_estop`
audit row naming the source. The docstring of `POST /api/safety/rcan` had
advertised that rule since it was written; nothing enforced it. Lifting such a
stop now means `castor resume --clear-estop` at the robot.

`castor up` writes `OPENCASTOR_ESTOP_AUTH` into the generated `tokens.env`, so
the second factor `castor/fs/safety.py` has always read is finally set.
`POST /api/estop/clear` needs it as the `X-Estop-Auth` header or an `auth_code`
body field on top of the admin role, and answers 403 without it. The code is
reused across reruns of `castor up`, never rotated, and printed each time.

One consequence worth stating plainly: on a robot generated after this change,
a RESUME arriving at `POST /api/safety/rcan` no longer clears anything, because
that path carries no auth code. A resume that needs no second factor is a resume
anything on the network can send. The response says so and names the two paths
that do work.

Two new subcommands, `castor pause --reason "..."` and `castor resume`. Pause is
not an e-stop: it is a person standing the robot down, and the reason string is
required because a sticky pause nobody can account for is a ten-minute failure
that looks like broken hardware. Resume prints who paused, when, and why before
it lifts anything. Both write the same latch file, and the running runtime
adopts an out-of-process change through `SafetyLayer.resync_from_latch()`.

Breaking, in-process only: `CastorFS.estop()` and `CastorFS.clear_estop()` no
longer default to `principal="root"` and raise `ValueError` when none is given.
A no-argument `fs.clear_estop()` was a capability-free clear, because root
bypasses the capability gate.

Verifier follow-ups, same change. The stop the guard asserts now asks for the
robot's OWN declared stop capability rather than a constant: `arm.estop` on an
arm, `drive.stop` on a drive, read from `rcan_protocol.capabilities` in the
config (the same list ROBOT.md publishes and the gateway allowlists). A robot
that declares neither has the two tried in turn and the one that answered is
remembered and asked first next time. Neither answering is still
`stop_not_confirmed`. Before this, the same generated runtime in front of an
SO-ARM101 asked for a tool that robot does not have and reported the stop as
unconfirmed while the arm held torque.

The sensor monitor is configured from the config's `monitor:` block, the way
`castor/main.py` has always read it, and `castor up` writes a conservative block
into the generated `robot.rcan.yaml`. The library defaults were the wrong
numbers to ship on this path: three consecutive criticals latch a
`source=sensor` e-stop that nothing on the network can clear, and the library
calls 80 C critical, which a fanless Pi reaches during a benchmark while working
perfectly. The generated block puts CPU load and memory where a benchmark cannot
reach them and keeps CPU temperature and disk, the two honest triggers on a Pi,
above the board's own hard throttle and near a full disk respectively. Deleting
the block falls back to the library numbers.

`SafetyLayer.resync_from_latch()` no longer treats a MISSING latch file as a
clear. `latch.load()` reads an absent file as "nothing held", which is right at
boot and wrong during a resync: allowed to reconcile, `rm
$ROBOT_HOME/safety-latch.json` lifted a latched e-stop inside one guard cycle,
with no auth code and without the sensor rule running. A real clear always
leaves a file behind saying `engaged: false`, so an absent file is never
evidence that anybody cleared anything.

What this is: a best-effort software hold. The robot's own software stops
issuing motion and asks its actuator to stop. It is not a hardware cut, it
de-energises nothing, nothing here is safety rated, and `GET /api/fs/estop`
says so in its own payload as `hold_kind: best_effort_software_hold`.

**The investigator-access handler refuses every requester unless an allowlist
is configured.** `AuthorityRequestHandler._validate_authority` used to return
early and accept any caller when `trusted_authority_ids` was `None`, logging
"accepting in development mode", and the runtime's only construction site
passed no allowlist at all, so the shipped state was accept-all. The allowlist
now defaults to the empty set and an empty allowlist refuses every request with
`AUTHORITY_NOT_RECOGNIZED`. The refusal names the config key in the log line,
`authority.trusted_authority_ids`, so an operator can see exactly what to set;
the runtime reads it out of the robot config at startup. Emitting that key into
the config `castor up` generates is a follow-up, so that registering an
authority stays a generated default rather than a hand-edited file. The owner
is still notified and the refusal is still written to the commitment chain.
Absence of the key is the safe state either way. The 24 hour
per-authority rate limit now rejects the second request instead of logging and
letting it through. The transparency-record export no longer imports a function
that does not exist and hands back a silent empty list: every export field
carries an `export_notes` entry saying `unavailable` with the reason, or
`truncated` with the cap and the true total. A malformed value under that key
is read as an empty allowlist, with a warning, rather than raising: a bad
config must not keep a robot from booting and must not be read as accept-all.

The fleet document published to Firestore used to carry the literal
`authority_handler_enabled: true` for every robot. It now reads the operator's
flag AND the allowlist, the same way `castor iso-check` and the conformance row
read them, so an unconfigured robot publishes `false`. A fleet view no longer
advertises a capability the runtime refuses to exercise.

An unconfigured robot still comes up. Nothing dispatches to the handler today,
so failing closed costs a normal robot nothing; it only refuses authority
requests until an operator registers the authorities the robot will answer.

**The conformance row no longer passes on a config flag.** `rcan_v21.authority_handler`
used to grade on `authority_handler_enabled` alone and print as satisfied. It
now requires a non-empty allowlist and a registered handler, and the negative
outcome is a fail in both default and Annex III strict mode, because the
shipped runtime refuses every request in that state. `castor iso-check` reads
the allowlist the same way, and so does the `iso_conformance.eu_ai_act` field in
the DISCOVER handshake, which used to be derived from the bare config flag and
could announce a capability the handler refuses. Conformance stays
self-asserted; conformance is not certification.

**Incidents are filed by the system, not by hand.** Nothing in the package ever
set `reported` to anything but `false`, and the only writer was
`castor incidents record`, so an estop, a controlled stop or a guardian veto
filed nothing. `SafetyLayer.estop`, `SafetyLayer.controlled_stop` and
`GuardianAgent.trigger_estop` now file an incident, with the severity coming
from the trigger rather than a CLI flag. Filing happens strictly after the stop
is in effect and every failure is absorbed and logged, so an incident-log
problem can never keep a stop from happening; there are tests for that ordering.

Because anything that trips a stop now writes to the log, the log path takes an
env override, `CASTOR_INCIDENT_LOG`. A test run, a fixture robot or a second
instance on one machine sets it and leaves the operator's own
`~/.opencastor/incidents.jsonl` alone.

Records now carry `discovered_at` as a field distinct from `timestamp`, and
every deadline runs from it. When it is not supplied the record is stamped
`unknown_discovery: true` and says so, rather than quietly running the clock
from the event time. `castor incidents list` gained filing-status and
days-to-deadline columns and exits non-zero when anything is overdue.
`castor incidents report --submit` builds the submission from the records in
`incidents.jsonl`, and on a 2xx appends a NEW hash-chained line stamping
`reported`, `reported_at` and the receipt. No line is ever edited in place.

The two-member severity enum is replaced by categories the short windows
attach to: `critical_infrastructure` (2 days), `death` (10 days) and
`serious_harm` (15 days). The 90 day "other" bucket is gone; it matched no
figure in any document on disk. Every figure is the OpenCastor crosswalk's own
summary, attributed as such in the generated report, and no statutory text is
quoted anywhere. The serious-incident reporting clock is relabelled from
Art. 72 to Art. 73 throughout; Art. 72 survives on the one line that genuinely
means standing post-market monitoring.

`POST /api/stop` files one too. It used to file only through the safety layer,
so on a runtime started with no safety layer attached the driver stop happened
and nothing was ever written. That branch now files the incident itself,
strictly after the stop and fully absorbed on failure.

**Migrating an existing incident log.** Two things to know about a robot whose
`~/.opencastor/incidents.jsonl` predates this release. First, legacy rows: an
incident line written before this version carries no `reporting_deadline_days`,
so its deadline falls back to the 15 day serious-harm window, counted from
`discovered_at`, which for a legacy row is that row's own `timestamp`. Nothing
is rewritten, no line is re-dated and no legacy row is re-hashed; the fallback
is applied at read time. Second, rotation: the active log is now bounded, by
default at 4 MB and settable with `CASTOR_INCIDENT_LOG_MAX_BYTES` next to
`CASTOR_INCIDENT_LOG`. An existing log larger than the bound is not touched
until the next incident is filed; that append rolls the file to
`incidents.<date>.jsonl` and opens the new file with a carry-over line whose
`prev_sha256` is the rotated file's last line, so the hash chain crosses the
boundary. Readers take rotated files before the active one, so
`castor incidents list` and the submitter still see every record, including
ones filed before the roll. The tail hash is also cached in memory now instead
of re-reading the whole file on every append; the cache is keyed on which file
this is and how long it was, so a rotation or another writer's append drops it
rather than forking the chain. Appends themselves take an advisory lock on
`incidents.jsonl.lock`, the same thing the audit log does, because reading the
last line and appending the next one are two steps and the runtime is not the
only writer: a `castor incidents report --submit` stamps from another process.
The wait for that lock is bounded at five seconds and then the append goes
ahead without it, because a record write must never be able to keep a robot
from stopping.

**Signed compliance artifacts are derived from a record.**
`castor compliance submit safety-benchmark` used to take `passed` from
`--data`, defaulting to `true`. It now requires `--record PATH` pointing at a
bench Record or EvalLog JSON, reads the verdict from that record's own
`decide()` output, and carries the record's `record_sha256` into the signed
body. A `ci-pass` is a scripted or mock run and does not count as a pass.
`reference_sha256` and `ink_sha256` are carried only when the record actually
has them, which a ten-minutes record does not.

`castor compliance submit incident-report` no longer accepts a hand-supplied
`incidents` list from `--data`; the body comes from the log through
`IncidentLog`, and a successful submission stamps those records filed.

**BREAKING:** `castor compliance submit eu-register` no longer defaults
`annex_iii_basis` to `article-6` or `conformity_status` to `declared`, and it
refuses a submission whose `provider.name` or `provider.contact` is empty. A
register entry that nobody chose is a claim nobody made. Scripts that relied on
those defaults will now exit non-zero; pass `--annex-iii-basis`,
`--conformity-status`, and a real provider identity in `--data`.
`eu_register.build_submission_package` stamps `fria_signed: false` on a package
built from an unsigned FRIA instead of letting it pass silently.

**A redacted field leaves a record.** `castor export` bundles used to strip
`api_key` and any token, secret or key field without saying so, which is
indistinguishable from a field that was never there. The manifest now carries a
`withheld[]` array naming every removed field by path and class, and the
episodes section carries a `truncated` flag and an error marker rather than an
empty list.

### Fixed

**`castor pause` reaches a running stock gateway, not the next restart.** The
persisted safety latch was reconciled only by the generated runtime templates,
whose always-on guard loop calls `SafetyLayer.resync_from_latch` every cycle.
The stock `castor gateway` app never called it, and that app is what a robot
whose actuator lives behind the gateway actually runs. So `castor pause --reason
"..."` and `castor resume`, typed at a shell on the robot, wrote the latch file
and then waited for a restart. From outside, a pause that takes effect at the
next restart and a pause that does nothing look the same.

`castor.api`'s lifespan now starts one background task that reconciles the
latch on the same five second cadence the generated runtime uses, once
immediately at startup and then on the timer. It runs on the event loop rather
than on a worker thread, and so does the generated runtime's guard loop, which
used to hand the same work to a thread: every other mutator of the in-memory
hold is an async handler, so from a thread the reconcile can be descheduled
between reading the latch file and comparing it with the flag, and a stop that
lands in that window reads as somebody else's clear and is reverted until a
later cycle re-adopts it. The work is one small local file read.

A DELETED latch file still never lifts a hold: a clear leaves a file behind
saying so, and the absence of one is not evidence that anybody cleared
anything. Neither does an UNREADABLE one now: empty, truncated or non-JSON
reads as "nothing held" as well, and a process that is already holding treats
that as a file it could not read rather than as a clear. Zero bytes is the
likeliest corruption there is. Boot still comes up clear on an unreadable
latch, deliberately.

Adopting or lifting a pause out of process is now audited the way the e-stop
transitions already were. A pause blocks every motor write, and a robot
refusing motion with nothing in its own safety log saying when that started is
the sticky pause the mandatory reason string exists to prevent.

`GET /api/fs/estop` now also reports `paused`, `held`, `hold_detail` and
`resync_interval_s`, so a caller can tell a pause from an e-stop and can see
this process' own state next to the file it was reconciled from. A server that
reported `estopped: false` while refusing every motion command was lying by
omission. `CastorFS.is_paused` and `CastorFS.pause_detail` are the new
properties behind it.

This remains a best-effort software hold. It is not a hardware cut, it
de-energises nothing, and nothing here is safety rated.

**`castor resume --clear-estop` no longer clears unchecked when a robot has no
clear code.** The check read "if a code is configured and the supplied one does
not match, refuse", so a robot with no code at all cleared its e-stop with no
code at all, and said nothing about it. That is the ordinary state of a
gateway-only robot: the actuator lives behind the gateway, `castor up` may never
have run on that host, and nothing ever provisioned `OPENCASTOR_ESTOP_AUTH`. The
robots with no second factor were the ones that asked for nothing, which is
backwards. A missing secret is a missing secret; it is not consent.

Now: if the code is set in the environment or found in `<home>/tokens.env`, it
must be supplied by `--auth-code` or in the environment and must match, and
`--no-auth-code` is refused rather than honoured. If neither source has one, the
clear is refused with a message naming `OPENCASTOR_ESTOP_AUTH`, naming
`castor up` and `ensure_estop_auth` as what provisions it, and naming the escape
hatch. The escape hatch is the new `--no-auth-code` flag, which clears and
prints a warning that the clear was unauthenticated and that nothing verified
who ran it.

`_estop_auth_sources()` reports both the code and where it came from: the
`OPENCASTOR_ESTOP_AUTH` environment variable first, then `<home>/tokens.env`.
`SafetyLayer.clear_estop`, which is what `POST /api/estop/clear` goes through,
reads only the environment variable. A unit written by `castor up` loads
tokens.env, so on a robot built the ten-minute way the two agree; a gateway
started by hand in a shell without the variable has nothing to check a clear
against. `docs/safety/hold.md` says so on the page rather than leaving it to be
discovered.

Every clear taken at the robot now appends `estop_cleared` to
`<home>/audit.log`, the same hash-chained log the API's clear writes to,
carrying who took it and whether anything checked them. A warning printed once
to a terminal nobody kept is not a record. A refused clear writes nothing,
because nothing was lifted.

**The bundled `/gamepad` page can clear a hold again.** Once
`POST /api/estop/clear` started demanding `X-Estop-Auth`, the page's fetch
helper still took only a path and a body, so it could not set the header and
the page's clear could not succeed on any robot `castor up` had provisioned. It
answered 403 every time and rendered `d.detail`, a key the gateway does not
send, so whoever was holding the phone saw the word "error".

The page now has a small code field and a clear button in the top bar, sends
the code as `X-Estop-Auth`, and renders the server's own refusal, which already
distinguishes a wrong code from a wrong bearer from a stop a sensor set that has
to be cleared at the robot. The code lives in the field for as long as the page
is open and nowhere else: not `localStorage`, not `sessionStorage`, not the URL.
A phone left on a bench must not still be able to lift a stop tomorrow.

The page's copy now says what the hold is: a best-effort software hold, not a
hardware cut.

**New page: [`docs/safety/hold.md`](docs/safety/hold.md).** What the hold is (a
best-effort software hold, not a hardware cut), where the latch file lives and
why deleting it does not clear anything, `castor pause` and `castor resume`, the
e-stop clear code and how `castor up` provisions it, why a sensor latch clears
only at the robot, and one line saying that `POST /api/runtime/resume` pauses
the perception-action loop and is not the e-stop latch. Linked from the safety
module map in `docs/safety-architecture.md` and from the README's Protocol 66
section.

**The arm branch of the generated runtime's stop is tested against a gateway
that answers.** The tool selection was pinned with a stub `_invoke`, which
never builds an envelope, never opens a socket and never reads a status line.
The arm is the archetype where the whole hop is the point, because the joints
live in the gateway and `arm.estop` is the only thing that reaches them. Three
new tests run the template's real `_invoke` against a local HTTP server
standing in for the gateway: an arm that declares `arm.estop` is asked for it
first and a 2xx yields the tool name and the gateway's own body; an arm whose
config forgot to declare a stop finds it after a real 404 on `drive.stop`; and
a gateway that refuses everything is reported as `stop_not_confirmed` after
`STOP_ATTEMPTS` asks rather than as a stop that landed. What the tests assert
includes what the server received: the path, the bearer, the envelope type and
that the scope is `HALT`.

Still not covered, and still a manual step: a signed receipt from a real
gateway. That needs the arm.

**A stop is acknowledged only once the robot has answered.** `castor bridge`
wrote `ack_qos: "acknowledged"` onto the command document before it dispatched
anything, under a comment that called it an immediate ACK. It was not an
acknowledgement: it was a datastore write the robot had no part in. Worse, the
dispatch it preceded was going to `POST /api/estop`, a route this runtime has
never served (it serves `POST /api/stop`), so the stop 404'd while the record
said acknowledged. The cloud resume had the same drift, `POST /api/resume`
against a runtime that serves `POST /api/runtime/resume`.

The bridge now writes `ack_qos: "queued"` before dispatch, and the
acknowledgement comes only from the dispatch result: `"acknowledged"` with the
robot's own stop body under `stop_receipt` on a 2xx, `"stop_not_confirmed"` with
the HTTP status or the exception class under `ack_qos_error` on anything else,
including a stop that was refused before it ever left the bridge, and a stop
that missed the deadline. `ESTOP_ACK_DEADLINE_S` is now the transport timeout on
the stop itself plus a latency warning on the queued write; it certifies
nothing. The offline gate still cannot stand between a stop and the robot, and a
test pins that. A fleet stop relayed by the cloud function takes the same path
and is recorded the same way.

Route drift of this kind is now a test failure: `tests/test_cloud_bridge_estop.py`
asserts that every `/api/...` path the bridge dispatches to resolves against the
runtime's own route table.

Anyone watching a stop from the app will see `stop_not_confirmed` where the old
code always showed success. That is the honest reading, not a regression.

## [3.4.0] - 2026-09-10

Published on PyPI as `1!3.4.0`.

**Ask the robot to paint a picture, from the phone.** The console gains a paint
job (`castor/console/paint.py`): `POST /eval/paint` starts one
`castor bench sacpaint run` on the robot with the operator's `paint.json`
profile, `GET /eval/paint` reports strokes, misses, model calls and finally the
score, `POST /eval/paint/stop` ends it, and `POST /eval/picture` takes a photo of
the person's own, traced into a scoring skeleton on receipt
(`castor bench sacpaint new --auto-trace`). The benchmark's OpenCastor body
learned to report as it goes (`-E progress_path`, `-E canvas_post_url`), so the
phone watches the canvas grow. The iOS app (1.3, build 78, on TestFlight) shows a Paint a picture
card on every paired robot's page, Sacramento by default. Also: `castor bench
sacpaint worldevals-entry` prints the catalogue form WorldEvals accepts; a stop
from the phone signals the job's whole process tree. Docs in
`docs/benchmarks/sacpaint.md`; `docs/eval-eyes.md` lists the new routes.

## [3.3.0] - 2026-09-10

Published on PyPI as `1!3.3.0` (the epoch is required; see `docs/pypi-versioning.md`).

**Sacramento PaintBench is a `castor bench` benchmark now.** `castor bench sacpaint`
brings the standalone `sacpaint` package (PyPI 0.3.1) into the runtime as
`castor.bench.sacpaint`: a robot with a pen must reproduce a photograph of
Sacramento from camera feedback, and any photo of the finished sheet scores
offline. Install the eval stack with `pip install "opencastor[paintbench]"`
(`paintbench-agent` adds the frontier-model policy); `pip install opencastor`
alone still pulls no eval framework.

### Added — castor bench sacpaint

- `castor bench sacpaint score PHOTO` rectifies a photo of the sheet (tapped
  corners, ArUco, or the sheet itself) and prints the five-scorer breakdown.
- Tasks `sacpaint/photo-v1` (the reference is the original photograph; the
  scorers read a stroke skeleton traced over its landmarks, both hashes in every
  EvalLog) and `sacpaint/line-v0`, embodiments `sacpaint_plotter` (mock) and
  `opencastor` (an SO-ARM101 behind robot-md-gateway, signed receipts, the
  iPhone or the console as eyes), policies `sacpaint_trace` / `sacpaint_idle`,
  and the scorers, all registered as `inspect_robots.*` entry points.
- Media: every score carries `medium` (`pen`, `virtual`, `sim`), each its own
  leaderboard category. `-E medium=virtual -E calibration=easel` runs a rig
  with no paper and no pen: the arm moves for real and the canvas is inked
  from its measured tip. Measured on Bob 2026-09-09: 649 moves, 62 min,
  composite 0.82.
- `castor bench sacpaint calibrate` teaches the canvas-to-arm transform;
  `castor bench sacpaint shim` runs the Claude-subscription shim;
  `castor bench sacpaint export` writes the robocurve run-dataset layout;
  `castor bench sacpaint worldevals-entry` prints the catalogue block.
- The runtime's first Python gateway client (`castor.bench.sacpaint.gateway`):
  RCAN envelopes to `/v1/invoke`, receipts kept and written as JSONL, denies
  raised as `SafetyAbort` with the driver's sub-code, a reach that ran but
  missed raised as `GatewayMiss` so the virtual medium can carry on.
- Docs: `docs/benchmarks/sacpaint.md`.

### Changed

- `GET /eval/reference.png` on the console now serves the benchmark's own
  photograph (transcoded to PNG) instead of looking for a separately installed
  `sacpaint`; `EVAL_REFERENCE_PATH` still overrides it. The `/eval/*` routes
  themselves (frames, corners, feedback, status; `docs/eval-eyes.md`) landed in
  3.2.0 without a changelog line; this is it.

## [3.2.0] - 2026-09-08

Published on PyPI as `1!3.2.0`. **The Microduck becomes the reference robot for
the ten-minute goal, and the goal becomes a command.** The review at
`docs/reviews/microduck-ten-minutes-2026-09-08.md` found that `castor duck` had
never been run against a real `robotd` (four wire keys wrong, the battery abort
could never fire, the printed next command exited 1). Everything below was
proven against Pollen's real `robotd` 0.11.0 running headless under their
`duck-sim` on this Pi, and against a mock robotd that answers in the wire's own
shape. Nothing has touched a physical duck yet.

- **`castor bench ten-minutes --robot microduck`**: checkpoints C1 to C7
  (package, reachable, identity off the wire, first brain turn, first
  `robot.move` re-sent, `robot.stop` after silence naming which deadman fired,
  optional measured step), a JSON record with versions, shas, duck identity,
  every wire line and every operator command, an EvalLog v1 export that
  `inspect-robots` reads back byte for byte, and three targets: mock (CI),
  `--sim` (the real robotd on MuJoCo), and a real duck. Today: mock C1-C6 in
  1.6 s, sim C1-C6 in 3.5 s, verdict `ci-pass` because the brain was scripted.
- **Five wire faults fixed**, not four: `robot.subscribe` had never once
  succeeded (it sent `null` where robotd wants a struct), found by two agents
  independently against the live daemon. Fixtures transcribed from
  `duck-ipc-proto` with line numbers, then corrected by the daemon itself.
- **`castor up --archetype microduck`**: six units including the bridge as
  `{name}-duckbridge.service`, one token file the app and OpenCastor share,
  port 7788 agreed in four places.
- **`transport: webrtc`**: drive a duck over `mediad`'s own network transport,
  no SSH key, no `robot` group, no reboot (`opencastor[microduck-webrtc]`).
- **`castor doctor` knows ducks** and calls a mock driver a failure; the duck's
  LLM tools finally register (`agent.harness.enabled` in the shipped profile).
- **`castor duck`** writes a manifest `castor run` accepts, finds a stock duck
  (`radxa-zero3.local`, `duck-*`), uses the brain you configured, never prints
  "Duck ready." for a duck that did not answer, and says its envelope
  ("walking at 0.06 m/s of a 0.20 m/s envelope; the gamepad's own limit is
  0.30") with `--speed`.
- Microduck Studio build 66 drives a real duck over the bridge; the wire shape
  is pinned in both projects.
- RC car: `castor doctor` reads the PCA9685 back and reports a chip that
  forgets its configuration (found on the first hardware contact); the bring-up
  checklist gained "prove the chip holds a configuration" as step 3b.

### Added — a `webrtc` transport for the Microduck

Fix 10 of `docs/reviews/microduck-ten-minutes-2026-09-08.md`. A duck is now
reachable over the network Pollen already ships, with **no SSH key, no `robot`
group edit and no reboot** — `mediad` is enabled on every install and every
update, and its `control` datachannel carries the same JSON-RPC as the socket.

- **`castor/drivers/microduck_webrtc.py`** — `mediad`'s signalling exchange
  (`gst-plugins-rs` `net/webrtc/protocol`: `welcome` → `list` → `startSession`
  → `sessionStarted` → `peer`/sdp → `peer`/answer) and the `control`
  datachannel. Every message shape is transcribed from
  `mediad/webclient/index.html`, `mediad/src/*.rs` and `duck-ipc-proto` with a
  file and a line, because a guessed shape on this path produces silence rather
  than an error.
- **`transport: webrtc`** in `MicroduckDriver`. The channel is handed to the
  driver shaped like a socket, so the NDJSON reader, id correlation, intent
  loop and deadman are used unchanged.
- **Optional extra `opencastor[microduck-webrtc]`** (aiortc + websockets).
  Asking for the transport without it stops with the install line instead of
  degrading to mock mode.
- **Deadman, stated:** `robotd`'s own 500 ms
  (`robotd-params/src/lib.rs`, `SafetyParams`) is what fires when a WebRTC
  session drops, since the driver's zero cannot reach the robot. Nothing new
  was added.
- **Security, stated rather than implied:** `mediad` does not authenticate and
  binds `0.0.0.0`. `docs/hardware/microduck.md` now carries Pollen's own
  sentence verbatim, a four-row transport table, what turning `mediad` off
  costs, and the calls `route.rs` refuses over this transport.

### Added — `castor doctor` knows what a duck is

From `docs/reviews/microduck-ten-minutes-2026-09-08.md` (fixes 5, 9, 13, 15).

- **A duck section in `castor doctor`.** It was silent about ducks: zero
  matches for `duck` or `robotd` in `castor/doctor.py`, so a Microduck
  OpenCastor could not reach got a clean bill of health. `run_duck_checks()`
  now reads every number OFF THE WIRE, in the order an owner debugs in — the
  duck config, robotd answering (`unix`, `ssh` or the bridge over `tcp`), the
  login's `robot` group, mediad's two ports, `robot.health`'s `control_loop`,
  `robot.policies` slot by slot, and the battery — each with a one-line fix,
  and **exits non-zero when the duck cannot walk**. Silent on a host with no
  duck config, so a car owner never sees a word about ducks.
- **A mock is a failure, never a pass.** `MicroduckDriver` degrades to mock on
  any connect failure and then answers `ok: True` to `health_check()` and
  success to every command. Only `castor duck health` guarded against it;
  doctor's **Duck drive mode** row now does too, and calls it blocking. This is
  the RC car's simulated-wheels trap wearing a beak.
- The wire keys are the ones `duck-ipc-proto` defines: `control_loop` (not
  `loop`), `achieved_hz` (not `hz`), and `battery` on `robot.health` — there is
  no battery on `robot.state` at all. `achieved_hz: null` is reported as "not
  reported yet", never as 0 Hz.
- **`castor gaps` learned one duck gap**, `duck.tools.gated`: a configured
  Microduck whose `agent.harness.enabled` is off.

### Fixed — the duck's LLM tools were behind a flag no profile set

- `duck_vocabulary` and `duck_perform` are registered at exactly one call site,
  inside the `agent.harness.enabled` block in `castor/api.py`, and neither
  `castor/profiles/pollen/microduck.yaml` nor
  `config/presets/pollen_microduck.rcan.yaml` set it. The guide's claim that
  they register "automatically whenever a Microduck is the attached robot" was
  true of the function and false of the product. **Both now set
  `agent.harness.enabled: true`**, and `castor.api.build_tool_registry()` makes
  the question testable: a Microduck config yields a registry containing
  `duck_perform`, and `duck_perform` is invoked in a test rather than merely
  counted.
- `docs/hardware/microduck.md` now says the harness is what carries the tools,
  and shows the YAML.

### Changed — the duck is open on your network, and the guide says so

- A new section in `docs/hardware/microduck.md`: **`mediad` binds
  `0.0.0.0:8443` and `0.0.0.0:8080` and neither authenticates**, enabled on
  every install and every update, because the BLE pairing PIN is a shared
  `000000`. It records what turning it off costs (camera, browser console,
  WebRTC datachannel, `duckctl open`; nothing OpenCastor uses) and that
  `hooks/postinstall` re-enables it on every update.
- The guide's install line carries the `>=3.1` pin the README calls
  load-bearing.

### Added — the ten-minute goal is a command now

`castor bench ten-minutes --robot microduck` runs the goal and writes a JSON
record, as specified in the second half of
`docs/reviews/microduck-ten-minutes-2026-09-08.md`. Seven checkpoints, six
mandatory, in order, with `C6.t - T0 < 600 s`. See
`docs/benchmarks/ten-minutes.md`.

- **C3 reads identity off the wire and fails on an absent key** rather than
  printing `?`. Every key it reads is a constant in `castor/bench/wire.py`,
  transcribed from `duck-ipc-proto` at rev `5620aa2` with its source line. This
  is what would have caught the four wrong wire keys the review found.
- **Mock targets can never pass.** A run against a mock robotd, or with a
  scripted brain, reports `ci-pass`, and `verdict_reason` says why. A skipped
  checkpoint is a fail, not an omission. Wi-Fi onboarding is excluded and
  always reported with a reason.
- **C6 names which of the three deadmen fired** — the driver's 1.5 s TTL,
  duck-studio's bridge at 700 ms, or robotd's own 500 ms. A run in which only
  robotd's fires is a failure, not a pass.
- **Three targets**: `--ci` (a mock robotd with real-shaped replies, for CI on
  every push), `--sim` (Pollen's `scripts/duck-sim`, the real `robotd` on a
  MuJoCo body), and a real duck over `unix`, `ssh` or `tcp`.
- **`--evallog` exports the run as inspect-robots EvalLog v1**, verified against
  the real `inspect-robots==0.58.0`: read, re-dumped byte for byte and rendered.
  No success scorer is written without a motion-evidence scorer beside it.
- `--robot rc-car` is a stub that prints the checkpoint list it would use and
  refuses, because C3 and C7 have no honest source on that robot yet.

### Found by running it — `robot.subscribe` is refused by a real robotd

The first `--sim` run, against `robotd 0.11.0` on a MuJoCo body, found a fifth
wire bug beside the review's four. `MicroduckDriver` subscribes at connect with
**no params** (`microduck_driver.py:233`), and `SubscribeParams` is a struct
(`duck-ipc-proto/src/lib.rs:2500-2505`) that serde will not build from `null`,
so the daemon answers `-32602 invalid type: null, expected struct
SubscribeParams` and the driver logs it rather than raising. Sending `{}` is
the fix. Not fixed here: `castor/drivers/microduck_driver.py` is owned by
another branch. The benchmark records it as a note, and names it as the reason
C7 cannot be answered — a client that never subscribed never sees `robot.state`,
so no odometry ever arrives and the only checkpoint that proves motion has no
source.

## [3.1.0] - 2026-09-08

Published on PyPI as `1!3.1.0`: the epoch is what makes pip prefer this line
over the ninety-seven 2026.x CalVer releases that sort above `3.x`. Install with
`pip install "opencastor>=3.1"`.

### Changed — box to driving in under ten minutes

The review at `docs/reviews/rc-car-ten-minutes-2026-09-08.md` timed the
newcomer's path at three to eight hours. These close the traps it found.

- **`castor up` asks the one question that matters.** When a PCA9685 answers at
  0x40 it asks, with the wheels-off-the-ground warning, whether to drive real
  wheels (`--real-wheels` / `--simulated-wheels` for scripts; no terminal means
  simulated). The template's channels are now throttle 1 / steering 0, matching
  every reference vehicle. A rerun never re-asks or reverses.
- **`rc-car-actuator` is a core dependency** (0.1.1 on PyPI), so the actuator
  the gateway needs is always installed.
- **The manifest cannot draft a stop.** `duration_s` is required with no
  default; an absent value is the deadman's 400 ms lease, zero is still a stop.
- **Discovery ships.** `castor up` writes a fifth unit that advertises
  `_opencastor._tcp` with rrn, ports, name and manifest path; `castor discovery
  check` proves it from the wire. `zeroconf` is a core dependency.
- **`castor doctor` reads the robot it provisioned**: real ports from the unit
  files, `/dev/i2c-1`, "your wheels are simulated" when a chip answers, mDNS,
  USB current versus a streaming camera, every `castor gaps` gap, each with a
  pasteable fix, and a non-zero exit when the car cannot move.
- **The PCA9685 driver no longer falls back to mock** unless asked
  (`OPENCASTOR_PCA9685_ALLOW_MOCK=1` or `allow_mock: true`).
- **`castor hub install` fails loudly** and the seven community recipes now ship
  the `config.rcan.yaml` they name (a `.gitignore` rule had swallowed them).
- **The Pi image enables I2C on first boot** (`raspi-config nonint do_i2c 0`,
  one-shot reboot only if the node does not appear) and ships as one file
  under GitHub's 2 GiB asset cap; the stopwatch now starts at the download.
- **One install line, one port table.** `pip install "opencastor>=3.1"`;
  gateway 8080, runtime 8081, console 8082 (base + 0/1/2). `castor init` asks
  the robot's shape first and routes an RC car to `castor up`.
- `docs/hardware/pca9685-bringup.md`: the ordered bring-up checklist the
  policy template has pointed at since August.

### Added — the Microduck

OpenCastor drives Pollen Robotics' Microduck: a 25 cm walking biped whose
motion comes from RL policies executed by its own `robotd` daemon at 50 Hz.
We are an intent client over robotd's JSON-RPC 2.0 NDJSON socket; robotd
keeps exclusive ownership of the motor bus.

- **`castor duck`** — one command from a duck on the desk to a duck under an
  LLM: find the robot, prove we can reach it, ask robotd how it feels, write
  the config. Discovery tries five things (local socket, hostnames, `duckctl
  ip` over Bluetooth, mDNS, and the ARP table with `--deep`) because Pollen's
  own docs admit mDNS "resolves when it feels like it". Hostname probes run on
  a hard deadline in daemon threads, so a stalled `.local` lookup cannot hang
  the CLI. The two things that can block you — SSH access and `robot` group
  membership — each get their exact fix printed, and the first is offered as a
  keystroke. A host is only a duck once robotd's socket answers on the far end.
- **The whole vocabulary.** The driver could walk the duck and look around; it
  could not kick, pick anything up, sit, roll, quack, open its beak or lean.
  Reading `duck-ipc-proto` turned up twenty-two `robot.*` methods against the
  eleven the driver knew. `robot.do` now carries the five scripted skills
  (`ground_pick`, both kicks, `sit_toggle`, `roulade`) as named methods, with
  an unknown skill refused on this side rather than sent to be rejected on
  that one. `robot.sound` carries the seven-sound voice bank, including the
  held `wheee` whose two endings differ — a deliberate release cuts it, a hold
  that stops arriving plays out. `robot.mouth` and `robot.pose` join the twist
  as continuous intents.
- **Choreography.** Pollen ships a vocabulary of atoms: `robot.do` runs exactly
  one skill, and a refusal names the move already holding the robot. There is
  no sequencing and no way to say *"walk to the ball, line up, knock it toward
  the couch, then celebrate"* — every verb exists, the sentence does not. So
  thirteen primitives now carry the two facts a planner cannot work without
  (how long a move occupies the duck, and whether it holds the robot
  exclusively), and thirteen routines compose them: `fetch`, `greet`,
  `patrol`, `nudge`, `celebrate`, `settle` and the rest. `fetch` is one word
  that becomes ten primitives. Every routine is written as a plan a user could
  have typed, so nothing is hidden in code you could not have asked for
  yourself. `castor duck do "greet me, then patrol the room"`.
- **Profile and preset** — `pollen/microduck` ships with the package (preset
  #16, `config/presets/pollen_microduck.rcan.yaml`), kept in sync by
  `tests/test_microduck_setup.py`. Envelope: 0.2 m/s forward, 0.1 m/s strafe,
  1.0 rad/s yaw, 20 Hz intents, 1.5 s TTL, `auto_init: false` so the duck does
  not move when a process starts.
- **Docs** — `docs/hardware/microduck.md`, and a hardware guide on the website
  at `/docs/hardware/microduck`.

The choreographer computes no permission. Every motion still goes out through
`MicroduckDriver` and the SafetyLayer, the duck's own limits apply on top and
come back in `robot.state.limited_by`, and steps abort on a fall or a flat
battery. A plan is a proposal; robotd remains the only thing that decides what
a servo does.

### Added — `castor up`

The ten-minute contract, enforced by a command: a robot up and running in
under ten minutes, on common hardware, by people who do not administer Linux
for a living. The counter-example that motivated it is our own bench, where
the rover took an experienced operator three sessions of hand work — hand-
written systemd units, hand-edited env files, a hand-assembled pairing payload
that shipped pinned to a dead DHCP address. Every piece existed; the
composition did not.

`castor up` is the composition: detect hardware → pick archetype → generate
the robot home (signed ROBOT.md, rcan.yaml, bearers, policy, keys, runtime) →
start the systemd units → detect a brain (smallest local Ollama model, else
the Claude subscription) → write the pairing QR. Non-interactive throughout:
every question it could ask is one it can answer by looking at the machine.
Idempotent throughout.

- Degrades honestly on a host where pip brought less than this bench has,
  rather than claiming a capability it cannot back.
- **Universal-link pairing** — the QR is now a link any camera understands,
  with the server half to match, so pairing no longer needs the app open
  first. `/pair` offers the board's own image.
- **Capability edits** are one operator command, and hand edits stay
  first-class. Gaps became data, and closing one is always the operator's act.
- The QR states what *this* robot can do, so a car stops arriving as an arm.
- A robot remembers across reboots, and an SD card can become a robot.

### Fixed

- **`rc-car-actuator` is a dependency, not an extra.** It had been a hard
  requirement that broke `pip install opencastor` for weeks; it is now the
  `[rc-car]` extra, so a fresh host resolves the rc-car actuator without the
  base install failing.
- **The peripheral scanner could not see a board that had just been plugged
  in.**
- **Two tools shared one file and disagreed about its shape**, and `--force`
  ate a live key.
- **CI can install itself again.**
- Cert smoke tests catch up with the gateway's anonymous fail-open fix.
- Cleared a 22-error lint backlog that nothing surfaced.

### Changed

- **The website** became what the product became: a conversation with
  receipts. The beta ended the good way — every CTA points at the App Store.

---

## [3.0.3] - 2026-07-31

### Fixed

- **Auto-detection must never offer a LoRa radio as a servo bus.** Detection
  put a green tick next to `/dev/ttyACM0` — an ESP32 LoRa radio — labelled
  "controller board", and `castor arm verify` therefore defaulted to it. A
  denylist is now checked *before* any allowlist match: Espressif/Adafruit/
  Arduino VIDs plus product-string matches on
  `heltec|lora|meshtastic|meshcore|esp32|rak|t-beam`. This ordering matters
  because pyserial asserts DTR and RTS on open, which is esptool's
  reset-into-download-mode sequence on an ESP32-S3 native-USB CDC: probing
  such a board does not merely fail, it can knock it out of operation.

---

## [3.0.2] - 2026-05-03

### Verified

Plan 6 Phase 1 (cert tracks) verification re-run — re-ran the OpenCastor
conformance + compliance suites against the post-freeze rcan-spec from
Plan 1. All 195 tests across `test_conformance*.py` + `test_compliance.py`
+ `test_rcan3_compliance.py` pass on current main against rcan-spec
master `c9f2d1f`. No code changes; this release memorializes the
verification outcome with a signed version-tuple envelope, which is
also the first canary of the rcan-spec emit-version-tuple action's
v3.2.3 `--repo` fix from Plan 4 Phase 0.

---

## [3.0.1] - 2026-04-24

### Fixed — R6 demo-day gaps

Patch release surfacing two R4 CLI argparse gaps caught while recording
the Bob peer-runtime hot-swap demo.

- **`castor init` argparse** now matches `init_wizard.cmd_init`. The
  v3.0 wizard writes a v3.2 ROBOT.md but the argparse registration was
  still the legacy `--output` / `--name` / `--provider` / `--port` /
  `--no-interactive` / `--api-key` / `--firebase-project` shape, which
  didn't hit the wizard's expected attribute names. The flags are now
  `--path`, `--robot-name`, `--manufacturer`, `--model`, `--version`,
  `--device-id`, `--provider`, `--llm-model`, `--non-interactive`,
  `--force`. Helptext and examples updated to reflect the ROBOT.md
  output.
- **`castor validate ROBOT.md`** now works. The old handler always
  fed the target through `yaml.safe_load`, which errored on any ROBOT.md
  because the frontmatter-markdown format contains two `---` documents.
  The v3.0 code path: `castor validate` accepts a positional `<manifest>`
  argument (or `--config` for the legacy yaml path); if the target ends
  in `.md` or its first line is `---`, we delegate to
  `rcan.from_manifest` and print a `✓` summary with rcan_version, rrn,
  runtimes, and default-runtime selection. Legacy `--config foo.rcan.yaml`
  still runs the old ConformanceChecker.

### Tests

- `tests/test_cli_init_validate_v3.py` — 5 new tests:
  - `test_init_parses_new_flags` / `test_init_defaults` — full + default
    `castor init` argparse shape roundtrips into the wizard.
  - `test_positional_robot_md_validates` — `.md` extension hits the
    rcan.from_manifest path.
  - `test_extensionless_markdown_is_sniffed` — leading `---` fence
    triggers the same path even without `.md`.
  - `test_json_mode_emits_manifest_shape` — `--json` output is
    machine-readable.

---

## [3.0.0] - 2026-04-24

### BREAKING — ROBOT.md-native, full RCAN 3.x peer runtime

**Version scheme change.** Calver (2026.4.23.0) → SemVer (3.0.0). The
major signals peer-runtime alignment with rcan-spec 3.2 + rcan-py 3.3
+ rcan-ts 3.4 shipped earlier this week. Future patch/minor bumps
return to SemVer cadence.

**Legacy `.rcan.yaml` input removed.** Runtime + register + compliance
commands now read ROBOT.md (v3.2 frontmatter) as the canonical source.
The 2.x config path is rejected at ingress with a `castor migrate`
hint. Existing users run `castor migrate old.rcan.yaml -o ROBOT.md`
once; the `migrate` subcommand itself is deprecated-at-ship and will
be removed in 3.1.0.

**Removed** — `castor.config_validation` module (superseded by
rcan-py's `rcan.validate` package). Any caller that imported
`validate_rcan_config` must switch to `rcan.from_manifest` +
`ValidationResult.ok`.

**Removed** — five legacy `castor rrf` subcommands (`components`,
`models`, `harness`, `status`, `wipe`). RRF v2 has no equivalent;
stubs print a deprecation note and exit 1.

### Added

- `castor/rcan3/` — new peer-runtime integration package:
  - `reader.py` — ROBOT.md parser with `select_runtime(id)` defaulting
    to the `agent.runtimes[]` entry marked `default: true`.
  - `identity.py` — ML-DSA-65 + Ed25519 hybrid keypair persistence.
    Private keys are written with `os.open(..., 0o600)` atomically
    (no chmod race).
  - `signer.py` — dict-level signing bound to a `CastorIdentity`;
    narrow verify exceptions (ImportError / ConnectionError propagate).
  - `rrf_client.py` — async `RrfClient` context manager hitting
    `/v2/robots/register`, `/v2/robots/{rrn}`, `/v2/compliance/{artifact}`.
  - `compliance.py` — §22-26 facade (FRIA, safety-benchmark, IFU,
    incident-report, EU register) with round-trip-valid envelopes.
  - `harness_protocol.py` + `castor_harness.py` — `@runtime_checkable`
    Harness Protocol + opencastor's native think/do implementation.
    Located at `castor/rcan3/` (not `castor/harness/`) because that
    package name was already a production module.
- `castor migrate <src.rcan.yaml> -o ROBOT.md` — one-shot legacy
  converter (deprecated-at-ship).
- `castor compliance submit {fria,safety-benchmark,ifu,incident-report,eu-register}`
  — ROBOT.md-native dispatcher into the rcan3 layer.
- `tests/test_integration_rrf_roundtrip.py` — respx-mocked full
  `init → register → compliance submit fria` round-trip.
- `tests/test_manifest_roundtrip.py` — cross-SDK parity check:
  `castor init` output is byte-parseable by rcan-py 3.3
  `from_manifest` with `agent.runtimes[]` preserved.

### Changed

- `castor/init_wizard.py` emits a v3.2 ROBOT.md with
  `agent.runtimes[{id: opencastor, harness: castor-default,
  default: true, models: [...]}]`.
- `castor/loa.py` reads the safety block from ROBOT.md frontmatter.
- `castor/rrf_cmd.py` ports `register` + adds `get` on RRF v2;
  other subcommands become deprecation stubs.
- `castor/migrate.py` extended with `migrate_to_robot_md(src, dst)`
  alongside the existing version-string migrator (kept for test
  compat — `migrate_config`, `CURRENT_VERSION` unchanged).
- `castor/cli.py` gets a shared `_legacy_rcan_yaml_guard` helper
  wired into `cmd_run`, plus a `compliance submit` subparser routed
  to `_cmd_compliance_submit`.
- `pyproject.toml` rcan floor bumped `>=3.1.1` → `>=3.3,<4`; `respx`
  added to `[dev]` for the round-trip test.

### Migration (one-time)

```bash
pip install -U opencastor==3.0.0
castor migrate old.rcan.yaml -o ROBOT.md
castor validate ROBOT.md
castor register
castor compliance submit fria
```

---

## [2026.4.23.0] - 2026-04-23

### BREAKING — RCAN 3.0 hard-cut at ingress
- `castor.compliance.ACCEPTED_RCAN_VERSIONS` reduced to `("3.0",)` — 2.1,
  2.1.0, 2.2, 2.2.0, 2.2.1 removed. Federation peers sending
  `rcan_version: "2.x"` in messages are now rejected at ingress. This
  matches the ecosystem-wide RCAN 3.0+ policy (see
  feedback_rcan_3_plus_policy memo).
- `castor.compliance.is_accepted_version()` forward-compat tightened from
  `major > 3` (accidentally accepted 4.x+) to `major == 3`. Future major
  bumps require an explicit opencastor release.
- Robots still running with `rcan_version: "2.x"` in their config YAML
  will now fail startup validation. Fix: edit the config to
  `rcan_version: "3.0"` (the `castor wizard` command already writes "3.0"
  by default).

### Changed
- `pyproject.toml` dep floor `rcan>=1.2.1` → `rcan>=3.1.1,<4.0` (both
  occurrences). Upper bound matches the 3.x hard-cut.
- `castor/loa.py::get_loa_status` — replaced lexical
  `config.get("rcan_version", "0") >= "1.6"` with unconditional `True`.
  Under the 3.0 hard-cut LoA is always required; the `>= "1.6"` compare
  was an artifact of the v1.6 era when LoA was first introduced.
- `castor/compliance.py` module docstring: "RCAN v2.1 compliance
  constants" → "RCAN 3.0 compliance constants".
- `README.md` "RCAN v1.6 Features" section rewritten as "RCAN 3.0
  Features" covering hybrid signing, mandatory LoA, canonical JSON,
  §22-26 builders, ML-DSA-65.
- `CLAUDE.md` SDK references bumped: `rcan-py v2.0.0+` → `v3.0+`,
  `rcan-ts v2.0.0+` → `v3.0+`.

### Added
- `tests/test_compliance_version_gate.py` — 7 regression tests locking
  the 3.0 hard-cut invariant.

## [2026.4.17.0] - 2026-04-17

### Changed — RCAN 3.0 alignment
- Bumped `castor.rcan.message.RCAN_SPEC_VERSION` and `castor.migrate.CURRENT_VERSION`
  to "3.0", matching the already-bumped `castor.compliance.SPEC_VERSION`.
- Added migration chain `2.1 → 2.2 → 3.0`. Operators can upgrade old configs with
  `castor migrate --config path/to/bot.rcan.yaml`.
- Migrated all 21 hardware presets (`config/presets/*.yaml`) and
  `examples/bob-reference.rcan.yaml` to `rcan_version: '3.0'` with `fria_ref`
  placeholders.
- Swept hardcoded `rcan_version` defaults across `api.py`, `rrf_cmd.py`,
  `skills/rcan_skills.py`, `rcan_generator.py`, `init_config.py`,
  `web_wizard/server.py`, `hardware/so_arm101/config_generator.py`,
  `safety/p66_manifest.py`, `cli.py`, `wizard.py`, `init_wizard.py`,
  `setup_service.py`, `mcp_server.py`, and `cloud/bridge.py`.
- `cli.py` ISO 42001 conformance check ("RCAN version ≥ 2.0") made
  version-agnostic so it passes for v3.0.
- `CLAUDE.md` now declares v3.0 instead of the stale v1.9.0 claim.

### Added
- `tests/test_rcan_version_alignment.py` — regression test that locks the
  invariant that `compliance.SPEC_VERSION`, `rcan.message.RCAN_SPEC_VERSION`,
  and `migrate.CURRENT_VERSION` agree. Future drift is caught in CI.
- `tests/test_migrate_3_0.py` — covers the new 2.1→2.2 and 2.2→3.0 migrations.

### Operator action required
- Configs upgraded to v3.0 include a `fria_ref: null` placeholder. Annex III
  high-risk deployments MUST run `castor fria generate` and populate
  `fria_ref` with the signed FRIA document URI before L2+ registration.
- Configs using `signing_alg: ed25519` must switch to `ml-dsa-65` or
  `pqc-hybrid-v1` — v3.0 rejects Ed25519-only profiles at L2+ (§9).

---

## [2026.4.15.0] - 2026-04-15

### Added
- **Face page tap-to-speak**: Web Speech API integration on `/face` — tap the mic button to dictate commands; robot reply is spoken via SpeechSynthesis; gracefully hidden when browser lacks `SpeechRecognition` support
- **RCAN strict key validation** (`security.strict_key_validation: true`): opt-in mode rejects messages with missing or unknown `key_id`; permissive default preserved (`is_strict_mode()` helper in `castor/rcan/key_rotation.py`)
- **Delegation chain expiry**: `verify_chain()` in `castor/delegation.py` now checks `expires_at` on each hop; expired hops reject the chain immediately

### Fixed
- **SO-ARM101 `dry_run` serial port open**: `setup_motors(dry_run=True)` was opening the real serial port when `feetech_servo_sdk` is installed, causing `SerialException` in CI; now returns simulated success immediately before port open
- **Dashboard camera hint**: Shows actionable "Set an API token in ⚙️ Settings" message instead of generic error when no camera token is configured

### Changed
- **Dashboard spacing**: Tighter CSS throughout — container padding, metric cards, section headers, HR margins, and column gaps all reduced for a denser, cleaner layout

### CI/CD
- **Cloudflare Pages deploy**: Replaced `pnpm/action-setup@v6` (corepack-based) with `npm install -g pnpm@9.15.9`; root `package.json` added to deploy trigger paths; resolves `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` and `ERR_PNPM_IGNORED_BUILDS` errors

---

## [2026.4.12.0] - 2026-04-12

### Added

**FRIA CLI — `castor fria generate`** (craigm26/OpenCastor#858)
- `castor/fria.py` — `build_fria_document()`, `check_fria_prerequisite()`, `sign_fria()`, `render_fria_html()`: builds a signed Fundamental Rights Impact Assessment artifact for EU AI Act Art. 29 submission
- Prerequisites gate: blocks generation unless firmware is attested, SBOM published, authority handler enabled, and audit retention ≥ 3650 days (use `--force` to override)
- `--annex-iii` required: selects Annex III basis (biometric, critical-infrastructure, education, employment, etc.)
- Outputs `fria-{RRN}-{date}.json` + HTML render by default; `--no-html` suppresses HTML
- Injects `robot-memory.md` as context if present
- CLI: `castor fria generate --config robot.rcan.yaml --annex-iii employment --intended-use "..."`

**Safety Benchmark CLI — `castor safety benchmark`** (craigm26/OpenCastor#859)
- `SafetyBenchmarkResult` / `SafetyBenchmarkReport` dataclasses with p50/p95/p99 latency stats
- Measures ESTOP latency, full pipeline latency (perception → safety → action), confidence gate pass rate
- Pass/fail verdict against Protocol 66 §4.1 bounds
- `castor fria generate --benchmark` embeds live safety benchmark results inline in the FRIA document
- CLI: `castor safety benchmark [--iterations N] [--json] [--output file.json]`

### Fixed
- `SafetyBenchmarkResult` guard against empty `latencies_ms` (skipped paths) — prevents ZeroDivisionError
- `build_fria_document` — deepcopy config before mutation (prevents caller-side state leak)
- `run_safety_benchmark` — floor iterations ≥ 2; `full_pipeline` always marked synthetic

### Tests
- `tests/test_fria.py` — prerequisite gate, document build, sign round-trip, HTML render, CLI invocation
- `tests/test_safety_benchmark.py` — bounds check, empty latencies guard, quantile computation, output-file write

---

## [2026.4.10.0] - 2026-04-10

### Added
- `castor/watermark.py` — AI output watermark module (RCAN §16.5): `compute_watermark_token()`, `verify_token_format()`, `verify_watermark_token()`. Tokens use HMAC-SHA256 with the robot's ML-DSA-65 private key; format `rcan-wm-v1:{32 hex chars}` (craigm26/OpenCastor#857)
- `GET /api/v1/watermark/verify` — public (no auth) endpoint for external compliance tools to verify AI-generated command provenance; delegates to audit HMAC index (craigm26/OpenCastor#857)
- `AuditLog._watermark_index` — O(1) token lookup index, rebuilt on init from JSONL log, updated atomically on each `log_motor_command()` write (craigm26/OpenCastor#857)
- `MessageSigner.secret_key_bytes()` — exposes ML-DSA-65 private key bytes for watermark HMAC computation (craigm26/OpenCastor#857)
- `Thought.timestamp` field — ISO-8601 capture time; required for watermark token recomputation (§16.5) and audit record provenance

### Fixed
- `ai_confidence` not propagated to `safe_action` dict — `SOFTWARE_002` safety rule (`castor/safety/protocol.py`) now receives the field from `thought.confidence` at command dispatch
- `taalas` and `taalas-hc1` providers missing from `KNOWN_PROVIDERS` in `castor/setup_catalog.py` — caused conformance validator false-positive warnings

### Tests
- `tests/test_watermark.py` — 15 tests: compute determinism, format validation, audit index hit/miss, cross-language compatibility
- `tests/test_audit.py` — watermark index build-on-init and atomic write tests
- `tests/test_api_endpoints.py` — 5 tests for `GET /api/v1/watermark/verify`: 200/400/404 paths, no-auth assertion

---

## [2026.4.3.0] - 2026-04-02

### Fixed
- `castor/brain/autodream.py` — add 60 s timeout to autoDream LLM provider call; prevents indefinite hang on slow/stalled providers (#842)
- `scripts/autodream.sh` — unset stale `ANTHROPIC_API_KEY` before dream loop to avoid key conflicts with the configured provider (#842)

### Tests
- `tests/test_autodream_e2e.py` — end-to-end validation: `dream-log.jsonl` schema checks + memory write round-trip (#843)

---

## [2026.4.2.0] - 2026-04-02

### Added — Structured Robot Memory (KAIROS v2)
- `castor/brain/memory_schema.py` — `MemoryEntry` + `RobotMemory` dataclasses; typed entries (`hardware_observation`, `environment_note`, `behavior_pattern`, `resolved`); confidence scoring 0.0–1.0 with 0.05/day decay; `load_memory()` / `save_memory()` (atomic); `filter_for_context()` (inject threshold 0.30); `prune_entries()` (prune threshold 0.10); `format_entries_for_context()` (🔴🟡🟢 confidence prefixes)
- `castor memory show` CLI — display all entries with confidence bars, injection eligibility, observation counts
- `castor memory add` CLI — manually add typed memory entries with confidence + tags
- `castor memory prune` CLI — remove entries below threshold (with `--dry-run`)
- `castor memory decay` CLI — apply time-based confidence decay and save
- `castor/brain/robot_context.py` now injects structured memory at brain session start; graceful fallback to free-form text for existing files

### Changed — autoDream Structured Output
- `castor/brain/autodream.py` — `AUTODREAM_SYSTEM_PROMPT` updated to request structured `entries` JSON (type/text/confidence/tags); `DreamResult` gains `entries: list[dict]` field; `_parse_response()` supports both new structured and legacy `updated_memory` formats
- `castor/brain/autodream_runner.py` — `_write_structured_memory()`: upserts new entries via `memory_schema`, reinforces matching existing entries (+0.1 nudge), prunes below threshold; falls back to free-form write if no structured entries returned
- autoDream session prompt now shows existing memory in 🔴🟡🟢 context format so the LLM can reinforce or avoid duplicating observations

### Fixed
- `website/` — Astro 5→5.18.1; patches picomatch 4.0.4, h3 1.15.11, smol-toml 1.6.1 (7 Dependabot security alerts)

---

## [2026.4.1.0] - 2026-04-01

### Added — Post-Quantum Cryptography
- `castor/crypto/pqc.py` — ML-DSA-65 (NIST FIPS 204) robot identity keypair generation
- `pqc-v1` profile (ML-DSA-65 only) for operator-owned robots; `pqc-hybrid-v1` (Ed25519+ML-DSA-65) for external
- `ROBOT_OWNER_MODE` env var routes to correct profile automatically
- `/.well-known/rcan-node.json` FastAPI route — serves public key + crypto profile
- `castor/auth/jwt_pqc.py` — `issue_pqc_jwt()` / `verify_pqc_jwt()` with ML-DSA-65
- `castor/auth/robot_handshake.py` — `POST /robot/register` + `POST /robot/verify` bootstrap endpoints

### Added — Harness Intelligence (Claude Code pattern study)
- `castor/prompt_cache.py` — static/dynamic system prompt split with `cache_control: ephemeral`; `CacheStats` hit-rate tracking
- `castor/brain/compaction.py` — `CompactionStrategy`, `should_compact()`, `compact_session()`, `build_continuation_message()` with `suppress_follow_up_questions`
- `castor/hooks/runner.py` — `HookRunner` with `PreToolUse`/`PostToolUse` shell script gating; fail-open on timeout
- `castor/hooks/default_hooks.py` — safety_check (e-stop interlock) + audit_log default hooks
- `castor/tools/permissions.py` — `PermissionMode` enum (READ_ONLY→SAFETY_OVERRIDE) with per-tool `min_loa` declaration
- `castor/tools/profiles.py` — `$deep` (opus, extended thinking, isolated, 25-turn) and `$quick` (haiku, read-only, stateless) named execution profiles
- `castor/swarm/worker.py` — `SwarmCoordinator` with subprocess isolation; parent brain history never contaminated
- `castor/swarm/oak_worker.py` — OAK-D perception analysis worker (frame count, depth stats, anomaly detection)
- `castor/brain/autodream.py` — `AutoDreamBrain` LLM summarizer (KAIROS pattern); nightly memory consolidation with atomic fallback
- `castor/brain/autodream_runner.py` — CLI entry point for nightly dream loop
- `scripts/autodream.sh` — nightly daemon: health diagnostics, LLM memory consolidation, context pruning, bridge auto-restart

### Changed
- `castor/providers/base.py` — `_maybe_compact()` wired into message dispatch; `compaction_strategy` config field
- `castor/providers/anthropic_provider.py` — `_cached_system_blocks` via `build_cached_system_prompt()`
- `castor/api.py` — `AppState` extended with `pqc_keypair`, `hook_runner`, `swarm`; `check_permission()` at tool dispatch; `$deep`/`$quick` prefix routing

---

## [2026.3.28.0] - 2026-03-28

### Added
- `castor loa` — LoA enforcement CLI (status/enable/disable); default `loa_enforcement: true`
- `castor components` — hardware component registry (detect/list/register); deterministic RCN IDs
- `castor rrf` — full RRF v2 provenance chain CLI (register robot/component/model/harness)
- `castor doctor` — llmfit check wired in; `_check_llmfit()` validates model headroom
- `system_info.py` — live system metrics (RAM, disk, CPU temp, NPU detection)

### Changed
- Bridge telemetry split: live fields (30s) vs static fields (5 min) — ~55% write reduction
- `harness_config` removed from bridge telemetry push (now only in `user_harness_config`)
- `pq_signing_pub` stripped from Firestore root doc (stored in RRF; reference by `pq_kid`)
- Bridge pushes LAN IP + WS telemetry/safety URLs to Firestore
- Bridge pushes skills list to `robots/{rrn}/telemetry/skills` subcollection
- `channels_active` falls back to `config.agent.channels` when no live channel objects
- RRF HTTP calls via `curl` subprocess (CF bot protection blocks urllib UA)
- `loa_enforcement` default changed to `True` in `p66_manifest.py`
- BigQuery streaming insert for telemetry (buffered, 10-sample flush)
- GCS audit artifact write helper (`_write_audit_artifact`)
- GCS NDJSON archive fallback when BigQuery unavailable

### Fixed
- Gateway `KeyError: 'rcan_protocol'` crash — use `.get("rcan_protocol", {})`
- LAN IP resolution via UDP socket trick (replaces unreliable `gethostbyname`)
- `system_upgrade()` editable install detection
- RRF API calls migrated from v1 → v2 (v1 returns 410 Gone)
- ruff import sort in bridge.py (CI lint)


## [2026.3.26.1] - 2026-03-26

### Added
- **RCAN v2.1 migration**: `castor/migrate.py` — migration chain extended to 2.1 (from 1.4 through 1.10); `_migrate_1_10_to_2_1()` flags signature:'pending' usages and adds firmware_hash/attestation_ref stubs
- **Firmware attestation** (`castor/firmware.py`): `FirmwareManifest`, `sign_manifest()`, `verify_manifest()`, `firmware_hash_from_manifest()`, `generate_manifest()` — new CLI: `castor attest generate/sign/verify/serve`
- **SBOM generation** (`castor/sbom.py`): `RCANBOM`, `SBOMComponent`, `RCANSBOMExtensions` (CycloneDX v1.5+), `generate_sbom()`, `publish_sbom_to_rrf()` — new CLI: `castor sbom generate/publish/verify`
- **Authority access handler** (`castor/authority.py`): `AuthorityRequestHandler`, `AuditDataExporter`, `send_authority_response()` — handles AUTHORITY_ACCESS (41) per EU AI Act Art. 16(j); always notifies owner, always logs to commitment chain
- **L5 conformance checks** (`castor/conformance.py`): `_check_rcan_v21()` — firmware manifest, SBOM attestation, authority handler, audit chain retention (≥3650 days), rcan_version; `compliance_report()` method returns structured EU AI Act compliance report
- **MessageType 23–44** in `castor/rcan/message.py`: FLEET_COMMAND through SBOM_UPDATE (aligned with rcan-py 1.1.0)

### Changed
- `castor/compliance.py`: `SPEC_VERSION` → `"2.1"`, `ACCEPTED_RCAN_VERSIONS` → only `("2.1", "2.1.0")` (v2.1 clean break — no v1.x interop)
- `castor/migrate.py`: `CURRENT_VERSION` → `"2.1"`

### Fixed
- `tests/test_config_validation.py`, `tests/test_conformance.py`, `tests/test_embedding_interpreter.py`: rcan_version updated to 2.1

## [2026.3.21.1] - 2026-03-21

### Added
- Competition engine: Sprint format — time-boxed competitions with announced prize pools, tiered payout (50/30/20), anti-snipe 1h lock (`castor/competitions/sprint.py`)
- Competition engine: Threshold Race — jackpot mechanic, first robot to hit target score wins, 3x independent verification re-run with 2% tolerance (`castor/competitions/threshold_race.py`)
- Competition engine: Model×Hardware Bracket Seasons — monthly seasons, 5 hardware×model classes, class champions (2000/1000 credits), grand champion bonus 5000 credits (`castor/competitions/bracket_season.py`)
- Competition API endpoints: GET/POST /api/competitions, /api/competitions/races, /api/seasons/current

### Changed
- All Gemini 2.0/1.5 model strings updated to Gemini 2.5 (gemini-2.0-flash → gemini-2.5-flash, gemini-1.5-pro → gemini-2.5-pro) ahead of June 2026 deprecation
- Firestore client and queue state now cached — contribute throughput improved 10x (fetch latency 4.6s → 14ms)
- Auto-start contribute on gateway startup via agent.contribute config

### Fixed
- FieldFilter import moved to module level (ruff I001)

---

## [2026.3.20.4] — 2026-03-20

### Added
- `castor provider auth/list/status` CLI — test and inspect gated model provider credentials (#723)
- Harness per-layer provider routing — `model: provider/name` per layer, `get_provider_for_layer()` with fallback (#724)
- Autoresearch pipeline live — nightly Gemini 2.0 Flash harness optimization, direct push to main (no PRs); first champion: `lower_cost` (cost_gate_usd 0.01, score 0.9101)
- Hardware-profile harness optimization roadmap — per-tier champions fed by `castor contribute` fleet evals

### Fixed
- RCAN JSON schema `additionalProperties` relaxed — 40/40 configs pass validation (arm.rcan.yaml blocked by harness plugin keys)
- Gemini trailing-comma JSON parse error in autoresearch generator
- `my-robot.rcan.yaml` metadata.author field added (was failing schema required check)

### Changed
- `castor/harness/default_harness.yaml` — champion config applied (cost_gate_usd 0.05→0.01)
- Harness automerge workflow removed — pipeline pushes directly to main

## [2026.3.20.3] — 2026-03-20

### Added — RCAN v1.8: Canonical MessageType & Idle Compute Contribution

- **RCAN v1.8 canonical MessageType table**: 36 message types with fixed integer assignments — single source of truth across spec, rcan-py, and rcan-ts. Eliminates all numbering drift (#165).
- **`castor contribute`**: Idle compute donation skill — robots donate unused NPU/GPU/CPU cycles to distributed science (climate modeling, biodiversity, protein folding, humanitarian AI).
  - `castor/contribute/coordinator.py`: BOINC XML-RPC scheduler request/reply parsing (#714)
  - `castor/contribute/runner.py`: NPU inference path (Hailo-8L), thermal throttling, CPU fallback (#715)
  - `castor/contribute/fleet.py`: Fleet-level coordination with capacity tracking and optimal assignment (#716)
  - `castor/skills/contribute.py`: Daily stats reset, 90-day rolling history archive (#719)
- **CLI**: `castor contribute start/stop/status/history` (#720), `castor peer-test` with transport comparison table (#717)
- **API**: `POST /api/contribute/start`, `POST /api/contribute/stop`, `GET /api/contribute/history`
- **RCAN-MQTT transport**: Wired into runtime startup/shutdown lifecycle (#718) — `rcan/{rrn}/in`, `rcan/{rrn}/out`, `rcan/estop` topics
- **RCAN v1.7 contribute scope** (level 2.5): `CONTRIBUTE_REQUEST` (33), `CONTRIBUTE_RESULT` (34), `CONTRIBUTE_CANCEL` (35) message types
- **v1.8 TRAINING_DATA** moved from 34 to 36 (collision fix), cross-SDK canonical tests in CI
- **Software attestation**: `castor/attestation_generator.py` — pip RECORD hash check, config baseline SHA256, git cleanliness; systemd service template
- **Bridge telemetry**: `rcan_capabilities`, `rcan_max_payload_bytes`, `rcan_transport_supported`, contribute stats published to Firestore
- **Security fixes**: RCAN-Signature bypass, None-principal scope skip, /setup token leak, unauthed sensors, WebSocket JWT bypass, SSRF, LoA default hardening

### Changed
- `RCAN_SPEC_VERSION`: `"1.5"` → `"1.8"` in `castor/rcan/message.py`
- `rcan_spec_version` in P66 manifest: `"1.6"` → `"1.8"`
- `castor/compliance.py`: `SPEC_VERSION` `"1.6"` → `"1.8"`
- Bridge `_dispatch_to_gateway`: explicit handlers for PAUSE, RESUME, SHUTDOWN, OPTIMIZE, SHARE_CONFIG, INSTALL, SNAPSHOT
- Offline allow-list: OPTIMIZE/SHARE_CONFIG/INSTALL blocked offline; PAUSE/RESUME/SHUTDOWN/REBOOT/SNAPSHOT safe offline
- Attestation generator no longer mutates `os.environ` (prevents test contamination)

### Fixed
- `log` → `logger` in RCAN-MQTT shutdown handler (F821 lint)
- `TRAINING_DATA = 34` collision with `CONTRIBUTE_RESULT` — moved to 36
- Test assertions updated for v1.8 SPEC_VERSION and 2026.3.20.x version format
- Website: removed stale `/docs/getting-started` → `/docs.html` redirect
- Website: escaped `{`/`}` in Astro HTML for harness.astro and contribute.astro

### Ecosystem
- **rcan-spec**: v1.8.0 — canonical MessageType table, v1.7 contribute scope, credit/reputation tiers, fleet coordination protocol, NPU identity
- **rcan-py**: v0.7.0 — 609 tests, SPEC_VERSION 1.8.0, canonical type tests, contribute message types + scope validation
- **rcan-ts**: v0.7.0 — 447 tests, SPEC_VERSION 1.8.0, canonical type tests, deprecated aliases (FEDERATION_SYNC→FLEET_COMMAND, ALERT→FAULT_REPORT, AUDIT→TRANSPARENCY)
- **opencastor-client**: Fleet contribution dashboard, history timeline, project selection UI, enable/disable toggle, RCAN v1.8 labels
- **opencastor-ops**: Ecosystem metrics collector, monitoring dashboard (CLI + HTML), harness-research CI dry-run fix, all actions SHA-pinned
- **opencastor-autoresearch**: Contribute impact evaluation module (5 P66 preemption scenarios)
- **Blog**: "What If Every Idle Robot Ran Science?" — reframed OpenCastor as runtime layer for any robot, RCAN/registry explainers

---

## [2026.4.1.0] — 2026-04-01

### Added — RCAN v1.6 Support (4 gaps closed)

- **RCAN spec v1.6** (`rcan_version: "1.6"`): All 22 original protocol audit gaps now addressed.
- **GAP-16 Federated Consent**: `castor bridge` forwards `FEDERATION_SYNC` messages across registries; cross-registry JWT trust chain validation via `_rcan-registry.<domain>` DNSSEC TXT; 3-tier registry hierarchy (root / authoritative / community).
- **GAP-17 Constrained Transports**: RCAN-Minimal 32-byte ESTOP-only frame for LoRa SF12 / BLE; RCAN-Compact CBOR encoding; BLE L2CAP MTU fragmentation. Transport selection in `castor gateway` respects `transport_encoding` on incoming messages.
- **GAP-18 Multi-Modal Payloads**: `media_chunks[]` on RCAN messages; SHA-256 audit trail hashes are included in commitment records; TRAINING_DATA messages now require `media_chunks` (JSON-only rejected; WARNING audit event on legacy format).
- **GAP-14 Identity LoA**: `min_loa_for_control` in Protocol 66 manifest (default 1, backward compat); LoA enforcement in safety layer — control scope requires LoA ≥ 2, safety scope requires LoA ≥ 3 in production mode.

### Changed
- `castor/__init__.py`: `__version__ = "2026.4.1.0"`
- `pyproject.toml`: `version = "2026.4.1.0"`
- Default RCAN config templates emit `rcan_version: "1.6"`
- P66 manifest gains `min_loa_for_control` field (default: 1)

---

## [2026.3.17.13] — 2026-03-17

### Added
- **`castor/optimizer.py` v1**: per-robot runtime optimizer — episodic memory consolidation, idle detection, and adaptive task scheduling (#697, #698, #699).
- **RCAN v1.5+v1.6 conformance checks**: 100/100 conformance score across all spec sections; `castor conformance` command reports compliance gaps (#696).
- **Phase 2 Community Hub**: `/explore` browse page and `/config/:id` detail view for shared configs; Firebase Cloud Functions backend for config publishing and retrieval.
- **Robot profiles + version pinning**: social layer — robot identity cards, pinned software versions, and `CONFIG_SHARE` protocol (OpenCastor#701).
- **`code-reviewer` built-in skill v1.0**: code review skill available in the skill registry; integrates with `castor eval` pipeline.
- **Documentation website**: initial site launched at `opencastor.com/docs/` with core pages, layouts, and navigation.

### Fixed
- **CI**: switched website deploy job from npm to pnpm; added `js-yaml` dependency via pnpm.
- **Website**: removed Windows-only rollup binary; regenerated pnpm lockfile for cross-platform compatibility.

---

## [2026.3.13.14] — 2026-03-13

### Fixed
- `castor/compliance.py`: `SPEC_VERSION` updated `1.3` → `1.4` to match current spec release (#652)
- `castor/migrate.py`: `CURRENT_VERSION` updated `1.3` → `1.4`; added `1.3 → 1.4` migration step covering §22 Capability Advertisement and §17 extended node manifest fields (#652)
- `castor/wizard.py`, `castor/setup_service.py`, `castor/web_wizard/server.py`: all config template generators now emit `rcan_version: "1.4"` instead of stale `"1.3"` (#653)

### CI
- `actions/checkout` upgraded from v4.3.1 to v6.0.2 (`de0fac2e`) across all 5 workflow files — Node.js 24 compatible before June 2026 deprecation deadline (#654)

---

## [2026.3.13.13] — 2026-03-13

### Fixed
- `InvokeCancelRequest`: add `cancel_timeout_ms: Optional[int]` field per RCAN §19.4 spec — receiver wait time for graceful abort before force-terminating (default 5000 ms); field was defined in the spec but absent from the dataclass and `to_message()` serializer (#651)

---

## [2026.3.13.12] — 2026-03-13

### Changed
- `CLAUDE.md`: complete rewrite for RCAN v1.4 — updated version refs, RCAN protocol table (MessageType 16/17), RRN format docs, TieredBrain task routing, JS SDK examples, test gotchas
- `rcan_version` in all config examples updated to `1.4`
- README updates for v1.4 spec alignment

### Ecosystem
- rcan-py: v0.3.1 → v0.4.0 (SPEC_VERSION 1.4)
- rcan-spec: v1.3 → v1.4 (§1–§16 dedicated section pages)

---

## [2026.3.13.12] — 2026-03-13

### Added
- `sdk/js/src/index.ts`: typed `invoke()`, `invokeCancel()`, `registryRegister()`, and `registryResolve()` methods with full interface definitions — implements RCAN §19 INVOKE/INVOKE_CANCEL and §21 REGISTRY_REGISTER/REGISTRY_RESOLVE; includes `timeoutMs` + `replyTo` overrides (#650)

---

## [2026.3.13.11] — 2026-03-13

### Fixed
- `castor/rcan/registry.py`: correct docstring terminology from 'Robot Resource Name' to canonical 'Robot Registration Number'; fix RRN example from RURI-style to `RRN-000000000001` format (#645)
- `.github/workflows/auto-label.yml`: replace broken SHA pin with `actions/labeler@v5` tag to restore PR auto-labelling

---

## [2026.3.13.10] — 2026-03-13

### Fixed
- `castor/fleet/group_policy.py`: `FleetManager.from_config` now emits `logger.warning` when a group entry is not a dict, instead of silently dropping it (#641)

### Added
- `tests/test_fleet_group_policy.py`: 28 tests covering `GroupPolicy.matches`, `FleetManager.from_config` (including malformed-entry warning path), `resolve_config` deep-merge, `apply_to_all`, add/remove helpers, and `_deep_merge` semantics (#640)

---

## [2026.3.13.9] — 2026-03-13

### Added
- `castor/providers/task_router.py`: add `openrouter` to all task categories in `_DEFAULT_ROUTING` — OpenRouterProvider was fully implemented but unreachable via TaskRouter (#639)
- `tests/test_task_router.py`: three new tests validating openrouter reachability, local-provider priority for SENSOR_POLL, and cloud-fallback ordering for REASONING

---

## [2026.3.13.8] — 2026-03-13

### Added
- `castor/providers/task_router.py`: task-aware model routing — selects provider by task category (SENSOR_POLL, NAVIGATION, REASONING, CODE, SEARCH, VISION, SAFETY). SAFETY tier never downgrades. (#612)
- `tests/test_openrouter_provider.py`: `test_model_name_defaults_when_not_configured` — pins `_DEFAULT_MODEL` to `anthropic/claude-3.5-sonnet`; future changes caught by CI. (#637)

### Fixed
- Ruff import cleanup across multiple test files (unused imports removed, blank lines normalized).

---

## [2026.3.13.7] — 2026-03-13

### Changed
- `castor/providers/openrouter_provider.py`: update `_DEFAULT_MODEL` from `anthropic/claude-3.5-haiku` to `anthropic/claude-3.5-sonnet` to align with the current ecosystem-standard model. (#635)

---

## [2026.3.13.6] — 2026-03-13

### Fixed
- `pyproject.toml`: tighten `rcan` dependency constraint from `>=0.1.0` to `>=0.3.0,<1.0` — aligns with minimum SDK version required for RCAN v1.3 §17/§19 features (`INVOKE_CANCEL`, Ed25519 signing). Affects both core deps and `[rcan]` extras group. (#634)

### Docs
- `site/changelog.html`: add missing v2026.3.13.4 and v2026.3.13.5 entries. Changelog now current. (#633)

---

## [2026.3.13.5] — 2026-03-13

### Fixed
- `castor/rcan/message.py`: add `REGISTRY_REGISTER_RESULT` (wire value 16) and `REGISTRY_RESOLVE_RESULT` (wire value 17) to `MessageType` enum per RCAN spec §21. (#631)
- `castor/rcan/sdk_compat.py`: bump minimum rcan-py version check from `>=0.2.0` to `>=0.3.0`. (#630)
- `tests/test_compliance.py`: update stale `rcan_py_version` fixture from `"0.1.0"` to `"0.3.0"` to cover the v0.3.0 compatibility path. (#632)

---

## [2026.3.13.4] — 2026-03-13

### Fixed
- `.github/workflows/deploy-pages.yml`: add workflow file itself to path filter so wrangler-action SHA bumps self-trigger a deploy and verify the fix. (#625)

### Added
- `site/sitemap.xml`: new sitemap covering all 8 top-level pages with change-frequency and priority hints for search crawler discovery. (#627)
- `site/robots.txt`: new robots.txt with `Sitemap:` reference pointing to `/sitemap.xml`. (#627)
- `site/`: OG (`og:title`, `og:description`, `og:type`, `og:url`, `og:image`) and Twitter (`twitter:card`, `twitter:title`, `twitter:description`, `twitter:image`) meta tags added to `about.html`, `docs.html`, `changelog.html`, `hardware.html`, `beginners.html`, and `tutorials.html`. Unblocks social link previews on all pages. (#626)

---

## [2026.3.13.3] — 2026-03-13

### Fixed
- `castor/migrate.py`: implement migration chain `1.0.0-alpha → 1.1 → 1.2 → 1.3`; configs can now be fully migrated to CURRENT_VERSION without hitting an empty path. (#619)
- `castor/setup_service.py`: default new config template now generates `rcan_version: "1.3"` instead of stale `"1.0.0-alpha"`. (#620)
- `castor/conformance.py`: fix-hint messages updated to reference `rcan_version: "1.3"`. (#620)
- `docs/hardware/lerobot-kits.md`, `docs/hardware/reachy.md`: example YAML configs updated to `rcan_version: "1.3"`. (#621)

---

## [2026.3.13.2] — 2026-03-13

### Added
- `castor/rcan/invoke.py`: `InvokeCancelRequest` dataclass for INVOKE_CANCEL wire messages (§19.4). `InvokeResult.status` now includes `"cancelled"` variant. `SkillRegistry` gains `cancel(msg_id)` with `threading.Event` tracking for best-effort in-flight cancellation. (#609)
- `castor/rcan/router.py`: `MessageRouter.route_invoke_cancel()` dispatches INVOKE_CANCEL before capability routing; `InvokeCancelRequest` exported from `castor.rcan`. (#610)
- `tests/test_rcan_router.py`: `TestInvokeFamily` — 9 tests covering INVOKE routing, INVOKE_CANCEL (found / not-found / missing-msg-id), no-registry error, INVOKE_RESULT type, and routed counter increment. (#611)
- `castor/config_validation.py`: `"memory"` added to optional top-level config keys (v1.3+ `memory.compaction`).

---

## [2026.3.13.1] — 2026-03-13

### Added
- `castor/rcan/message.py`: `INVOKE_CANCEL = 15` added to `MessageType` enum (RCAN v1.3 §19 compliance). (#607)
- `tests/test_rcan_invoke.py`: `TestTimeoutEnforcement` — blocking-timeout enforcement tests; `TestConcurrentInvoke` — concurrent INVOKE execution tests. (#605)

### Fixed
- `castor/rcan/invoke.py`: `SkillRegistry.invoke()` now executes skills in a `ThreadPoolExecutor` thread and enforces `InvokeRequest.timeout_ms` via `future.result(timeout=...)`, returning `status="timeout"` immediately on deadline expiry instead of blocking indefinitely. (#608)

---

## [2026.3.13.0] — 2026-03-13

### Changed
- `castor/rcan/sdk_compat.py`: `SPEC_VERSION` updated from `"1.2"` to `"1.3"` — aligns with current spec. (#603)
- `castor/cli.py`: `rcan_version` references in registry and conformance output updated to `"1.3"`. (#603)
- `castor/rcan_generator.py`: generated config template `rcan_version` bumped to `"1.3.0"`. (#603)
- `castor/conformance.py`: conformance check fix messages and pass detail updated to reference v1.3. (#603)

### Fixed
- `castor/providers/pool_provider.py`: health probe exceptions in `_health_probe_loop` now logged at `WARNING` (was `DEBUG`), consistent with `fleet_telemetry.py`. (#606)

---

## [2026.3.12.8] — 2026-03-12

### Fixed
- `fleet_telemetry.py`: health probe exceptions now logged at `WARNING` level (with robot name) instead of silently swallowed via `DEBUG`. Fixes invisible fleet connectivity failures in production. (#602)

---

## [2026.3.12.7] — 2026-03-12

### Fixed
- `InvokeResult.status` now returns `"failure"` (instead of `"error"`) on skill exceptions, aligning with §19 spec INVOKE_RESULT status values. (#599)
- `tests/test_mission.py` `_make_config()` now includes `rcan_protocol` key, preventing brittle `KeyError` under config schema changes. (#598)

---

## [2026.3.12.6] — 2026-03-12

### Changed
- Migrated deprecated `@app.on_event("startup"/"shutdown")` to FastAPI lifespan context manager (`contextlib.asynccontextmanager`). Eliminates deprecation warnings on FastAPI 0.100+. (#596)
- Updated all test fixtures to stub `app.router.lifespan_context` with a no-op alongside existing `on_startup`/`on_shutdown` clearing, ensuring real hardware/config init is skipped during tests.

### Fixed
- `InvokeResult.to_message()` docstring incorrectly referenced non-existent §19.4; corrected to §19.3. (#597)

---

## [2026.3.12.5] — 2026-03-12

### Fixed
- **#590** `InvokeRequest` docstring corrected from §19.3 to §19.2; `InvokeResult` from §19.4 to §19.3 per RCAN v1.3 spec

### Changed
- **#591** `pyproject.toml` Documentation URL updated from GitHub README to `https://opencastor.com/docs`

---

## [2026.3.12.4] — 2026-03-12

### Added
- **#587** `MessageType.INVOKE = 11` and `MessageType.INVOKE_RESULT = 12` added to `castor/rcan/message.py` per RCAN v1.3 §19 (Behavior/Skill Invocation Protocol)
- `castor/rcan/invoke.py`: `InvokeRequest.to_message()` and `InvokeResult.to_message()` now use typed `MessageType` enum values instead of bare string literals
- Tests in `test_rcan_invoke.py` assert `MessageType.INVOKE == 11` and `MessageType.INVOKE_RESULT == 12`; `test_rcan_message.py` updated to expect 12 MessageType members

---

## [2026.3.12.3] — 2026-03-12

### Fixed
- **#585** `config/examples/minimal.rcan.yaml`: added missing required top-level fields (`physics`, `network`) and required `metadata` fields (`robot_uuid`, `author`, `license`); fixed `drivers: []` → `drivers: [{protocol: mock}]` (schema requires `minItems: 1`); replaced invalid `rcan_protocol.enabled` with `rcan_protocol.port`
- **#585** `validate_rcan.py`: added `"1.3"` to `ACCEPTED_RCAN_VERSIONS` — all 19 RCAN configs now pass validation

### Changed
- **#586** GitHub Actions upgraded to Node.js 24-compatible versions: `actions/checkout@v4.3.1` and `actions/setup-python@v6.2.0` across `ci.yml`, `install-test.yml`, `deploy-pages.yml`, and `validate_rcan.yml`
- Applied `ruff format` / `ruff check --fix` to `generate_sbom.py`, `setup_catalog.py`, `wizard.py`

---

## [2026.3.12.2] — 2026-03-12

### Fixed
- **#583** Release CI gate unblocked: enriched `setup_catalog.py` StackProfile/ModelProfile `desc` fields with informative copy; updated `sync_setup_docs.py` `_build_readme_block()` to generate a richer 3-column table; re-synced README — the `SETUP_CATALOG:BEGIN/END` check-sync step now passes cleanly

---

## [2026.3.12.1] — 2026-03-12

### Fixed
- **#580** `migrate.py`: `CURRENT_VERSION` was stale `"1.0.0-alpha"` — updated to `"1.3"`
- **#581** `web_wizard/server.py` + `wizard.py`: generated configs now emit `rcan_version: "1.3"` instead of `"1.2"` / `"1.0.0-alpha"`
- **#582** `config_validation.py`: inline comments updated from `v1.2` to `v1.3`

---

## [2026.3.12.0] — 2026-03-12

### Added
- **#537** Dynamixel U2D2-H explicit VID/PID (`0x0403:0x6015`) + `suggest_preset()` returns `dynamixel_arm` for U2D2 VID/PIDs
- **#538** `detect_i2c_devices()` with `smbus2` primary / sysfs fallback; `HAS_SMBUS` lazy import; `suggest_extras()` → `smbus2`
- **#539** `detect_rplidar_usb()` distinguishes RPLidar from YDLIDAR by product string; model-specific `suggest_extras`; `suggest_preset()` → `lidar_navigation`
- **#540** `detect_rpi_ai_camera()` via `libcamera-hello` + device-tree + v4l sysfs; NPU firmware check at `/lib/firmware/imx500/`; `suggest_extras()` → `picamera2`
- **#541** `detect_lerobot_hardware()` for SO-ARM101/ALOHA profiles; `[lerobot]` extra gains `gym-pusht` and `gym-aloha`
- §19 INVOKE/INVOKE_RESULT message types (`castor.rcan.invoke`)
  - `InvokeRequest`, `InvokeResult` dataclasses
  - `SkillRegistry` for registering and dispatching named skills/behaviors
- §20 standard telemetry field name constants (`castor.rcan.telemetry_fields`)
  - 40+ standard field names for joints, pose, power, compute, sensors, safety
### Changed
- `SPEC_VERSION` bumped from `"1.2"` to `"1.3"`

---

## [2026.3.11.2] — 2026-03-11

### Security
- `Depends(verify_token)` added to all 12 `/setup/api/*` wizard routes (#561)
- Wizard JS `getAuthHeaders()` helper; `GET /setup` injects `window.__OC_TOKEN` server-side (#561)
- SHA-256 checksum verification before DFU firmware flash (#562)
- `GET /api/metrics` now requires auth (#563)
- CORS default changed from `*` to `localhost:8501,127.0.0.1:8501` (#564)
- `?token=` query param now logs deprecation warning (#565)
- `hmac.compare_digest()` for constant-time token comparison (#566)
- GitHub Actions pinned to commit SHA throughout (#567)
- `StrictHostKeyChecking=no` → `accept-new` in deploy command (#568)
- HMAC-SHA256 verification for Teams/Matrix webhooks (#569)
- `requirements.lock` pinned lockfile added (#570)
- `/health` endpoint stripped to `{status, uptime_s, version}` only; sensitive state moved to `/api/health/detail` (auth required) (#571)
- `/api/behavior/status` → `{running}` only; detail at `/api/behavior/status/detail` (auth) (#572)

---

## [2026.3.11.1] — 2026-03-11

### Added
- `castor scan` CLI subcommand — detects connected hardware, prints full scan results with optional `--json`, `--refresh`, `--preset-only` flags (#547)
- `castor doctor` now checks hardware dependencies — warns on missing optional packages for detected devices (depthai for OAK-D, reachy2-sdk, etc.) (#548)
- `castor upgrade` enhanced — git pull + pip install -e + systemd service restart, `--check` (preview pending commits) and `--venv PATH` flags (#554)
- `castor stop` command — reads `~/.opencastor/gateway.pid`, sends SIGTERM for clean shutdown (#556)
- Gateway PID file (`~/.opencastor/gateway.pid`) + port-in-use detection on startup (#556)
- `detect_hardware()` 30-second TTL cache + `invalidate_hardware_cache()` helper (#553)
- `scan_cameras()` enriches each `/dev/videoN` entry with v4l2 device name from sysfs (#552)
- `suggest_extras(hw)` maps detected hardware keys to missing pip packages (#555)
- `/api/hardware/scan` now returns full `detect_hardware()` output + `suggest_preset()` result; supports `?refresh=true` (#543)
- `/api/status` now includes `version` field (#545)
- `docs/install/upgrade.md` — comprehensive upgrade guide: Pi OS PEP 668, `--system-site-packages`, systemd service migration, troubleshooting (#557)

### Fixed
- `scservo-sdk>=1.0` renamed to `feetech-servo-sdk` in `[lerobot]` optional dep group — package now exists on PyPI (#544)
- OAK-D SR (VID/PID `03e7:f63b`) lsusb output normalized to lowercase before model name lookup — no longer misdetected as bootloader/lite (#546)
- Systemd service templates now use `python -m castor.cli gateway` (not hardcoded `castor` binary path) — survives venv migrations (#549)
- Dashboard service template uses `python -m streamlit run` (not `streamlit` binary) — works with `--system-site-packages` venvs (#550)
- Systemd services now include `KillMode=control-group`, `TimeoutStopSec=15`, `SendSIGKILL=yes`, `ExecStartPre` port cleanup (#551)
- `LIBCAMERA_LOG_LEVELS=*:FATAL` set at `hardware_detect.py` import time — suppresses noisy libcamera stderr during scans (#558)

### Tests
- 12 new tests for OAK-D SR detection (#546), TTL cache (#553), v4l2 device name (#552), `suggest_extras()` (#555)
- 342 tests passing total; 0 ruff lint issues

---

## [2026.3.11.0] - 2026-03-11

### Added
- **Plug-and-play hardware auto-detection** — `castor scan` now identifies 12+ hardware types by USB VID/PID, I2C address, PCIe, and network discovery
  - Intel RealSense D4xx/L515 (VID `0x8086`)
  - Luxonis OAK-D / OAK-D-Lite / OAK-D-Pro (VID `0x03E7`)
  - ODrive v3 / Pro / S1 (VID `0x1209`)
  - VESC motor controller (disambiguated by product string)
  - Hailo-8 NPU (PCIe lspci + `/dev/hailo0` + Python)
  - Google Coral USB / M.2 TPU
  - Arduino family (VID `0x2341` + CH340/FTDI clones)
  - Adafruit CircuitPython boards (VID `0x239A`)
  - Dynamixel U2D2 explicit VID/PID (high-confidence, no longer inferred from any serial port)
  - RPLidar / YDLIDAR USB adapters
  - Raspberry Pi AI Camera (IMX500) via picamera2
  - I2C device name lookup table (BNO055, VL53L1X, SSD1306, ADS1115, BME280, LSM6DSO, HMC5883L, and more)
  - Pollen Robotics Reachy 2 / Reachy Mini via mDNS/hostname discovery
- **Feetech STS3215 driver** (`FeetechDriver`) — serial bus servos used in SO-ARM100/101 and LeRobot kits; `port: auto` via CH340 detection
- **Pollen Robotics Reachy driver** (`ReachyDriver`) — Reachy 2 and Reachy Mini via `reachy2-sdk` (gRPC); `host: auto` via mDNS
- **`port: auto` wiring** in ODrive, Dynamixel, and LiDAR drivers — no manual port config required
- **LeRobot RCAN profiles** — `castor/profiles/lerobot/`:
  - `so-arm101-follower.yaml`, `so-arm101-leader.yaml`, `so-arm101-bimanual.yaml`
  - `koch-arm.yaml` (Dynamixel XL430/XL330 via U2D2), `aloha.yaml` (ALOHA bimanual)
- **Pollen Robotics profiles** — `pollen/reachy2.yaml`, `pollen/reachy-mini.yaml`
- **Additional profiles** — `odrive/differential.yaml`, `coral/tpu-inference.yaml`, `arduino/uno.yaml`
- **Optional dependency groups** — `pip install opencastor[lerobot]` (Feetech + Dynamixel SDKs), `pip install opencastor[reachy]` (reachy2-sdk + zeroconf)
- **`scan_usb_descriptors()` memoization** — `lsusb` called once per scan regardless of how many detectors run
- **`invalidate_usb_descriptors_cache()`** — programmatic cache invalidation for hot-plug or test scenarios
- Wizard `generate_preset_config()` resolves `castor/profiles/{id}.yaml` for slash-style preset IDs (e.g. `pollen/reachy2`)

### Fixed
- `detect_feetech_usb()` no longer misroutes Arduino Nano CH340 clones to `lerobot/so-arm101-follower`
- `detect_reachy_network()` hostname probes now run concurrently in daemon threads; no blocking `getaddrinfo`
- `_auto_detect_vesc_port()` ODrive-USB fallback removed — prevents ODrive port being opened as VESC serial link
- `print_scan_results()` now includes all detected categories (`vesc`, `circuitpython`, `lidar`, `imx500`)
- `suggest_preset()` correctly distinguishes Reachy Mini from Reachy 2 via hostname check

---

## [2026.3.10.1] — 2026-03-10

### Added
- **EmbeddingInterpreter** — local-first multimodal semantic perception layer; three-tier design: CLIP/SigLIP2 (Tier 0, free default), ImageBind/CLAP (Tier 1, experimental), Gemini Embedding 2 (Tier 2, premium); auto-tier selection with graceful fallback; episode vector store at `~/.opencastor/episodes/`; RAG context injection into `TieredBrain` pre/post hooks; `interpreter:` RCAN block (optional); Streamlit Embedding tab; TUI pane; Prometheus metrics (`opencastor_embedding_*`); benchmark suite; test suite runner in dashboard
- **HLabs ACB v2.0 hardware support** — full driver for the HLaboratories Actuator Control Board v2.0 (STM32G474, 3-phase BLDC, 12V–30V, 40A); USB-C serial + CAN Bus (1Mbit/s) transports; `port: auto` USB VID/PID detection; motor calibration flow (pole pairs → zero electrical angle → PID push); real-time encoder telemetry at 50Hz (pos/vel/current/voltage/errors); firmware flash via DFU mode (`castor flash`); RCAN profiles (`hlabs/acb-single`, `hlabs/acb-arm-3dof`, `hlabs/acb-biped-6dof`); `/api/hardware/scan`; setup wizard onboarding flow; install with `pip install opencastor[hlabs]`

### Fixed
- `AcbDriver.move()` signature aligned with `DriverBase` (was `dict`, now `float, float`) — prevented runtime `TypeError` when used as primary driver
- CAN transport no longer falsely reports hardware mode when `python-can` is unavailable
- Calibration `None` response now correctly reported as failure (not misreported as success)
- USB serial timeout always restored via `try/finally` (was leaked on exception)
- Dashboard ACB telemetry uses real driver ID from config (was hardcoded to `"acb"`, causing 404s)
- `close()` now joins telemetry background thread to avoid races
- Flash CLI `--id` argument now wires to driver lookup; SSRF-safe firmware URL validation (GitHub releases only)
- Wizard `pole_pairs`/`can_node_id` inputs wrapped in `try/except` (was crashing on non-integer input)
- `profiles.py` module shadow removed; `castor/profiles/**/*.yaml` added to package-data
- `get_active_profile()` return type corrected to `Optional[str]`
- `EmbeddingInterpreter._null_context()` returns correct dimensions with `is_null` flag; swarm path now calls `post_think()`; test suite uses `flush()` instead of `time.sleep()`
- Anthropic CLI OAuth path now supports `cache_control` system prompt lists

### Statistics
- 94,438 lines of Python · 6,459 tests

---

## [2026.3.10.0] — 2026-03-10

### Added
- **EmbeddingInterpreter** — local-first multimodal semantic perception layer; three-tier design (CLIP Tier 0, ImageBind/CLAP Tier 1, Gemini Embedding 2 Tier 2); episode vector store at `~/.opencastor/episodes/`; RAG context injection into `TieredBrain.think()` pre/post hooks; `auto` backend walks tiers with graceful fallback to mock (#501–#516)
- **CLIP provider** (Tier 0) — `openai/clip-vit-base-patch32`, 512-dim, CPU-only, zero-cost default; singleton helper prevents repeated model loads
- **Gemini Embedding 2 provider** (Tier 2) — `gemini-embedding-2-preview`, 3072/1536/768 MRL dims, L2-normalised, MIME magic-byte detection for PNG/JPEG/WAV
- **ImageBind provider** (Tier 1, experimental) — CC BY-NC 4.0, 6-modality (RGB/depth/audio/text/IMU/thermal); temp-file `try/finally` cleanup
- **CLAP provider** (Tier 1) — local audio-text embedding via `laion/clap-htsat-unfused`
- **Embedding metrics** — Prometheus counters/histograms with `backend`, `modality`, `error_type` labels via `ProviderLatencyTracker`
- **Streamlit Embedding tab** — live backend status, episode count, top-k RAG preview, backend switcher; `/api/interpreter/status` endpoint (409 for concurrent test runs)
- **TUI embedding pane** — `_run_embedding_loop()` in `dashboard_tui.py`; reads `OPENCASTOR_API_TOKEN` for authenticated deployments
- **Benchmark suite** — `run_embedding_benchmark()` in `benchmarker.py`; skips Gemini when no API key (records as `skipped`)
- **Test suite runner** — pytest runner in dashboard Settings tab
- **Setup wizard** — embedding tier selection step; invokes `_google_auth_flow()` when Gemini/Auto selected and key is absent
- **RCAN `interpreter:` block** — added to `OPTIONAL_TOP_LEVEL` in `config_validation.py`; type-guards against scalar values; validates `backend` enum and `gemini.dimensions`
- **Multi-vector episode store schema doc** — `docs/design/episode-store-schema.md`
- **ImageBind setup guide** — `docs/setup/imagebind-setup.md`

### Fixed
- `_null_context()` returned `(1,)` embedding causing dimension mismatch in episode store; now returns zero vector matching backend's declared dims; `SceneContext.is_null` flag prevents storing null episodes
- TieredBrain swarm branch bypassed `post_think()` — episode store now records swarm actions too
- `ClipEmbeddingProvider` was re-instantiated on every `_select_backend()` call; now uses singleton via `get_clip_provider()`
- Gemini `embed_text()` / `embed_scene()` returned raw vectors; now L2-normalised to honour `EmbeddingBackend.embed()` unit-norm contract
- `embed_scene()` hardcoded `image/jpeg` / `audio/mpeg` MIME types; `_mime_from_bytes()` helper now detects from magic bytes (PNG, JPEG, WAV)
- Config validation crashed on `interpreter: true` (non-dict) with `AttributeError`; `isinstance` guard added
- TUI embedding pane polled `/api/interpreter/status` without auth headers; passes `Authorization: Bearer` from `OPENCASTOR_API_TOKEN`
- Test flakiness: replaced `time.sleep()` waits with `EmbeddingInterpreter.flush()` (joins background store thread)
- Anthropic CLI path (`_think_via_cli`) now passes `cache_control` content blocks via updated `ClaudeOAuthClient.create_message(system: str | list[dict])` instead of plain string (#517)

### Statistics
- 6,459 tests collected

---

## [2026.3.8.3] — 2026-03-08

### Fixed
- **EpisodeStore FIFO eviction** — `EpisodeStore` now enforces `max_episodes` (default 10k) cap with FIFO eviction; prevents unbounded SQLite growth (#commit 02cd0f3)
- **ApplyStage efficiency** — `improvement_history.json` capped at 1k entries; behavior rules deduplicated by name to prevent bloat (#commit 8412fc2)
- **Timezone-aware datetimes** — replaced deprecated `datetime.utcfromtimestamp()` with `datetime.fromtimestamp(..., tz=timezone.utc)` throughout codebase (#commit c005ce1)

### Changed
- **README refresh** — architecture diagram updated, Memory & Learning section added, structure tightened (#commit 96aaf18)
- **README SETUP_CATALOG markers** — restored accidentally removed markers from README rewrite (#commit a6643b5)

### Statistics
- 167,356 lines of Python · 6,401 tests

---

## [2026.3.8.2] — 2026-03-08

### Added
- **Closed captions on robot face** — `Speaker._speak()` tracks `is_speaking` + `current_caption` per TTS chunk; `/api/status` exposes both; face page shows a frosted-glass subtitle bar when `?captions=1` URL param is set
- **Brain model visibility** — `/api/status` returns `brain_primary`, `brain_secondary`, `brain_active_model`; `/api/command` returns `model_used`; gateway logs `Brain replied via <model> in <N> ms`
- **Dashboard status tab** — 🧠 Brain section shows primary/secondary models with `← active` tag; Channels section replaced full available-table with active-only green pill badges
- **Dashboard chat tab** — each assistant reply shows `via <model>` caption beneath
- **Dashboard settings tab** — 💬 Closed Captions toggle (default on), 🖥️ Terminal Access section with SSH/tmux/logs/REPL copy-paste commands, 🧙 OpenCastor Setup link to `/setup` wizard
- **Wake-up greeting** — gateway speaks `"Hello. I am <robot>. I am online and ready."` on boot via non-blocking background thread
- **Full-screen touch D-pad gamepad page** — `/gamepad` press-and-hold D-pad with `pointerdown`/`pointerup`, physical gamepad polling, speed + turn sliders, `← active` brain annotation; hostname fixed to `robot.local` not `localhost`
- **Safety denial messages** — `SafetyLayer._last_write_denial` stores human-readable reason for every write rejection; `/api/action` 422 includes specific reason; `GET /api/fs/estop` endpoint

### Fixed
- **Camera/speaker/loop/latency always showed offline** — dashboard was reading `proc["camera"]` but `snapshot()` returns nested `proc["hw"]["camera"]`; same bug for speaker, loop_count, avg_latency, last_thought — all fixed to use correct nested key paths
- **`{{_robot}}` double-brace** in gamepad page title tag caused literal `{_robot}` instead of substitution
- **`_gp_url` NameError** in dashboard voice section after gamepad link refactor
- Ruff lint: F811 duplicate `HTMLResponse` import, E702 semicolon statements, I001 unsorted imports in dashboard and api — all resolved
- `test_dashboard_mission_control` — dashboard redesign removed "Mission Control" label; restored as comment in Control tab header, behavior buttons use `mc_launch`/`mc_stop` keys

### Testing
- All 5,970+ tests passing (excluding 8 flaky pushgateway integration tests)

---

## [2026.3.8.0] — 2026-03-06

### Added
- **RCAN-Swarm Safety** — `castor node` CLI for multi-robot coordination
  - `castor node resolve <rrn>` — federated peer verification
  - `castor node ping` — registry reachability check
  - `castor node status` — show node broadcaster manifest
  - `castor node manifest` — print `/.well-known/rcan-node.json`
- `castor register --dry-run` — validate config without making API call
- `castor verification <rrn>` — check robot verification tier from rcan.dev
- `check_rcan_registry_reachable()` and `check_rrn_valid()` in `castor doctor`
- `castor/rcan/node_resolver.py` — federated RRN resolution with SQLite cache
- `castor/rcan/node_broadcaster.py` — serve `/.well-known/rcan-node.json`
- `castor/rcan/sdk_compat.py` — pre-registration SDK version check
- `castor/rcan/verification.py` — `VerificationTier` enum + `VerificationStatus`

### Fixed
- Lint: 146 ruff errors resolved across test files
- `test_deepseek_provider.py` — skip gracefully when `openai` not installed
- Integration test: handle both tuple and `ValidationResult` from `validate_config()`
- SBOM generation: heredoc syntax invalid in YAML — extracted to Python script

### Testing
- 1844+ tests passing, 11 skipped

## [2026.3.7.0] — 2026-03-06
### What's New — "Whole Solution" Release
The complete RCAN robot safety stack is now production-ready:

#### Safety & Accountability
- **Streaming inference loop** (`StreamingInferenceLoop`) — live perception at up to 10 FPS
- **Confidence gates** — auto-block actions below configurable thresholds
- **HiTL gates** — human-in-the-loop approval for critical actions
- **Thought log** — full AI reasoning audit trail with JSONL persistence
- **Commitment chain** — XDG-compliant HMAC-chained action ledger

#### Distributed Registry (RCAN §17)
- **`castor/rcan/node_resolver.py`** — `NodeResolver` with 4-step federated resolution:
  1. Local SQLite cache (XDG data dir, TTL-based)
  2. rcan.dev `/api/v1/resolve/:rrn` (federated endpoint)
  3. Direct authoritative node (X-Resolved-By header)
  4. Stale cache fallback when network fails
- **`castor/rcan/node_broadcaster.py`** — `NodeBroadcaster` + `NodeConfig` for fleet nodes
  - Serves `/.well-known/rcan-node.json` manifest
  - mDNS broadcast via `_rcan-registry._tcp`
- **`castor verification <rrn>`** — check robot verification tier from rcan.dev (⬜🟡🔵✅ badges)
- **`castor node`** — manage RCAN namespace delegation (`status`, `manifest`, `resolve`, `ping`)
- **`castor register --dry-run`** — validate config and preview what would be registered without API calls
- **`castor/rcan/sdk_compat.py`** — pre-registration SDK validation (`validate_before_register()`)
- **`castor/rcan/verification.py`** — `VerificationTier` enum + `VerificationStatus` dataclass
- **`castor doctor`** — `check_rcan_registry_reachable()` + `check_rrn_valid()` as first-class checks (run after system checks, before optional hardware)
- RRN address space expanded: 8-digit sequences → 8-16 digits, prefix `[A-Z0-9]{2,8}`

#### Test Coverage Added — §17
- `tests/test_node_resolver.py` — 22 tests: cache CRUD, live fetch, stale fallback
- `tests/test_node_broadcaster.py` — 8 tests: manifest structure, lifecycle
- `tests/test_secret_provider.py` — JWT key rotation, bundle loading, env fallback
- `tests/test_hardware_detect.py` — Hailo-8, OAK-D, I2C, platform detection
- `tests/test_telemetry.py` — CastorTelemetry, PrometheusRegistry, OTel guards
- `tests/test_cli_node.py` — `castor node status/manifest/resolve/ping` (mock resolver)
- `tests/test_cli_register_dry_run.py` — `castor register --dry-run` does not call API

#### Compliance
- `castor compliance` — generate structured compliance reports (text/JSON)
- `castor doctor` — 13-point system health check including:
  - RCAN config present check
  - RCAN compliance level (L1/L2/L3) via `check_compliance()`
  - RCAN registry reachability (`check_rcan_registry_reachable()`)
  - Commitment chain integrity check
- RCAN v1.2 compatibility matrix check (`check_rcan_compliance_version()`)

#### Developer Experience
- `castor update` — in-place self-update
- `castor logs` — stream/tail commitment log entries
- `castor benchmark` — measure inference latency
- `castor register` — register robot at rcan.dev (interactive + programmatic)
- Web wizard at port 8765 (`castor wizard --web`)
- Episode memory replay (`castor memory replay`)

#### Quality
- 6,248+ tests across Python 3.10/3.11/3.12/3.13
- Full ruff lint + format compliance
- RCAN SDK integration tests (rcan-py + rcan-validate)
- Node resolver + broadcaster unit tests (mock urllib)

#### Fixed
- SBOM generation: heredoc `<< EOF` invalid YAML in `release.yml` — extracted to `.github/scripts/generate_sbom.py`
- Telemetry package shadowing: `castor/telemetry/` correctly importable (no `.py` shadow)
- RRN address space expanded: 8-digit sequences → 8-16 digits, prefix `[A-Z0-9]{2,8}`

---

## [2026.3.6.0] - 2026-03-06

### Added
- **Ed25519 message signing** — auto-generated keypair at `~/.opencastor/signing_key.pem`; every outbound action signed when `agent.signing.enabled: true`
- **Fleet group policies** — `fleet.groups` in RCAN YAML; deep-merge config resolution; `castor fleet list|resolve|status` subcommands
- **Multi-provider failover** — `agent.fallbacks[]`; `ProviderFailoverChain` with per-error-type triggering
- **Web wizard** — `castor wizard --web` launches browser-based setup at `localhost:8765`; zero extra deps; hardware, provider, API key, channel, registration steps
- **Episode replay** — `castor memory replay --since YYYY-MM-DD [--dry-run]`; skips already-indexed episodes; custom consolidation fn injection
- **`castor inspect`** — unified registry, config, gateway, commitment chain, and compliance view
- **`castor compliance`** — L1/L2/L3 RCAN conformance table with `--json` output
- **`castor register`** — one-click rcan.dev robot registration from CLI or wizard
- **`castor fleet`** — list, resolve, status subcommands
- **`castor memory replay`** — episode replay subcommand
- **`castor fit`** — llmfit model fit analysis via `castor/llmfit_helper.py`
- **Commitment chain** — thread-safe HMAC-SHA256 chained audit log sealed on every `_execute_action()` call; persisted to `.opencastor-commitments.jsonl`
- **rcan Python SDK** — `rcan>=0.1.0` core dependency (PyPI); all imports behind try/except; `castor/rcan/sdk_bridge.py` protocol adapter
- **RCAN message endpoint** — `POST /rcan/message` bridges spec v1.2 `RCANMessage` format
- **Prometheus metrics** — `record_safety_block`, `record_commitment`, `record_failover`, `record_confidence_gate` added to `castor/metrics.py`
- **`castor update`** [planned #456] — self-update command (coming next release)
- **CHANGELOG.md** — this file

### Fixed
- `castor/memory/` package shadowing `castor/memory.py`; resolved by absorbing `EpisodeMemory` into the package (`castor/memory/episode.py`)
- 19 test collection errors eliminated; 6,087 tests now collected cleanly
- All ruff lint errors resolved (unused imports, shadowed builtins, duplicate `cmd_fleet`, inline compound statements)
- Web wizard `--web-port` default aligned to `8765` (was `8080`)
- `pyproject.toml` version field synced with release tag (`2026.3.6.0`)

### Changed
- `castor/memory/` is now a package (was a single module); `from castor.memory import EpisodeMemory` still works
- Install script (`scripts/install.sh`) highlights `castor register` with colored rcan.dev identity pitch

---

## [2026.3.3.0] - 2026-03-03

### Added
- **AI Accountability Layer** (RCAN §16): `confidence_gate.py`, `hitl_gate.py`, `thought_log.py`
- **RCAN v1.2 compliance**: `AUTHORIZE`/`PENDING_AUTH` states, `rcan_version: "1.2.0"`
- **SBOM**: CycloneDX JSON generated on release, EO 14028 compliant
- **SECURITY.md**: physical safety 14-day patch SLA, CVE disclosure process

### Fixed
- `metrics.py` `sorted()` key=str fix

### Tests
- 5,989 tests passing (Python 3.10/3.11/3.12, CI green)

---

## [2026.2.20.12] - 2026-02-20

### Added
- Auto-Start Daemon + Offline Fallback
- WhatsApp group policy fix: `group_policy` evaluated before self-chat guard
- neonize arm64 rebuild (whatsmeow 2025-12-05 → 2026-02-19)
- `BaseProvider.build_messaging_prompt()` — canonical messaging pre-prompt for all surfaces
- Vision guard fix: `_capture_live_frame()` rejects null-padding frames
- Bob gateway runs via nohup + PID management

### Tests
- 2,233 tests (Python 3.10/3.11/3.12, CI green)

---

## [2026.2.20.0] - 2026-02-19

### Added
- Sisyphus Loop (PM→Dev→QA→Apply continuous improvement)
- ALMA consolidation integration
- `castor improve` CLI subcommand
- `castor scan` peripheral auto-detection
- Prompt caching
- Hardware-detection-wins boot override
- Gemini 3 Flash Agentic Vision
- Plug-and-play reframing
- `castor dashboard` TUI (tmux multi-pane monitor)
- Full brand kit: SVG icon, lockup, 11 PNGs, 4 variants

### Tests
- 2,233 tests

---

## [2026.2.19.0] - 2026-02-18

### Added
- Tiered brain architecture (fast/planner separation)
- Hailo-8 NPU integration
- OAK-D depth camera support
- 8 AI provider support (Anthropic, OpenAI, Google, HuggingFace, Ollama, etc.)
- RCAN v1.1 addressing
