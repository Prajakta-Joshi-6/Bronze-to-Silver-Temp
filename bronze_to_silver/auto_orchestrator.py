"""
Auto-Discovery Orchestrator
============================

Intelligent orchestrator that automatically:
1. Discovers which Bronze tables have data
2. Maps them to corresponding Silver tables
3. Transforms all tables in one run

True agentic behavior - no manual table specification needed!
"""

import argparse
import logging
import os
import sys
import time
from typing import Dict, List, Tuple
from uuid import uuid4

from .orchestrator import initialize_llm, print_summary, run_sequential
from .state import BronzeTable, SilverTable, SilverTransformState
from .utils import create_supabase_client, load_all_configs

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger(__name__)


# Bronze → Silver table mapping
BRONZE_TO_SILVER_MAP: Dict[BronzeTable, SilverTable] = {
    "raw_recipes": "recipes",
    "raw_products": "products",
    "raw_ingredients": "ingredients",
    "raw_product_categories": "product_categories",
    "raw_allergens": "allergens",
    "raw_diets": "diets",
    "raw_households": "households",
    "raw_customers": "b2c_customers",
}


def discover_bronze_tables_with_data(supabase_client: any) -> List[Tuple[str, int]]:
    """
    Automatically discover which Bronze tables have data.
    
    Args:
        supabase_client: Supabase client instance
        
    Returns:
        List of (table_name, record_count) tuples for tables with data
    """
    logger.info("🔍 Auto-discovering Bronze tables with data...")
    
    tables_with_data = []
    
    for bronze_table in BRONZE_TO_SILVER_MAP.keys():
        try:
            # Query table in bronze schema to get count
            # Use bronze schema explicitly
            if hasattr(supabase_client, 'schema'):
                result = supabase_client.schema('bronze').table(bronze_table).select("id", count="exact").limit(1).execute()
            else:
                # Fallback: try with table name including schema
                result = supabase_client.table(bronze_table).select("id", count="exact").limit(1).execute()
            
            count = result.count if hasattr(result, 'count') else 0
            
            if count and count > 0:
                tables_with_data.append((bronze_table, count))
                logger.info(f"   ✅ {bronze_table}: {count} records")
            else:
                logger.info(f"   ⊘ {bronze_table}: empty (skipping)")
                
        except Exception as e:
            logger.warning(f"   ⚠️ {bronze_table}: error checking ({e})")
            continue
    
    return tables_with_data


