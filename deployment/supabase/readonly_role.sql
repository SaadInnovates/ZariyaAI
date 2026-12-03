-- Read-only database role for the FastAPI ML service (ARCHITECTURE §4): it may read the two ML views, nothing else.
-- Run ONCE in the Supabase SQL editor (Dashboard -> SQL Editor), after `migrate` has created the views.
-- Replace CHANGE_ME with a long random password, then put the role in .env / the server env as:
--   POSTGRES_ML_READONLY_USER=zariya_ml_ro      POSTGRES_ML_READONLY_PASSWORD=<that password>
--   POSTGRES_ML_READONLY_ENABLED=true
-- (With the Session pooler the user name is `zariya_ml_ro.<project-ref>`, same pattern as POSTGRES_USER.)
-- Until this is done, the ML service falls back to the POSTGRES_* credentials (dev only).

CREATE ROLE zariya_ml_ro LOGIN PASSWORD 'CHANGE_ME' NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE postgres TO zariya_ml_ro;
GRANT USAGE ON SCHEMA public TO zariya_ml_ro;
GRANT SELECT ON v_price_observation, v_weather_daily TO zariya_ml_ro;
ALTER ROLE zariya_ml_ro SET default_transaction_read_only = on;
