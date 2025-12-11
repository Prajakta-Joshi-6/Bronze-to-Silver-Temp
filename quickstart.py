"""
QUICK START: Running the Nutrition Silver Layer
================================================

This script demonstrates a complete workflow from Bronze → Silver.
"""

import json
import logging
from datetime import datetime
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# ========================================================================== #
# Quick Start Example 1: Setup Everything
# ========================================================================== #

def quickstart_setup():
    """
    Run this first time to set everything up.
    """
    logger.info("=" * 70)
    logger.info("NUTRITION SILVER LAYER - QUICK START SETUP")
    logger.info("=" * 70)
    
    # Step 1: Create nutrition database
    logger.info("\n[1/3] Creating nutrition database...")
    from nutrition_setup import NutritionDatabaseBuilder, NutritionDataValidator
    
    NutritionDatabaseBuilder.build_and_save("nutrition_database_100g.json")
    logger.info("✓ Nutrition database created: nutrition_database_100g.json")
    
    # Step 2: Validate database
    logger.info("\n[2/3] Validating nutrition database...")
    if NutritionDataValidator.validate_database("nutrition_database_100g.json"):
        logger.info("✓ Database validation passed")
    else:
        logger.warning("✗ Database validation had issues")
    
    # Step 3: Display schema
    logger.info("\n[3/3] Silver layer schema (run in Supabase SQL Editor)...")
    from nutrition_setup import SilverLayerSchemaCreator
    
    schema_creator = SilverLayerSchemaCreator("", "")
    schema_creator.create_tables()
    
    logger.info("\n" + "=" * 70)
    logger.info("NEXT STEPS:")
    logger.info("1. Copy the SQL above and run in your Supabase dashboard")
    logger.info("2. Verify PROJECT_URL and PROJECT_API_KEY in environment")
    logger.info("3. Run: python quickstart.py --run")
    logger.info("=" * 70)


# ========================================================================== #
# Quick Start Example 2: Process Sample Recipes
# ========================================================================== #

def quickstart_process_samples():
    """
    Run this to process sample recipes.
    """
    logger.info("=" * 70)
    logger.info("NUTRITION SILVER LAYER - QUICK START PROCESSING")
    logger.info("=" * 70)
    
    from nutrition_silver_v1 import (
        NutritionConfig,
        RecipeNutritionCalculator,
        NutritionDatabase,
        MeasurementNormalizer
    )
    
    # Initialize components
    config = NutritionConfig()
    nutrition_db = NutritionDatabase(config)
    calculator = RecipeNutritionCalculator(config, nutrition_db)
    
    # Sample recipes
    sample_recipes = [
        {
            "id": "recipe-001",
            "title": "Simple Pasta with Olive Oil and Garlic",
            "ingredients": {
                "pasta": 200,
                "olive oil": 30,
                "garlic": 10,
                "salt": 5,
            },
            "servings": 2,
        },
        {
            "id": "recipe-002",
            "title": "Grilled Chicken Salad",
            "ingredients": {
                "chicken breast": 150,
                "spinach": 100,
                "tomato": 80,
                "olive oil": 15,
                "salt": 3,
            },
            "servings": 1,
        },
        {
            "id": "recipe-003",
            "title": "Vegetable Stir Fry",
            "ingredients": {
                "broccoli": 150,
                "carrot": 100,
                "onion": 80,
                "garlic": 15,
                "rice": 150,
                "vegetable oil": 20,
            },
            "servings": 2,
        },
    ]
    
    # Process each recipe
    for recipe in sample_recipes:
        logger.info("\n" + "-" * 70)
        logger.info(f"Processing: {recipe['title']}")
        logger.info("-" * 70)
        
        recipe_nutrition, ingredients_list, warnings = calculator.calculate_recipe_nutrition(
            recipe["id"],
            recipe["title"],
            recipe["ingredients"],
            recipe["servings"],
        )
        
        # Display results
        logger.info(f"Recipe ID: {recipe['id']}")
        logger.info(f"Servings: {recipe_nutrition['servings']}")
        logger.info(f"Ingredients: {recipe_nutrition['ingredient_count']}")
        
        # Total nutrition
        logger.info("\nTOTAL NUTRITION (whole recipe):")
        totals = recipe_nutrition["total_nutrition"]
        logger.info(f"  Calories: {totals.get('calories', 0):.1f}")
        logger.info(f"  Protein: {totals.get('protein_g', 0):.1f}g")
        logger.info(f"  Carbs: {totals.get('carbs_g', 0):.1f}g")
        logger.info(f"  Fat: {totals.get('fat_g', 0):.1f}g")
        logger.info(f"  Fiber: {totals.get('fiber_g', 0):.1f}g")
        logger.info(f"  Sodium: {totals.get('sodium_mg', 0):.1f}mg")
        
        # Per serving
        if recipe_nutrition["per_serving"]:
            logger.info("\nPER SERVING:")
            per_serving = recipe_nutrition["per_serving"]
            logger.info(f"  Calories: {per_serving.get('calories', 0):.1f}")
            logger.info(f"  Protein: {per_serving.get('protein_g', 0):.1f}g")
            logger.info(f"  Carbs: {per_serving.get('carbs_g', 0):.1f}g")
            logger.info(f"  Fat: {per_serving.get('fat_g', 0):.1f}g")
        
        # Ingredient breakdown
        logger.info("\nINGREDIENT BREAKDOWN:")
        for ing in ingredients_list:
            logger.info(f"  {ing['ingredient_name']:20} | "
                       f"{ing['quantity_grams']:6.1f}g | "
                       f"{ing['nutrition'].get('calories', 0):7.1f} cal | "
                       f"{ing['nutrition'].get('protein_g', 0):5.1f}g protein")
        
        # Warnings
        if warnings:
            logger.warning(f"Warnings: {warnings}")
        else:
            logger.info("✓ No warnings")
    
    logger.info("\n" + "=" * 70)
    logger.info("Sample processing complete!")
    logger.info("=" * 70)


