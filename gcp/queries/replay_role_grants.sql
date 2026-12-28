-- FEAT-REPLAY-001 Decision 2: the grants of the replay role, replay_writer.
--
-- The role reads schema public and writes only schema replay, so a write the
-- code fence (gcp/replay_store.py) misses is refused by the database. The
-- role itself is created by the owner (gcloud sql users create, its password
-- from Secret Manager), and no password appears here. Apply after the role
-- exists, as the role that owns schema replay. The integration test
-- tests/integration/test_replay_store_pg.py applies this file to a throwaway
-- database and inserts as the role.
--
-- ALTER DEFAULT PRIVILEGES covers replay tables created later by the role
-- that runs this file, which is the schema apply's role.

GRANT USAGE ON SCHEMA public TO replay_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO replay_writer;

GRANT USAGE ON SCHEMA replay TO replay_writer;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA replay TO replay_writer;
ALTER DEFAULT PRIVILEGES IN SCHEMA replay
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO replay_writer;
