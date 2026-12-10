CREATE TABLE investigations (
 id TEXT PRIMARY KEY,
 owner_id TEXT NOT NULL,
 status TEXT NOT NULL,
 payload TEXT NOT NULL,
 engine_state TEXT,
 version INTEGER NOT NULL DEFAULT 0,
 lease_token TEXT,
 lease_until INTEGER NOT NULL DEFAULT 0,
 cancel_requested INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
