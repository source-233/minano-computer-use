# Architecture

Minano is a Windows MCP executor, not a task planner. It exposes seven tools over
stdio and keeps UI Automation, foreground native input and background window
messages as separate execution channels. The default is strict UIA; a backend
failure never authorizes switching channels, activating a window or replaying a
mutation.

CPython 3.13 is required. The isolated Windows process launcher adapts private
stdlib bootstrap behavior for that version; other Python versions are not
declared supported. See [third-party notices](../third_party/NOTICE.md) for the
applicable license and modification summary.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `server.py`, `tool_schema.py` | Seven MCP tools, initialization guidance, parameter metadata, image content and clean stdio |
| `runtime.py` | Whole-plan validation, per-call mode selection, serialized execution, batches, timed scripts and observations |
| `contracts.py`, `wire.py`, `output.py` | Result vocabulary, public identity representation and bounded responses |
| `win32.py` | Window/process identity, geometry, foreground and cursor observations |
| `uia_backend.py`, `uia_membership.py` | UIA traversal, exact selectors, tokens, semantic actions, live membership and sensitive-value policy |
| `broker.py`, `worker.py`, `isolated_spawn.py` | Disposable UIA worker, JSON IPC, cancellation, deadlines and process cleanup |
| `native.py`, `input_plan.py`, `input_context.py` | Explicit native input, pure normalization, event receipts and read-only context |
| `message_backend.py`, `message_worker.py` | Isolated background HWND-message delivery and held-state ownership |
| `control.py` | Active-operation ownership, cancellation checkpoints and cleanup coordination |
| `coordinates.py` | Caller-scoped capture references, viewports and validated image-to-screen mapping |
| `capture.py`, `window_capture.py`, `video_encoder.py` | Screenshots, bounded sampling, window backends and isolated PyAV encoding |
| `automation_services.py`, `jobs.py`, `ocr.py` | Process services, explicit permissions, clipboard, contained shell and fixed WinRT OCR worker |
| `playscript.py` | Bounded action DSL and restricted condition evaluation, without `eval` or arbitrary Python |
| `trace.py` | Optional redacted call facts and safe, ownership-scoped artifact retention |

Transport/schema metadata describes the contract; it does not grant permission,
coerce action objects, remove unknown fields or replace runtime validation.

## Execution and process boundaries

Runtime validates an entire action plan before its first effect. A batch contains
only predetermined steps; callers should inspect an intermediate result before
choosing result-dependent actions. Batches are ordered, not transactional: earlier
effects are not rolled back when a later action fails.

UIA/COM objects are created and used on one fixed thread in a dedicated spawned
worker. They never cross process boundaries. Broker traffic is UTF-8 JSON over
`send_bytes`/`recv_bytes`; mutations are not automatically retried after timeout,
cancellation or worker loss. A failed worker is terminated and reaped before
replacement. Standard handles are isolated at Windows process creation time, not
by globally patching Python or redirecting the MCP process's handles.

Other potentially blocking boundaries use their own workers: background messages,
window capture and video encoding. Shell execution uses a suspended launch and a
Job Object before running, so cancellation can contain its owned process tree.
Ordinary programs launched for the user are not treated as disposable workers.
All cleanup is bounded and retains uncertainty or outstanding ownership when it
cannot confirm completion.

## Input channels

| Channel | Selection | Target and delivery rules |
| --- | --- | --- |
| UIA | Default, or `input_mode="uia"` | Exact semantic control operation; no physical-input fallback or implicit activation |
| Native | `native=true` or `input_mode="native"` | Real input; explicit window recipient and foreground checks at event checkpoints |
| Message | `input_mode="message"` | Fixed messages to a bound root/eligible same-process child; no native input or focus API fallback |

Conflicting mode flags refuse before effects. `key_method="message"` belongs to
the foreground-native keyboard route; it is not the background channel.
`focus`/`force_focus` are explicit native actions. A target's UIA provider or
window procedure may independently change focus, which observations can report.

Native SendInput short writes are not success. Background payloads use bounded
`SendMessageTimeoutW` consistently to preserve the ordering of text and complete
value replacement. Neither system acceptance nor a returned window procedure
proves that the application completed the requested task.

Held keys/buttons belong to the operation that submitted them. Release occurs on
the owner thread and never guesses ownership of the user's input. Failed native
release blocks further native execution until cleanup succeeds. Hard message-worker
loss cannot be repaired by pretending a replacement worker released old holds.

## Identity, UIA and sensitive data

Window bindings distinguish HWND, PID and process creation time. Selectors match
exact UIA fields; multiple matches or incomplete uniqueness proof refuse. Discovery
may use bounded substring queries without relaxing write selection.

