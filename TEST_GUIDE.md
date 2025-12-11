# Bronze-to-Silver Pipeline Testing Guide

## Prerequisites Checklist

Before testing, ensure you have:

- [ ] Python 3.9+ installed
- [ ] Virtual environment activated
- [ ] Dependencies installed (`pip install -r requirements.txt`)
- [ ] `.env` file configured with Supabase credentials
- [ ] Bronze table(s) with sample data in Supabase

---

## Step 1: Environment Setup

```bash
# Navigate to project
cd /Users/prajaktajoshi/Desktop/bronze-to-silver

# Create and activate virtual environment (if not done)
python -m venv venv
source venv/bin/activate  # macOS/Linux
# venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Create .env file
cp .env.example .env
```

**Edit `.env` file:**
```bash
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key_here
OPENAI_API_KEY=sk-your-key-here  # Optional for basic testing
```

---

## Step 2: Verify Bronze Data Exists

Before testing, check that you have data in Bronze:

```sql
-- Run in Supabase SQL Editor
SELECT 
    'raw_recipes' as table_name, 
    COUNT(*) as record_count 
FROM bronze.raw_recipes
UNION ALL
SELECT 
    'raw_products', 
    COUNT(*) 
FROM bronze.raw_products
UNION ALL
SELECT 
    'raw_ingredients', 
    COUNT(*) 
FROM bronze.raw_ingredients;
```

**If you don't have Bronze data yet**, you need to:
1. Use the prebronze-to-bronze pipeline first to populate Bronze tables
2. Or manually insert sample Bronze records (see Step 3 below)

---

## Step 3: Insert Sample Bronze Data (If Needed)

If you don't have Bronze data, insert a sample recipe:

```sql
-- Insert sample Bronze recipe
INSERT INTO bronze.raw_recipes (
    id,
    source_name,
    source_record_id,
    raw_payload,
    nutrition_payload,
    payload_language,
    ingestion_run_id,
    data_hash
) VALUES (
    gen_random_uuid(),
    'test_vendor',
    'recipe_001',
    '{
        "title": "Classic Spaghetti Carbonara",
        "description": "Traditional Italian pasta dish",
        "cuisine": "Italian",
        "difficulty": "medium",
        "prep_time": "15",
        "cook_time": "20",
        "servings": 4,
        "ingredients": [
            "400g spaghetti",
            "200g bacon",
            "4 eggs",
            "100g parmesan cheese",
            "black pepper",
            "salt"
        ],
        "instructions": [
            "Boil pasta in salted water",
            "Cook bacon until crispy",
            "Beat eggs with parmesan",
            "Mix hot pasta with bacon",
            "Add egg mixture off heat",
            "Serve immediately"
        ],
        "meal_type": "dinner",
        "image_url": "https://example.com/carbonara.jpg"
    }'::jsonb,
    '{
        "calories": 450,
        "protein": 25,
        "carbs": 55,
        "fat": 18,
        "sodium": 650
    }'::jsonb,
    'en',
    gen_random_uuid(),
    md5(random()::text)
);
```

**Verify insertion:**
```sql
SELECT id, source_name, raw_payload->>'title' as title 
FROM bronze.raw_recipes 
WHERE source_name = 'test_vendor';
```

---

## Step 4: Test Scenarios

### **Test 1: Dry Run (No Database Writes)**

Perfect for first test - see what would happen without making changes:

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 5 \
  --dry-run \
  --log-level DEBUG
```

**Expected Output:**
```
=== TOOL 1: Fetching Bronze Records ===
Fetched 5 records from bronze.raw_recipes

=== TOOL 2: Flattening Payloads ===
Flattened 5 records with 0 unmapped fields

=== TOOL 3: Inferring and Applying Tags ===
Applied 15 tags across 5 recipes

=== TOOL 7: Loading into Silver ===
DRY RUN: Skipping actual database writes

TRANSFORMATION SUMMARY
📊 Records Processed:
   - Bronze records fetched: 5
   - Silver records written: 5  (DRY RUN - not actually written)
```

✅ **Success Criteria**: No errors, sees your Bronze records, shows transformation summary

---

### **Test 2: Small Batch Transformation (Real Write)**

Transform just a few records to Silver:

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 5 \
  --log-level INFO
```

**Expected Output:**
```
=== TOOL 7: Loading into Silver ===
Loaded 5 records to silver.recipes
Loaded 3 DQ issues
Loaded 35 nutrition fact records

✅ Transformation completed!
   - Records written: 5
   - DQ issues: 3
   - Nutrition facts: 35
```

