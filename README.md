# Bronze-to-Silver Transformation Pipeline

An intelligent, agentic data transformation pipeline that converts Bronze layer JSONB payloads into typed, normalized Silver layer records with automated data quality tracking, tag inference, and semantic normalization.

## 🚀 Overview

This pipeline transforms raw Bronze data into clean, structured Silver records using:
- **LangGraph orchestration** for intelligent workflow management
- **LLM-powered agents** for semantic operations (schema diff detection, tag inference, normalization)
- **Automated data quality** validation and issue tracking
- **Nutrition fact extraction** into normalized tables
- **Think-React pattern** for adaptive decision-making

## 📋 Features

### Core Transformation
- ✅ Flatten JSONB payloads to typed columns
- ✅ Extract nutrition facts to separate tables
- ✅ Preserve data lineage (bronze_id tracking)
- ✅ Handle nested structures (instructions, ingredients as JSONB)

### Agentic Capabilities
- 🤖 **Schema Diff Detection**: Auto-detect new fields in payloads
- 🤖 **Tag Inference**: Automatically populate diet_tags, allergen_tags, flag_tags
- 🤖 **Semantic Normalization**: Standardize cuisines, difficulty levels, meal types
- 🤖 **Dynamic DQ Rules**: Generate new data quality rules from anomaly patterns

### Data Quality
- ✅ Configurable DQ rule engine
- ✅ Quality scoring (0-100) per record
- ✅ Issue tracking in `silver.data_quality_issues`
- ✅ Multiple severity levels (error, warning, info)

## 🏗️ Architecture

```
Bronze Records (JSONB) → [Agent with 7 Tools] → Silver Records (Typed)
                              ↓
                    ┌─────────┴─────────┐
                    │                   │
              Data Quality        Nutrition Facts
                 Issues              Tables
```

### Tool Pipeline

1. **fetch_bronze_records**: Query Bronze table for records to transform
2. **flatten_payloads**: Extract JSONB → typed columns with schema diff detection
3. **infer_and_apply_tags**: Populate diet/allergen/flag tags using rules + LLM
4. **normalize_semantic_values**: Standardize cuisines, difficulty, meal types
5. **validate_data_quality**: Run DQ rules and generate quality scores
6. **extract_nutrition_facts**: Create nutrition_facts table rows
7. **load_into_silver**: Upsert to Silver tables with conflict handling

## 📦 Installation

### Prerequisites
- Python 3.9+
- Supabase project with Bronze and Silver schemas deployed
- OpenAI API key (for agentic features)

### Setup

```bash
# Clone the repository
cd bronze-to-silver

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your Supabase and OpenAI credentials
```

## 🔧 Configuration

### Environment Variables

```bash
# Required
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key

# Optional (for agentic features)
OPENAI_API_KEY=sk-your-openai-key
OPENAI_MODEL_NAME=gpt-4o-mini
```

### Configuration Files

Located in `bronze_to_silver/config/`:

- **silver_field_mappings.yaml**: Maps Bronze JSONB keys to Silver columns
- **dq_rules.yaml**: Data quality validation rules per table
- **tag_inference_rules.yaml**: Rules for inferring diet/allergen/flag tags
- **normalization_rules.yaml**: Semantic normalization mappings

## 🎯 Usage

### 🤖 Auto Mode (Recommended) - Transform ALL Tables Automatically

The agent automatically discovers which Bronze tables have data and transforms them all:

```bash
python -m bronze_to_silver.auto_orchestrator
```

**What it does:**
- ✅ Scans all Bronze tables for data
- ✅ Automatically maps Bronze → Silver tables
- ✅ Transforms everything in one run
- ✅ No manual table specification needed!

### Manual Mode - Transform Specific Table

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 100
```

### 🚀 Auto Mode with All Agentic Features

```bash
python -m bronze_to_silver.auto_orchestrator \
  --enable-schema-diff \
  --enable-dq-generation \
  --batch-size 50
```

### Manual Mode with All Agentic Features

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --enable-schema-diff \
  --enable-dq-generation \
  --use-graph
```

### Dry Run (Preview Only)

**Auto Mode:**
```bash
python -m bronze_to_silver.auto_orchestrator --dry-run
```

