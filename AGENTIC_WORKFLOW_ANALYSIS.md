# Bronze-to-Silver: Agentic Workflow Analysis

## Executive Summary

**YES, this is an Agentic Workflow** ✅

The Bronze-to-Silver pipeline is a **Hybrid Agentic-Deterministic** data transformation system that uses LLM-augmented agents to autonomously transform, enrich, validate, and normalize Bronze JSONB payloads into typed Silver records with intelligent schema adaptation, semantic inference, and quality tracking.

---

## 1. Architecture Overview

### Framework Stack
- **Orchestration**: LangGraph (framework that supports multi-agent architectures, but this implementation uses a single agent)
- **LLM Backend**: LangChain (OpenAI GPT models with temperature=0 for determinism)
- **State Management**: Shared `SilverTransformState` TypedDict passed between nodes (stateful within a single run)
- **Execution Mode**: Sequential pipeline (can optionally use LangGraph runtime)
- **Auto-Discovery**: Intelligent table discovery and mapping (no manual table specification needed)

### Workflow Structure
```
Bronze Records (JSONB)
    ↓
[1] fetch_bronze_records (Deterministic + Incremental Filtering)
    ↓
[2] flatten_payloads (Deterministic + Agent Decision: Schema Diff)
    ↓
[3] infer_and_apply_tags (Rule-Based + Agent Fallback)
    ↓
[4] normalize_semantic_values (Rule-Based + Agent Inference)
    ↓
[5] validate_data_quality (Deterministic + Agent Decision: DQ Rule Generation)
    ↓
[6] extract_nutrition_facts (Deterministic Extraction)
    ↓
[7] load_into_silver (Deterministic Load)
    ↓
Silver Records (Typed) + DQ Issues + Nutrition Facts
```

### Auto-Discovery Orchestrator
An additional orchestrator (`auto_orchestrator.py`) provides **true agentic behavior**:
- **Autonomous Discovery**: Automatically finds Bronze tables with data
- **Intelligent Mapping**: Maps Bronze tables to Silver tables without manual specification
- **Batch Processing**: Processes all discovered tables in one run
- **Incremental Processing**: Automatically filters out already-processed records

---

## 2. Agent Type Classification

### **Type: Single Orchestrator Agent with Multi-Tool Capabilities**

**Important**: While LangGraph is a framework that *supports* multi-agent architectures, this implementation uses it with a **single agent** pattern.

The system implements a **"Tool-Using Agent"** pattern:
- **Single Agent**: `SilverTransformAgent` (conceptual entity) - one agent orchestrates the entire pipeline
- **Multiple Tools**: 7 specialized tools that the agent invokes sequentially (tools are functions, not separate agents)
- **Agent Capabilities**: 
  - Semantic understanding (via LLM)
  - Decision-making under uncertainty
  - Adaptive reasoning based on data patterns
  - Schema evolution detection
  - Missing value inference
  - Dynamic rule generation

### Agent Characteristics

| Characteristic | Implementation |
|---------------|----------------|
| **Autonomy** | ✅ Makes independent decisions about schema adaptation, value inference, normalization, DQ rule generation |
| **Reactivity** | ✅ Responds to data patterns (unmapped fields, missing values, anomalies) |
| **Proactivity** | ⚠️ Limited (follows fixed sequence, no dynamic replanning) |
| **Social** | ❌ Single agent, no multi-agent collaboration (tools are functions, not agents) |
| **Learning** | ❌ No memory/learning across runs (stateless across runs, but stateful within a run) |
| **Planning** | ⚠️ Fixed sequence, no dynamic replanning |
| **Auto-Discovery** | ✅ Automatically discovers and processes Bronze tables without manual specification |

**Classification**: **Reactive Single-Agent System** with **LLM-Augmented Intelligence** and **Auto-Discovery Capabilities**

**Note on LangGraph**: LangGraph is a framework that *can* support multi-agent architectures, but this implementation uses it in a single-agent pattern. The framework provides state management and orchestration capabilities, but all decision-making is done by one conceptual agent that invokes tools sequentially.

