-- 001_create_schema.sql
-- SQL schema for Telegram survey bot (PostgreSQL)

-- Create ENUM type for group column
CREATE TYPE group_enum AS ENUM ('A', 'B');

CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    group group_enum NOT NULL UNIQUE,
    anchor_value INTEGER NOT NULL,
    user_answer INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

CREATE TABLE IF NOT EXISTS surveys (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

CREATE TABLE IF NOT EXISTS questions (
    id SERIAL PRIMARY KEY,
    survey_id INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    question_type TEXT NOT NULL DEFAULT 'text', -- e.g. text, single_choice, multiple_choice
    meta JSONB, -- optional additional metadata (choices etc.)
    position INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS responses (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    survey_id INTEGER REFERENCES surveys(id) ON DELETE CASCADE,
    question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
    answer TEXT,
    raw JSONB, -- store original structured answer if needed
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

-- Table to store derived features per user for ML pipelines
CREATE TABLE IF NOT EXISTS user_features (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    feature_name TEXT NOT NULL,
    feature_value DOUBLE PRECISION,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    UNIQUE(user_id, feature_name)
);

-- Migration history table
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);