Cross-process UIA controls require a bounded live raw-view ancestry chain to the
pinned host root and a native child-HWND anchor owned by the element's process.
Win32 descendant/owner checks and separate host/element process-lifetime checks
support that proof. No executable-name allowlist grants membership; missing
anchors, inaccessible identity and changed ancestry fail closed.

Tokens are opaque, worker-local references with a 60-second TTL and 256-entry
bound. Their published node metadata must match the cached live reference. State,
tree and text can request tokens; find/inspect issue them where safely supported.
Every use revalidates the original binding. Expiration, restart or stale identity
requires explicit rediscovery, not automatic name-based rebinding.

`set_value` writes once and polls the same element read-only at up to 50 ms
intervals for at most 600 ms inside the remaining call deadline. No new provider
reads start after expiry; in-flight calls remain subject to broker cleanup. An
unconfirmed write remains unknown and is never replayed.

Password/unknown-sensitivity policy applies to text, values, aggregate ancestors,
selection and mutation readback. Unsafe or unverified payloads are omitted, and
detached focus/selection candidates cannot expose another root's content. Failure
diagnostics record static stage/predicate information at the original failing
checkpoint without repeating provider reads or publishing raw provider text.
Screenshots are not automatically masked by UIA text redaction.

## Observations, geometry and result budgets

`act` normally returns its final observation in the same call: UIA text, native
image, or bound message state with an image when available. Reuse that observation;
request another only when it is missing, failed or deliberately different. Its
failure never changes the primary mutation result or triggers replay.

Combined application state resolves one original root binding for UIA and capture,
with independent timestamps and component errors. It is explicitly non-atomic.
Message after-observation uses the action's original binding, never a reused title.

Image clicks carry capture provenance plus a concrete input recipient. Mapping
validates identity, geometry, DPI, coordinate space and bounds. The private pin
survives plan preparation and is rechecked before dispatch and event checkpoints;
replacements are refused rather than rediscovered. Desktop/display images are
coordinate surfaces, not keyboard/mouse recipients. Montages are not click maps.
Window rectangles, image bounds, crops and response scaling are separately labeled;
unknown physical transforms remain unknown. Relative look deltas are not scaled.

Public `process_creation_time` is a decimal string or null, while internal Win32,
IPC and binding decisions use exact integers. Response budgets apply after public
conversion and include duplicated MCP text/structured JSON, not image bytes.
Identity references are whole or omitted. Truncation preserves core action counts,
first failures, component failure summaries and cleanup uncertainty, and invalidates
focus/selection references to omitted nodes.

## Cancellation and permissions

An active operation owns its UUID and cancellation event. Queued callers must not
reset or cancel another call's ownership. `system.cancel` and status bypass the
long execution lock and default executor; cancellation acceptance is not release
confirmation. The owner completes input/capture/worker cleanup before releasing
the operation slot. Cancellation stops later actions even when stop-on-error is off.

Native input is selected per call. Arbitrary shell/probe execution and external
close/kill each require both their startup flag and per-call permission. Missing
layers return `PERMISSION_REQUIRED`; aliases and tool annotations cannot bypass
the gates. Permissions run with the current Windows user's rights, not a sandbox.
The fixed OCR worker does not accept caller-provided shell code and needs no
arbitrary-shell permission. UIA text failure, redaction, truncation or uncertain
sensitivity must not trigger OCR fallback.

## Capture, recording and artifacts

Screen capture may contain occluders. PrintWindow/WGC run with bounded worker
lifecycle and report actual backend, geometry and failures. Screen fallback is
explicit; capture never activates a target. WGC is optional and environment-specific.

PyAV encodes H.264/MP4 in a terminable Python worker, without an external ffmpeg
executable. Anonymous temporary handles avoid worker reopening of public paths.
The parent registers only completed output. Odd dimensions receive right/bottom
padding for encoding, not coordinate shifts. Sampling and input have independent
timestamps, without strict frame/action pairing.

ArtifactStore creates a `minano-artifacts` subdirectory under the output directory.
Its SQLite ownership ledger records allocated filenames and creation order.
Atomic safe writers and directory/regular-file checks guard writes and pruning;
only registered owned files are quota candidates. The current result group stays
pinned until the next group starts and may temporarily report `over_budget`.
Optional traces omit input text, values, titles, selectors, clipboard content and
raw exception messages. Logging/retention failure cannot overwrite action evidence.

## Engineering checks

Module owners run focused regressions; reconcile writers before final checks.
Default tests use injected adapters rather than user-desktop input. Real Windows
integration scripts operate only owned fixtures; synthetic video, real UIA and
user-application behavior are separate evidence levels. See
[verification](verification.md) and [usage](usage.md).