---

## 3. Agentic Decisions Made by the System

### Decision Point 1: **Schema Evolution Detection** (`flatten_payloads`)

**Agent Decision**: Are there new fields in Bronze payloads that should be added to Silver schema?

**Decision Logic**:
1. **Field Mapping** (deterministic):
   - Uses `config/silver_field_mappings.yaml` to map known fields
   - Tracks unmapped fields that don't have mappings

2. **LLM Analysis** (agentic, if `enable_schema_diff=True`):
   ```python
   prompt = """
   You are a database schema analyst. Analyze the following unmapped fields
   from a Bronze payload that don't have mappings to the Silver {target_table} table.
   
   Unmapped fields: {unmapped_fields}
   Sample record: {...}
   
   For each unmapped field, determine:
   1. Is it relevant for the Silver layer?
   2. Should it map to an existing Silver column?
   3. Should it be added as a new column?
   4. What data type should it have?
   
   Respond with JSON: {
     "relevant_fields": [...],
     "irrelevant_fields": [...],
     "suggested_schema_changes": ["ALTER TABLE ..."]
   }
   """
   ```
   - **Decision**: LLM analyzes semantic relevance of unmapped fields
   - **Output**: Suggested schema changes (ALTER TABLE statements)
   - **Action**: Stores suggestions in `state.schema_diff` for manual review

**Why Agentic?** 
- Requires semantic understanding of field relevance
- Handles novel fields that weren't in original schema
- Provides actionable schema evolution recommendations

---

### Decision Point 2: **Missing Value Inference** (`normalize_semantic_values`)

**Agent Decision**: What should the value be for missing `cuisine`, `meal_type`, or `difficulty` fields?

**Decision Logic**:
1. **Rule-Based Normalization** (deterministic):
   - Uses `config/normalization_rules.yaml` to normalize existing values
   - Example: `"North Indian"` → `"Indian"`, `"Tex-Mex"` → `"Mexican"`

2. **LLM Inference for Missing Values** (agentic):
   ```python
   # For cuisine inference:
   prompt = """
   Based on the recipe details below, what cuisine type is this?
   
   Recipe Title: {title}
   Description: {description}
   Ingredients: {ingredients}
   
   Choose ONLY from these valid cuisine types:
   {Italian, Mexican, Indian, Chinese, ...}
   
   Respond in JSON:
   {"cuisine": "cuisine_name", "confidence": "high/medium/low", "reasoning": "..."}
   """
   ```
   - **Decision**: LLM infers missing values from recipe context
   - **Validation**: Only accepts if confidence is "high" or "medium" AND value is in whitelist
   - **Output**: Inferred value with audit trail (context, reasoning, confidence)
   - **Anti-Hallucination**: Uses strict whitelists to prevent invalid values

3. **Similar Logic for**:
   - `meal_type`: Infers from title, description, ingredients, time of day context
   - `difficulty`: Infers from prep time, cook time, ingredient complexity, instruction count

**Why Agentic?**
- Requires semantic understanding of recipe context
- Handles cases where values are completely missing
- Provides reasoning and confidence scores
- Uses whitelist validation to prevent hallucinations

---

### Decision Point 3: **Tag Inference** (`infer_and_apply_tags`)

**Agent Decision**: What diet tags, allergen tags, and flag tags should be applied?

**Decision Logic**:
1. **Rule-Based Inference** (deterministic):
   - **Diet Tags**: Checks ingredient exclusion lists and nutrition thresholds
   - **Allergen Tags**: Keyword matching against allergen keywords
   - **Flag Tags**: Time-based, nutrition-based, and ingredient-based rules

2. **LLM Fallback** (agentic, for ambiguous cases):
   - Currently rule-based only, but architecture supports LLM fallback
   - Could be extended for complex dietary pattern recognition

**Why Agentic?**
- Handles complex dietary pattern recognition
- Adapts to novel ingredient combinations
- Provides semantic understanding beyond keyword matching

---

### Decision Point 4: **Dynamic DQ Rule Generation** (`validate_data_quality`)

