-- MetaHub catalog schema.
--
-- This schema is applied idempotently on application startup. Clients own
-- categories and tags; bindings point at downstream nodes without storing the
-- node content itself.

CREATE TABLE IF NOT EXISTS clients (
    id SERIAL PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    host TEXT,
    ui_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    ref UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_client_name
    ON categories (client_id, lower(name));

CREATE TABLE IF NOT EXISTS tags (
    id SERIAL PRIMARY KEY,
    ref UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    parent_id INTEGER REFERENCES tags(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    exposed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tags_category ON tags (category_id);
CREATE INDEX IF NOT EXISTS idx_tags_parent ON tags (parent_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tags_sibling_name
    ON tags (category_id, COALESCE(parent_id, 0), lower(name));

CREATE TABLE IF NOT EXISTS bindings (
    id SERIAL PRIMARY KEY,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE RESTRICT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    client_node_id UUID NOT NULL,
    -- Cached from the client instance when the binding is created/refreshed.
    node_title TEXT,
    description TEXT,
    node_tag_ids INTEGER[] NOT NULL DEFAULT '{}',
    info_updated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_bindings_unique_node
    ON bindings (tag_id, client_id, client_node_id);
CREATE INDEX IF NOT EXISTS idx_bindings_tag ON bindings (tag_id);
CREATE INDEX IF NOT EXISTS idx_bindings_client ON bindings (client_id);

-- A monotonically increasing revision lets downstream TC mirrors detect
-- whether a snapshot has changed since their last successful sync.
CREATE TABLE IF NOT EXISTS catalog_state (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    revision BIGINT NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO catalog_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING;
