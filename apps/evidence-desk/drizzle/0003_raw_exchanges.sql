CREATE TABLE raw_exchanges (
 id TEXT PRIMARY KEY,
 owner_id TEXT NOT NULL,
 investigation_id TEXT NOT NULL,
 turn_id TEXT NOT NULL,
 provider_turn INTEGER NOT NULL,
 archive_key TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending',
 byte_count INTEGER NOT NULL,
 revision INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL,
 UNIQUE (investigation_id, turn_id, provider_turn)
);
--> statement-breakpoint
CREATE INDEX raw_exchanges_owner_run ON raw_exchanges(owner_id, investigation_id, turn_id, provider_turn);
--> statement-breakpoint
CREATE TABLE raw_exchange_chunks (
 exchange_id TEXT NOT NULL REFERENCES raw_exchanges(id),
 chunk_index INTEGER NOT NULL,
 content TEXT NOT NULL,
 PRIMARY KEY (exchange_id, chunk_index)
);
