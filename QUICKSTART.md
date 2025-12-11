# Quick Start Guide

Get the Bronze-to-Silver pipeline running in 5 minutes!

## Prerequisites Checklist

- [ ] Python 3.9+ installed
- [ ] Supabase project with Bronze and Silver schemas deployed
- [ ] OpenAI API key (optional, for agentic features)

## Step 1: Setup Environment

```bash
# Clone or navigate to repository
cd bronze-to-silver

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Step 2: Configure Credentials

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your credentials
# Required:
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key_here

# Optional (for AI features):
OPENAI_API_KEY=sk-your-key-here
```

## Step 3: Verify Bronze Data

Make sure you have data in your Bronze tables:

```sql
-- Check Bronze recipes
SELECT COUNT(*) FROM bronze.raw_recipes;

-- View sample Bronze record
SELECT id, source_name, raw_payload::text 
FROM bronze.raw_recipes 
LIMIT 1;
```

## Step 4: Run Your First Transformation

### 🤖 AUTO MODE (Recommended) - Simplest Way!

The agent discovers and transforms ALL Bronze tables automatically:

```bash
# Just run this - no table specification needed!
python -m bronze_to_silver.auto_orchestrator --batch-size 10 --dry-run
```

**What happens:**
- Agent scans Bronze database for tables with data
- Automatically maps: raw_recipes→recipes, raw_products→products, etc.
- Transforms everything in one go!

### Manual Mode (If you want specific table only)

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 10
```

### With All Features Enabled

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 10 \
  --enable-schema-diff \
  --enable-dq-generation \
  --use-graph
```

### Dry Run (Preview Only)

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 5 \
  --dry-run
```

## Step 5: Verify Results

Check your Silver tables:

```sql
-- Check Silver recipes
SELECT COUNT(*) FROM silver.recipes;

-- View transformed recipe
SELECT 
    id,
    title,
    cuisine,
    difficulty,
    prep_time_minutes,
    diet_tags,
    quality_score
FROM silver.recipes
LIMIT 5;

-- Check data quality issues
SELECT 
    issue_code,
    issue_detail,
    COUNT(*) as count
FROM silver.data_quality_issues
GROUP BY issue_code, issue_detail
ORDER BY count DESC;

-- Check nutrition facts
SELECT 
    nutrient_name,
    amount,
    unit,
    per_amount
FROM silver.recipe_nutrition_facts
WHERE silver_recipe_id = 'some-uuid'
LIMIT 10;
```

## Common Use Cases

### Transform Products

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_products \
  --target-table products \
  --batch-size 50
```

### Transform Ingredients

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_ingredients \
  --target-table ingredients \
  --batch-size 100
```

### Transform Customers

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_customers \
  --target-table b2c_customers \
  --batch-size 100
```

## Troubleshooting

### Issue: "Supabase credentials not provided"

**Solution**: Make sure `.env` file exists and contains:
```bash
SUPABASE_URL=...
SUPABASE_SERVICE_ROLE_KEY=...
```

### Issue: "No bronze records to flatten"

**Solution**: Check if Bronze table has data:
```sql
SELECT COUNT(*) FROM bronze.raw_recipes;
```

### Issue: "LLM features requested but initialization failed"

**Solution**: 
1. Add OpenAI key to `.env`: `OPENAI_API_KEY=sk-...`
2. Or run without LLM features (remove `--enable-schema-diff` and `--enable-dq-generation`)

### Issue: "Failed to upsert batch"

**Solution**: Check Supabase logs and verify:
1. Silver schema is deployed
2. Service role key has write permissions
3. No data type mismatches

## Understanding the Output

When you run the pipeline, you'll see output like:

```
===========================================
Bronze-to-Silver Transformation Pipeline Starting
===========================================
Transformation Run ID: 123e4567-e89b-12d3-a456-426614174000
Loading configuration files...
Loaded 4 configuration files
Connecting to Supabase...
Supabase client created successfully

=== TOOL 1: Fetching Bronze Records ===
Fetched 10 records from bronze.raw_recipes

=== TOOL 2: Flattening Payloads ===
Flattened 10 records with 2 unmapped fields

=== TOOL 3: Inferring and Applying Tags ===
Applied 45 tags across 10 recipes

=== TOOL 4: Normalizing Semantic Values ===
Normalized 3 field types across 10 records

=== TOOL 5: Validating Data Quality ===
Found 5 DQ issues across 10 records

=== TOOL 6: Extracting Nutrition Facts ===
Extracted 70 nutrition fact records

=== TOOL 7: Loading into Silver ===
Loaded 10 records to silver.recipes
Loaded 5 DQ issues
Loaded 70 nutrition fact records

================================================================================
TRANSFORMATION SUMMARY
================================================================================

📊 Records Processed:
   - Bronze records fetched: 10
   - Silver records written: 10
   - DQ issues written: 5
   - Nutrition facts written: 70

🏷️  Tags Applied:
   - diet_tags: 15 tags across 5 unique types
   - allergen_tags: 20 tags across 6 unique types
   - flag_tags: 10 tags across 4 unique types

✅ Data Quality:
   - Total issues found: 5
   - Average quality score: 88.50/100

⏱️  Execution Time: 12.34 seconds (0.21 minutes)
================================================================================
```

## Next Steps

1. ✅ **Successful run**: Increase `--batch-size` and process more records
2. 📊 **Analyze results**: Query Silver tables to see transformed data
3. 🔧 **Customize config**: Edit YAML files in `bronze_to_silver/config/`
4. 🚀 **Automate**: Set up scheduled runs (cron, Airflow, etc.)

## Need Help?

- 📖 Full documentation: [README.md](README.md)
- 📚 Technical docs: [bronze_to_silver/docs/bronze_to_silver_orchestrator.md](bronze_to_silver/docs/bronze_to_silver_orchestrator.md)
- 🐛 Check logs for detailed error messages
- 💬 Contact Data Engineering Team

---

**Happy Transforming! 🎉**

