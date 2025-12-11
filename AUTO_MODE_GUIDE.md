# 🤖 Auto-Discovery Mode Guide

## Overview

The **Auto-Discovery Orchestrator** is a truly agentic system that:
- ✅ **Discovers** which Bronze tables have data
- ✅ **Maps** them automatically to Silver tables
- ✅ **Transforms** everything in one run
- ✅ **No manual specification** needed!

---

## 🆚 Auto Mode vs Manual Mode

| Feature | Auto Mode | Manual Mode |
|---------|-----------|-------------|
| **Command** | `python -m bronze_to_silver.auto_orchestrator` | `python -m bronze_to_silver.orchestrator --source-table ... --target-table ...` |
| **Table Discovery** | ✅ Automatic | ❌ Must specify |
| **Multi-Table** | ✅ All tables in one run | ❌ One table per run |
| **Agentic** | ✅ Fully autonomous | 🔶 Semi-autonomous |
| **Use Case** | Production batch processing | Debugging specific table |

---

## 🚀 Quick Start

### 1. Dry Run (Preview)

See what would be transformed without writing to database:

```bash
python -m bronze_to_silver.auto_orchestrator --dry-run
```

**Output:**
```
🔍 Auto-discovering Bronze tables with data...
   ✅ raw_recipes: 150 records
   ✅ raw_products: 500 records
   ⊘ raw_ingredients: empty (skipping)
   ⊘ raw_allergens: empty (skipping)

🚀 Starting transformation for 2 table(s)...

===============================================================================
📊 Processing: raw_recipes → silver.recipes
   Records available: 150
===============================================================================
...

🎉 AUTO-TRANSFORMATION COMPLETE
===============================================================================

📊 Overall Summary:
   - Tables processed: 2
   - Total records fetched: 150
   - Total records written: 150
   - Total DQ issues found: 12
   - Total nutrition facts: 1050

📋 Per-Table Results:
   Table                     Fetched    Written    DQ Issues    Duration  
   ------------------------- ---------- ---------- ------------ ----------
   raw_recipes → recipes     150        150        12           15.23s
   raw_products → products   500        500        8            45.67s
```

---

### 2. Real Transformation (Small Batch)

```bash
python -m bronze_to_silver.auto_orchestrator --batch-size 10
```

This will:
- Fetch up to 10 records from EACH Bronze table
- Transform them to Silver
- Write to database

---

### 3. Full Transformation with Agentic Features

```bash
python -m bronze_to_silver.auto_orchestrator \
  --enable-schema-diff \
  --enable-dq-generation \
  --batch-size 100
```

Enables:
- **Schema diff detection**: LLM analyzes new fields
- **DQ rule generation**: Agent suggests new rules from anomalies
- Larger batch size

---

## 📊 What Gets Transformed

Auto mode processes these Bronze → Silver mappings:

| Bronze Table | Silver Table | Features |
|--------------|--------------|----------|
| `raw_recipes` | `recipes` | Tags, nutrition, DQ |
| `raw_products` | `products` | Nutrition, DQ |
| `raw_ingredients` | `ingredients` | Nutrition (per 100g), DQ |
| `raw_product_categories` | `product_categories` | DQ |
| `raw_allergens` | `allergens` | DQ |
| `raw_diets` | `diets` | DQ |
| `raw_households` | `households` | DQ |
| `raw_customers` | `b2c_customers` | DQ |

---

## 🎯 Common Use Cases

### Use Case 1: Daily Batch Processing

Transform all new Bronze data from last 24 hours:

```bash
# Run via cron job at 2 AM daily
0 2 * * * cd /path/to/bronze-to-silver && python -m bronze_to_silver.auto_orchestrator --batch-size 1000
```

### Use Case 2: Initial Bulk Load

Load all historical Bronze data to Silver:

```bash
python -m bronze_to_silver.auto_orchestrator --batch-size 500
```

### Use Case 3: Testing with Small Sample

