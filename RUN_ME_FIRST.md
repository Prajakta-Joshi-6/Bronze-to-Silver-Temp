# 🚀 START HERE!

## ✨ You Asked, I Delivered!

You wanted the agent to **automatically discover and transform ALL Bronze tables** without manual specification. 

**✅ DONE!** Now you just run ONE command and it does everything! 🎉

---

## 🤖 THE SIMPLEST WAY (AUTO MODE)

### Step 1: Make sure `.env` is configured

Your `.env` file should have:
```bash
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_actual_key_here
```

### Step 2: Run this ONE command:

```bash
python -m bronze_to_silver.auto_orchestrator
```

**That's it!** The agent will:
1. 🔍 Scan all Bronze tables for data
2. 🗺️ Auto-map Bronze → Silver tables
3. 🚀 Transform EVERYTHING automatically
4. 📊 Show you a complete summary

---

## 📝 Test Commands (Copy & Paste)

### Option 1: Preview (Dry Run) - SAFE!

```bash
cd /Users/prajaktajoshi/Desktop/bronze-to-silver
python -m bronze_to_silver.auto_orchestrator --dry-run --batch-size 5
```

**What it does:** Shows what WOULD happen without writing to database

---

### Option 2: Small Batch Test

```bash
python -m bronze_to_silver.auto_orchestrator --batch-size 10
```

**What it does:** Transforms up to 10 records from EACH Bronze table

---

### Option 3: Full Auto with AI Features

```bash
python -m bronze_to_silver.auto_orchestrator \
  --enable-schema-diff \
  --enable-dq-generation \
  --batch-size 100
```

**What it does:** 
- Detects new fields in payloads
- Suggests new DQ rules
- Transforms 100 records per table

---

## 🎯 What You'll See

```
🤖 AGENTIC AUTO-DISCOVERY ORCHESTRATOR
===============================================================================

🔍 Auto-discovering Bronze tables with data...
   ✅ raw_recipes: 150 records
   ✅ raw_products: 500 records
   ⊘ raw_ingredients: empty (skipping)

🚀 Starting transformation for 2 table(s)...

📊 Processing: raw_recipes → silver.recipes
   ✅ Completed: 150 records written

📊 Processing: raw_products → silver.products
   ✅ Completed: 500 records written

🎉 AUTO-TRANSFORMATION COMPLETE
   - Tables processed: 2
   - Total records: 650
```

---

## ⚡ Quick Comparison

### ❌ OLD WAY (Manual):
```bash
# Had to run separately for EACH table:
python -m bronze_to_silver.orchestrator --source-table bronze.raw_recipes --target-table recipes
python -m bronze_to_silver.orchestrator --source-table bronze.raw_products --target-table products
python -m bronze_to_silver.orchestrator --source-table bronze.raw_ingredients --target-table ingredients
# ... repeat for 8 tables!
```

### ✅ NEW WAY (Auto):
```bash
# ONE command for ALL tables:
python -m bronze_to_silver.auto_orchestrator
```

---

## 📚 Documentation

- **AUTO_MODE_GUIDE.md** - Complete auto mode documentation
- **README.md** - Full pipeline documentation
- **QUICKSTART.md** - 5-minute setup guide
- **TEST_GUIDE.md** - Testing scenarios

---

## 🐛 Troubleshooting

### "No Bronze tables with data found!"

**Solution:** Run prebronze-to-bronze pipeline first, or insert sample data:

```sql
INSERT INTO bronze.raw_recipes (
    source_name, source_record_id, raw_payload, nutrition_payload,
    payload_language, ingestion_run_id, data_hash
) VALUES (
    'test', 'recipe_001',
    '{"title": "Test Recipe", "cuisine": "Italian", "ingredients": ["pasta"]}'::jsonb,
    '{"calories": 450}'::jsonb,
    'en', gen_random_uuid(), md5(random()::text)
);
```

### "Supabase credentials not provided"

**Solution:** Check `.env` file exists and has correct values

### "ModuleNotFoundError"

**Solution:** 
```bash
pip install -r requirements.txt
```

---

## 🎉 Ready to Run?

**Copy this command and run it now:**

```bash
cd /Users/prajaktajoshi/Desktop/bronze-to-silver
python -m bronze_to_silver.auto_orchestrator --dry-run --batch-size 5
```

This will show you what would be transformed without actually writing to the database!

---

**Questions? Check AUTO_MODE_GUIDE.md for detailed examples! 🚀**

