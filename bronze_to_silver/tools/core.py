"""
Core Transformation Tools
==========================

Seven sequential tools for bronze-to-silver transformation pipeline.
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from ..parsers import NutritionExtractor, PayloadFlattener
from ..state import SilverTransformState
from ..utils import (
    calculate_quality_score,
    llm_invoke_with_retry,
    llm_parse_json_response,
    normalize_text,
)

logger = logging.getLogger(__name__)


# ============================================================================
# TOOL 1: Fetch Bronze Records
# ============================================================================

def _get_existing_bronze_ids_cached(
    client: Any,
    silver_table: str
) -> set:
    """
    Get all bronze_ids already in Silver (cached for performance).
    
    Args:
        client: Supabase client
        silver_table: Target Silver table name (e.g., 'recipes')
        
    Returns:
        set of bronze_id UUIDs already in Silver
    """
    cache_key = f'_bronze_ids_cache_{silver_table}'
    if not hasattr(_get_existing_bronze_ids_cached, cache_key):
        try:
            if hasattr(client, 'schema'):
                result = client.schema('silver').table(silver_table).select('bronze_id').execute()
            else:
                result = client.table(silver_table).select('bronze_id').execute()
            
            bronze_ids = [
                row['bronze_id'] 
                for row in (result.data or []) 
                if row.get('bronze_id')
            ]
            setattr(_get_existing_bronze_ids_cached, cache_key, set(bronze_ids))
            logger.info(f"Cached {len(bronze_ids)} existing bronze_ids from silver.{silver_table}")
        except Exception as e:
            logger.warning(f"Failed to fetch existing bronze_ids: {e}. Processing all records.")
            setattr(_get_existing_bronze_ids_cached, cache_key, set())
    
    return getattr(_get_existing_bronze_ids_cached, cache_key)


def fetch_bronze_records(state: SilverTransformState) -> SilverTransformState:
    """
    Fetch records from Bronze table for transformation.
    
    In incremental mode, only fetches records not already in Silver.
    Uses bronze_id comparison for safety.
    """
    logger.info("=== TOOL 1: Fetching Bronze Records ===")
    
    source_table = state.get("source_table", "bronze.raw_recipes")
    target_table = state.get("target_silver_table", "recipes")
    batch_size = state.get("batch_size", 100)
    incremental = state.get("incremental", True)  # Default to incremental mode
    supabase_client = state.get("supabase_client")
    
    if not supabase_client:
        raise RuntimeError("Supabase client not initialized")
    
    try:
        # Query bronze table
        table_name = source_table.split(".")[-1]  # Extract table name from schema.table
        schema_name = source_table.split(".")[0] if "." in source_table else "bronze"
        
        # Get existing bronze_ids if incremental mode
        existing_bronze_ids = None
        if incremental:
            existing_bronze_ids = _get_existing_bronze_ids_cached(supabase_client, target_table)
            logger.info(f"Found {len(existing_bronze_ids)} existing records in Silver")
        
        # Build query
        if hasattr(supabase_client, 'schema'):
            query = supabase_client.schema(schema_name).table(table_name)
        else:
            query = supabase_client.table(table_name)
        
        # Fetch records (may fetch more than needed if filtering in Python)
        # For incremental mode, we'll filter in Python to avoid Supabase filter syntax issues
        fetch_limit = batch_size * 2 if incremental and existing_bronze_ids else batch_size
        
        query = query.select("*").limit(fetch_limit)
        response = query.execute()
        all_bronze_records = response.data if response else []
        
        # Filter out already processed records if incremental mode
        if incremental and existing_bronze_ids and all_bronze_records:
            bronze_records = [
                rec for rec in all_bronze_records 
                if rec.get("id") not in existing_bronze_ids
            ]
            # Limit to batch_size after filtering
            bronze_records = bronze_records[:batch_size]
            logger.info(f"Filtered to {len(bronze_records)} new records (excluding {len(existing_bronze_ids)} existing)")
        else:
            bronze_records = all_bronze_records[:batch_size]
        
        bronze_ids = [rec.get("id") for rec in bronze_records if rec.get("id")]
        
        new_count = len(bronze_records)
        skipped_count = len(existing_bronze_ids) if existing_bronze_ids else 0
        
        logger.info(f"Fetched {new_count} new records from {source_table}")
        if incremental and skipped_count > 0:
            logger.info(f"Skipped {skipped_count} already processed records")
        
        return {
            **state,
            "bronze_records": bronze_records,
            "bronze_ids": bronze_ids,
            "records_fetched": new_count,
            "records_skipped": skipped_count if incremental else 0,
        }
    
    except Exception as e:
        logger.error(f"Failed to fetch bronze records: {e}")
        raise


# ============================================================================
# TOOL 2: Flatten Payloads
# ============================================================================

def flatten_payloads(state: SilverTransformState) -> SilverTransformState:
    """
    Flatten JSONB payloads into typed Silver columns.
    
    Extracts data from raw_payload and nutrition_payload, applies type conversions,
    and detects schema diffs.
    """
    logger.info("=== TOOL 2: Flattening Payloads ===")
    
    bronze_records = state.get("bronze_records", [])
    target_table = state.get("target_silver_table", "recipes")
    config = state.get("config", {})
    enable_schema_diff = state.get("enable_schema_diff", True)
    llm = state.get("llm")
    
    if not bronze_records:
        logger.warning("No bronze records to flatten")
        return {**state, "flattened_rows": [], "unmapped_fields": []}
    
    # Initialize flattener
    field_mappings = config.get("field_mappings", {})
    flattener = PayloadFlattener(field_mappings)
    
    # Flatten all records
    flattened_rows, summary = flattener.flatten_batch(bronze_records, target_table)
    
    # Detect schema diff if enabled
    schema_diff = {}
    if enable_schema_diff and summary["unmapped_fields"]:
        logger.info(f"Detected {len(summary['unmapped_fields'])} unmapped fields")
        
        # Use LLM to analyze new fields
        if llm:
            schema_diff = _analyze_schema_diff_with_llm(
                llm,
                summary["unmapped_fields"],
                target_table,
                bronze_records[0] if bronze_records else {}
            )
    
    logger.info(f"Flattened {len(flattened_rows)} records with {len(summary['unmapped_fields'])} unmapped fields")
    
    return {
        **state,
        "flattened_rows": flattened_rows,
        "schema_diff": schema_diff,
        "unmapped_fields": summary["unmapped_fields"],
        "type_conversions": summary["type_conversions"],
    }


def _analyze_schema_diff_with_llm(
    llm: Any,
    unmapped_fields: List[str],
    target_table: str,
    sample_record: Dict[str, Any]
) -> Dict[str, Any]:
    """Use LLM to analyze unmapped fields and suggest schema updates."""
    
    prompt = f"""You are a database schema analyst. Analyze the following unmapped fields from a Bronze payload