Test transformations with small batch:

```bash
python -m bronze_to_silver.auto_orchestrator --batch-size 5 --dry-run
```

### Use Case 4: Schema Evolution Detection

Check for new fields in Bronze payloads:

```bash
python -m bronze_to_silver.auto_orchestrator \
  --enable-schema-diff \
  --batch-size 100 \
  --dry-run
```

---

## 🔍 How Auto-Discovery Works

### Step 1: Discovery Phase

Agent queries each Bronze table:

```sql
SELECT COUNT(*) FROM bronze.raw_recipes;
SELECT COUNT(*) FROM bronze.raw_products;
-- ... for all 8 tables
```

### Step 2: Mapping Phase

Agent uses built-in mapping:

```python
BRONZE_TO_SILVER_MAP = {
    "raw_recipes": "recipes",
    "raw_products": "products",
    "raw_ingredients": "ingredients",
    # ... etc
}
```

### Step 3: Transformation Phase

For each table with data:
1. Fetch records (up to `batch_size`)
2. Run 7-tool pipeline
3. Write to Silver
4. Collect metrics

### Step 4: Summary Phase

Aggregate results across all tables and display summary.

---

## 📈 Performance Considerations

### Batch Size Recommendations

| Bronze Records | Recommended Batch Size | Estimated Time |
|----------------|------------------------|----------------|
| < 100 | 50 | < 1 min |
| 100 - 1,000 | 100 | 2-5 min |
| 1,000 - 10,000 | 200 | 10-30 min |
| > 10,000 | 500 | 1-2 hours |

### Memory Usage

Auto mode processes tables **sequentially**, so memory usage is the same as manual mode for one table at a time.

---

## ✅ Verification Queries

After auto-transformation, verify results:

```sql
-- Check all Silver tables were populated
SELECT 
    'recipes' as table_name, COUNT(*) as count FROM silver.recipes
UNION ALL
SELECT 'products', COUNT(*) FROM silver.products
UNION ALL
SELECT 'ingredients', COUNT(*) FROM silver.ingredients
UNION ALL
SELECT 'product_categories', COUNT(*) FROM silver.product_categories
UNION ALL
SELECT 'allergens', COUNT(*) FROM silver.allergens
UNION ALL
SELECT 'diets', COUNT(*) FROM silver.diets
UNION ALL
SELECT 'households', COUNT(*) FROM silver.households
UNION ALL
SELECT 'b2c_customers', COUNT(*) FROM silver.b2c_customers;

-- Check DQ issues across all tables
SELECT 
    r.title as recipe,
    dq.issue_code,
    dq.issue_detail
FROM silver.data_quality_issues dq
JOIN silver.recipes r ON r.id = dq.silver_recipe_id
LIMIT 10;

-- Check average quality scores by table
SELECT 
    'recipes' as table_name,
    ROUND(AVG(quality_score), 2) as avg_quality,
    COUNT(*) as count
FROM silver.recipes
UNION ALL
SELECT 
    'products',
    ROUND(AVG(quality_score), 2),
    COUNT(*)
FROM silver.products;
```

---

## 🐛 Troubleshooting

### Issue: "No Bronze tables with data found!"

**Cause:** Bronze database is empty

**Solution:**
1. Run prebronze-to-bronze pipeline first
2. Or manually insert sample Bronze data

```sql
-- Check Bronze tables
SELECT COUNT(*) FROM bronze.raw_recipes;
```

---

### Issue: Some tables skipped

**Cause:** Those tables have no data (expected behavior)

**Solution:** This is normal! Agent only processes tables with data.

---

### Issue: Transformation failed for one table

**Cause:** Schema mismatch or data quality issue

**Solution:** Check logs for specific error:
```bash
python run_auto_transform.py --log-level DEBUG
```

Agent will continue processing other tables even if one fails.

---

## 🎛️ All Command-Line Options