**Agent Decision**: What new data quality rules should be created based on anomaly patterns?

**Decision Logic**:
1. **Rule-Based Validation** (deterministic):
   - Uses `config/dq_rules.yaml` to validate data
   - Checks for missing fields, excessive values, suspicious data
   - Calculates quality scores (0-100)

2. **Anomaly Pattern Detection** (deterministic):
   - Tracks issue codes and their frequencies
   - Identifies patterns that occur ≥3 times

3. **LLM Rule Generation** (agentic, if `enable_dq_generation=True`):
   ```python
   prompt = """
   You are a data quality analyst. Based on the following anomaly patterns
   detected in the silver recipe data, suggest new data quality rules.
   
   Anomaly patterns (issue_code: count):
   {MISSING_PREP_TIME: 15, SUSPICIOUS_SERVINGS: 8, ...}
   
   Sample records with issues: {...}
   
   Suggest new DQ rules in the format:
   {
     "rule_code": "RULE_NAME",
     "check": "SQL condition",
     "severity": "error|warning|info",
     "message": "Description"
   }
   """
   ```
   - **Decision**: LLM analyzes anomaly patterns and suggests new rules
   - **Output**: Suggested DQ rules stored in `state.new_dq_rules_suggested`
   - **Action**: Rules are logged for manual review and addition to config

**Why Agentic?**
- Requires understanding of data quality patterns
- Generates actionable rules from anomalies
- Adapts to new data quality issues automatically

---

### Decision Point 5: **Auto-Discovery and Routing** (`auto_orchestrator`)

**Agent Decision**: Which Bronze tables have data and should be processed?

**Decision Logic**:
1. **Automatic Discovery** (deterministic):
   - Queries all known Bronze tables to check for data
   - Counts records in each table
   - Filters out empty tables

2. **Intelligent Mapping** (deterministic):
   - Uses `BRONZE_TO_SILVER_MAP` to map Bronze → Silver tables
   - Example: `raw_recipes` → `recipes`, `raw_products` → `products`

3. **Incremental Processing** (deterministic):
   - Queries Silver to get existing `bronze_id` values
   - Filters Bronze records to exclude already-processed ones
   - Processes only new records

**Why Agentic?**
- Autonomous operation without manual table specification
- Adapts to available data automatically
- Handles incremental processing intelligently

---

## 4. Agentic vs. Deterministic Breakdown

| Tool | Agentic? | Decision Type | LLM Used? |
|------|----------|---------------|-----------|
| `fetch_bronze_records` | ⚠️ Partial | Incremental filtering | ❌ No (deterministic filtering) |
| `flatten_payloads` | ✅ Yes | Schema diff detection | ✅ Yes (if enabled) |
| `infer_and_apply_tags` | ⚠️ Partial | Tag inference | ⚠️ Architecture supports, not fully implemented |
| `normalize_semantic_values` | ✅ Yes | Value inference & normalization | ✅ Yes (for missing values) |
| `validate_data_quality` | ✅ Yes | DQ rule generation | ✅ Yes (if enabled) |
| `extract_nutrition_facts` | ❌ No | Nutrition extraction | ❌ No (deterministic mapping) |
| `load_into_silver` | ❌ No | Database load | ❌ No |
| `auto_orchestrator` | ✅ Yes | Table discovery & routing | ❌ No (rule-based, but autonomous) |

**Agentic Tools**: 4-5 out of 8 (50-63%)

**Key Agentic Capabilities**:
1. ✅ Schema evolution detection
2. ✅ Missing value inference (cuisine, meal_type, difficulty)
3. ✅ Dynamic DQ rule generation
4. ✅ Auto-discovery and routing

---

## 5. LangGraph Orchestration

### State Management

**Important Distinction**:
- **Within-Run Stateful**: LangGraph maintains state throughout a single execution. The `SilverTransformState` object is passed between nodes, accumulating data (decisions, mappings, transformed rows) as the pipeline progresses.
- **Across-Runs Stateless**: Each pipeline execution is completely independent. There's no persistent memory or learning that carries over from one run to the next. If you run the pipeline twice with the same data, it will make the same decisions independently each time.

