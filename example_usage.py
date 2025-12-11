"""
Example Usage of Bronze-to-Silver Transformation Pipeline
==========================================================

This script demonstrates programmatic usage of the pipeline.

For CLI usage, run:
    python -m bronze_to_silver.auto_orchestrator --dry-run
    python -m bronze_to_silver.orchestrator --source-table bronze.raw_recipes --target-table recipes
"""

import logging
import os
from uuid import uuid4

from bronze_to_silver.orchestrator import (
    build_transformation_graph,
    initialize_llm,
    run_sequential,
)
from bronze_to_silver.state import SilverTransformState
from bronze_to_silver.utils import create_supabase_client, load_all_configs

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

logger = logging.getLogger(__name__)


def example_1_basic_transformation():
    """
    Example 1: Basic transformation of recipes without agentic features.
    """
    logger.info("=" * 80)
    logger.info("EXAMPLE 1: Basic Recipe Transformation")
    logger.info("=" * 80)
    
    # Load configs
    configs = load_all_configs()
    
    # Connect to Supabase
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    supabase_client = create_supabase_client(supabase_url, supabase_key)
    
    # Build initial state
    state: SilverTransformState = {
        "source_table": "bronze.raw_recipes",
        "target_silver_table": "recipes",
        "transformation_run_id": str(uuid4()),
        "batch_size": 10,
        "enable_schema_diff": False,
        "enable_dq_generation": False,
        "dry_run": False,
        "config": configs,
        "supabase_client": supabase_client,
        "llm": None,  # No LLM for basic mode
        "logger": logger,
    }
    
    # Run sequential transformation
    final_state = run_sequential(state)
    
    # Print results
    logger.info(f"✅ Transformation completed!")
    logger.info(f"   - Records written: {final_state.get('silver_rows_written', 0)}")
    logger.info(f"   - DQ issues: {final_state.get('dq_issues_written', 0)}")
    logger.info(f"   - Nutrition facts: {final_state.get('nutrition_facts_written', 0)}")


def example_2_with_agentic_features():
    """
    Example 2: Transform products with full agentic features enabled.
    """
    logger.info("=" * 80)
    logger.info("EXAMPLE 2: Product Transformation with Agentic Features")
    logger.info("=" * 80)
    
    # Load configs
    configs = load_all_configs()
    
    # Connect to Supabase
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    supabase_client = create_supabase_client(supabase_url, supabase_key)
    
    # Initialize LLM for agentic features
    llm = initialize_llm()
    
    # Build initial state with agentic features enabled
    state: SilverTransformState = {
        "source_table": "bronze.raw_products",
        "target_silver_table": "products",
        "transformation_run_id": str(uuid4()),
        "batch_size": 50,
        "enable_schema_diff": True,       # Enable schema diff detection
        "enable_dq_generation": True,     # Enable DQ rule generation
        "dry_run": False,
        "config": configs,
        "supabase_client": supabase_client,
        "llm": llm,
        "logger": logger,
    }
    
    # Use LangGraph for intelligent workflow
    try:
        graph = build_transformation_graph()
        final_state = graph.invoke(state)
        
        # Print results
        logger.info(f"✅ Transformation completed!")
        logger.info(f"   - Records written: {final_state.get('silver_rows_written', 0)}")
        
        # Print agentic insights
        schema_diff = final_state.get("schema_diff", {})
        if schema_diff.get("relevant_fields"):
            logger.info(f"🔍 Schema diff detected: {len(schema_diff['relevant_fields'])} new fields")
        
        new_rules = final_state.get("new_dq_rules_suggested", [])
        if new_rules:
            logger.info(f"💡 Agent suggested {len(new_rules)} new DQ rules")
    
    except ImportError:
        logger.warning("LangGraph not available, falling back to sequential execution")
        final_state = run_sequential(state)


def example_3_dry_run():
    """
    Example 3: Dry run to preview transformation without writing to database.
    """
    logger.info("=" * 80)
    logger.info("EXAMPLE 3: Dry Run Preview")
    logger.info("=" * 80)
    
    # Load configs
    configs = load_all_configs()
    
    # Connect to Supabase
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    supabase_client = create_supabase_client(supabase_url, supabase_key)
    
    # Build initial state with dry_run enabled
    state: SilverTransformState = {
        "source_table": "bronze.raw_recipes",
        "target_silver_table": "recipes",
        "transformation_run_id": str(uuid4()),
        "batch_size": 5,
        "enable_schema_diff": True,
        "enable_dq_generation": True,
        "dry_run": True,  # Preview mode - no writes
        "config": configs,
        "supabase_client": supabase_client,
        "llm": initialize_llm(),
        "logger": logger,
    }
    
    # Run transformation
    final_state = run_sequential(state)
    
    # Print preview results
    logger.info(f"🔍 DRY RUN Results (no data written):")
    logger.info(f"   - Records that would be written: {final_state.get('silver_rows_written', 0)}")
    logger.info(f"   - Tags applied: {sum(sum(v.values()) for v in final_state.get('tag_summary', {}).values())}")
    logger.info(f"   - Quality score: {sum(final_state.get('quality_scores', {}).values()) / max(len(final_state.get('quality_scores', {})), 1):.2f}")


def example_4_batch_processing():
    """
    Example 4: Process large dataset in multiple batches.
    """
    logger.info("=" * 80)
    logger.info("EXAMPLE 4: Batch Processing")
    logger.info("=" * 80)
    
    # Load configs
    configs = load_all_configs()
    
    # Connect to Supabase
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    supabase_client = create_supabase_client(supabase_url, supabase_key)
    
    # Process in multiple batches
    batch_sizes = [10, 20, 50]
    total_processed = 0
    
    for batch_size in batch_sizes:
        logger.info(f"\n📦 Processing batch of {batch_size} records...")
        
        state: SilverTransformState = {
            "source_table": "bronze.raw_recipes",
            "target_silver_table": "recipes",
            "transformation_run_id": str(uuid4()),
            "batch_size": batch_size,
            "enable_schema_diff": False,
            "enable_dq_generation": False,
            "dry_run": True,  # Dry run for demo
            "config": configs,
            "supabase_client": supabase_client,
            "llm": None,
            "logger": logger,
        }
        
        final_state = run_sequential(state)
        records_processed = final_state.get("records_fetched", 0)
        total_processed += records_processed
        
        if records_processed < batch_size:
            logger.info("   No more records to process")
            break
    
    logger.info(f"\n✅ Batch processing completed! Total records: {total_processed}")


if __name__ == "__main__":
    # Run examples
    # Uncomment the example you want to run:
    
    # example_1_basic_transformation()
    # example_2_with_agentic_features()
    example_3_dry_run()
    # example_4_batch_processing()
    
    logger.info("\n" + "=" * 80)
    logger.info("Examples completed!")
    logger.info("=" * 80)

