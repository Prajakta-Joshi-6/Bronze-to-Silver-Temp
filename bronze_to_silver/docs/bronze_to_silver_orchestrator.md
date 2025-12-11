# Bronze-to-Silver Orchestrator Technical Documentation

## Overview

The Bronze-to-Silver orchestrator is an agentic data transformation pipeline that converts raw Bronze JSONB payloads into typed, normalized Silver records with intelligent enrichment, validation, and quality tracking.

## Architecture

### Design Pattern: Think-React Agent

The orchestrator implements a **think-react** pattern where a single agent manages multiple sequential tools, analyzing state after each tool execution and adapting behavior based on results.

```
┌─────────────────────────────────────────────────────────────┐
│                    Silver Transform Agent                     │
│  (LangGraph State Machine with LLM-powered decisions)        │
└───────────────────┬─────────────────────────────────────────┘
                    │
        ┌───────────┴──────────┐
        │                      │
    State Input          State Output
        │                      │
        ▼                      ▼
┌────────────────────────────────────────────────────┐
│  Tool 1: fetch_bronze_records                      │
│  → Query Bronze table for transformation           │
└────────────────┬───────────────────────────────────┘
                 │ state.bronze_records
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 2: flatten_payloads                          │
│  → Extract JSONB to typed columns                  │
│  → Detect schema diffs (new fields)                │
│  → LLM analyzes unmapped fields                    │
└────────────────┬───────────────────────────────────┘
                 │ state.flattened_rows
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 3: infer_and_apply_tags                      │
│  → Rule-based + LLM tag inference                  │
│  → diet_tags, allergen_tags, flag_tags             │
└────────────────┬───────────────────────────────────┘
                 │ state.flattened_rows (with tags)
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 4: normalize_semantic_values                 │
│  → Standardize cuisines, difficulty, meal types    │
│  → Use canonical lookup + LLM fallback             │
└────────────────┬───────────────────────────────────┘
                 │ state.flattened_rows (normalized)
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 5: validate_data_quality                     │
│  → Run DQ rules from config                        │
│  → Generate quality scores (0-100)                 │
│  → LLM suggests new DQ rules from anomalies        │
└────────────────┬───────────────────────────────────┘
                 │ state.dq_issues
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 6: extract_nutrition_facts                   │
│  → Extract to recipe/product/ingredient_facts      │
│  → Normalize nutrient names and units              │
└────────────────┬───────────────────────────────────┘
                 │ state.nutrition_facts_rows
                 ▼
┌────────────────────────────────────────────────────┐
│  Tool 7: load_into_silver                          │
│  → Upsert to silver.recipes/products/etc.          │
│  → Insert to silver.data_quality_issues            │
│  → Insert to silver.*_nutrition_facts              │
└────────────────────────────────────────────────────┘
```

## State Management

### SilverTransformState (TypedDict)

State flows through all tools sequentially, with each tool reading and updating specific keys:

```python
{
    # Config & Metadata
    "source_table": "bronze.raw_recipes",
    "target_silver_table": "recipes",
    "transformation_run_id": "uuid",
    "batch_size": 100,
    
    # Tool 1 output
    "bronze_records": [...],
    "bronze_ids": [...],
    
    # Tool 2 output
    "flattened_rows": [...],
    "schema_diff": {...},
    "unmapped_fields": [...],
    
    # Tool 3 output
    "tags_applied": True,
    "tag_summary": {...},
    
    # Tool 4 output
    "normalization_applied": True,
    "normalization_summary": {...},
    
    # Tool 5 output
    "dq_issues": [...],
    "quality_scores": {...},
    "new_dq_rules_suggested": [...],
    
    # Tool 6 output
    "nutrition_facts_rows": [...],
    
    # Tool 7 output
    "silver_rows_written": 100,
    "dq_issues_written": 15,
    "nutrition_facts_written": 700,
    
    # Shared resources
    "llm": <LLM instance>,
    "config": {...},
    "supabase_client": <Client>,
}
```

## Tool Specifications

### Tool 1: fetch_bronze_records

**Purpose**: Query Bronze table and retrieve records for transformation.

**Inputs**:
- `source_table`: Bronze table name (e.g., "bronze.raw_recipes")
- `batch_size`: Number of records to fetch
- `supabase_client`: Supabase client instance

**Outputs**:
- `bronze_records`: List of raw Bronze records with JSONB payloads
- `bronze_ids`: List of Bronze record UUIDs
- `records_fetched`: Count of records fetched

