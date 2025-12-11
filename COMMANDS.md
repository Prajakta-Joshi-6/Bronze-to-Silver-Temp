# 🚀 Quick Command Reference

## Auto Mode (Recommended)

Transform **ALL** Bronze tables automatically:

```bash
# Dry run (preview only)
python -m bronze_to_silver.auto_orchestrator --dry-run --batch-size 5

# Real transformation (incremental - only new records)
python -m bronze_to_silver.auto_orchestrator --batch-size 100

# Full refresh (reprocess all records)
python -m bronze_to_silver.auto_orchestrator --reprocess-all --batch-size 100

# With agentic features
python -m bronze_to_silver.auto_orchestrator \
  --enable-schema-diff \
  --enable-dq-generation
```

### Incremental Processing (Default)

By default, the pipeline processes **only new records** not already in Silver:
- ✅ Faster execution (skips existing records)
- ✅ Safe (uses upsert to prevent duplicates)
- ✅ Efficient for regular runs

**To force full refresh:**
```bash
python -m bronze_to_silver.auto_orchestrator --reprocess-all
```

---

## Manual Mode (Specific Table)

Transform one table at a time:

```bash
# Recipes
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes

# Products
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_products \
  --target-table products

# Ingredients
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_ingredients \
  --target-table ingredients
```

---

## Help

```bash
# Auto mode help
python -m bronze_to_silver.auto_orchestrator --help

# Manual mode help
python -m bronze_to_silver.orchestrator --help
```

---

## First Time Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure .env
# Edit .env with your Supabase credentials

# 3. Test
python -m bronze_to_silver.auto_orchestrator --dry-run --batch-size 5
```