**Verify in Supabase:**
```sql
-- Check Silver recipes
SELECT 
    id,
    title,
    cuisine,
    difficulty,
    prep_time_minutes,
    cook_time_minutes,
    diet_tags,
    allergen_tags,
    quality_score
FROM silver.recipes
ORDER BY inserted_at DESC
LIMIT 5;

-- Check DQ issues
SELECT 
    r.title,
    dq.issue_code,
    dq.issue_detail
FROM silver.data_quality_issues dq
JOIN silver.recipes r ON r.id = dq.silver_recipe_id
ORDER BY dq.created_at DESC;

-- Check nutrition facts
SELECT 
    r.title,
    nf.nutrient_name,
    nf.amount,
    nf.unit,
    nf.per_amount
FROM silver.recipe_nutrition_facts nf
JOIN silver.recipes r ON r.id = nf.silver_recipe_id
WHERE r.title LIKE '%Carbonara%'
ORDER BY nf.nutrient_name;
```

✅ **Success Criteria**: 
- Silver records exist
- DQ issues logged (if any validation failures)
- Nutrition facts extracted
- Tags populated (diet_tags, allergen_tags arrays)

---

### **Test 3: With Agentic Features (Schema Diff + DQ Generation)**

Test LLM-powered features:

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 5 \
  --enable-schema-diff \
  --enable-dq-generation \
  --use-graph \
  --log-level INFO
```

**Expected Output:**
```
Initialized LLM: gpt-4o-mini
Building LangGraph workflow...

=== TOOL 2: Flattening Payloads ===
Detected 2 unmapped fields
🔍 Schema diff detected: 2 new fields

=== TOOL 5: Validating Data Quality ===
💡 Agent suggested 1 new DQ rules

TRANSFORMATION SUMMARY
🔍 Schema Diff:
   - 2 new fields detected
💡 Suggested DQ Rules:
   - 1 new rules suggested by agent
```

✅ **Success Criteria**: 
- LLM initializes successfully
- Schema diff detection works (if new fields exist)
- DQ rule suggestions appear (if anomalies found)

---

### **Test 4: Products Transformation**

Test with a different table type:

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_products \
  --target-table products \
  --batch-size 10 \
  --log-level INFO
```

---

### **Test 5: Programmatic Usage**

Test using Python directly:

```bash
python example_usage.py
```

Or create a custom test script:

```python
# test_transformation.py
from bronze_to_silver.orchestrator import run_sequential, initialize_llm
from bronze_to_silver.utils import create_supabase_client, load_all_configs
from bronze_to_silver.state import SilverTransformState
import os
from uuid import uuid4

# Load configs
configs = load_all_configs()

# Connect to Supabase
supabase_client = create_supabase_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
)

# Build state
state: SilverTransformState = {
    "source_table": "bronze.raw_recipes",
    "target_silver_table": "recipes",
    "transformation_run_id": str(uuid4()),
    "batch_size": 5,
    "dry_run": True,  # Safe dry run
    "config": configs,
    "supabase_client": supabase_client,
    "llm": None,
}

# Run
final_state = run_sequential(state)

# Print results
print(f"Records fetched: {final_state.get('records_fetched')}")
print(f"Tags applied: {final_state.get('tags_applied')}")
print(f"DQ issues: {len(final_state.get('dq_issues', []))}")
```

Run it:
```bash
python test_transformation.py
```

---

## Step 5: Verify Results

### **Check Silver Tables**

```sql
-- View transformed recipes with tags
SELECT 
    title,
    cuisine,
    difficulty,
    prep_time_minutes,
    cook_time_minutes,
    servings,
    calories,
    diet_tags,
    allergen_tags,
    flag_tags,
    quality_score,
    inserted_at
FROM silver.recipes
ORDER BY inserted_at DESC
LIMIT 10;
```

### **Check Data Quality Issues**

```sql
-- Group issues by code
SELECT 
    issue_code,
    COUNT(*) as count,
    STRING_AGG(DISTINCT issue_detail, '; ') as details
FROM silver.data_quality_issues
GROUP BY issue_code
ORDER BY count DESC;
```

### **Check Nutrition Facts**

```sql
-- Nutrition summary per recipe
SELECT 
    r.title,
    COUNT(nf.id) as nutrient_count,
    ARRAY_AGG(nf.nutrient_name ORDER BY nf.nutrient_name) as nutrients
FROM silver.recipes r
LEFT JOIN silver.recipe_nutrition_facts nf ON r.id = nf.silver_recipe_id
GROUP BY r.id, r.title
ORDER BY r.inserted_at DESC
LIMIT 10;
```

### **Check Tag Distribution**