that don't have mappings to the Silver {target_table} table.

Unmapped fields: {unmapped_fields}

Sample record (first 500 chars of raw_payload): {str(sample_record.get('raw_payload', ''))[:500]}

For each unmapped field, determine:
1. Is it relevant for the Silver layer?
2. Should it map to an existing Silver column?
3. Should it be added as a new column?
4. What data type should it have?

Respond with JSON:
{{
  "relevant_fields": [{{"field": "field_name", "suggested_column": "column_name", "data_type": "type", "reason": "explanation"}}],
  "irrelevant_fields": ["field1", "field2"],
  "suggested_schema_changes": ["ALTER TABLE silver.{target_table} ADD COLUMN new_col TYPE;"]
}}
"""
    
    response = llm_invoke_with_retry(llm, prompt)
    return llm_parse_json_response(response, {})


# ============================================================================
# TOOL 3: Infer and Apply Tags
# ============================================================================

def infer_and_apply_tags(state: SilverTransformState) -> SilverTransformState:
    """
    Infer diet_tags, allergen_tags, and flag_tags from recipe data.
    
    Uses rule-based inference with LLM fallback for ambiguous cases.
    """
    logger.info("=== TOOL 3: Inferring and Applying Tags ===")
    
    flattened_rows = state.get("flattened_rows", [])
    target_table = state.get("target_silver_table", "recipes")
    config = state.get("config", {})
    llm = state.get("llm")
    
    # Only apply tags to recipes table
    if target_table != "recipes":
        logger.info(f"Tag inference not applicable for {target_table}")
        return {**state, "tags_applied": False, "tag_summary": {}}
    
    if not flattened_rows:
        return {**state, "tags_applied": False, "tag_summary": {}}
    
    tag_rules = config.get("tag_rules", {})
    tag_summary = {"diet_tags": {}, "allergen_tags": {}, "flag_tags": {}}
    llm_inferences = 0
    
    for row in flattened_rows:
        # Initialize tag arrays
        row["diet_tags"] = []
        row["allergen_tags"] = []
        row["flag_tags"] = []
        
        # Infer diet tags
        diet_tags = _infer_diet_tags(row, tag_rules.get("diet_tags", {}), llm)
        row["diet_tags"] = diet_tags
        for tag in diet_tags:
            tag_summary["diet_tags"][tag] = tag_summary["diet_tags"].get(tag, 0) + 1
        
        # Infer allergen tags
        allergen_tags = _infer_allergen_tags(row, tag_rules.get("allergen_tags", {}))
        row["allergen_tags"] = allergen_tags
        for tag in allergen_tags:
            tag_summary["allergen_tags"][tag] = tag_summary["allergen_tags"].get(tag, 0) + 1
        
        # Infer flag tags
        flag_tags = _infer_flag_tags(row, tag_rules.get("flag_tags", {}))
        row["flag_tags"] = flag_tags
        for tag in flag_tags:
            tag_summary["flag_tags"][tag] = tag_summary["flag_tags"].get(tag, 0) + 1
    
    total_tags = sum(len(row.get("diet_tags", [])) + len(row.get("allergen_tags", [])) + len(row.get("flag_tags", [])) for row in flattened_rows)
    
    logger.info(f"Applied {total_tags} tags across {len(flattened_rows)} recipes")
    
    return {
        **state,
        "flattened_rows": flattened_rows,
        "tags_applied": True,
        "tag_summary": tag_summary,
        "tags_inferred_by_llm": llm_inferences,
    }


def _infer_diet_tags(row: Dict[str, Any], diet_rules: Dict[str, Any], llm: Any = None) -> List[str]:
    """Infer diet tags using rules and LLM."""
    tags = []
    ingredients_text = str(row.get("ingredients", "")).lower()
    
    for diet_name, rules in diet_rules.items():
        exclude_list = rules.get("exclude_ingredients", [])
        
        # Check if any excluded ingredients are present
        has_excluded = any(excl.lower() in ingredients_text for excl in exclude_list)
        
        if not has_excluded:
            # Check nutritional requirements if specified
            if "max_carbs_per_serving" in rules:
                carbs = row.get("total_carbs_g", float("inf"))
                if carbs > rules["max_carbs_per_serving"]:
                    continue
            
            if "min_protein_per_serving" in rules:
                protein = row.get("protein_g", 0)
                if protein < rules["min_protein_per_serving"]:
                    continue
            
            tags.append(diet_name)
    
    return tags


def _infer_allergen_tags(row: Dict[str, Any], allergen_rules: Dict[str, Any]) -> List[str]:
    """Infer allergen tags from ingredients."""
    tags = []
    ingredients_text = str(row.get("ingredients", "")).lower()
    
    for allergen_name, rules in allergen_rules.items():
        keywords = rules.get("keywords", [])
        
        # Check if any allergen keywords are present
        if any(kw.lower() in ingredients_text for kw in keywords):
            tags.append(allergen_name)
    
    return tags


def _infer_flag_tags(row: Dict[str, Any], flag_rules: Dict[str, Any]) -> List[str]:
    """Infer flag tags from recipe metadata."""
    tags = []
    
    for flag_name, rules in flag_rules.items():
        # Check time-based flags
        if "total_time_max" in rules:
            total_time = row.get("total_time_minutes") or float("inf")
            if total_time <= rules["total_time_max"]:
                tags.append(flag_name)
                continue
        
        if "cook_time_min" in rules:
            cook_time = row.get("cook_time_minutes") or 0
            if cook_time >= rules["cook_time_min"]:
                tags.append(flag_name)
                continue
        
        # Check nutrition-based flags
        if "max_sodium_per_serving" in rules:
            sodium = row.get("sodium_mg") or float("inf")
            if sodium <= rules["max_sodium_per_serving"]:
                tags.append(flag_name)
                continue
        
        if "max_calories_per_serving" in rules:
            calories = row.get("calories") or float("inf")
            if calories <= rules["max_calories_per_serving"]:
                tags.append(flag_name)
                continue
        
        # Check keyword-based flags
        if "keywords" in rules:
            search_text = " ".join([
                str(row.get("title", "")),
                str(row.get("description", ""))
            ]).lower()
            
            if any(kw.lower() in search_text for kw in rules["keywords"]):
                tags.append(flag_name)
    
    return tags


# ============================================================================
# TOOL 4: Normalize Semantic Values
# ============================================================================

def normalize_semantic_values(state: SilverTransformState) -> SilverTransformState:
    """
    Normalize semantic values to canonical forms.
    
    Standardizes cuisines, difficulty levels, meal types, etc.
    Also INFERS missing values using LLM when available.
    """
    logger.info("=== TOOL 4: Normalizing Semantic Values ===")
    
    flattened_rows = state.get("flattened_rows", [])
    config = state.get("config", {})
    llm = state.get("llm")
    
    if not flattened_rows:
        return {**state, "normalization_applied": False, "normalization_summary": {}}
    
    normalization_rules = config.get("normalization", {})
    normalization_summary = {}
    inference_count = 0
    inference_audit = []  # Track all inferences for validation
    
    logger.debug(f"LLM available: {llm is not None}")
    logger.debug(f"Processing {len(flattened_rows)} rows")
    
    for i, row in enumerate(flattened_rows):
        if i == 0:  # Log first row details
            logger.debug(f"First row keys: {list(row.keys())}")
            logger.debug(f"First row cuisine value: {row.get('cuisine')}")
            logger.debug(f"First row title value: {row.get('title')}")
            logger.debug(f"First row has these populated fields: {[k for k,v in row.items() if v is not None][:10]}")
        # Normalize OR INFER cuisine
        if "cuisine" in row:
            if row["cuisine"]:
                # Normalize existing value
                original = row["cuisine"]
                normalized = _normalize_field(original, normalization_rules.get("cuisines", {}), llm)
                if normalized != original:
                    row["cuisine"] = normalized
                    normalization_summary.setdefault("cuisine", {})[original] = normalized
            elif llm:
                # INFER missing cuisine using LLM
                logger.debug(f"Attempting to infer cuisine for: {row.get('title', 'NO TITLE')}")
                inferred, context = _infer_cuisine(row, llm)
                if inferred:
                    row["cuisine"] = inferred
                    normalization_summary.setdefault("cuisine_inferred", {})[f"row_{len(normalization_summary)}"] = inferred
                    inference_count += 1
                    # Audit trail
                    inference_audit.append({
                        "field": "cuisine",
                        "inferred_value": inferred,
                        "recipe_title": row.get("title"),
                        "context": context,
                    })
                else:
                    logger.debug(f"  → Inference returned None for: {row.get('title', 'NO TITLE')}")
        
        # Normalize OR INFER difficulty
        if "difficulty" in row:
            if row["difficulty"]:
                # Normalize existing value
                original = row["difficulty"]
                normalized = _normalize_field(original, normalization_rules.get("difficulty", {}), llm)
                if normalized != original:
                    row["difficulty"] = normalized
                    normalization_summary.setdefault("difficulty", {})[original] = normalized
            elif llm:
                # INFER missing difficulty using LLM
                inferred, context = _infer_difficulty(row, llm)
                if inferred:
                    row["difficulty"] = inferred
                    normalization_summary.setdefault("difficulty_inferred", {})[f"row_{len(normalization_summary)}"] = inferred
                    inference_count += 1
                    # Audit trail
                    inference_audit.append({
                        "field": "difficulty",
                        "inferred_value": inferred,
                        "recipe_title": row.get("title"),
                        "context": context,
                    })
        
        # Normalize OR INFER meal_type
        if "meal_type" in row:
            if row["meal_type"]:
                # Normalize existing value
                original = row["meal_type"]
                normalized = _normalize_field(original, normalization_rules.get("meal_type", {}), llm)
                if normalized != original:
                    row["meal_type"] = normalized
                    normalization_summary.setdefault("meal_type", {})[original] = normalized
            elif llm:
                # INFER missing meal_type using LLM
                inferred, context = _infer_meal_type(row, llm)
                if inferred:
                    row["meal_type"] = inferred
                    normalization_summary.setdefault("meal_type_inferred", {})[f"row_{len(normalization_summary)}"] = inferred
                    inference_count += 1
                    # Audit trail
                    inference_audit.append({
                        "field": "meal_type",
                        "inferred_value": inferred,
                        "recipe_title": row.get("title"),
                        "context": context,
                    })
    
    logger.info(f"Normalized {len(normalization_summary)} field types across {len(flattened_rows)} records")
    if inference_count > 0:
        logger.info(f"Inferred {inference_count} missing values using LLM")
        # Log inferences for audit
        for audit in inference_audit:
            logger.info(f"   → {audit['field']} = '{audit['inferred_value']}' for '{audit['recipe_title']}'")
    
    return {
        **state,
        "flattened_rows": flattened_rows,
        "normalization_applied": True,
        "normalization_summary": normalization_summary,
        "canonical_updates": [],
        "inference_count": inference_count,
        "inference_audit": inference_audit,  # For validation
    }


def _normalize_field(value: str, rules: Dict[str, List[str]], llm: Any = None) -> str:
    """Normalize a field value using rules."""
    if not value:
        return value
    
    value_normalized = normalize_text(value)
    
    # Check each canonical value's variants
    for canonical, variants in rules.items():
        for variant in variants:
            if normalize_text(variant) == value_normalized:
                return canonical
    
    # If no match and LLM available, ask LLM
    if llm:
        # Could implement LLM normalization here
        pass
    
    # Return original if no normalization found
    return value


def _infer_cuisine(row: Dict[str, Any], llm: Any) -> tuple[Optional[str], Dict[str, Any]]:
    """Infer missing cuisine using LLM based on recipe context.
    
    Returns:
        (inferred_cuisine, context_used) for audit trail
    """
    if not llm:
        return None, {}
    
    title = row.get("title", "")
    description = row.get("description", "")
    ingredients = row.get("ingredients", [])
    
    # Handle non-string types
    if not isinstance(title, str):
        title = str(title) if title else ""
    if not isinstance(description, str):
        description = str(description) if description and description == description else ""  # Check for NaN
    
    if not title:
        return None, {}
    
    # Build context
    ingredients_str = ", ".join(ingredients[:10]) if isinstance(ingredients, list) else str(ingredients)[:200]
    
    # Allowed cuisine types (validation list)
    allowed_cuisines = [
        "Italian", "Mexican", "Indian", "Chinese", "Japanese", "Thai", 
        "French", "American", "Mediterranean", "Korean", "Vietnamese", 
        "Spanish", "Caribbean", "African", "Latin American"
    ]
    
    prompt = f"""Based on the recipe details below, what cuisine type is this?

