"""
Bronze-to-Silver Orchestrator
==============================

Main orchestrator using LangGraph for agentic bronze-to-silver transformation.
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path
from typing import List, Optional
from uuid import uuid4

from .state import SilverTransformState
from .tools import (
    extract_nutrition_facts,
    fetch_bronze_records,
    flatten_payloads,
    infer_and_apply_tags,
    load_into_silver,
    normalize_semantic_values,
    validate_data_quality,
)
from .utils import create_supabase_client, load_all_configs

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from langgraph.graph import END, StateGraph
except ImportError:
    StateGraph = None
    END = None

logger = logging.getLogger(__name__)


def build_transformation_graph():
    """
    Build the LangGraph transformation pipeline.
    
    Returns:
        Compiled LangGraph workflow
    """
    if not StateGraph:
        raise ImportError(
            "langgraph is not installed. Install with: pip install langgraph"
        )
    
    graph = StateGraph(SilverTransformState)
    
    # Add all 7 tools as nodes
    graph.add_node("fetch_bronze_records", fetch_bronze_records)
    graph.add_node("flatten_payloads", flatten_payloads)
    graph.add_node("infer_and_apply_tags", infer_and_apply_tags)
    graph.add_node("normalize_semantic_values", normalize_semantic_values)
    graph.add_node("validate_data_quality", validate_data_quality)
    graph.add_node("extract_nutrition_facts", extract_nutrition_facts)
    graph.add_node("load_into_silver", load_into_silver)
    
    # Define sequential flow
    graph.set_entry_point("fetch_bronze_records")
    graph.add_edge("fetch_bronze_records", "flatten_payloads")
    graph.add_edge("flatten_payloads", "infer_and_apply_tags")
    graph.add_edge("infer_and_apply_tags", "normalize_semantic_values")
    graph.add_edge("normalize_semantic_values", "validate_data_quality")
    graph.add_edge("validate_data_quality", "extract_nutrition_facts")
    graph.add_edge("extract_nutrition_facts", "load_into_silver")
    graph.add_edge("load_into_silver", END)
    
    return graph.compile()


def run_sequential(state: SilverTransformState) -> SilverTransformState:
    """
    Run tools sequentially without LangGraph.
    
    Args:
        state: Initial transformation state
        
    Returns:
        Final transformation state
    """
    state = fetch_bronze_records(state)
    state = flatten_payloads(state)
    state = infer_and_apply_tags(state)
    state = normalize_semantic_values(state)
    state = validate_data_quality(state)
    state = extract_nutrition_facts(state)
    state = load_into_silver(state)
    return state


def initialize_llm(model_name: Optional[str] = None) -> Optional[any]:
    """
    Initialize LangChain LLM for semantic operations.
    
    Args:
        model_name: OpenAI model name
        
    Returns:
        LLM instance or None
    """
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        try:
            from langchain.chat_models import ChatOpenAI
        except ImportError:
            logger.warning("langchain-openai not installed, LLM features disabled")
            return None
    
    model_name = model_name or os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini")
    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")  # Support custom base URL (e.g., LiteLLM)
    
    if not api_key:
        logger.warning("OPENAI_API_KEY not set, LLM features disabled")
        return None
    
    try:
        # Initialize with custom base_url if provided
        if base_url:
            llm = ChatOpenAI(
                temperature=0,
                model_name=model_name,
                openai_api_key=api_key,
                openai_api_base=base_url
            )
            logger.info(f"Initialized LLM: {model_name} (base_url: {base_url})")
        else:
            llm = ChatOpenAI(temperature=0, model_name=model_name)
            logger.info(f"Initialized LLM: {model_name}")
        return llm
    except Exception as e:
        logger.warning(f"Failed to initialize LLM: {e}")
        return None


def main(argv: Optional[List[str]] = None) -> None:
    """
    Main CLI entry point.
    
    Args:
        argv: Command line arguments (for testing)
    """
    parser = argparse.ArgumentParser(
        description="Bronze-to-Silver transformation orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Transform recipes from bronze to silver
  python -m bronze_to_silver.orchestrator \\
    --source-table bronze.raw_recipes \\
    --target-table recipes \\
    --batch-size 100

  # Dry run with schema diff detection
  python -m bronze_to_silver.orchestrator \\
    --source-table bronze.raw_products \\
    --target-table products \\
    --enable-schema-diff \\
    --dry-run

  # Enable all agentic features
  python -m bronze_to_silver.orchestrator \\
    --source-table bronze.raw_recipes \\
    --target-table recipes \\
    --enable-schema-diff \\
    --enable-dq-generation \\
    --use-graph
        """
    )
    
    # Required arguments
    parser.add_argument(
        "--source-table",
        required=True,
        help="Bronze source table (e.g., bronze.raw_recipes)"
    )
    parser.add_argument(
        "--target-table",
        required=True,
        choices=["recipes", "products", "ingredients", "product_categories", 
                 "allergens", "diets", "households", "b2c_customers"],
        help="Target silver table name"
    )
    
    # Optional arguments
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of records to process per batch (default: 100)"
    )
    parser.add_argument(
        "--transformation-run-id",
        help="UUID for this transformation run (auto-generated if omitted)"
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
        "--use-graph",
        action="store_true",
        help="Use LangGraph runtime (vs sequential execution)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview transformations without writing to database"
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
    logger.info("Bronze-to-Silver Transformation Pipeline Starting")
    logger.info("=" * 80)
    
    # Initialize components
    run_id = args.transformation_run_id or str(uuid4())
    logger.info(f"Transformation Run ID: {run_id}")
    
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
    
    # Initialize LLM
    llm = None
    if args.enable_schema_diff or args.enable_dq_generation:
        logger.info("Initializing LLM for agentic features...")
        llm = initialize_llm(args.openai_model)
        if not llm:
            logger.warning("LLM features requested but initialization failed")
    
    # Build initial state
    initial_state: SilverTransformState = {
        "source_table": args.source_table,
        "target_silver_table": args.target_table,
        "transformation_run_id": run_id,
        "batch_size": args.batch_size,
        "enable_schema_diff": args.enable_schema_diff,
        "enable_dq_generation": args.enable_dq_generation,
        "dry_run": args.dry_run,
        "config": configs,
        "supabase_client": supabase_client,
        "llm": llm,
        "logger": logger,
    }
    
    # Run pipeline
    start_time = time.time()
    
    try:
        if args.use_graph and StateGraph:
            logger.info("Building LangGraph workflow...")
            graph = build_transformation_graph()
            logger.info("Executing LangGraph workflow...")
            final_state = graph.invoke(initial_state)
        else:
            logger.info("Executing sequential workflow...")
            final_state = run_sequential(initial_state)
        
        # Print summary
        duration = time.time() - start_time
        print_summary(final_state, duration)
        
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        sys.exit(1)
    
    logger.info("=" * 80)
    logger.info("Bronze-to-Silver Transformation Pipeline Completed Successfully")
    logger.info("=" * 80)


def print_summary(state: SilverTransformState, duration: float) -> None:
    """
    Print pipeline execution summary.
    
    Args:
        state: Final transformation state
        duration: Execution duration in seconds
    """
    print("\n" + "=" * 80)
    print("TRANSFORMATION SUMMARY")
    print("=" * 80)
    
    print(f"\n📊 Records Processed:")
    print(f"   - Bronze records fetched: {state.get('records_fetched', 0)}")
    print(f"   - Silver records written: {state.get('silver_rows_written', 0)}")
    print(f"   - DQ issues written: {state.get('dq_issues_written', 0)}")
    print(f"   - Nutrition facts written: {state.get('nutrition_facts_written', 0)}")
    
    print(f"\n🏷️  Tags Applied:")
    tag_summary = state.get("tag_summary", {})
    if tag_summary:
        for tag_type, tags in tag_summary.items():
            total = sum(tags.values())
            print(f"   - {tag_type}: {total} tags across {len(tags)} unique types")
    
    print(f"\n🔄 Normalization:")
    norm_summary = state.get("normalization_summary", {})
    if norm_summary:
        total_normalizations = sum(len(v) for v in norm_summary.values())
        print(f"   - {total_normalizations} values normalized across {len(norm_summary)} fields")
    
    print(f"\n✅ Data Quality:")
    print(f"   - Total issues found: {state.get('total_issues_found', 0)}")
    quality_scores = state.get("quality_scores", {})
    if quality_scores:
        avg_score = sum(quality_scores.values()) / len(quality_scores)
        print(f"   - Average quality score: {avg_score:.2f}/100")
    
    schema_diff = state.get("schema_diff", {})
    if schema_diff.get("relevant_fields"):
        print(f"\n🔍 Schema Diff:")
        print(f"   - {len(schema_diff['relevant_fields'])} new fields detected")
    
    new_rules = state.get("new_dq_rules_suggested", [])
    if new_rules:
        print(f"\n💡 Suggested DQ Rules:")
        print(f"   - {len(new_rules)} new rules suggested by agent")
    
    print(f"\n⏱️  Execution Time: {duration:.2f} seconds ({duration/60:.2f} minutes)")
    
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()