**Shared State Object** (`SilverTransformState`):
```python
{
    # Configuration
    "source_table": str,                    # Bronze source table
    "target_silver_table": SilverTable,     # Target Silver table
    "transformation_run_id": str,           # Run identifier
    "batch_size": int,                     # Records per batch
    "enable_schema_diff": bool,            # Schema diff flag
    "enable_dq_generation": bool,          # DQ generation flag
    "incremental": bool,                   # Incremental processing flag
    "dry_run": bool,                       # Preview mode
    
    # Tool 1: fetch_bronze_records
    "bronze_records": List[Dict],           # Raw Bronze records
    "bronze_ids": List[str],               # Bronze record IDs
    "records_fetched": int,                # Count fetched
    "records_skipped": int,               # Count skipped (incremental)
    
    # Tool 2: flatten_payloads
    "flattened_rows": List[Dict],          # Typed Silver columns
    "schema_diff": Dict,                   # Agent decision: new fields
    "unmapped_fields": List[str],          # Fields without mapping
    
    # Tool 3: infer_and_apply_tags
    "tags_applied": bool,                  # Tag inference status
    "tag_summary": Dict,                   # Tag counts
    
    # Tool 4: normalize_semantic_values
    "normalization_applied": bool,         # Normalization status
    "normalization_summary": Dict,        # Normalization mappings
    "inference_count": int,                # LLM inferences made
    "inference_audit": List[Dict],         # Audit trail for inferences
    
    # Tool 5: validate_data_quality
    "dq_issues": List[Dict],              # DQ issues found
    "quality_scores": Dict[str, float],    # Per-record scores
    "new_dq_rules_suggested": List[Dict],  # Agent decision: new rules
    
    # Tool 6: extract_nutrition_facts
    "nutrition_facts_rows": List[Dict],     # Nutrition fact records
    
    # Tool 7: load_into_silver
    "silver_rows_written": int,           # Records written
    "dq_issues_written": int,             # DQ issues written
    "nutrition_facts_written": int,       # Nutrition facts written
    
    # Shared Resources
    "llm": Any,                           # LLM instance
    "config": Dict,                        # Loaded YAML configs
    "supabase_client": Any,               # Supabase client
}
```

### Graph Structure

```python
graph = StateGraph(SilverTransformState)
graph.add_node("fetch_bronze_records", fetch_bronze_records)
graph.add_node("flatten_payloads", flatten_payloads)
graph.add_node("infer_and_apply_tags", infer_and_apply_tags)
graph.add_node("normalize_semantic_values", normalize_semantic_values)
graph.add_node("validate_data_quality", validate_data_quality)
graph.add_node("extract_nutrition_facts", extract_nutrition_facts)
graph.add_node("load_into_silver", load_into_silver)

# Sequential edges (deterministic flow)
graph.set_entry_point("fetch_bronze_records")
graph.add_edge("fetch_bronze_records", "flatten_payloads")
graph.add_edge("flatten_payloads", "infer_and_apply_tags")
# ... (all sequential)
```

**Current Implementation**: **Sequential Linear Graph** (no conditional branches)

**Note**: The system currently runs in "sequential mode" by default (`run_sequential()`), but supports LangGraph runtime via `--use-graph` flag.

---

## 6. Agent Decision-Making Characteristics

### ✅ Autonomy
- Makes decisions without human intervention
- Detects schema changes, infers missing values, generates DQ rules independently
- Auto-discovers and processes Bronze tables without manual specification

### ✅ Adaptability
- Handles unmapped fields via LLM schema analysis
- Adapts to missing values via LLM inference
- Generates new DQ rules based on anomaly patterns
- Auto-discovers available Bronze tables

### ✅ Reasoning Under Uncertainty
- Provides confidence scores for value inference
- Uses whitelist validation to prevent hallucinations
- Provides reasoning and context for all inferences
- Handles ambiguous cases with semantic understanding