def transform_all_tables(
    supabase_client: any,
    configs: Dict,
    llm: any = None,
    batch_size: int = 100,
    enable_schema_diff: bool = False,
    enable_dq_generation: bool = False,
    dry_run: bool = False,
    incremental: bool = True,
    reprocess_all: bool = False,
) -> Dict[str, any]:
    """
    Automatically transform all Bronze tables with data to Silver.
    
    Args:
        supabase_client: Supabase client
        configs: Loaded configurations
        llm: LLM instance for agentic features
        batch_size: Records per batch
        enable_schema_diff: Enable schema diff detection
        enable_dq_generation: Enable DQ rule generation
        dry_run: Preview mode
        incremental: Process only new records (default: True)
        reprocess_all: Force reprocess all records, overrides incremental (default: False)
        
    Returns:
        Summary of all transformations
    """
    # Discover tables
    tables_with_data = discover_bronze_tables_with_data(supabase_client)
    
    if not tables_with_data:
        logger.warning("❌ No Bronze tables with data found!")
        logger.info("💡 Run the prebronze-to-bronze pipeline first to populate Bronze tables.")
        return {
            "tables_processed": 0,
            "total_records_fetched": 0,
            "total_records_skipped": 0,
            "total_records_written": 0,
            "total_dq_issues": 0,
            "total_nutrition_facts": 0,
            "table_results": {},
            "errors": [],
        }
    
    logger.info(f"\n🚀 Starting transformation for {len(tables_with_data)} table(s)...\n")
    
    # Transform each table
    summary = {
        "tables_processed": 0,
        "total_records_fetched": 0,
        "total_records_skipped": 0,
        "total_records_written": 0,
        "total_dq_issues": 0,
        "total_nutrition_facts": 0,
        "table_results": {},
        "errors": [],
    }
    
    for bronze_table, record_count in tables_with_data:
        silver_table = BRONZE_TO_SILVER_MAP[bronze_table]
        
        logger.info("=" * 80)
        logger.info(f"📊 Processing: {bronze_table} → silver.{silver_table}")
        logger.info(f"   Records available: {record_count}")
        logger.info("=" * 80)
        
        try:
            # Determine incremental mode: reprocess_all overrides incremental
            is_incremental = incremental and not reprocess_all
            
            if reprocess_all:
                logger.info("   🔄 Reprocess-all mode: Processing all records (ignoring incremental filter)")
            elif is_incremental:
                logger.info("   ⚡ Incremental mode: Processing only new records")
            else:
                logger.info("   🔄 Full refresh mode: Processing all records")
            
            # Build state for this table
            state: SilverTransformState = {
                "source_table": f"bronze.{bronze_table}",
                "target_silver_table": silver_table,
                "transformation_run_id": str(uuid4()),
                "batch_size": min(batch_size, record_count),  # Don't exceed available records
                "enable_schema_diff": enable_schema_diff,
                "enable_dq_generation": enable_dq_generation,
                "dry_run": dry_run,
                "incremental": is_incremental,
                "config": configs,
                "supabase_client": supabase_client,
                "llm": llm,
                "logger": logger,
            }
            
            # Run transformation
            start_time = time.time()
            final_state = run_sequential(state)
            duration = time.time() - start_time
            
            # Collect results
            table_result = {
                "bronze_table": bronze_table,
                "silver_table": silver_table,
                "records_fetched": final_state.get("records_fetched", 0),
                "records_skipped": final_state.get("records_skipped", 0),
                "records_written": final_state.get("silver_rows_written", 0),
                "dq_issues": final_state.get("dq_issues_written", 0),
                "nutrition_facts": final_state.get("nutrition_facts_written", 0),
                "duration_seconds": round(duration, 2),
                "tags_applied": final_state.get("tags_applied", False),
                "quality_score_avg": (
                    sum(final_state.get("quality_scores", {}).values()) / 
                    max(len(final_state.get("quality_scores", {})), 1)
                ) if final_state.get("quality_scores") else None,
            }
            
            summary["table_results"][bronze_table] = table_result
            summary["tables_processed"] += 1
            summary["total_records_fetched"] += table_result["records_fetched"]
            summary["total_records_skipped"] = summary.get("total_records_skipped", 0) + table_result["records_skipped"]
            summary["total_records_written"] += table_result["records_written"]
            summary["total_dq_issues"] += table_result["dq_issues"]
            summary["total_nutrition_facts"] += table_result["nutrition_facts"]
            
            logger.info(f"✅ Completed {bronze_table}: {table_result['records_written']} records written")
            
        except Exception as e:
            logger.error(f"❌ Failed to process {bronze_table}: {e}", exc_info=True)
            summary["errors"].append({
                "table": bronze_table,
                "error": str(e)
            })
            continue
    
    return summary


def print_auto_summary(summary: Dict, duration: float, dry_run: bool = False):
    """
    Print comprehensive summary of auto-transformation.
    
    Args:
        summary: Transformation summary
        duration: Total execution time
        dry_run: Whether this was a dry run
    """
    print("\n" + "=" * 80)
    print("🎉 AUTO-TRANSFORMATION COMPLETE")
    print("=" * 80)
    
    if dry_run:
        print("\n⚠️  DRY RUN MODE - No data was actually written to database\n")
    
    print(f"\n📊 Overall Summary:")
    print(f"   - Tables processed: {summary['tables_processed']}")
    print(f"   - Total records fetched: {summary['total_records_fetched']}")
    if summary.get('total_records_skipped', 0) > 0:
        print(f"   - Total records skipped: {summary['total_records_skipped']} (already in Silver)")
    print(f"   - Total records written: {summary['total_records_written']}")
    print(f"   - Total DQ issues found: {summary['total_dq_issues']}")
    print(f"   - Total nutrition facts: {summary['total_nutrition_facts']}")
    
    print(f"\n📋 Per-Table Results:")
    print(f"   {'Table':<25} {'Fetched':<10} {'Skipped':<10} {'Written':<10} {'DQ Issues':<12} {'Duration':<10}")
    print(f"   {'-'*25} {'-'*10} {'-'*10} {'-'*10} {'-'*12} {'-'*10}")
    
    for bronze_table, result in summary["table_results"].items():
        silver_table = result["silver_table"]
        display_name = f"{bronze_table} → {silver_table}"
        skipped = result.get('records_skipped', 0)
        print(f"   {display_name:<25} {result['records_fetched']:<10} {skipped:<10} {result['records_written']:<10} {result['dq_issues']:<12} {result['duration_seconds']:.2f}s")
    
    if summary["errors"]:
        print(f"\n⚠️  Errors Encountered:")
        for error in summary["errors"]:
            print(f"   - {error['table']}: {error['error']}")
    
    print(f"\n⏱️  Total Execution Time: {duration:.2f} seconds ({duration/60:.2f} minutes)")
    print("=" * 80 + "\n")