Recipe Title: {title}
Description: {description[:200] if description else "N/A"}
Ingredients: {ingredients_str}

Choose ONLY from these valid cuisine types:
{', '.join(allowed_cuisines)}

Respond in JSON format:
{{"cuisine": "cuisine_name", "confidence": "high/medium/low", "reasoning": "brief explanation"}}
"""
    
    response = llm_invoke_with_retry(llm, prompt, default=None)
    if response:
        parsed = llm_parse_json_response(response, {})
        cuisine = parsed.get("cuisine", "").strip()
        confidence = parsed.get("confidence", "low")
        reasoning = parsed.get("reasoning", "")
        
        # Validate cuisine is in allowed list
        if cuisine in allowed_cuisines and confidence in ("high", "medium"):
            context = {
                "title": title,
                "ingredients_sample": ingredients_str[:100],
                "confidence": confidence,
                "reasoning": reasoning,
            }
            return cuisine, context
    
    return None, {}


def _infer_difficulty(row: Dict[str, Any], llm: Any) -> tuple[Optional[str], Dict[str, Any]]:
    """Infer missing difficulty using LLM based on recipe context.
    
    Returns:
        (inferred_difficulty, context_used) for audit trail
    """
    if not llm:
        return None, {}
    
    title = row.get("title", "")
    prep_time = row.get("prep_time_minutes", 0)
    cook_time = row.get("cook_time_minutes", 0)
    instructions = row.get("instructions", [])
    ingredients = row.get("ingredients", [])
    
    # Handle non-string types
    if not isinstance(title, str):
        title = str(title) if title else ""
    
    if not title:
        return None, {}
    
    # Build context
    total_time = (prep_time or 0) + (cook_time or 0)
    num_steps = len(instructions) if isinstance(instructions, list) else 0
    num_ingredients = len(ingredients) if isinstance(ingredients, list) else 0
    
    prompt = f"""Based on the recipe details below, what difficulty level is this?

