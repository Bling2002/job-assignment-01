# AI usage record

## Tools used

- OpenAI Codex in ChatGPT Work mode for repository inspection, implementation
  suggestions, test generation, diff review, and command execution.
- The ChatGPT GitHub plugin for publishing the prepared branches, opening pull
  requests, recording self-review comments, and merging with expected-head SHA
  checks.
- Local Python, pytest, compileall, Git, and Node syntax checks were used to
  verify the suggested changes; these tools did not generate the solution.

## Important prompts or prompt summaries

- Review the starter repository against `docs/protocol.md`,
  `docs/runtime-contract.md`, and `docs/api.md`, and identify the smallest fixes
  for all six required behaviors without replacing FastAPI or SQLite.
- Repair telemetry identity and ordering so duplicates are idempotent, separate
  boots remain distinct, raw history is preserved, and device clocks cannot
  control current state.
- Move realtime publication behind the successful database transaction and add
  tests proving duplicates, non-current events, and transaction failures do not
  publish.
- Design bounded per-client WebSocket delivery so a stalled connection cannot
  block healthy clients, and make the dashboard reload authoritative state after
  reconnecting.
- Review the final diffs for protocol compatibility, migration safety, focused
  scope, and clear risks; then run all project checks and a chaos-mode smoke test.
- Publish the verified work as focused pull requests against the detached
  repository only, review each diff, and merge it into the default branch.

## Generated output rejected or corrected

- An initial generated edit to `FakeRepository` retained the obsolete line
  `self.state = state`. Pytest reported a `NameError` in all three service tests,
  so I removed the stale assignment and reran the suite successfully.
- The first GitHub publication script assumed a nested `result` response object,
  while the plugin returned the blob SHA directly in `structuredContent`. Parsing
  stopped before any branch reference changed; I inspected the response, corrected
  the parser, and resumed using the same verified file content.
- A simple broadcaster that awaited `send_json` for every client would still
  serialize delivery and violate client isolation. I rejected that approach in
  favor of one bounded queue and sender task per WebSocket.
- I did not use `device_time` as a fallback ordering value. The protocol defines
  only generation and sequence for current-state ordering, even when clocks look
  plausible.
- I rejected deleting or recreating the local database as a shortcut. A
  versioned migration copies existing audit rows into the corrected schema.

## Verification performed

- Ran the unmodified baseline suite first: 7 tests passed.
- Ran `python -m compileall -q telemetry_gateway simulator.py tests` after the
  code changes.
- Ran the complete pytest suite after each repair branch; the final suite has 16
  passing tests.
- Added focused coverage for repeated delivery, identical sequences across
  boots, delayed/future-clock events, older-boot events, version-1 migration,
  commit-before-publish ordering, failed ingestion, slow WebSocket isolation,
  and reconnect snapshot recovery.
- Ran `node --check telemetry_gateway/static/app.js` to validate dashboard
  JavaScript syntax.
- Reviewed `git diff --check` and the complete staged diffs before committing.
- Ran a short local server and chaos-simulator smoke test to exercise duplicate,
  delayed, restart, and clock-skew traffic without external services.
- Fetched each opened pull request to verify its base, head SHA, mergeability,
  changed-file scope, and review record, then merged only with the expected head
  SHA.