def main(argv: List[str] = None) -> None:
    """
    Main CLI entry point for auto-discovery orchestrator.
    
    Args:
        argv: Command line arguments (for testing)
    """
    parser = argparse.ArgumentParser(
        description="Auto-discovery Bronze-to-Silver transformation orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
🤖 AGENTIC AUTO-MODE

This orchestrator automatically:
1. Discovers which Bronze tables have data
2. Maps them to corresponding Silver tables  
3. Transforms ALL tables in one run

No need to specify --source-table or --target-table!

Examples:
  # Transform all Bronze tables (dry run)
  python -m bronze_to_silver.auto_orchestrator --dry-run

  # Transform all with default settings
  python -m bronze_to_silver.auto_orchestrator

  # Transform all with agentic features
  python -m bronze_to_silver.auto_orchestrator \\
    --enable-schema-diff \\
    --enable-dq-generation

  # Small batch test
  python -m bronze_to_silver.auto_orchestrator \\
    --batch-size 10 \\
    --dry-run
        """
    )
    
    # Optional arguments
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of records to process per batch per table (default: 100)"
    )
    parser.add_argument(
        "--supabase-url",
        help="Supabase project URL (or set SUPABASE_URL env var)"
    )
    parser.add_argument(
        "--supabase-key",
        help="Supabase service role key (or set SUPABASE_SERVICE_ROLE_KEY env var)"
    )
    parser.add_argument(
        "--openai-model",
        help="OpenAI model name (default: gpt-4o-mini)"
    )
    
    # Feature flags
    parser.add_argument(
        "--enable-schema-diff",
        action="store_true",
        help="Enable schema diff detection for new fields"
    )
    parser.add_argument(
        "--enable-dq-generation",
        action="store_true",
        help="Enable automatic DQ rule generation"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview transformations without writing to database"
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        default=True,
        help="Process only new records not already in Silver (default: True)"
    )
    parser.add_argument(
        "--reprocess-all",
        action="store_true",
        help="Force reprocess all records, overrides --incremental"
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)"
    )
    
    args = parser.parse_args(argv)
    
    # Configure logging
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    logger.info("=" * 80)
    logger.info("🤖 AGENTIC AUTO-DISCOVERY ORCHESTRATOR")
    logger.info("=" * 80)
    logger.info("Automatically discovering and transforming all Bronze tables...")
    
    # Load configs
    logger.info("Loading configuration files...")
    configs = load_all_configs()
    
    # Initialize Supabase client
    supabase_url = args.supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = args.supabase_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
    
    if not supabase_url or not supabase_key:
        logger.error("Supabase credentials not provided. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        sys.exit(1)
    
    logger.info("Connecting to Supabase...")
    supabase_client = create_supabase_client(supabase_url, supabase_key)
    
    # Initialize LLM (always try to initialize for inference features)
    logger.info("Initializing LLM for agentic features...")
    llm = initialize_llm(args.openai_model)
    
    if llm:
        logger.info("✅ LLM ready for semantic inference (cuisine, meal_type, difficulty)")
    else:
        logger.warning("⚠️  LLM not available - missing value inference disabled")
        if args.enable_schema_diff or args.enable_dq_generation:
            logger.warning("   Schema diff and DQ generation features will not work")
    
    # Run auto-transformation
    start_time = time.time()
    
    try:
        summary = transform_all_tables(
            supabase_client=supabase_client,
            configs=configs,
            llm=llm,
            batch_size=args.batch_size,
            enable_schema_diff=args.enable_schema_diff,
            enable_dq_generation=args.enable_dq_generation,
            dry_run=args.dry_run,
            incremental=args.incremental,
            reprocess_all=args.reprocess_all,
        )
        
        # Print summary
        duration = time.time() - start_time
        print_auto_summary(summary, duration, args.dry_run)
        
    except Exception as e:
        logger.error(f"Auto-transformation failed: {e}", exc_info=True)
        sys.exit(1)
    
    logger.info("🎉 Auto-discovery orchestrator completed successfully!")


if __name__ == "__main__":
    main()

