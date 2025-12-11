-- ================================================================================
-- SILVER LAYER SCHEMA V4.0 - COMPLETE DDL FOR SUPABASE / POSTGRES
-- ================================================================================
-- Version: 4.0 (Aligned with Bronze Schema V4)
-- Date: December 2025
-- Owners: Recipes Ingestion Team
--
-- PURPOSE
-- -------
-- 1. Normalize bronze payloads into typed recipe records
-- 2. Stage nutrition facts required for gold.nutrition_facts
-- 3. Persist structured data-quality findings
-- 4. Support asset storage tracking from bronze layer
--
-- CHANGES IN V4
-- --------------
-- 1. Added asset_storage_uri to recipes and products tables
-- 2. Reordered table definitions to fix FK constraint ordering
-- 3. Added customer_type field to b2c_customers for bronze alignment
-- 4. Enhanced indexing for better query performance
--
-- USAGE
-- -----
-- - Execute after bronze schema exists.
-- - Safe to re-run; CREATE statements are idempotent.
--
-- ================================================================================

CREATE SCHEMA IF NOT EXISTS silver;

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ================================================================================
-- TABLE: silver.recipes
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.recipes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID NOT NULL,
    vendor_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    title TEXT NOT NULL,
    description TEXT,
    cuisine TEXT,
    meal_type TEXT,
    difficulty TEXT,
    prep_time_minutes INTEGER,
    cook_time_minutes INTEGER,
    total_time_minutes INTEGER,
    servings INTEGER,
    calories NUMERIC(7,2),
    protein_g NUMERIC(6,2),
    total_carbs_g NUMERIC(6,2),
    total_fat_g NUMERIC(6,2),
    saturated_fat_g NUMERIC(6,2),
    dietary_fiber_g NUMERIC(6,2),
    total_sugars_g NUMERIC(6,2),
    sodium_mg NUMERIC(7,2),
    percent_calories_protein NUMERIC(5,2),
    percent_calories_fat NUMERIC(5,2),
    percent_calories_carbs NUMERIC(5,2),
    image_url TEXT,
    asset_storage_uri TEXT,
    source_url TEXT,
    source_type TEXT,
    language_code TEXT,
    created_by_user_id UUID,
    instructions JSONB,
    ingredients JSONB,
    ingredients_parsed JSONB,
    diet_tags TEXT[],
    allergen_tags TEXT[],
    flag_tags TEXT[],
    quality_score NUMERIC(5,2),
    issues TEXT[],
    enriched_image BOOLEAN DEFAULT FALSE,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_recipes_source
    ON silver.recipes (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_silver_recipes_bronze_id
    ON silver.recipes (bronze_id);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.recipes ADD CONSTRAINT recipes_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.recipes IS 'Typed recipes ready for gold promotion (enriched with macro split + language metadata).';
COMMENT ON COLUMN silver.recipes.asset_storage_uri IS 'Storage path for recipe assets (images, PDFs) tracked from bronze layer.';

-- ================================================================================
-- TABLE: silver.data_quality_issues
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.data_quality_issues (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_recipe_id UUID NOT NULL REFERENCES silver.recipes(id) ON DELETE CASCADE,
    issue_code TEXT NOT NULL,
    issue_detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_dq_issues_recipe
    ON silver.data_quality_issues (silver_recipe_id);

COMMENT ON TABLE silver.data_quality_issues IS 'Per-recipe data quality findings surfaced during normalization.';

-- ================================================================================
-- TABLE: silver.recipe_nutrition_facts
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.recipe_nutrition_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_recipe_id UUID NOT NULL REFERENCES silver.recipes(id) ON DELETE CASCADE,
    nutrient_name TEXT NOT NULL,
    amount NUMERIC(12,4) NOT NULL,
    unit TEXT NOT NULL,
    per_amount TEXT DEFAULT 'per_recipe',
    data_source TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (silver_recipe_id, nutrient_name, per_amount)
);

CREATE INDEX IF NOT EXISTS idx_silver_recipe_nutrition_recipe
    ON silver.recipe_nutrition_facts (silver_recipe_id);

COMMENT ON TABLE silver.recipe_nutrition_facts IS 'Staging table for macro + micronutrient data powering gold.nutrition_facts.';

-- ================================================================================
-- TABLE: silver.products
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    vendor_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    name TEXT NOT NULL,
    brand TEXT,
    description TEXT,
    category_code TEXT,
    barcode TEXT,
    gtin_type TEXT,
    price NUMERIC(10,2),
    currency TEXT,
    package_weight TEXT,
    package_weight_g NUMERIC(10,2),
    serving_size TEXT,
    serving_size_g NUMERIC(10,2),
    servings_per_container NUMERIC(5,2),
    image_url TEXT,
    asset_storage_uri TEXT,
    product_url TEXT,
    manufacturer TEXT,
    country_of_origin TEXT,
    status TEXT,
    vendor_specific_attrs JSONB,
    ingredients TEXT,
    ingredients_parsed JSONB,
    calories NUMERIC(7,2),
    total_fat_g NUMERIC(6,2),
    saturated_fat_g NUMERIC(6,2),
    trans_fat_g NUMERIC(6,2),
    polyunsaturated_fat_g NUMERIC(6,2),
    monounsaturated_fat_g NUMERIC(6,2),
    cholesterol_mg NUMERIC(6,2),
    sodium_mg NUMERIC(7,2),
    total_carbs_g NUMERIC(6,2),
    dietary_fiber_g NUMERIC(6,2),
    total_sugars_g NUMERIC(6,2),
    added_sugars_g NUMERIC(6,2),
    sugar_alcohols_g NUMERIC(6,2),
    protein_g NUMERIC(6,2),
    vitamin_a_mcg NUMERIC(6,2),
    vitamin_c_mg NUMERIC(6,2),
    vitamin_d_mcg NUMERIC(6,2),
    calcium_mg NUMERIC(6,2),
    iron_mg NUMERIC(6,2),
    potassium_mg NUMERIC(6,2),
    nutrition_sync_status TEXT,
    -- quality_score NUMERIC(5,2),
    -- issues TEXT[],
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_products_source
    ON silver.products (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_silver_products_bronze_id
    ON silver.products (bronze_id);

CREATE INDEX IF NOT EXISTS idx_silver_products_barcode
    ON silver.products (barcode);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.products ADD CONSTRAINT products_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.products IS 'Normalized product records (pre-Gold) with inline nutrition snapshot.';
COMMENT ON COLUMN silver.products.asset_storage_uri IS 'Storage path for product assets (images, nutrition labels, PDFs) tracked from bronze layer.';

-- ================================================================================
-- TABLE: silver.product_images
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.product_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_product_id UUID NOT NULL REFERENCES silver.products(id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    image_type TEXT,
    asset_metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_product_images_product
    ON silver.product_images (silver_product_id);

COMMENT ON TABLE silver.product_images IS 'Multiple images per product (front, back, nutrition label, etc.).';

-- ================================================================================
-- TABLE: silver.product_nutrition_facts
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.product_nutrition_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_product_id UUID NOT NULL REFERENCES silver.products(id) ON DELETE CASCADE,
    nutrient_name TEXT NOT NULL,
    amount NUMERIC(12,4) NOT NULL,
    unit TEXT NOT NULL,
    per_amount TEXT DEFAULT 'per_serving',
    data_source TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (silver_product_id, nutrient_name, per_amount)
);

CREATE INDEX IF NOT EXISTS idx_silver_product_nutrition_product
    ON silver.product_nutrition_facts (silver_product_id);

COMMENT ON TABLE silver.product_nutrition_facts IS 'Per-product nutrient facts feeding gold.nutrition_facts.';

-- ================================================================================
-- TABLE: silver.ingredients
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.ingredients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    vendor_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    name TEXT NOT NULL,
    ingredient_type TEXT,
    category TEXT,
    description TEXT,
    source_type TEXT,
    usda_fdc_id TEXT,
    is_allergen BOOLEAN,
    is_additive BOOLEAN,
    regulatory_status TEXT,
    calories NUMERIC(7,2),
    total_fat_g NUMERIC(6,2),
    saturated_fat_g NUMERIC(6,2),
    trans_fat_g NUMERIC(6,2),
    cholesterol_mg NUMERIC(6,2),
    sodium_mg NUMERIC(7,2),
    total_carbs_g NUMERIC(6,2),
    dietary_fiber_g NUMERIC(6,2),
    total_sugars_g NUMERIC(6,2),
    protein_g NUMERIC(6,2),
    polyunsaturated_fat_g NUMERIC(6,2),
    monounsaturated_fat_g NUMERIC(6,2),
    vitamin_a_mcg NUMERIC(6,2),
    vitamin_c_mg NUMERIC(6,2),
    vitamin_d_mcg NUMERIC(6,2),
    vitamin_e_mg NUMERIC(6,2),
    vitamin_k_mcg NUMERIC(6,2),
    calcium_mg NUMERIC(6,2),
    iron_mg NUMERIC(6,2),
    magnesium_mg NUMERIC(6,2),
    potassium_mg NUMERIC(6,2),
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_ingredients_source
    ON silver.ingredients (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_silver_ingredients_bronze_id
    ON silver.ingredients (bronze_id);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.ingredients ADD CONSTRAINT ingredients_bronze_id_unique UNIQUE (bronze_id);

CREATE INDEX IF NOT EXISTS idx_silver_ingredients_usda_fdc_id
    ON silver.ingredients (usda_fdc_id);

COMMENT ON TABLE silver.ingredients IS 'Normalized ingredient master (per 100g nutrition snapshot).';

-- ================================================================================
-- TABLE: silver.ingredient_images
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.ingredient_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_ingredient_id UUID NOT NULL REFERENCES silver.ingredients(id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    image_type TEXT,
    asset_metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_ingredient_images_ingredient
    ON silver.ingredient_images (silver_ingredient_id);

COMMENT ON TABLE silver.ingredient_images IS 'Images associated with ingredients for visual reference.';

-- ================================================================================
-- TABLE: silver.ingredient_nutrition_facts
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.ingredient_nutrition_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_ingredient_id UUID NOT NULL REFERENCES silver.ingredients(id) ON DELETE CASCADE,
    nutrient_name TEXT NOT NULL,
    amount NUMERIC(12,4) NOT NULL,
    unit TEXT NOT NULL,
    per_amount TEXT DEFAULT '100g',
    data_source TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (silver_ingredient_id, nutrient_name, per_amount)
);

CREATE INDEX IF NOT EXISTS idx_silver_ingredient_nutrition_ingredient
    ON silver.ingredient_nutrition_facts (silver_ingredient_id);

COMMENT ON TABLE silver.ingredient_nutrition_facts IS 'Ingredient-level nutrients staged for gold.nutrition_facts.';

-- ================================================================================
-- TABLE: silver.product_categories
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.product_categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    code TEXT,
    name TEXT NOT NULL,
    parent_code TEXT,
    level INTEGER,
    path TEXT[],
    description TEXT,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_product_categories_source
    ON silver.product_categories (source_name, source_record_id);

CREATE INDEX IF NOT EXISTS idx_silver_product_categories_code
    ON silver.product_categories (code);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.product_categories ADD CONSTRAINT product_categories_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.product_categories IS 'Normalized product taxonomy staging table.';

-- ================================================================================
-- TABLE: silver.allergens
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.allergens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    common_names TEXT[],
    category TEXT,
    is_top_9 BOOLEAN,
    severity_typical TEXT,
    description TEXT,
    regulatory_region TEXT,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (code)
);

CREATE INDEX IF NOT EXISTS idx_silver_allergens_code
    ON silver.allergens (code);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.allergens ADD CONSTRAINT allergens_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.allergens IS 'Master allergen reference table for food safety tracking.';

-- ================================================================================
-- TABLE: silver.ingredient_allergens
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.ingredient_allergens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_ingredient_id UUID NOT NULL REFERENCES silver.ingredients(id) ON DELETE CASCADE,
    allergen_code TEXT NOT NULL,
    threshold_ppm NUMERIC(10,2),
    cross_reactivity BOOLEAN,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (silver_ingredient_id, allergen_code)
);

CREATE INDEX IF NOT EXISTS idx_silver_ingredient_allergens_ingredient
    ON silver.ingredient_allergens (silver_ingredient_id);

COMMENT ON TABLE silver.ingredient_allergens IS 'Links ingredients to their allergen content.';

-- ================================================================================
-- TABLE: silver.ingredient_synonyms
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.ingredient_synonyms (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    silver_ingredient_id UUID NOT NULL REFERENCES silver.ingredients(id) ON DELETE CASCADE,
    synonym TEXT NOT NULL,
    language TEXT,
    confidence_score NUMERIC(3,2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (synonym)
);

CREATE INDEX IF NOT EXISTS idx_silver_ingredient_synonyms_ingredient
    ON silver.ingredient_synonyms (silver_ingredient_id);

COMMENT ON TABLE silver.ingredient_synonyms IS 'Alternative names for ingredients across languages.';

-- ================================================================================
-- TABLE: silver.diets
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.diets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT,
    description TEXT,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (code)
);

CREATE INDEX IF NOT EXISTS idx_silver_diets_code
    ON silver.diets (code);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.diets ADD CONSTRAINT diets_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.diets IS 'Master dietary preference reference table.';

-- ================================================================================
-- TABLE: silver.households (MUST BE DEFINED BEFORE REFERENCES)
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.households (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    source_name TEXT,
    source_record_id TEXT,
    household_name TEXT,
    primary_account_email TEXT,
    account_status TEXT,
    household_type TEXT,
    total_members INTEGER,
    location_country TEXT,
    location_region TEXT,
    location_city TEXT,
    location_postal_code TEXT,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_households_email
    ON silver.households (primary_account_email);

CREATE INDEX IF NOT EXISTS idx_silver_households_bronze_id
    ON silver.households (bronze_id);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.households ADD CONSTRAINT households_bronze_id_unique UNIQUE (bronze_id);

COMMENT ON TABLE silver.households IS 'Household/account aggregation for B2C customers.';

-- ================================================================================
-- TABLE: silver.household_preferences
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.household_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    household_id UUID NOT NULL REFERENCES silver.households(id) ON DELETE CASCADE,
    preference_type TEXT,
    preference_value TEXT,
    priority INTEGER,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_household_preferences_household
    ON silver.household_preferences (household_id);

COMMENT ON TABLE silver.household_preferences IS 'Household-level dietary and shopping preferences.';

-- ================================================================================
-- TABLE: silver.household_budgets
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.household_budgets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    household_id UUID NOT NULL REFERENCES silver.households(id) ON DELETE CASCADE,
    budget_type TEXT,
    amount NUMERIC(10,2),
    currency TEXT,
    period TEXT,
    start_date DATE,
    end_date DATE,
    is_active BOOLEAN,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_household_budgets_household
    ON silver.household_budgets (household_id);

COMMENT ON TABLE silver.household_budgets IS 'Budget tracking for household meal planning.';

-- ================================================================================
-- TABLE: silver.b2c_customers
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.b2c_customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bronze_id UUID,
    household_id UUID REFERENCES silver.households(id) ON DELETE SET NULL,
    source_name TEXT,
    source_record_id TEXT,
    customer_type TEXT CHECK (customer_type IN ('b2c', 'b2b', 'unknown')) DEFAULT 'b2c',
    email TEXT,
    full_name TEXT,
    first_name TEXT,
    last_name TEXT,
    birth_month INTEGER,
    birth_year INTEGER,
    date_of_birth DATE,
    age INTEGER,
    gender TEXT,
    phone TEXT,
    household_role TEXT,
    is_profile_owner BOOLEAN,
    account_status TEXT,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_customers_household
    ON silver.b2c_customers (household_id);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_customers_email
    ON silver.b2c_customers (LOWER(email));

CREATE INDEX IF NOT EXISTS idx_silver_b2c_customers_bronze_id
    ON silver.b2c_customers (bronze_id);

-- UNIQUE constraint on bronze_id to enable upsert conflict resolution
ALTER TABLE silver.b2c_customers ADD CONSTRAINT b2c_customers_bronze_id_unique UNIQUE (bronze_id);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_customers_source
    ON silver.b2c_customers (source_name, source_record_id);

COMMENT ON TABLE silver.b2c_customers IS 'Normalized B2C customer profiles linked to households.';
COMMENT ON COLUMN silver.b2c_customers.customer_type IS 'Customer classification aligned with bronze layer (b2c, b2b, unknown).';

-- ================================================================================
-- TABLE: silver.b2c_customer_health_profiles
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.b2c_customer_health_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES silver.b2c_customers(id) ON DELETE CASCADE,
    bronze_health_profile_id UUID,
    height_cm NUMERIC(5,2),
    weight_kg NUMERIC(5,2),
    bmi NUMERIC(4,2),
    bmr NUMERIC(6,2),
    tdee NUMERIC(6,2),
    activity_level TEXT,
    health_goal TEXT,
    target_calories INTEGER,
    target_protein_g NUMERIC(6,2),
    target_carbs_g NUMERIC(6,2),
    target_fat_g NUMERIC(6,2),
    target_fiber_g NUMERIC(5,2),
    target_sodium_mg INTEGER,
    target_sugar_g NUMERIC(5,2),
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_health_profiles_customer
    ON silver.b2c_customer_health_profiles (customer_id);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_health_profiles_bronze
    ON silver.b2c_customer_health_profiles (bronze_health_profile_id);

COMMENT ON TABLE silver.b2c_customer_health_profiles IS 'Health metrics and nutrition targets for B2C customers.';
COMMENT ON COLUMN silver.b2c_customer_health_profiles.bronze_health_profile_id IS 'Links to bronze.raw_customer_health_profiles for lineage tracking.';

-- ================================================================================
-- TABLE: silver.b2c_customer_dietary_preferences
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.b2c_customer_dietary_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES silver.b2c_customers(id) ON DELETE CASCADE,
    diet_code TEXT,
    strictness TEXT,
    start_date DATE,
    is_active BOOLEAN,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (customer_id, diet_code)
);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_dietary_prefs_customer
    ON silver.b2c_customer_dietary_preferences (customer_id);

COMMENT ON TABLE silver.b2c_customer_dietary_preferences IS 'Dietary preferences (vegan, keto, etc.) for B2C customers.';

-- ================================================================================
-- TABLE: silver.b2c_customer_allergens
-- ================================================================================
CREATE TABLE IF NOT EXISTS silver.b2c_customer_allergens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES silver.b2c_customers(id) ON DELETE CASCADE,
    allergen_code TEXT NOT NULL,
    severity TEXT,
    reaction_description TEXT,
    diagnosis_date DATE,
    is_active BOOLEAN,
    metadata JSONB,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (customer_id, allergen_code)
);

CREATE INDEX IF NOT EXISTS idx_silver_b2c_allergens_customer
    ON silver.b2c_customer_allergens (customer_id);

COMMENT ON TABLE silver.b2c_customer_allergens IS 'Customer-specific allergen tracking for safety and personalization.';

-- ================================================================================
-- END OF FILE
-- ================================================================================

