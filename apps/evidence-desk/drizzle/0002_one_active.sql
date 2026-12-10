CREATE UNIQUE INDEX investigations_one_active ON investigations(owner_id) WHERE status IN ('queued','running');
