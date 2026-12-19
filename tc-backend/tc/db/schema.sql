-- Core TemplateClient schema (items + tags).
--
-- Downstream applications may extend this schema with their own tables/columns.

-- ---------------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------------
-- Nodes (content records) and their tags
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS nodes (
    id             UUID PRIMARY KEY DEFAULT uuidv7(),
    title          VARCHAR(100) NOT NULL,
    description    TEXT,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creator_sub    VARCHAR(255),
    creator_name   VARCHAR(255),
    status         VARCHAR(50) NOT NULL DEFAULT 'draft',
    visibility     VARCHAR NOT NULL DEFAULT 'public',
    content_type   VARCHAR(50),
    valid          BOOLEAN NOT NULL DEFAULT TRUE,
    -- release / analysis links
    backlink       VARCHAR(255),
    frozenlink     VARCHAR(255),
    validate_key   VARCHAR(20) DEFAULT NULL,
    -- source resource represented by this catalog node
    source_system      VARCHAR(50),
    source_id          VARCHAR(255),
    source_part        VARCHAR(50),
    source_url         TEXT,
    source_linked_at   TIMESTAMP,
    source_linked_by   VARCHAR(255),
    -- full-text search over title + description
    search_vector  TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, ''))
    ) STORED
);
-- status values: draft, pending_review, published, archived

-- Migration for databases created before source links existed.
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_system VARCHAR(50);
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_id VARCHAR(255);
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_part VARCHAR(50);
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_url TEXT;
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_linked_at TIMESTAMP;
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS source_linked_by VARCHAR(255);

-- Immutability is derived from status (TC_FROZEN_STATUSES); the old manual
-- ``frozen`` flag was never written by the application.
ALTER TABLE nodes DROP COLUMN IF EXISTS frozen;

CREATE INDEX IF NOT EXISTS idx_nodes_search_vector ON nodes USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS idx_nodes_source ON nodes(source_system, source_id, source_part);
CREATE UNIQUE INDEX IF NOT EXISTS idx_nodes_source_unique
    ON nodes(source_system, source_id, source_part)
    WHERE source_system IS NOT NULL AND source_id IS NOT NULL AND source_part IS NOT NULL;

DROP TRIGGER IF EXISTS node_updated_at_trigger ON nodes;
CREATE TRIGGER node_updated_at_trigger
BEFORE UPDATE ON nodes
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();

CREATE TABLE IF NOT EXISTS node_tags (
    id       SERIAL PRIMARY KEY,
    node_id  UUID NOT NULL,
    tag_id   INTEGER NOT NULL,
    FOREIGN KEY (node_id) REFERENCES nodes(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_node_tags_tag_id ON node_tags(tag_id);
CREATE INDEX IF NOT EXISTS idx_node_tags_node_id ON node_tags(node_id);

-- ---------------------------------------------------------------------------
-- Tag catalog mirror.
--
-- TC keeps its own copy of categories/tags/hierarchy so display, filtering and
-- parent-tag expansion do not call the tag provider at runtime. node_tags
-- continues to store the local numeric catalog id. The provider-owned
-- external_ref is the stable identity: names, categories and parents may
-- change without rewriting node_tags.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tag_categories (
    id           SERIAL PRIMARY KEY,
    provider_id  TEXT NOT NULL DEFAULT 'local',
    external_ref TEXT NOT NULL,
    name         TEXT NOT NULL,
    state        TEXT NOT NULL DEFAULT 'active',
    updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (provider_id, external_ref)
);

CREATE TABLE IF NOT EXISTS tag_catalog (
    id           SERIAL PRIMARY KEY,
    provider_id  TEXT NOT NULL DEFAULT 'local',
    external_ref TEXT NOT NULL,
    category_id  INTEGER REFERENCES tag_categories(id) ON DELETE SET NULL,
    parent_id    INTEGER REFERENCES tag_catalog(id) ON DELETE SET NULL,
    name         TEXT NOT NULL,
    exposed      BOOLEAN NOT NULL DEFAULT FALSE,
    state        TEXT NOT NULL DEFAULT 'active',
    updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (provider_id, external_ref)
);

CREATE INDEX IF NOT EXISTS idx_tag_catalog_category ON tag_catalog(category_id);
CREATE INDEX IF NOT EXISTS idx_tag_catalog_parent ON tag_catalog(parent_id);
CREATE INDEX IF NOT EXISTS idx_tag_catalog_state ON tag_catalog(state);

CREATE TABLE IF NOT EXISTS tag_sync_state (
    provider_id TEXT PRIMARY KEY,
    synced_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    cursor      TEXT
);