Recipe: {title}
Total Time: {total_time} minutes
Number of Steps: {num_steps}
Number of Ingredients: {num_ingredients}

Choose from: easy, medium, hard

Respond in JSON format:
{{"difficulty": "easy/medium/hard", "reasoning": "brief explanation based on time, steps, and complexity"}}
"""
    
    response = llm_invoke_with_retry(llm, prompt, default=None)
    if response:
        parsed = llm_parse_json_response(response, {})
        difficulty = parsed.get("difficulty", "").strip().lower()
        reasoning = parsed.get("reasoning", "")
        
        if difficulty in ("easy", "medium", "hard"):
            context = {
                "title": title,
                "total_time": total_time,
                "num_steps": num_steps,
                "num_ingredients": num_ingredients,
                "reasoning": reasoning,
            }
            return difficulty, context
    
    return None, {}


def _infer_meal_type(row: Dict[str, Any], llm: Any) -> tuple[Optional[str], Dict[str, Any]]:
    """Infer missing meal_type using LLM based on recipe context.
    
    Returns:
        (inferred_meal_type, context_used) for audit trail
    """
    if not llm:
        return None, {}
    
    title = row.get("title", "")
    description = row.get("description", "")
    
    # Handle non-string types
    if not isinstance(title, str):
        title = str(title) if title else ""
    if not isinstance(description, str):
        description = str(description) if description and description == description else ""  # Check for NaN
    
    if not title:
        return None, {}
    
    valid_types = ["breakfast", "lunch", "dinner", "snack", "dessert", "beverage", "side"]
    
    prompt = f"""Based on the recipe details below, what meal type is this?

