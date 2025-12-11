-- Bronze Layer Core Entities Schema (Recipes, Products, Customers, Customer Health Profiles, Ingredients)
-- Generated from bronze-core-entities-schema-v4.md

CREATE SCHEMA IF NOT EXISTS bronze;

CREATE EXTENSION IF NOT EXISTS "pgcrypto"; -- for gen_random_uuid()

-- =========================================
-- Table: bronze.raw_recipes
-- =========================================

CREATE TABLE IF NOT EXISTS bronze.raw_recipes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source & lineage
    vendor_id UUID,
    source_name TEXT NOT NULL,
    source_record_id TEXT,
    ingestion_run_id UUID NOT NULL,

    -- Raw vendor data
    raw_payload JSONB NOT NULL,
    nutrition_payload JSONB,           -- optional pre-parsed nutrition block
    payload_language TEXT,             -- e.g., 'en', 'es'

    -- File-level metadata (if coming from batch files)
    file_name TEXT,
    row_number INTEGER,

    -- Image enrichment hook
    image_url_original TEXT,
    image_enriched BOOLEAN NOT NULL DEFAULT FALSE,
    enriched_image_url TEXT,

    -- Operational metadata
    arrived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_hash TEXT,                     -- hash of canonicalized raw payload

    asset_payload JSONB,
    asset_storage_uri TEXT
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_recipes_source
    ON bronze.raw_recipes (source_name, source_record_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bronze_raw_recipes_hash
    ON bronze.raw_recipes (data_hash);

COMMENT ON TABLE bronze.raw_recipes IS 'Landing table containing raw recipe payloads plus image/nutrition enrichment metadata.';
COMMENT ON COLUMN bronze.raw_recipes.nutrition_payload IS 'Optional nutrition block copied from the vendor payload for fast Silver transforms.';
COMMENT ON COLUMN bronze.raw_recipes.payload_language IS 'Detected or vendor-supplied locale (used for multilingual Silver transforms).';

-- =========================================
-- Table: bronze.raw_products
-- =========================================

CREATE TABLE IF NOT EXISTS bronze.raw_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source & lineage
    vendor_id UUID,
    source_name TEXT NOT NULL,
    source_record_id TEXT,
    ingestion_run_id UUID NOT NULL,

    -- Raw vendor data
    raw_payload JSONB NOT NULL,
    nutrition_payload JSONB,           -- optional: vendor-provided nutrition
    asset_payload JSONB,               -- optional: images / PDFs / labels
    payload_language TEXT,

    -- File-level metadata
    file_name TEXT,
    row_number INTEGER,

    -- Storage-enriched assets
    asset_storage_uri TEXT,            -- e.g., bucket path for downloaded assets
    image_url_original TEXT,
    image_enriched BOOLEAN NOT NULL DEFAULT FALSE,
    enriched_image_url TEXT,

    -- Operational metadata
    arrived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_hash TEXT
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_products_source
    ON bronze.raw_products (source_name, source_record_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bronze_raw_products_hash
    ON bronze.raw_products (data_hash);

COMMENT ON TABLE bronze.raw_products IS 'Landing table for vendor product catalog payloads (nutrition facts + label assets).';
COMMENT ON COLUMN bronze.raw_products.asset_payload IS 'JSON array describing downloaded asset files (type, uri, checksum).';

-- =========================================
-- Table: bronze.raw_customers
-- =========================================

CREATE TABLE IF NOT EXISTS bronze.raw_customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source & lineage
    vendor_id UUID,
    source_name TEXT NOT NULL,
    source_record_id TEXT,             -- vendor-specific customer ID
    ingestion_run_id UUID NOT NULL,

    -- High-value fields for quick lookup & matching
    customer_type TEXT CHECK (customer_type IN ('b2c', 'b2b', 'unknown')) DEFAULT 'unknown',
    email TEXT,
    full_name TEXT,

    -- Raw vendor data (everything as-is)
    raw_payload JSONB NOT NULL,
    payload_language TEXT,

    -- File-level metadata
    file_name TEXT,
    row_number INTEGER,

    -- Operational metadata
    arrived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_hash TEXT
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_customers_source
    ON bronze.raw_customers (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_customers_email
    ON bronze.raw_customers (LOWER(email));

CREATE UNIQUE INDEX IF NOT EXISTS uq_bronze_raw_customers_hash
    ON bronze.raw_customers (data_hash);

COMMENT ON TABLE bronze.raw_customers IS 'Landing table for raw customer profiles (before splitting into B2C/B2B in Silver/Gold).';
COMMENT ON COLUMN bronze.raw_customers.customer_type IS 'Rough classification used later to route into b2c_customers vs b2b_customers.';

-- =========================================
-- Table: bronze.raw_customer_health_profiles
-- =========================================

CREATE TABLE IF NOT EXISTS bronze.raw_customer_health_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source & linkage back to a Bronze customer
    vendor_id UUID,
    source_name TEXT NOT NULL,
    source_record_id TEXT,                 -- health profile record ID from source
    customer_type TEXT CHECK (customer_type IN ('b2c', 'b2b', 'unknown')) DEFAULT 'unknown',
    customer_source_record_id TEXT,        -- customer ID in source system
    ingestion_run_id UUID NOT NULL,

    -- Raw health profile data
    raw_payload JSONB NOT NULL,           -- includes vitals, goals, conditions, allergies, diets
    payload_language TEXT,

    -- File-level metadata
    file_name TEXT,
    row_number INTEGER,

    -- Operational metadata
    arrived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_hash TEXT
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_cust_health_source
    ON bronze.raw_customer_health_profiles (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_cust_health_customer
    ON bronze.raw_customer_health_profiles (customer_type, customer_source_record_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bronze_raw_cust_health_hash
    ON bronze.raw_customer_health_profiles (data_hash);

COMMENT ON TABLE bronze.raw_customer_health_profiles IS 'Landing table for raw health & nutrition profiles (vitals, conditions, allergies, diets).';
COMMENT ON COLUMN bronze.raw_customer_health_profiles.customer_source_record_id IS 'Foreign key to the vendor customer ID used in bronze.raw_customers.source_record_id.';

-- =========================================
-- Table: bronze.raw_ingredients
-- =========================================

CREATE TABLE IF NOT EXISTS bronze.raw_ingredients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Source & lineage
    vendor_id UUID,
    source_name TEXT NOT NULL,
    source_record_id TEXT,             -- ingredient ID from USDA, Spoonacular, vendor, etc.
    ingestion_run_id UUID NOT NULL,

    -- Raw vendor data
    raw_payload JSONB NOT NULL,        -- complete ingredient record (names, tags, etc.)
    nutrition_payload JSONB,           -- optional nested nutrition block
    payload_language TEXT,

    -- File-level metadata
    file_name TEXT,
    row_number INTEGER,

    -- Operational metadata
    arrived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_hash TEXT
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_ingredients_source
    ON bronze.raw_ingredients (source_name, source_record_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bronze_raw_ingredients_hash
    ON bronze.raw_ingredients (data_hash);

COMMENT ON TABLE bronze.raw_ingredients IS 'Landing table for ingredient master payloads and associated nutrition facts blocks.';
COMMENT ON COLUMN bronze.raw_ingredients.nutrition_payload IS 'Optional per-ingredient nutrition array used to populate Gold nutrition_facts.';