# ========================================================================== #
# Quick Start Example 3: Single Recipe Lookup
# ========================================================================== #

def quickstart_single_lookup():
    """
    Look up nutrition for a single ingredient.
    """
    logger.info("=" * 70)
    logger.info("SINGLE INGREDIENT NUTRITION LOOKUP")
    logger.info("=" * 70)
    
    from nutrition_silver_v1 import NutritionDatabase, NutritionConfig
    
    config = NutritionConfig()
    db = NutritionDatabase(config)
    
    # Test lookups
    test_ingredients = [
        ("chicken breast", 150),
        ("olive oil", 30),
        ("pasta", 200),
        ("broccoli", 100),
    ]
    
    logger.info("\nLookup Results:")
    logger.info("-" * 70)
    
    for ingredient, grams in test_ingredients:
        nutrition = db.lookup_nutrition(ingredient, grams)
        
        if nutrition:
            logger.info(f"\n{ingredient} ({grams}g):")
            logger.info(f"  Calories: {nutrition.get('calories', 0):.1f}")
            logger.info(f"  Protein: {nutrition.get('protein_g', 0):.1f}g")
            logger.info(f"  Carbs: {nutrition.get('carbs_g', 0):.1f}g")
            logger.info(f"  Fat: {nutrition.get('fat_g', 0):.1f}g")
        else:
            logger.warning(f"\n{ingredient}: No nutrition data found")


# ========================================================================== #
# Quick Start Example 4: Measurement Normalization
# ========================================================================== #

def quickstart_measurement_demo():
    """
    Demonstrate measurement normalization.
    """
    logger.info("=" * 70)
    logger.info("MEASUREMENT NORMALIZATION EXAMPLES")
    logger.info("=" * 70)
    
    from nutrition_silver_v1 import MeasurementNormalizer
    
    normalizer = MeasurementNormalizer()
    
    test_cases = [
        (2, "cups"),
        (1.5, "tablespoons"),
        (3, "teaspoons"),
        (4, "oz"),
        (0.5, "lb"),
        (200, "ml"),
        (1, "kg"),
        (2.5, None),  # No unit = assume grams
    ]
    
    logger.info("\nNormalization Results (to grams):")
    logger.info("-" * 70)
    
    for quantity, unit in test_cases:
        grams = normalizer.normalize(quantity, unit)
        unit_str = f"{unit}" if unit else "grams (no unit)"
        logger.info(f"{quantity:6.1f} {unit_str:20} → {grams:7.1f}g")


# ========================================================================== #
# Quick Start Example 5: Full Pipeline Run
# ========================================================================== #

def quickstart_full_pipeline():
    """
    Run the full pipeline (requires Supabase).
    """
    logger.info("=" * 70)
    logger.info("FULL PIPELINE RUN (Supabase Required)")
    logger.info("=" * 70)
    
    import os
    
    # Check environment
    if not os.getenv("PROJECT_URL") or not os.getenv("PROJECT_API_KEY"):
        logger.error("✗ Missing environment variables:")
        logger.error("  - PROJECT_URL")
        logger.error("  - PROJECT_API_KEY")
        logger.info("\nSet these and try again:")
        logger.info("  export PROJECT_URL=https://your-project.supabase.co")
        logger.info("  export PROJECT_API_KEY=your-api-key")
        return
    
    from nutrition_silver_v1 import NutritionSilverPipeline, NutritionConfig
    
    logger.info("\n✓ Environment variables found")
    
    config = NutritionConfig()
    pipeline = NutritionSilverPipeline(config)
    
    logger.info("Starting pipeline...")
    logger.info("(Processing first 10 recipes for demo)")
    logger.info("-" * 70)
    
    try:
        pipeline.run(limit=10)
    except Exception as e:
        logger.error(f"Pipeline error: {e}")


# ========================================================================== #
# Main Entry Point
# ========================================================================== #

def main():
    """Main entry point with menu."""
    import sys
    
    logger.info("\n")
    logger.info("╔" + "=" * 68 + "╗")
    logger.info("║" + " NUTRITION SILVER LAYER - QUICK START ".center(68) + "║")
    logger.info("╚" + "=" * 68 + "╝")
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
    else:
        logger.info("\nAvailable commands:")
        logger.info("  python quickstart.py setup      → Set up everything (first time)")
        logger.info("  python quickstart.py demo       → Process sample recipes")
        logger.info("  python quickstart.py lookup     → Ingredient nutrition lookup")
        logger.info("  python quickstart.py normalize  → Measurement normalization")
        logger.info("  python quickstart.py run        → Full pipeline (requires Supabase)")
        logger.info("\nUsage: python quickstart.py <command>")
        return
    
    if command == "setup":
        quickstart_setup()
    elif command == "demo":
        quickstart_process_samples()
    elif command == "lookup":
        quickstart_single_lookup()
    elif command == "normalize":
        quickstart_measurement_demo()
    elif command == "run":
        quickstart_full_pipeline()
    else:
        logger.error(f"Unknown command: {command}")
        logger.info("Try: python quickstart.py setup")


if __name__ == "__main__":
    main()
