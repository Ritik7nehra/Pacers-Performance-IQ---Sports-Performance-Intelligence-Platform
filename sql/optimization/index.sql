-- Equality column first, then the range column; the load is included so the table is never read.
create index idx_session_load on session_load (athlete_id, date, external_load_au);
