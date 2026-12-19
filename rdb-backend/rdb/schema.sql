-- RDB application schema: content, source links, contributions, files and
-- projection index.
--
-- Applied after tc/db/schema.sql by the RDB application startup hook. RDB
-- owns all of these tables; the TC core `nodes` table stays base-only.

-- Typed content payloads for RDB items.
CREATE TABLE IF NOT EXISTS rdb_contents (
    node_id        UUID PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    data_type      VARCHAR(50),
    content        JSONB NOT NULL DEFAULT '{}',
    validate_key   VARCHAR(20) DEFAULT NULL,
    updated_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- The single source owner of an item (used when an external application
-- binds its resource/state into RDB).
CREATE TABLE IF NOT EXISTS rdb_source_links (
    node_id          UUID PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    source_system    VARCHAR(50) NOT NULL,
    source_id        VARCHAR(255) NOT NULL,
    source_part      VARCHAR(50) NOT NULL,
    source_url       TEXT,
    source_linked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_linked_by VARCHAR(255),
    UNIQUE (source_system, source_id, source_part)
);

CREATE INDEX IF NOT EXISTS idx_rdb_source_links_source
    ON rdb_source_links(source_system, source_id, source_part);

-- ---------------------------------------------------------------------------
-- Contributions: several source resources may push content into one node.
-- rdb_source_links is the single owner link; this table records every source
-- that contributed data (upserted per node + source resource).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS node_contributions (
    id               BIGSERIAL PRIMARY KEY,
    node_id          UUID NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    source_system    VARCHAR(50) NOT NULL,
    source_id        VARCHAR(255) NOT NULL,
    source_part      VARCHAR(50) NOT NULL,
    source_url       TEXT,
    data_type        VARCHAR(50),
    mode             VARCHAR(1) NOT NULL DEFAULT 'a',
    push_count       INTEGER NOT NULL DEFAULT 1,
    pushed_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    pushed_by        VARCHAR(255),
    UNIQUE (node_id, source_system, source_id, source_part)
);

CREATE INDEX IF NOT EXISTS idx_node_contributions_node
    ON node_contributions(node_id);
CREATE INDEX IF NOT EXISTS idx_node_contributions_source
    ON node_contributions(source_system, source_id, source_part);

-- ---------------------------------------------------------------------------
-- Files (bytes on disk under TC_STORAGE_ROOT; metadata here)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS files (
    id             UUID PRIMARY KEY DEFAULT uuidv7(),
    node_id        UUID REFERENCES nodes(id) ON DELETE CASCADE,
    data_type      VARCHAR(50) NOT NULL,
    original_name  VARCHAR(255),
    mime_type      VARCHAR(100) NOT NULL,
    size_bytes     BIGINT NOT NULL,
    width          INTEGER,
    height         INTEGER,
    stored_path    VARCHAR(512) NOT NULL,
    thumb_path     VARCHAR(512),
    creator_sub    VARCHAR(255),
    creator_name   VARCHAR(255),
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_files_node_id ON files(node_id);
CREATE INDEX IF NOT EXISTS idx_files_creator_sub ON files(creator_sub);

-- ---------------------------------------------------------------------------
-- Cross-type retrieval / aggregation projection index.
--
-- The source of truth stays in rdb_contents.content (JSONB); these tables are
-- a type-aware inverted index maintained on every content write.
-- ---------------------------------------------------------------------------

-- Seeded from code (rdb.content_types.registry) on startup.
CREATE TABLE IF NOT EXISTS data_types (
    "type"        TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    version       INTEGER NOT NULL DEFAULT 0,
    "schema"      JSONB,
    fields        JSONB NOT NULL DEFAULT '[]'::jsonb,
    preview       JSONB NOT NULL DEFAULT '[]'::jsonb,
    ui            JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled       BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_data_types_enabled ON data_types(enabled);

-- Shared vocabulary: one row per canonical field key.
CREATE TABLE IF NOT EXISTS field_keys (
    key         TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    unit        TEXT,
    label       TEXT,
    comparable  BOOLEAN NOT NULL DEFAULT FALSE
);

-- One row per declared field value per node (list fields yield several rows).
CREATE TABLE IF NOT EXISTS node_fields (
    id          BIGSERIAL PRIMARY KEY,
    node_id     UUID NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    key         TEXT NOT NULL,
    kind        TEXT NOT NULL,
    unit        TEXT,
    num_value   DOUBLE PRECISION,
    text_value  TEXT,
    ts_value    TIMESTAMPTZ,
    idx_path    INTEGER[],
    search_tsv  TSVECTOR
);

-- Migration for databases created before correlation support.
ALTER TABLE node_fields ADD COLUMN IF NOT EXISTS idx_path INTEGER[];

CREATE INDEX IF NOT EXISTS idx_node_fields_node_id ON node_fields(node_id);
CREATE INDEX IF NOT EXISTS idx_node_fields_key_num ON node_fields(key, num_value);
CREATE INDEX IF NOT EXISTS idx_node_fields_key_text ON node_fields(key, text_value);
CREATE INDEX IF NOT EXISTS idx_node_fields_key_ts ON node_fields(key, ts_value);
CREATE INDEX IF NOT EXISTS idx_node_fields_search_tsv ON node_fields USING GIN(search_tsv);