```sql
-- Diet tag distribution
SELECT 
    UNNEST(diet_tags) as diet_tag,
    COUNT(*) as recipe_count
FROM silver.recipes
WHERE diet_tags IS NOT NULL
GROUP BY diet_tag
ORDER BY recipe_count DESC;

-- Allergen tag distribution
SELECT 
    UNNEST(allergen_tags) as allergen_tag,
    COUNT(*) as recipe_count
FROM silver.recipes
WHERE allergen_tags IS NOT NULL
GROUP BY allergen_tag
ORDER BY recipe_count DESC;
```

---

## Troubleshooting Common Issues

### **Issue 1: "Supabase credentials not provided"**

**Solution:**
```bash
# Check .env file exists
cat .env

# Verify values are set
echo $SUPABASE_URL
echo $SUPABASE_SERVICE_ROLE_KEY

# Or set explicitly:
export SUPABASE_URL="https://your-project.supabase.co"
export SUPABASE_SERVICE_ROLE_KEY="your_key_here"
```

---

### **Issue 2: "No bronze records to flatten"**

**Cause:** Bronze table is empty or query returned no results

**Solution:**
```sql
-- Check if Bronze table exists and has data
SELECT COUNT(*) FROM bronze.raw_recipes;

-- If empty, insert sample data (see Step 3)
```

---

### **Issue 3: "ModuleNotFoundError: No module named 'langgraph'"**

**Solution:**
```bash
# Reinstall dependencies
pip install -r requirements.txt

# Or install individually
pip install langgraph langchain langchain-openai supabase
```

---

### **Issue 4: "Failed to upsert batch"**

**Cause:** Schema mismatch or missing Silver tables

**Solution:**
```sql
-- Verify Silver schema is deployed
SELECT table_name 
FROM information_schema.tables 
WHERE table_schema = 'silver';

-- Should see: recipes, data_quality_issues, recipe_nutrition_facts, etc.

-- If missing, run silver-schema-v4-complete.sql
```

---

### **Issue 5: "LLM features requested but initialization failed"**

**Cause:** Missing or invalid OpenAI API key

**Solution:**
```bash
# Check if key is set
echo $OPENAI_API_KEY

# Add to .env
OPENAI_API_KEY=sk-your-actual-key-here

# Or run without LLM features:
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 5
# (omit --enable-schema-diff and --enable-dq-generation)
```

---

### **Issue 6: Permission Errors**

**Cause:** Using anon key instead of service role key

**Solution:**
```bash
# Use service_role key (not anon key) in .env
SUPABASE_SERVICE_ROLE_KEY=eyJhbGc...  # Starts with eyJ, long key
```

---

## Test Checklist

After running tests, verify:

- [ ] Bronze records fetched successfully
- [ ] Payloads flattened to typed columns
- [ ] Tags applied (diet_tags, allergen_tags, flag_tags)
- [ ] Values normalized (cuisines, difficulty standardized)
- [ ] DQ issues detected and logged
- [ ] Nutrition facts extracted
- [ ] Silver records written to database
- [ ] Quality scores calculated (0-100 range)
- [ ] No Python errors or exceptions
- [ ] Logs show expected flow through all 7 tools

---

## Next Steps After Successful Testing

1. **Process Full Dataset:**
   ```bash
   python -m bronze_to_silver.orchestrator \
     --source-table bronze.raw_recipes \
     --target-table recipes \
     --batch-size 100
   ```

2. **Set Up Automation:**
   - Cron job for scheduled runs
   - Airflow/Prefect DAG
   - Triggered by Bronze writes

3. **Customize Configuration:**
   - Add custom DQ rules to `dq_rules.yaml`
   - Adjust tag inference rules
   - Add normalization mappings

4. **Monitor and Optimize:**
   - Track quality scores over time
   - Review suggested DQ rules
   - Handle schema diffs
   - Tune batch sizes for performance

---

## Quick Reference Commands

```bash
# Dry run test
python -m bronze_to_silver.orchestrator --source-table bronze.raw_recipes --target-table recipes --batch-size 5 --dry-run

# Small batch real transform
python -m bronze_to_silver.orchestrator --source-table bronze.raw_recipes --target-table recipes --batch-size 5

# Full featured
python -m bronze_to_silver.orchestrator --source-table bronze.raw_recipes --target-table recipes --enable-schema-diff --enable-dq-generation --use-graph

# Products
python -m bronze_to_silver.orchestrator --source-table bronze.raw_products --target-table products --batch-size 10

# Ingredients
python -m bronze_to_silver.orchestrator --source-table bronze.raw_ingredients --target-table ingredients --batch-size 50
```

---

**Happy Testing! 🚀**