Recipe Title: {title}
Description: {description[:200] if description else "N/A"}

Choose ONLY from these valid meal types:
{', '.join(valid_types)}

Respond in JSON format:
{{"meal_type": "type", "reasoning": "brief explanation"}}
"""
    
    response = llm_invoke_with_retry(llm, prompt, default=None)
    if response:
        parsed = llm_parse_json_response(response, {})
        meal_type = parsed.get("meal_type", "").strip().lower()
        reasoning = parsed.get("reasoning", "")
        
        if meal_type in valid_types:
            context = {
                "title": title,
                "description_sample": description[:100] if description else "N/A",
                "reasoning": reasoning,
            }
            return meal_type, context
    
    return None, {}


# ============================================================================
# TOOL 5: Validate Data Quality
# ============================================================================

def validate_data_quality(state: SilverTransformState) -> SilverTransformState:
    """
    Validate data quality and generate DQ issues.
    
    Runs DQ rules against each record and creates issues for silver.data_quality_issues.
    """
    logger.info("=== TOOL 5: Validating Data Quality ===")
    
    flattened_rows = state.get("flattened_rows", [])
    target_table = state.get("target_silver_table", "recipes")
    config = state.get("config", {})
    enable_dq_generation = state.get("enable_dq_generation", False)
    llm = state.get("llm")
    
    if not flattened_rows:
        return {
            **state,
            "dq_issues": [],
            "quality_scores": {},
            "total_issues_found": 0,
        }
    
    dq_rules = config.get("dq_rules", {}).get(target_table, {})
    all_dq_issues = []
    quality_scores = {}
    anomaly_patterns = {}
    
    for row in flattened_rows:
        record_id = str(uuid4())  # Will be replaced with actual silver ID after insert
        row["_temp_id"] = record_id
        
        record_issues = []
        
        # Run each DQ rule
        for rule_code, rule_config in dq_rules.items():
            check_condition = rule_config.get("check", "")
            severity = rule_config.get("severity", "info")
            message = rule_config.get("message", "Data quality issue")
            
            # Evaluate check condition
            if _evaluate_dq_check(row, check_condition):
                issue = {
                    "id": str(uuid4()),
                    "silver_recipe_id": record_id,  # Placeholder
                    "issue_code": rule_code,
                    "issue_detail": message,
                    "severity": severity,
                }
                record_issues.append(issue)
                all_dq_issues.append(issue)
                
                # Track anomaly patterns
                anomaly_patterns.setdefault(rule_code, 0)
                anomaly_patterns[rule_code] += 1
        
        # Calculate quality score for this record
        quality_score = calculate_quality_score(record_issues)
        quality_scores[record_id] = quality_score
        # NOTE: Uncomment below when 'quality_score' and 'issues' columns are added to Silver schema
        # row["quality_score"] = quality_score
        # row["issues"] = [issue["issue_code"] for issue in record_issues]
    
    # Generate new DQ rules if patterns detected
    new_dq_rules_suggested = []
    if enable_dq_generation and llm and anomaly_patterns:
        new_dq_rules_suggested = _suggest_new_dq_rules(llm, anomaly_patterns, flattened_rows)
    
    logger.info(
        f"Found {len(all_dq_issues)} DQ issues across {len(flattened_rows)} records. "
        f"Suggested {len(new_dq_rules_suggested)} new DQ rules."
    )
    
    return {
        **state,
        "flattened_rows": flattened_rows,
        "dq_issues": all_dq_issues,
        "quality_scores": quality_scores,
        "new_dq_rules_suggested": new_dq_rules_suggested,
        "total_issues_found": len(all_dq_issues),
    }


def _evaluate_dq_check(row: Dict[str, Any], check_condition: str) -> bool:
    """Evaluate a DQ check condition against a row."""
    if not check_condition:
        return False
    
    try:
        # Simple evaluation for common checks
        # Note: In production, use a proper expression evaluator
        
        # IS NULL checks
        if "IS NULL" in check_condition:
            field_match = check_condition.split()[0]
            return row.get(field_match) is None
        
        # Empty string checks
        if "= ''" in check_condition:
            field_match = check_condition.split()[0]
            return row.get(field_match) == ""
        
        # Numeric comparisons
        if ">" in check_condition or "<" in check_condition:
            parts = check_condition.split()
            field = parts[0]
            operator = parts[1]
            threshold = float(parts[2])
            value = row.get(field)
            
            if value is None:
                return False
            
            value = float(value)
            if operator == ">":
                return value > threshold
            elif operator == "<":
                return value < threshold
            elif operator == ">=":
                return value >= threshold
            elif operator == "<=":
                return value <= threshold
        
        return False
    except Exception:
        return False


def _suggest_new_dq_rules(
    llm: Any,
    anomaly_patterns: Dict[str, int],
    sample_records: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Use LLM to suggest new DQ rules based on anomaly patterns."""
    
    # Find patterns that occur frequently
    frequent_patterns = {k: v for k, v in anomaly_patterns.items() if v >= 3}
    
    if not frequent_patterns:
        return []
    
    prompt = f"""You are a data quality analyst. Based on the following anomaly patterns detected
in the silver recipe data, suggest new data quality rules.

Anomaly patterns (issue_code: count):
{frequent_patterns}

Sample records with issues:
{sample_records[:3]}

Suggest 1-3 new DQ rules that would catch similar issues in future data.

Respond with JSON:
{{
  "suggested_rules": [
    {{
      "rule_code": "RULE_CODE",
      "check": "SQL-like condition",
      "severity": "error/warning/info",
      "message": "Description",
      "rationale": "Why this rule is needed"
    }}
  ]
}}
"""
    
    response = llm_invoke_with_retry(llm, prompt)
    parsed = llm_parse_json_response(response, {})
    return parsed.get("suggested_rules", [])


