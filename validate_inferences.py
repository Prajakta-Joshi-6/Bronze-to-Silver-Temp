#!/usr/bin/env python
"""
LLM Inference Validation Report
=================================

Validates that LLM inferences are accurate and not hallucinated.
Shows reasoning and context for manual review.
"""

import os
import json
from bronze_to_silver.orchestrator import initialize_llm, run_sequential
from bronze_to_silver.utils import create_supabase_client, load_all_configs
from bronze_to_silver.state import SilverTransformState
from uuid import uuid4

try:
    from dotenv import load_dotenv
    load_dotenv()
except:
    pass


def validate_inferences():
    """Run transformation and show detailed inference validation report."""
    
    print("\n" + "="*80)
    print("🔍 LLM INFERENCE VALIDATION REPORT")
    print("="*80)
    print("\nThis report shows what the LLM inferred and WHY.")
    print("Review each inference to ensure it's accurate and not hallucinated.\n")
    
    # Setup
    configs = load_all_configs()
    supabase_client = create_supabase_client(
        os.getenv("SUPABASE_URL"),
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    )
    llm = initialize_llm()
    
    if not llm:
        print("❌ LLM not available. Set OPENAI_API_KEY in .env file.")
        return
    
    print("✅ LLM initialized\n")
    
    # Run transformation
    state: SilverTransformState = {
        "source_table": "bronze.raw_recipes",
        "target_silver_table": "recipes",
        "transformation_run_id": str(uuid4()),
        "batch_size": 10,
        "dry_run": True,
        "config": configs,
        "supabase_client": supabase_client,
        "llm": llm,
    }
    
    print("🤖 Running transformation with LLM inference...\n")
    final_state = run_sequential(state)
    
    # Get inference audit trail
    inference_audit = final_state.get("inference_audit", [])
    
    if not inference_audit:
        print("ℹ️  No inferences were made (all fields already populated)")
        return
    
    print("="*80)
    print(f"📊 FOUND {len(inference_audit)} LLM INFERENCES")
    print("="*80 + "\n")
    
    # Show each inference with context
    for i, audit in enumerate(inference_audit, 1):
        print(f"\n{'='*80}")
        print(f"INFERENCE #{i}")
        print('='*80)
        
        print(f"\n📝 Recipe: {audit['recipe_title']}")
        print(f"🔍 Field:  {audit['field']}")
        print(f"✅ Inferred Value: {audit['inferred_value']}")
        
        context = audit.get('context', {})
        
        print(f"\n📋 Context Used:")
        if 'ingredients_sample' in context:
            print(f"   Ingredients: {context['ingredients_sample']}")
        if 'description_sample' in context:
            print(f"   Description: {context['description_sample']}")
        if 'total_time' in context:
            print(f"   Total Time: {context['total_time']} minutes")
        if 'num_steps' in context:
            print(f"   Number of Steps: {context['num_steps']}")
        if 'num_ingredients' in context:
            print(f"   Number of Ingredients: {context['num_ingredients']}")
        
        if 'reasoning' in context:
            print(f"\n🤖 LLM Reasoning:")
            print(f"   {context['reasoning']}")
        
        if 'confidence' in context:
            confidence = context['confidence']
            emoji = "🟢" if confidence == "high" else "🟡" if confidence == "medium" else "🔴"
            print(f"\n{emoji} Confidence: {confidence.upper()}")
        
        print(f"\n{'='*80}")
        
        # Validation prompt
        print(f"\n❓ Does this look correct? (Review manually)")
        print(f"   If '{audit['inferred_value']}' seems wrong for '{audit['recipe_title']}',")
        print(f"   the LLM may have hallucinated.\n")
    
    # Summary
    print("\n" + "="*80)
    print("📊 VALIDATION SUMMARY")
    print("="*80)
    
    # Count by field type
    field_counts = {}
    for audit in inference_audit:
        field = audit['field']
        field_counts[field] = field_counts.get(field, 0) + 1
    
    print("\nInferences by field:")
    for field, count in field_counts.items():
        print(f"  - {field}: {count}")
    
    print("\n" + "="*80)
    print("✅ VALIDATION CHECKLIST:")
    print("="*80)
    print("""
1. Review each inference above
2. Check if the inferred value makes sense given the recipe title
3. Verify ingredients/context support the inference
4. Look for any obvious mismatches (hallucinations)
5. If you find errors, the LLM prompt may need tuning

Common hallucination signs:
❌ Italian cuisine for "Pad Thai"
❌ Breakfast for "Chocolate Cake"  
❌ Easy difficulty for "Beef Wellington"

Good inferences:
✅ Italian cuisine for "Spaghetti Carbonara"
✅ Dessert for "Chocolate Cake"
✅ Hard difficulty for "Beef Wellington"
    """)
    
    print("="*80 + "\n")


if __name__ == "__main__":
    validate_inferences()

