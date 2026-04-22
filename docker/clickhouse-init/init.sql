-- Users for slice 5 test-connection checks
CREATE USER IF NOT EXISTS hoiho_ro IDENTIFIED WITH plaintext_password BY 'hoiho_ro_password';
GRANT SELECT ON *.* TO hoiho_ro;

-- DANGER: hoiho_rw exists ONLY to prove the grant-audit check fails loudly for write-capable users.
-- hoiho itself never uses this account.
CREATE USER IF NOT EXISTS hoiho_rw IDENTIFIED WITH plaintext_password BY 'hoiho_rw_password';
GRANT SELECT ON *.* TO hoiho_rw;
GRANT INSERT ON default.* TO hoiho_rw;

-- Small demo schema
CREATE DATABASE IF NOT EXISTS demo;
CREATE TABLE IF NOT EXISTS demo.events (
  id UInt64,
  ts DateTime,
  user_id UInt32,
  kind String
) ENGINE = MergeTree ORDER BY (ts, id);

INSERT INTO demo.events
SELECT number, now() - number * 60, (number % 100) + 1, ['click','view','purchase'][1 + (number % 3)]
FROM numbers(1000);