### ✅ Anti-Hallucination Safeguards
- **Whitelist Validation**: LLM can only choose from predefined valid values
- **Confidence Filtering**: Only accepts inferences with "high" or "medium" confidence
- **Reasoning Required**: LLM must provide reasoning for all inferences
- **Audit Trail**: All inferences logged with context for validation

### ⚠️ Limited Planning
- **Fixed sequence**: No dynamic replanning based on validation failures
- **No retry logic**: If validation fails, pipeline stops (doesn't attempt fixes)
- **No self-correction loops**: Errors propagate forward, no backward correction

### ❌ Multi-Agent Collaboration
- Single orchestrator agent
- No specialized agents (e.g., separate schema agent, validation agent)
- Tools are functions, not independent agents

### ❌ Persistent Memory Across Runs
- **Stateless across runs**: Each execution is independent
- No learning/memory that persists between different pipeline runs
- Each run starts fresh with no knowledge from previous executions
- Note: "Stateful" refers to within-run state management (LangGraph maintains state during one execution), but there's no cross-run persistence

---

## 7. What Makes It "Agentic"?

### Key Agentic Properties Present:

1. **Semantic Understanding**: LLMs understand meaning, not just patterns
2. **Decision-Making**: Makes choices under uncertainty (schema evolution, value inference, DQ rules)
3. **Reasoning**: Provides rationale for decisions (LLM outputs include `reasoning` fields)
4. **Adaptation**: Handles novel data structures without hardcoded rules
5. **Autonomous Operation**: Runs end-to-end without human intervention
6. **Auto-Discovery**: Automatically finds and processes Bronze tables
7. **Anti-Hallucination**: Uses whitelists, confidence filtering, and reasoning requirements

### Limitations (Preventing Full "Strong Agentic" Status):

1. **No Dynamic Planning**: Fixed sequence, no replanning
2. **No Learning**: Stateless across runs
3. **No Multi-Agent**: Single agent, no collaboration
4. **Limited Error Recovery**: Fails fast, no self-correction loops
5. **Optional LLM Features**: Schema diff and DQ generation require explicit flags

---

## 8. Summary: Agent Type

**Classification**: **LLM-Augmented Reactive Single-Agent System with Auto-Discovery**

**Pattern**: **Tool-Using Agent** with **Hybrid Rule-Based-LLM Decision Making**

**State Management Clarification**:
- **Stateful within run**: LangGraph maintains `SilverTransformState` throughout a single execution, accumulating data as it flows through nodes
- **Stateless across runs**: Each pipeline execution is independent - no persistent memory/learning carries over between different runs

**Strengths**:
- Semantic understanding via LLM
- Autonomous decision-making
- Auto-discovery of Bronze tables
- Missing value inference with anti-hallucination safeguards
- Schema evolution detection
- Dynamic DQ rule generation
- Incremental processing intelligence

**Areas for Enhancement** (to become "strongly agentic"):
- Dynamic replanning based on validation failures
- Self-correction loops (retry with fixes)
- Multi-agent specialization (schema agent, validation agent, inference agent, etc.)
- Memory/learning across runs
- Automatic LLM feature enablement (currently requires flags)

---

## 9. Example: Agent Decision Flow

### Scenario: Transforming a recipe with missing cuisine and new field

1. **Agent receives**: Bronze record with `raw_payload` containing:
   ```json
   {
     "title": "Chicken Tikka Masala",
     "description": "Creamy Indian curry",
     "ingredients": ["chicken", "yogurt", "spices"],
     "cuisine": null,  // Missing!
     "smoke_point": 350  // New field not in mapping!
   }
   ```

2. **`fetch_bronze_records` decision**:
   - Incremental mode: Checks if `bronze_id` already in Silver
   - **Output**: Fetches record (not yet processed)

3. **`flatten_payloads` agent decision**:
   - Rule-based: Maps `title` → `title`, `description` → `description`
   - **LLM decision** (if `enable_schema_diff=True`): 
     - Analyzes `smoke_point` field
     - **Output**: `{schema_diff: {relevant_fields: [{"field": "smoke_point", "suggested_column": "cooking_temperature", "data_type": "integer"}]}}`

4. **`normalize_semantic_values` agent decision**:
   - Rule-based: No normalization needed (cuisine is null)
   - **LLM inference**: 
     - Analyzes title "Chicken Tikka Masala", description "Creamy Indian curry"
     - **Output**: `{cuisine: "Indian", confidence: "high", reasoning: "Tikka Masala is a classic Indian dish"}`
     - **Validation**: "Indian" is in whitelist, confidence is "high" → ✅ Accepted
     - **Audit Trail**: Logged with context for validation

5. **`validate_data_quality` agent decision**:
   - Rule-based: Validates required fields, calculates quality score
   - **LLM decision** (if `enable_dq_generation=True` and anomalies found):
     - Analyzes anomaly patterns
     - **Output**: `{new_dq_rules_suggested: [{rule_code: "MISSING_CUISINE", ...}]}`

6. **Deterministic steps**: Tag inference, nutrition extraction, loading

**Result**: Recipe successfully transformed with:
- ✅ Missing cuisine inferred: "Indian"
- ✅ New field detected: `smoke_point` suggested for schema
- ✅ Quality score calculated
- ✅ All inferences logged with audit trail

---

## 10. Comparison with PreBronze-to-Bronze

| Aspect | PreBronze-to-Bronze | Bronze-to-Silver |
|--------|---------------------|------------------|
| **Primary Focus** | Data ingestion & routing | Data transformation & enrichment |
| **Agentic Decisions** | Table routing, column mapping, translation | Schema evolution, value inference, DQ rules |
| **LLM Usage** | Table classification, column mapping, translation | Schema diff, value inference, DQ generation |
| **Auto-Discovery** | ❌ Manual table specification | ✅ Automatic table discovery |
| **Incremental Processing** | ❌ Not implemented | ✅ Automatic incremental filtering |
| **Anti-Hallucination** | ⚠️ Limited | ✅ Strong (whitelists, confidence, reasoning) |
| **State Management** | Within-run stateful | Within-run stateful |
| **Learning** | ❌ Stateless across runs | ❌ Stateless across runs |
| **Planning** | ⚠️ Fixed sequence | ⚠️ Fixed sequence |

**Key Differences**:
- **Bronze-to-Silver** has stronger anti-hallucination safeguards
- **Bronze-to-Silver** has auto-discovery capabilities
- **Bronze-to-Silver** focuses on transformation vs. ingestion
- **Bronze-to-Silver** has incremental processing intelligence

---

## 11. Conclusion

The Bronze-to-Silver pipeline is **definitely an agentic workflow**, though it's a **"weak" or "hybrid" agentic system** rather than a "strong" fully autonomous agent. It demonstrates key agentic properties:

✅ **Autonomous decision-making** via LLM  
✅ **Semantic understanding** of data meaning  
✅ **Adaptation** to novel data structures  
✅ **Reasoning** with confidence scores and rationale  
✅ **Auto-discovery** of Bronze tables  
✅ **Anti-hallucination safeguards** (whitelists, confidence filtering)  
✅ **Incremental processing** intelligence  

The system uses **LangGraph as an orchestration framework** to manage state and tool execution, even though the current implementation favors sequential execution over dynamic graph traversal.

**Recommendation**: This qualifies as an "Agentic Data Transformation Pipeline" for academic/industry classification purposes, with the caveat that it's a **reactive single-agent system** with limited planning capabilities but strong semantic inference and auto-discovery features.

**Notable Strengths**:
- Strong anti-hallucination safeguards for LLM inferences
- Auto-discovery eliminates need for manual table specification
- Incremental processing reduces redundant work
- Comprehensive audit trails for all agent decisions

**Future Enhancements**:
- Dynamic replanning based on validation failures
- Self-correction loops for error recovery
- Multi-agent specialization (schema agent, inference agent, validation agent)
- Persistent memory/learning across runs
- Automatic LLM feature enablement (currently requires flags)
