#!/usr/bin/env python
"""Quick check of Silver products data"""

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

# Fetch all products
response = client.schema("silver").table("products").select("name, brand, category_code, ingredients, ingredients_parsed, barcode").execute()

if response.data:
    print("\n" + "="*100)
    print("🔍 SILVER PRODUCTS VERIFICATION")
    print("="*100)
    print(f"\nTotal products: {len(response.data)}\n")
    
    for i, product in enumerate(response.data, 1):
        name = product.get('name', 'N/A')
        brand = product.get('brand', 'N/A')
        category = product.get('category_code', 'N/A')
        barcode = product.get('barcode', 'N/A')
        ingredients = product.get('ingredients', '')
        ingredients_parsed = product.get('ingredients_parsed', [])
        
        # Truncate long strings
        ingredients_short = (ingredients[:60] + "...") if ingredients and len(ingredients) > 60 else ingredients
        
        print(f"Product {i}: {name[:60] if name else 'N/A'}")
        print(f"  🏷️  Brand:       {brand}")
        print(f"  📂 Category:    {category[:50] if category else 'N/A'}...")
        print(f"  🔢 Barcode:     {barcode}")
        print(f"  🥗 Ingredients: {ingredients_short if ingredients_short else '❌ MISSING'}")
        print(f"  📋 Parsed:      {len(ingredients_parsed) if ingredients_parsed else 0} items")
        
        # Flag issues
        issues = []
        if not ingredients:
            issues.append("⚠️  No ingredients text")
        if not ingredients_parsed:
            issues.append("⚠️  No parsed ingredients")
        if not brand:
            issues.append("⚠️  No brand")
            
        if issues:
            for issue in issues:
                print(f"  {issue}")
        print()
    
    print("="*100)
    print("✅ Products review complete!")
    print("="*100)
else:
    print("No products found in silver.products")


