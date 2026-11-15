# Verification

This document describes repeatable checks and their evidence boundaries. Generated
reports belong under `.artifacts/` and are not repository content. A passing unit
suite is not a guarantee that every Windows application, UIA provider, graphics
backend, remote session or game consumes input correctly.

## Automated checks

From the repository root with CPython 3.13 and uv:

```powershell
uv sync --python 3.13 --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run python scripts/smoke_stdio.py
uv run python scripts/verify_feedback.py
uv run python scripts/verify_pyav.py
uv run python scripts/verify_recording.py
uv run python scripts/verify_playback.py
uv lock --check --offline
uv build
```

Use `--extra wgc` when explicitly evaluating the optional capture dependency.
If an installed/development server holds the environment's executable open, sync
when it is safe to disconnect, then use `uv run --no-sync` for checks. Do not kill
unrelated applications just to release a package-installation lock.

| Evidence | Coverage | Does not establish |
| --- | --- | --- |
| Unit/regression tests | Pure validation, identity changes, refusal, budgets, cancellation, cleanup and injected backend failures | Arbitrary target application compatibility |
| Real stdio smoke | Actual entrypoint, initialization guidance, seven schemas, status and protocol framing | Desktop input effects |
| Feedback round-trip | Exact internal identities, public decimal strings/null, matching text/structured JSON and JavaScript fidelity | Provider identity correctness on every desktop |
| Synthetic PyAV checks | Production encoding/decoding, frame order, odd-size padding, montage/PNG export and failure handling | Real game capture or temporal input/frame alignment |
| Wheel/source build | Distributable package contents and license files | The code loaded by an already-running server |

Tool-definition tests read the published schema and initialization response, check
English-only guidance without restricting user/application text, validate complete
UIA/native/message examples without effects, and protect precise parameter bounds.
Guidance size budgets are 1100 characters for initialization, under 1600 per tool,
7000 across tool descriptions and 30000 for initialization plus all descriptions.
These are character limits, not a tokenizer estimate or proof of model compliance.

## Owned Windows integration

Run one focused integration script at a time on a stable desktop:

```powershell
uv run python scripts/verify_windows.py
uv run python scripts/verify_hosted_uia.py
uv run python scripts/verify_background.py
uv run python scripts/verify_window_capture.py --backend printwindow
```

- `verify_windows.py` launches a standard Win32 fixture and checks UIA SetValue,
  Invoke, Toggle, refusal, tokens, waits and bound state with independent native
  readback. It does not inject physical keyboard/mouse input.
- `verify_hosted_uia.py` creates an owned host and an Edit control in a second
  process. It checks membership, state-token operation and independent WM_GETTEXT
  readback without treating PID equality as universal UIA membership.
- `verify_background.py` uses owned nonactivating windows with Edit/Button and
  message counters. Expected app state, exact text ordering, recipient identity,
  foreground, cursor and child cleanup are observed independently of submission
  receipts. It does not use focus or physical-input fallback to make a test pass.
- `verify_window_capture.py` checks a requested backend and ROI on an owned fixture.
  Add `--extra wgc` and select `--backend wgc` for a separate optional capability
  check. A failed WGC check is not converted to success by a different backend.

Record the exact command, exit status, check results and fixture cleanup. Real
cursor/foreground interference can invalidate a no-side-effect experiment even
when functional readback succeeded. Preserve a failed/partial report; do not
restore the user's pointer, automatically replay input or label the run passed.
Unavailable UIA focus/selection remains unavailable: native selection readback is
not proof that UIA TextPattern supplied it. Unknown capture-coordinate transforms
must not be guessed from rectangle size or DPI.

## Release and installation verification

1. Freeze source and reconcile all changes before the final automated gate.
2. Build from the validated tree; compare packaged modules and required licenses.
3. Back up the current installation and client configuration before replacement.
4. Install a non-editable wheel into the isolated tool environment. From its own
   interpreter, disable user-site/source-path overrides and verify import origin,
   version, module hashes, initialization instructions and tool definitions.
5. Query the reconnected server's `system.status`: package version, instance facts,
   strict UIA default and disabled shell/process-control gates must be observed.
   Restore unrelated configuration and output paths unchanged.

Installed-file hashes prove disk provenance, not what an old resident process
loaded. Runtime build/revision remain null unless the build actually embeds them.
Code changes after a check invalidate that check for the modified scope. Reports
should distinguish source tests, installed stdio, real fixtures and user apps.

## Known boundaries

- `invoked` and accepted-event counts are not application completion evidence.
- A timed-out write may have acted; cancellation acceptance is not release proof.
- Combined UIA/image state is bound but non-atomic. Screenshots can be occluded,
  and timestamps do not prove strict game-frame/action pairing.
- A provider may change focus independently; no client-side policy can promise
  every provider is side-effect-free.
- Cross-process UIA requires a reliable ancestry/native-anchor/lifetime proof.
  Anchor-less or inaccessible provider topologies refuse rather than bypass it.
- WGC, UIPI/elevation, mixed-DPI desktops and remote-control environments require
  their own checks. Failure on one host must remain an explicit failure.
- IME/layout/modifier observations are partial, read-only and non-atomic. They do
  not prove event consumption or justify unrequested input-language switching.
- Synthetic video does not establish real-game MP4 recording. Any real-input or
  user-application experiment requires separate permission and a stop boundary.
- Images, video, clipboard and explicit command output can contain sensitive data.
  UIA text redaction is not pixel masking or arbitrary-command sandboxing.