**Manual Mode:**
```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_products \
  --target-table products \
  --dry-run
```

### CLI Options

```
Required:
  --source-table          Bronze table (e.g., bronze.raw_recipes)
  --target-table          Silver table (recipes, products, ingredients, etc.)

Optional:
  --batch-size           Records per batch (default: 100)
  --transformation-run-id UUID for this run (auto-generated if omitted)
  --supabase-url         Supabase URL (or use env var)
  --supabase-key         Supabase key (or use env var)
  --openai-model         OpenAI model (default: gpt-4o-mini)

Feature Flags:
  --enable-schema-diff    Detect new fields in payloads
  --enable-dq-generation  Auto-generate DQ rules from anomalies
  --use-graph            Use LangGraph (vs sequential execution)
  --dry-run              Preview without writing to database
  --log-level            DEBUG, INFO, WARNING, ERROR (default: INFO)
```

## 📊 Supported Tables

| Bronze Table | Silver Table | Features |
|--------------|--------------|----------|
| `raw_recipes` | `recipes` | Tag inference, nutrition extraction, DQ validation |
| `raw_products` | `products` | Nutrition extraction, DQ validation |
| `raw_ingredients` | `ingredients` | Nutrition extraction (per 100g), DQ validation |
| `raw_product_categories` | `product_categories` | DQ validation |
| `raw_allergens` | `allergens` | DQ validation |
| `raw_diets` | `diets` | DQ validation |
| `raw_households` | `households` | DQ validation |
| `raw_customers` | `b2c_customers` | DQ validation |

## 🔍 Examples

### Example 1: Transform Recipes with Full Enrichment

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_recipes \
  --target-table recipes \
  --batch-size 50 \
  --enable-schema-diff \
  --enable-dq-generation \
  --log-level INFO
```

**Output**:
```
📊 Records Processed:
   - Bronze records fetched: 50
   - Silver records written: 50
   - DQ issues written: 12
   - Nutrition facts written: 350

🏷️  Tags Applied:
   - diet_tags: 85 tags across 8 unique types
   - allergen_tags: 42 tags across 6 unique types
   - flag_tags: 28 tags across 5 unique types

✅ Data Quality:
   - Total issues found: 12
   - Average quality score: 87.50/100
```

### Example 2: Products with Dry Run

```bash
python -m bronze_to_silver.orchestrator \
  --source-table bronze.raw_products \
  --target-table products \
  --batch-size 100 \
  --dry-run
```

**Output**: Preview transformation without database writes

## 🧪 Testing

```bash
# Run tests (when implemented)
pytest tests/

# With coverage
pytest --cov=bronze_to_silver tests/
```

## 📁 Project Structure

```
bronze-to-silver/
├── bronze_to_silver/
│   ├── __init__.py
│   ├── orchestrator.py          # Main CLI & LangGraph orchestrator
│   ├── state.py                 # State TypedDict definitions
│   ├── utils.py                 # Helper functions
│   ├── config/                  # YAML configuration files
│   │   ├── silver_field_mappings.yaml
│   │   ├── dq_rules.yaml
│   │   ├── tag_inference_rules.yaml
│   │   └── normalization_rules.yaml
│   ├── parsers/                 # Payload parsing modules
│   │   ├── payload_flattener.py
│   │   └── nutrition_extractor.py
│   └── tools/                   # Transformation tools
│       └── core.py              # 7 sequential tools
├── docs/
│   └── bronze_to_silver_orchestrator.md
├── outputs/                     # CSV outputs (optional)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 🤝 Contributing

This is an internal tool. For changes:
1. Create a feature branch
2. Make changes
3. Test thoroughly
4. Submit PR with description

## 📝 License

Internal use only. All rights reserved.

## 🔗 Related Documentation

- [Prebronze-to-Bronze Pipeline](../prebronze-to-bronze/README.md)
- [Bronze Schema v4](../bronze-schema-v4-complete.sql)
- [Silver Schema v4](../silver-schema-v4-complete.sql)
- [Gold Schema v3](../gold-schema-v3-complete.sql)

## 📧 Support

For questions or issues, contact the Data Engineering Team.

---

**Built with ❤️ using LangGraph, LangChain, and Supabase**