# ============================================================================
# TOOL 6: Extract Nutrition Facts
# ============================================================================

def extract_nutrition_facts(state: SilverTransformState) -> SilverTransformState:
    """
    Extract nutrition facts to separate normalized table.
    
    Creates rows for silver.*_nutrition_facts tables.
    """
    logger.info("=== TOOL 6: Extracting Nutrition Facts ===")
    
    flattened_rows = state.get("flattened_rows", [])
    target_table = state.get("target_silver_table", "recipes")
    
    if not flattened_rows:
        return {**state, "nutrition_facts_rows": [], "nutrition_facts_count": 0}
    
    # Generate temporary IDs for nutrition extraction (will be replaced in load step)
    for row in flattened_rows:
        if "id" not in row or not row["id"]:
            row["id"] = str(uuid4())
    
    # Initialize nutrition extractor
    extractor = NutritionExtractor(target_table)
    
    # Extract nutrition facts from all records
    nutrition_facts = extractor.extract_from_batch(flattened_rows)
    
    logger.info(f"Extracted {len(nutrition_facts)} nutrition fact records")
    
    return {
        **state,
        "nutrition_facts_rows": nutrition_facts,
        "nutrition_facts_count": len(nutrition_facts),
    }


# ============================================================================
# TOOL 7: Load into Silver
# ============================================================================

