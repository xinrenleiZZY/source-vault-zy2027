CREATE TABLE IF NOT EXISTS file_folder (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id bigint NOT NULL DEFAULT 1,
    parent_id uuid REFERENCES file_folder(id) ON DELETE RESTRICT,
    name varchar(255) NOT NULL,
    owner_id varchar(128),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS file_object (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id bigint NOT NULL DEFAULT 1,
    folder_id uuid REFERENCES file_folder(id) ON DELETE RESTRICT,
    file_name varchar(255) NOT NULL,
    content_type varchar(255),
    size_bytes bigint NOT NULL DEFAULT 0,
    storage_key text NOT NULL,
    sha256 char(64),
    owner_id varchar(128),
    owner_name varchar(100),
    status varchar(32) NOT NULL DEFAULT 'active',
    created_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);

CREATE TABLE IF NOT EXISTS file_version (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id uuid NOT NULL REFERENCES file_object(id) ON DELETE CASCADE,
    version_no integer NOT NULL DEFAULT 1,
    storage_key text NOT NULL,
    size_bytes bigint NOT NULL DEFAULT 0,
    sha256 char(64),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(file_id, version_no)
);

CREATE TABLE IF NOT EXISTS file_upload_session (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id bigint NOT NULL DEFAULT 1,
    file_name varchar(255) NOT NULL,
    expected_size bigint,
    uploaded_size bigint NOT NULL DEFAULT 0,
    status varchar(32) NOT NULL DEFAULT 'created',
    storage_key text,
    owner_id varchar(128),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '1 day',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS file_quota (
    tenant_id bigint PRIMARY KEY,
    max_bytes bigint NOT NULL DEFAULT 10737418240,
    used_bytes bigint NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_file_object_owner ON file_object(owner_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_file_object_folder ON file_object(folder_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_file_object_name_trgm ON file_object USING gin (file_name gin_trgm_ops);

INSERT INTO file_quota (tenant_id) VALUES (1) ON CONFLICT (tenant_id) DO NOTHING;