**Implementation**:
```python
query = supabase_client.table(table_name).select("*").limit(batch_size)
response = query.execute()
bronze_records = response.data
```

**Agent Decision**: Determine optimal batch size based on payload complexity.

---

### Tool 2: flatten_payloads

**Purpose**: Extract typed columns from Bronze JSONB payloads.

**Inputs**:
- `bronze_records`: Raw Bronze records
- `target_silver_table`: Target table name
- `config.field_mappings`: YAML configuration
- `enable_schema_diff`: Whether to detect new fields
- `llm`: LLM for semantic analysis

**Outputs**:
- `flattened_rows`: List of dicts with typed Silver columns
- `schema_diff`: New fields detected
- `unmapped_fields`: Fields without mapping
- `type_conversions`: Count of type conversions per field

**Key Operations**:
1. Parse `raw_payload` and `nutrition_payload` from JSONB
2. Map JSON keys to Silver columns using config
3. Apply type conversions (string → int for times, etc.)
4. Detect unmapped fields
5. If `enable_schema_diff` and LLM available:
   - Ask LLM to analyze unmapped fields
   - Suggest schema changes (ALTER TABLE statements)

**LLM Prompt Example**:
```
You are a database schema analyst. Analyze these unmapped fields
from a Bronze payload: ["smoke_point", "fermentation_time"]

Sample record: {...}

For each field:
1. Is it relevant for Silver layer?
2. Should it map to existing column?
3. Should it be added as new column?
4. What data type should it have?

Respond with JSON: {...}
```

**Agent Capability**: Transform Authoring – Auto-detect new fields and suggest schema updates.

---

### Tool 3: infer_and_apply_tags

**Purpose**: Populate `diet_tags`, `allergen_tags`, `flag_tags` arrays.

**Inputs**:
- `flattened_rows`: Typed Silver rows
- `target_silver_table`: Table name (only applicable for recipes)
- `config.tag_rules`: Tag inference rules YAML
- `llm`: LLM for ambiguous cases

**Outputs**:
- `flattened_rows`: Updated with tag arrays
- `tags_applied`: Boolean flag
- `tag_summary`: Count of each tag type applied
- `tags_inferred_by_llm`: Count of LLM inferences

**Tag Inference Logic**:

#### Diet Tags (e.g., vegan, vegetarian, keto)
1. **Rule-based**: Check ingredients against exclusion lists
2. **Nutrition-based**: Check macro thresholds (e.g., keto: max 10g carbs)
3. **LLM fallback**: For ambiguous cases

#### Allergen Tags (e.g., milk, eggs, wheat)
1. **Keyword matching**: Check ingredients for allergen keywords
2. **No LLM needed**: High confidence with keyword approach

#### Flag Tags (e.g., quick_meal, high_protein)
1. **Time-based**: total_time_minutes <= 30 → quick_meal
2. **Nutrition-based**: protein_g >= 20 → high_protein
3. **Keyword-based**: Check description for keywords

**Agent Capability**: Tag Inference – Ensure tags are populated even if vendor omits them.

---

### Tool 4: normalize_semantic_values

**Purpose**: Standardize variant values to canonical forms.

**Inputs**:
- `flattened_rows`: Rows with potentially variant values
- `config.normalization`: Normalization rules YAML
- `llm`: LLM for unmapped variants

**Outputs**:
- `flattened_rows`: Updated with normalized values
- `normalization_applied`: Boolean flag
- `normalization_summary`: Map of original → normalized values
- `canonical_updates`: Suggested updates to canonical tables

**Normalization Fields**:
- **cuisine**: "Tex-Mex" → "Mexican", "North Indian" → "Indian"
- **difficulty**: "beginner" → "easy", "expert" → "hard"
- **meal_type**: "brunch" → "breakfast", "supper" → "dinner"

**Process**:
1. Load canonical mappings from config
2. Normalize text (lowercase, trim)
3. Check against variant lists
4. If no match and LLM available, ask LLM for classification
5. Track all normalizations for reporting

**Agent Capability**: Semantic Normalization – Standardize values before Gold promotion.

---

### Tool 5: validate_data_quality

**Purpose**: Run DQ rules and generate quality issues.

**Inputs**:
- `flattened_rows`: Typed Silver rows
- `target_silver_table`: Table name
- `config.dq_rules`: DQ rules YAML per table
- `enable_dq_generation`: Whether to suggest new rules
- `llm`: LLM for rule generation