def load_into_silver(state: SilverTransformState) -> SilverTransformState:
    """
    Load transformed data into Silver tables.
    
    Upserts to silver main table, data_quality_issues, and nutrition_facts.
    """
    logger.info("=== TOOL 7: Loading into Silver ===")
    
    flattened_rows = state.get("flattened_rows", [])
    dq_issues = state.get("dq_issues", [])
    nutrition_facts = state.get("nutrition_facts_rows", [])
    target_table = state.get("target_silver_table", "recipes")
    supabase_client = state.get("supabase_client")
    dry_run = state.get("dry_run", False)
    
    if dry_run:
        logger.info("DRY RUN: Skipping actual database writes")
        return {
            **state,
            "silver_rows_written": len(flattened_rows),
            "dq_issues_written": len(dq_issues),
            "nutrition_facts_written": len(nutrition_facts),
            "load_errors": [],
        }
    
    if not supabase_client:
        raise RuntimeError("Supabase client not initialized")
    
    load_errors = []
    
    try:
        # 1. Load main silver table records
        silver_rows_written = _load_silver_records(
            supabase_client, target_table, flattened_rows
        )
        logger.info(f"Loaded {silver_rows_written} records to silver.{target_table}")
        
        # 2. Load DQ issues
        dq_issues_written = 0
        if dq_issues:
            # Update issue records with actual silver IDs
            dq_issues_written = _load_dq_issues(supabase_client, dq_issues, flattened_rows)
            logger.info(f"Loaded {dq_issues_written} DQ issues")
        
        # 3. Load nutrition facts
        nutrition_facts_written = 0
        if nutrition_facts:
            nutrition_facts_written = _load_nutrition_facts(
                supabase_client, target_table, nutrition_facts, flattened_rows
            )
            logger.info(f"Loaded {nutrition_facts_written} nutrition fact records")
        
    except Exception as e:
        logger.error(f"Error loading into silver: {e}")
        load_errors.append(str(e))
        raise
    
    logger.info("=== Silver transformation pipeline completed successfully ===")
    
    return {
        **state,
        "silver_rows_written": silver_rows_written,
        "dq_issues_written": dq_issues_written,
        "nutrition_facts_written": nutrition_facts_written,
        "load_errors": load_errors,
    }