```bash
python -m bronze_to_silver.auto_orchestrator [OPTIONS]

Options:
  --batch-size INT           Records per batch per table (default: 100)
  --enable-schema-diff       Enable schema diff detection
  --enable-dq-generation     Enable DQ rule generation
  --dry-run                  Preview without writing to database
  --log-level LEVEL          DEBUG, INFO, WARNING, ERROR (default: INFO)
  --supabase-url URL         Override Supabase URL
  --supabase-key KEY         Override Supabase key
  --openai-model MODEL       OpenAI model name (default: gpt-4o-mini)
  -h, --help                 Show help message
```

---

## 📊 Example Output

### Successful Auto-Transformation

```
🤖 AGENTIC AUTO-DISCOVERY ORCHESTRATOR
===============================================================================
Automatically discovering and transforming all Bronze tables...

🔍 Auto-discovering Bronze tables with data...
   ✅ raw_recipes: 250 records
   ✅ raw_products: 1000 records
   ✅ raw_ingredients: 500 records
   ⊘ raw_allergens: empty (skipping)
   ⊘ raw_diets: empty (skipping)

🚀 Starting transformation for 3 table(s)...

===============================================================================
📊 Processing: raw_recipes → silver.recipes
   Records available: 250
===============================================================================
=== TOOL 1: Fetching Bronze Records ===
Fetched 100 records from bronze.raw_recipes
...
✅ Completed raw_recipes: 100 records written

===============================================================================
📊 Processing: raw_products → silver.products
   Records available: 1000
===============================================================================
...
✅ Completed raw_products: 100 records written

===============================================================================
📊 Processing: raw_ingredients → silver.ingredients
   Records available: 500
===============================================================================
...
✅ Completed raw_ingredients: 100 records written

🎉 AUTO-TRANSFORMATION COMPLETE
===============================================================================

📊 Overall Summary:
   - Tables processed: 3
   - Total records fetched: 300
   - Total records written: 300
   - Total DQ issues found: 25
   - Total nutrition facts: 2100

📋 Per-Table Results:
   Table                          Fetched    Written    DQ Issues    Duration  
   ------------------------------ ---------- ---------- ------------ ----------
   raw_recipes → recipes          100        100        15           12.45s
   raw_products → products        100        100        8            18.32s
   raw_ingredients → ingredients  100        100        2            9.87s

⏱️  Total Execution Time: 40.64 seconds (0.68 minutes)
===============================================================================

🎉 Auto-discovery orchestrator completed successfully!
```

---

## 🚀 Production Deployment

### Cron Job Example

```bash
# /etc/cron.d/bronze-to-silver
# Run every 6 hours
0 */6 * * * cd /path/to/bronze-to-silver && /path/to/venv/bin/python -m bronze_to_silver.auto_orchestrator --batch-size 500 >> /var/log/bronze-to-silver.log 2>&1
```

### Airflow DAG Example

```python
from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime, timedelta

default_args = {
    'owner': 'data-team',
    'depends_on_past': False,
    'start_date': datetime(2025, 1, 1),
    'email_on_failure': True,
    'retries': 2,
    'retry_delay': timedelta(minutes=5),
}

dag = DAG(
    'bronze_to_silver_auto',
    default_args=default_args,
    schedule_interval='0 2 * * *',  # Daily at 2 AM
    catchup=False,
)

transform_task = BashOperator(
    task_id='auto_transform',
    bash_command='cd /path/to/bronze-to-silver && python -m bronze_to_silver.auto_orchestrator --batch-size 1000',
    dag=dag,
)
```

---

## 💡 Best Practices

1. **Start with dry-run** to preview results
2. **Use small batch sizes** for testing (5-10 records)
3. **Enable agentic features** for production (schema diff, DQ generation)
4. **Monitor logs** for schema changes and DQ issues
5. **Review suggested DQ rules** and add to config
6. **Run regularly** (daily/hourly) for incremental processing

---

**Happy Auto-Transforming! 🎉**