**Outputs**:
- `dq_issues`: List of issue dicts for `silver.data_quality_issues`
- `quality_scores`: Per-record quality score (0-100)
- `new_dq_rules_suggested`: LLM-generated rule suggestions
- `total_issues_found`: Total issue count

**DQ Rule Evaluation**:

Each rule has:
```yaml
RULE_CODE:
  check: "SQL-like condition"
  severity: error|warning|info
  message: "Description"
```

Example:
```yaml
PREP_TIME_EXCESSIVE:
  check: "prep_time_minutes > 1440"
  severity: warning
  message: "Prep time exceeds 24 hours"
```

**Quality Score Calculation**:
```python
penalties = {
    "error": 20 points,
    "warning": 10 points,
    "info": 2 points
}
score = max(0, 100 - sum(penalties))
```

**Dynamic DQ Rule Generation**:
1. Track anomaly patterns (issue_code → count)
2. If pattern occurs ≥3 times, ask LLM:
   ```
   Based on these anomaly patterns:
   - MISSING_PREP_TIME: 15 occurrences
   
   Suggest new DQ rules to catch similar issues.
   ```
3. LLM returns rule specifications
4. Store in `new_dq_rules_suggested` for manual review

**Agent Capability**: Dynamic DQ Rule Generation – Learn from anomalies and propose new rules.

---

### Tool 6: extract_nutrition_facts

**Purpose**: Extract nutrition data to normalized `*_nutrition_facts` tables.

**Inputs**:
- `flattened_rows`: Silver rows with nutrition columns
- `target_silver_table`: Table name

**Outputs**:
- `nutrition_facts_rows`: List of nutrition fact records
- `nutrition_facts_count`: Total facts extracted

**Nutrient Mapping**:
```python
silver_column → (nutrient_name, unit)
"calories" → ("calories", "kcal")
"protein_g" → ("protein", "g")
"sodium_mg" → ("sodium", "mg")
...
```

**Output Format**:
```python
{
    "id": "uuid",
    "silver_recipe_id": "uuid",
    "nutrient_name": "protein",
    "amount": 25.5,
    "unit": "g",
    "per_amount": "per_serving",
    "data_source": "vendor_name"
}
```

**Per Amount Logic**:
- Recipes: `per_serving`
- Products: `per_serving`
- Ingredients: `per_100g`

---

### Tool 7: load_into_silver

**Purpose**: Upsert transformed data to Silver tables.

**Inputs**:
- `flattened_rows`: Final Silver records
- `dq_issues`: DQ issue records
- `nutrition_facts_rows`: Nutrition fact records
- `target_silver_table`: Table name
- `supabase_client`: Supabase client
- `dry_run`: Whether to skip actual writes

**Outputs**:
- `silver_rows_written`: Count of main table rows
- `dq_issues_written`: Count of DQ issues inserted
- `nutrition_facts_written`: Count of nutrition facts inserted
- `load_errors`: Any errors encountered

**Load Sequence**:
1. **Main Silver Table**:
   - Clean records (remove temp fields)
   - Generate UUIDs if missing
   - Batch upsert (500 records per batch)
   - Use `ON CONFLICT` for idempotency

2. **Data Quality Issues**:
   - Map temp IDs to actual silver IDs
   - Insert into `silver.data_quality_issues`

3. **Nutrition Facts**:
   - Map temp IDs to actual silver IDs
   - Insert into `silver.recipe_nutrition_facts` (or product/ingredient)
   - Use `ON CONFLICT (silver_recipe_id, nutrient_name, per_amount)` to handle duplicates

**Error Handling**:
- Retry logic for transient failures
- Batch-level error isolation
- Collect errors in `load_errors` array

---

## Configuration System

### silver_field_mappings.yaml

Maps Bronze JSONB keys to Silver typed columns:

```yaml
recipes:
  raw_payload:
    title: title
    prep_time: prep_time_minutes  # with type conversion to INT
    ingredients: ingredients       # preserve as JSONB
  nutrition_payload:
    calories: calories
    protein: protein_g
```

### dq_rules.yaml

Defines data quality validation rules per table:

```yaml
recipes:
  MISSING_TITLE:
    check: "title IS NULL OR title = ''"
    severity: error
    message: "Recipe title is required"
  
  PREP_TIME_EXCESSIVE:
    check: "prep_time_minutes > 1440"
    severity: warning
    message: "Prep time exceeds 24 hours"
```

### tag_inference_rules.yaml

Rules for inferring tags:

