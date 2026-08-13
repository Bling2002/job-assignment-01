# Engineering decisions

## Invariants identified

- A boot is identified by the opaque `(device_id, boot_id)` pair. Re-registering
  that pair must return its original generation, while a new boot for the same
  device must receive a strictly larger server-assigned generation.
- A logical telemetry event is identified by `(device_id, boot_id, sequence)`.
  Its raw audit row may be inserted once only, even when transport delivery is
  repeated.
- Current state is unique per `(device_id, metric)` and moves forward only by
  `(generation, sequence)`. `device_time` is stored for diagnostics and is never
  used for ordering.
- Raw accepted events are retained even when they are delayed or no longer
  eligible to become current state.
- Realtime publication happens only after the database transaction commits,
  only for a current-state change, and never for a duplicate.
- The database and `/api/devices` snapshot are authoritative. WebSocket messages
  are bounded, best-effort notifications that clients can recover from by
  loading another snapshot.

## Incidents fixed

- The original `UNIQUE (device_id, sequence)` constraint treated sequence 1 from
  a restarted device as a duplicate of sequence 1 from its earlier boot. The
  constraint now includes `boot_id`.
- The original current-state upsert compared `device_time`. A delayed event or a
  device clock far in the future could therefore move displayed state backward
  or block a genuinely newer boot. The upsert now compares generation first and
  sequence second.
- The service previewed and published an event before attempting its database
  transaction. It now ingests first and publishes only the committed state
  returned by the repository.
- The original broadcaster awaited each socket in a shared loop. One slow client
  delayed every client and had no memory bound. Each connection now has an
  independent sender and a queue capped at 64 messages by default. A client that
  exceeds its queue is removed and closed with WebSocket code 1013.
- The dashboard originally loaded one snapshot only at page startup. It now
  reloads after every successful WebSocket connection, including reconnections,
  and buffers notifications received while that snapshot is in flight.

## Design choices and trade-offs

- Migration 002 rebuilds only `telemetry_events`, copies every existing row with
  its original primary key, and recreates its index. This is more work than
  starting with a clean database, but preserves the required audit history and
  supports existing installations.
- The telemetry insert uses a conflict target matching the complete logical
  identity. This avoids broadly ignoring unrelated integrity failures.
- Ordering is enforced inside the SQLite upsert rather than in Python. The
  current-state decision and raw-event insert therefore remain atomic under the
  same `BEGIN IMMEDIATE` transaction.
- Per-client in-memory queues keep publication non-blocking and memory bounded.
  Slow clients are disconnected instead of receiving an unbounded backlog,
  which is appropriate because the dashboard needs the latest state rather than
  every event.
- While a reconnect snapshot is loading, the browser buffers realtime changes
  and applies them using the same generation/sequence ordering rule. This closes
  the race where a snapshot response could otherwise overwrite a newer socket
  update.

## Schema or API compatibility concerns

- Migration 002 changes only the uniqueness definition of `telemetry_events`.
  Table and column names, stored rows, event IDs, foreign keys, and the existing
  HTTP and WebSocket payloads remain compatible.
- Existing version-1 databases are upgraded in place; the application does not
  delete or recreate the database on startup.
- `create_app` gained an optional `websocket_queue_size` argument for tests and
  local tuning. Existing callers keep the default behavior and all documented
  endpoints and status codes are unchanged.

## Remaining risks or incomplete work

- WebSocket delivery is intentionally not durable. A process crash or dropped
  connection can lose notifications, but reconnect snapshot loading restores
  the database-backed current state as required.
- The single SQLite connection and process-local lock favor correctness and the
  assignment's local runtime scope over high write throughput or multi-process
  deployment.
- Queue capacity is a per-process default rather than a user-facing setting.
  Production tuning would normally expose it through validated local
  configuration and add queue-depth metrics.
- No physical devices or long-duration soak test were available. Focused unit,
  API, migration, and short chaos-mode checks cover the required failure modes.