def _clean_nan_values(obj):
    """Recursively clean NaN values from a dict/list (JSON doesn't support NaN)."""
    import math
    
    if isinstance(obj, dict):
        return {k: _clean_nan_values(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_clean_nan_values(item) for item in obj]
    elif isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None  # Convert NaN/Inf to None (null in JSON)
    else:
        return obj


def _load_silver_records(
    client: Any,
    table_name: str,
    records: List[Dict[str, Any]]
) -> int:
    """Load records into silver main table."""
    if not records:
        return 0
    
    # Fields to skip (not in Silver schema yet)
    skip_fields = {"issues", "quality_score"}
    
    # Clean records (remove temp fields and NaN values)
    cleaned_records = []
    for rec in records:
        # Remove temp fields, skip_fields, and clean NaN values
        clean_rec = {
            k: _clean_nan_values(v) 
            for k, v in rec.items() 
            if not k.startswith("_") and k not in skip_fields
        }
        # Generate UUID if not present
        if "id" not in clean_rec:
            clean_rec["id"] = str(uuid4())
        cleaned_records.append(clean_rec)
    
    # Batch upsert
    batch_size = 500
    total_inserted = 0
    
    for i in range(0, len(cleaned_records), batch_size):
        batch = cleaned_records[i:i + batch_size]
        try:
            # Use silver schema with bronze_id as conflict resolution key
            # This ensures we update existing records instead of creating duplicates
            if hasattr(client, 'schema'):
                result = client.schema('silver').table(table_name).upsert(batch, on_conflict='bronze_id').execute()
            else:
                result = client.table(table_name).upsert(batch, on_conflict='bronze_id').execute()
            total_inserted += len(batch)
        except Exception as e:
            logger.error(f"Failed to upsert batch {i//batch_size}: {e}")
            raise
    
    return total_inserted


def _load_dq_issues(
    client: Any,
    issues: List[Dict[str, Any]],
    silver_records: List[Dict[str, Any]]
) -> int:
    """Load DQ issues into silver.data_quality_issues."""
    if not issues:
        return 0
    
    # Map temp IDs to actual silver IDs
    temp_id_map = {rec.get("_temp_id"): rec.get("id") for rec in silver_records if rec.get("_temp_id")}
    
    # Update issue records
    updated_issues = []
    for issue in issues:
        temp_id = issue.get("silver_recipe_id")
        if temp_id in temp_id_map:
            issue["silver_recipe_id"] = temp_id_map[temp_id]
            updated_issues.append(issue)
    
    # Insert issues
    if updated_issues:
        try:
            # Use silver schema
            if hasattr(client, 'schema'):
                result = client.schema('silver').table("data_quality_issues").insert(updated_issues).execute()
            else:
                result = client.table("data_quality_issues").insert(updated_issues).execute()
            return len(updated_issues)
        except Exception as e:
            logger.error(f"Failed to insert DQ issues: {e}")
            return 0
    
    return 0


def _load_nutrition_facts(
    client: Any,
    table_type: str,
    facts: List[Dict[str, Any]],
    silver_records: List[Dict[str, Any]]
) -> int:
    """Load nutrition facts into appropriate nutrition_facts table."""
    if not facts:
        return 0
    
    # Determine nutrition facts table name
    if table_type == "recipes":
        facts_table = "recipe_nutrition_facts"
    elif table_type == "products":
        facts_table = "product_nutrition_facts"
    elif table_type == "ingredients":
        facts_table = "ingredient_nutrition_facts"
    else:
        logger.warning(f"No nutrition facts table for {table_type}")
        return 0
    
    # Map temp IDs to actual silver IDs
    temp_id_map = {rec.get("_temp_id"): rec.get("id") for rec in silver_records if rec.get("_temp_id")}
    
    # Update fact records
    id_field = f"silver_{table_type[:-1]}_id"
    updated_facts = []
    for fact in facts:
        temp_id = fact.get(id_field)
        if temp_id in temp_id_map:
            fact[id_field] = temp_id_map[temp_id]
            updated_facts.append(fact)
    
    # Batch insert
    if updated_facts:
        batch_size = 500
        total_inserted = 0
        
        for i in range(0, len(updated_facts), batch_size):
            batch = updated_facts[i:i + batch_size]
            try:
                # Use silver schema
                if hasattr(client, 'schema'):
                    result = client.schema('silver').table(facts_table).upsert(batch, on_conflict=f"{id_field},nutrient_name,per_amount").execute()
                else:
                    result = client.table(facts_table).upsert(batch, on_conflict=f"{id_field},nutrient_name,per_amount").execute()
                total_inserted += len(batch)
            except Exception as e:
                logger.error(f"Failed to insert nutrition facts batch: {e}")
        
        return total_inserted
    
    return 0


__all__ = [
    "fetch_bronze_records",
    "flatten_payloads",
    "infer_and_apply_tags",
    "normalize_semantic_values",
    "validate_data_quality",
    "extract_nutrition_facts",
    "load_into_silver",
]