```yaml
diet_tags:
  vegan:
    exclude_ingredients: [chicken, beef, milk, egg, ...]
    require_all_excluded: true
    confidence_threshold: 0.9
  
  keto:
    max_carbs_per_serving: 10
    max_carbs_percentage: 10
    confidence_threshold: 0.75
```

### normalization_rules.yaml

Canonical value mappings:

```yaml
cuisines:
  Italian:
    - italian
    - tuscan
    - sicilian
  Mexican:
    - mexican
    - tex-mex
    - texmex
```

---

## LLM Integration

### When LLM is Used

1. **Schema Diff Analysis** (Tool 2):
   - Analyze unmapped fields
   - Suggest schema changes

2. **Tag Inference** (Tool 3):
   - Ambiguous diet classification
   - Complex ingredient analysis

3. **Semantic Normalization** (Tool 4):
   - Classify unmapped cuisine variants
   - Standardize complex difficulty descriptions

4. **DQ Rule Generation** (Tool 5):
   - Suggest new rules from anomaly patterns
   - Explain rationale for rules

### LLM Prompt Strategy

- **Temperature: 0** for deterministic outputs
- **JSON format** for structured responses
- **Retry with exponential backoff** for resilience
- **Fallback to rules** when LLM unavailable

---

## Performance Considerations

### Batch Processing
- Default batch size: 100 records
- Adjustable based on payload size
- Supabase upserts in batches of 500

### Database Operations
- Use upserts with conflict handling
- Index on `bronze_id` for lineage
- Parallel nutrition fact inserts

### Memory Management
- Stream large Bronze queries
- Process in batches
- Clear intermediate state between batches

---

## Error Handling

### Graceful Degradation
- LLM failures → fall back to rule-based logic
- Missing config → log warning, continue with defaults
- Validation errors → log issues but don't fail pipeline

### Failure Modes
- Bronze query failure → FAIL (no data to process)
- Supabase write failure → RETRY with backoff, then FAIL
- LLM timeout → CONTINUE without LLM features

---

## Monitoring & Observability

### Logs
```
INFO: Fetched 100 records from bronze.raw_recipes
INFO: Flattened 100 records with 5 unmapped fields
INFO: Applied 245 tags across 100 recipes
INFO: Found 18 DQ issues across 100 records
INFO: Loaded 100 records to silver.recipes
```

### Metrics
- Records fetched/processed/written
- Tag counts by type
- DQ issue counts by severity
- Average quality score
- Execution time per tool

---

## Testing Strategy

### Unit Tests
- Test each tool independently with mock state
- Test utility functions (type conversions, JSON parsing)
- Test parsers (PayloadFlattener, NutritionExtractor)

### Integration Tests
- Test full pipeline with sample Bronze data
- Verify Silver records match expectations
- Verify DQ issues are created correctly

### End-to-End Tests
- Test against real Supabase instance (dev environment)
- Verify LLM integration works
- Test dry-run mode

---

## Future Enhancements

### Planned Features
- [ ] Parallel batch processing
- [ ] Incremental transformation (process only new Bronze records)
- [ ] Schema versioning and migration
- [ ] Advanced anomaly detection (ML-based)
- [ ] Custom DQ rule DSL

### Agentic Evolution
- [ ] Agent learns optimal normalization mappings
- [ ] Agent auto-updates config files
- [ ] Agent generates SQL migrations
- [ ] Multi-agent collaboration (one per table type)

---

## Appendices

### A. Table Mapping Reference

| Bronze Table | Silver Table | Nutrition Table |
|--------------|--------------|-----------------|
| raw_recipes | recipes | recipe_nutrition_facts |
| raw_products | products | product_nutrition_facts |
| raw_ingredients | ingredients | ingredient_nutrition_facts |
| raw_product_categories | product_categories | - |
| raw_allergens | allergens | - |
| raw_diets | diets | - |
| raw_households | households | - |
| raw_customers | b2c_customers | - |

### B. Quality Score Ranges

| Score Range | Quality Level | Typical Issues |
|-------------|---------------|----------------|
| 90-100 | Excellent | 0-1 info issues |
| 75-89 | Good | 1-2 warnings |
| 50-74 | Fair | Multiple warnings or 1 error |
| 0-49 | Poor | Multiple errors |

### C. Tag Coverage Goals

| Table | Tag Type | Coverage Target |
|-------|----------|-----------------|
| recipes | diet_tags | 80%+ |
| recipes | allergen_tags | 95%+ |
| recipes | flag_tags | 60%+ |

---

**Document Version**: 1.0  
**Last Updated**: December 2025  
**Maintainer**: Data Engineering Team

