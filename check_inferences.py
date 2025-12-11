#!/usr/bin/env python
"""Quick check of LLM-inferred values in Silver recipes"""

import os
from pathlib import Path

env_path = Path(__file__).parent / "bronze_to_silver" / ".env"

try:
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=env_path)
except:
    pass

from bronze_to_silver.utils import create_supabase_client

client = create_supabase_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
)

# Fetch all recipes
response = client.schema("silver").table("recipes").select("title, cuisine, meal_type, difficulty, description").execute()

if response.data:
    print("\n" + "="*100)
    print("🔍 LLM INFERENCE VERIFICATION - Silver Recipes")
    print("="*100)
    print(f"\nTotal recipes: {len(response.data)}\n")
    
    for i, recipe in enumerate(response.data, 1):
        title = recipe.get('title', 'N/A')
        cuisine = recipe.get('cuisine', 'N/A')
        meal_type = recipe.get('meal_type', 'N/A')
        difficulty = recipe.get('difficulty', 'N/A')
        desc = recipe.get('description', '')[:80] if recipe.get('description') else 'N/A'
        
        print(f"Recipe {i}: {title}")
        print(f"  📍 Cuisine:    {cuisine}")
        print(f"  🍽️  Meal Type:  {meal_type}")
        print(f"  📊 Difficulty: {difficulty}")
        print(f"  📝 Desc:       {desc}...")
        print()
        
        # Flag potentially wrong inferences
        title_lower = title.lower() if title else ""
        issues = []
        
        if "breakfast" in title_lower and meal_type != "breakfast":
            issues.append(f"⚠️  Title has 'breakfast' but meal_type is '{meal_type}'")
        if "pizza" in title_lower and cuisine not in ["Italian", "American"]:
            issues.append(f"⚠️  Pizza usually Italian/American, got '{cuisine}'")
        if "mexican" in title_lower and cuisine != "Mexican":
            issues.append(f"⚠️  Title has 'mexican' but cuisine is '{cuisine}'")
        if "shake" in title_lower and meal_type != "beverage":
            issues.append(f"⚠️  Shake should be 'beverage', got '{meal_type}'")
        if "chili" in title_lower and meal_type not in ["dinner", "lunch"]:
            issues.append(f"⚠️  Chili usually dinner/lunch, got '{meal_type}'")
            
        if issues:
            for issue in issues:
                print(f"  {issue}")
            print()
    
    print("="*100)
    print("✅ Review complete! Check any ⚠️ warnings above.")
    print("="*100)
else:
    print("No recipes found in silver.recipes")


