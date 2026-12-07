-- Runs once, on first container start, before Alembic.
-- Alembic migrations assume these extensions already exist.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Trigram index support for safe fuzzy alias matching (spec 7.4 step 6).
-- This is what lets "godaveri" resolve to "Godavari" without an LLM call.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- unaccent() normalises diacritics during name normalisation.
CREATE EXTENSION IF NOT EXISTS unaccent;
