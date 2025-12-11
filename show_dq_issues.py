#!/usr/bin/env python
"""
Show Data Quality Issues from Last Run
=======================================

Quick diagnostic script to see what DQ issues were found.
"""

import os
from bronze_to_silver.orchestrator import initialize_llm, run_sequential
from bronze_to_silver.utils import create_supabase_client, load_all_configs
from bronze_to_silver.state import SilverTransformState
from uuid import uuid4
from collections import Counter

try:
    from dotenv import load_dotenv
    load_dotenv()
except:
    pass


def show_dq_issues():
    """Run transformation and show detailed DQ issues."""
    
    print("\n" + "="*80)
    print("🔍 DATA QUALITY ISSUES DIAGNOSTIC")
    print("="*80 + "\n")
    
    # Setup
    configs = load_all_configs()
    supabase_client = create_supabase_client(
        os.getenv("SUPABASE_URL"),
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    )
    
    # Run for recipes
    print("📊 Analyzing RECIPES...\n")
    
    state: SilverTransformState = {
        "source_table": "bronze.raw_recipes",
        "target_silver_table": "recipes",
        "transformation_run_id": str(uuid4()),
        "batch_size": 10,
        "dry_run": True,
        "config": configs,
        "supabase_client": supabase_client,
        "llm": None,
    }
    
    final_state = run_sequential(state)
    
    # Show DQ issues
    dq_issues = final_state.get("dq_issues", [])
    
    if dq_issues:
        print(f"Found {len(dq_issues)} DQ issues:\n")
        
        # Group by issue code
        issue_counts = Counter(issue["issue_code"] for issue in dq_issues)
        
        print("Issue Summary:")
        print("-" * 80)
        for issue_code, count in issue_counts.most_common():
            severity = dq_issues[0]["severity"] if dq_issues else "unknown"
            print(f"  [{severity.upper():8}] {issue_code:30} → {count} occurrences")
        
        print("\n" + "-" * 80)
        print("\nDetailed Issues:\n")
        
        # Show first 10 issues
        for i, issue in enumerate(dq_issues[:10], 1):
            print(f"{i}. [{issue['severity'].upper()}] {issue['issue_code']}")
            print(f"   Message: {issue['issue_detail']}")
            print()
        
        if len(dq_issues) > 10:
            print(f"   ... and {len(dq_issues) - 10} more issues")
    else:
        print("✅ No DQ issues found!")
    
    # Show quality scores
    quality_scores = final_state.get("quality_scores", {})
    if quality_scores:
        avg_score = sum(quality_scores.values()) / len(quality_scores)
        min_score = min(quality_scores.values())
        max_score = max(quality_scores.values())
        
        print("\n" + "="*80)
        print("📊 Quality Scores:")
        print("-" * 80)
        print(f"  Average: {avg_score:.2f}/100")
        print(f"  Range:   {min_score:.2f} - {max_score:.2f}")
        print("="*80 + "\n")


if __name__ == "__main__":
    show_dq_issues()

