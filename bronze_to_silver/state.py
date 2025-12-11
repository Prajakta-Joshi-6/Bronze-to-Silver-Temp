"""
State Management for Bronze-to-Silver Transformation
=====================================================

TypedDict definitions for LangGraph state flow.
"""

from typing import Any, Dict, List, Literal, Optional, TypedDict


SilverTable = Literal[
    "recipes",
    "products",
    "ingredients",
    "product_categories",
    "allergens",
    "diets",
    "households",
    "b2c_customers",
]


BronzeTable = Literal[
    "raw_recipes",
    "raw_products",
    "raw_ingredients",
    "raw_product_categories",
    "raw_allergens",
    "raw_diets",
    "raw_households",
    "raw_customers",
]


class SilverTransformState(TypedDict, total=False):
    """
    State dictionary for the bronze-to-silver transformation pipeline.
    Flows through all 7 tools sequentially, accumulating results.
    """
    
    # ========== Configuration & Metadata ==========
    source_table: str                           # e.g., "bronze.raw_recipes"
    target_silver_table: SilverTable            # e.g., "recipes"
    transformation_run_id: str                  # UUID for this transformation run
    batch_size: int                             # Records to process per batch
    enable_schema_diff: bool                    # Detect new fields in payloads
    enable_dq_generation: bool                  # Auto-generate DQ rules
    dry_run: bool                               # Preview without writing to DB
    incremental: bool                           # Process only new records (default: True)
    
    # ========== Tool 1: fetch_bronze_records ==========
    bronze_records: List[Dict[str, Any]]        # Raw records from Bronze table
    bronze_ids: List[str]                       # Bronze record UUIDs
    records_fetched: int                        # Count of records fetched
    records_skipped: int                        # Count of records skipped (already in Silver)
    
    # ========== Tool 2: flatten_payloads ==========
    flattened_rows: List[Dict[str, Any]]        # Typed Silver columns extracted
    schema_diff: Dict[str, Any]                 # New fields detected vs schema
    unmapped_fields: List[str]                  # Fields in payload not in mapping
    type_conversions: Dict[str, int]            # Count of type conversions per field
    
    # ========== Tool 3: infer_and_apply_tags ==========
    tags_applied: bool                          # Whether tag inference ran
    tag_summary: Dict[str, int]                 # {tag_name: count_applied}
    tags_inferred_by_llm: int                   # Tags inferred via LLM vs rules
    
    # ========== Tool 4: normalize_semantic_values ==========
    normalization_applied: bool                 # Whether normalization ran
    normalization_summary: Dict[str, Any]       # {field: {old_value: new_value}}
    canonical_updates: List[Dict[str, Any]]     # Suggested canonical table updates
    
    # ========== Tool 5: validate_data_quality ==========
    dq_issues: List[Dict[str, Any]]             # DQ issues for silver.data_quality_issues
    quality_scores: Dict[str, float]            # Per-record quality score (0-100)
    new_dq_rules_suggested: List[Dict[str, Any]] # LLM-suggested new DQ rules
    total_issues_found: int                     # Total DQ issues across all records
    
    # ========== Tool 6: extract_nutrition_facts ==========
    nutrition_facts_rows: List[Dict[str, Any]]  # Rows for silver.*_nutrition_facts
    nutrition_facts_count: int                  # Count of nutrition fact records
    
    # ========== Tool 7: load_into_silver ==========
    silver_rows_written: int                    # Main silver table rows upserted
    dq_issues_written: int                      # DQ issues inserted
    nutrition_facts_written: int                # Nutrition facts rows inserted
    load_errors: List[str]                      # Any errors during load
    
    # ========== Shared Resources ==========
    llm: Any                                    # LangChain LLM for semantic operations
    config: Dict[str, Any]                      # Loaded YAML configs
    supabase_client: Any                        # Supabase client instance
    logger: Any                                 # Logger instance


__all__ = ["SilverTransformState", "SilverTable", "BronzeTable"]

