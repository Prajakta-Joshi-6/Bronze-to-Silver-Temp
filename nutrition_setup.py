"""
Nutrition Database Setup & Schema Creation
===========================================

Utility scripts for:
1. Creating nutrition reference database (JSON file with 100g base values)
2. Creating Silver layer tables in Supabase
3. Validating nutrition data integrity
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

from supabase import Client, create_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ========================================================================== #
# Nutrition Database Builder
# ========================================================================== #

class NutritionDatabaseBuilder:
    """Build nutrition reference database from common ingredients."""
    
    # Common ingredients with 100g nutritional values
    # Source: USDA FoodData Central, approximate values
    COMMON_INGREDIENTS = {
        "chicken breast": {
            "calories": 165,
            "protein_g": 31.0,
            "carbs_g": 0.0,
            "fat_g": 3.6,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 74.0,
            "saturated_fat_g": 1.0,
            "cholesterol_mg": 85.0,
            "potassium_mg": 366.0,
        },
        "beef": {
            "calories": 250,
            "protein_g": 26.0,
            "carbs_g": 0.0,
            "fat_g": 15.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 75.0,
            "saturated_fat_g": 6.0,
            "cholesterol_mg": 86.0,
            "potassium_mg": 318.0,
        },
        "salmon": {
            "calories": 208,
            "protein_g": 20.0,
            "carbs_g": 0.0,
            "fat_g": 13.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 59.0,
            "saturated_fat_g": 3.0,
            "cholesterol_mg": 55.0,
            "potassium_mg": 383.0,
        },
        "egg": {
            "calories": 155,
            "protein_g": 13.0,
            "carbs_g": 1.1,
            "fat_g": 11.0,
            "fiber_g": 0.0,
            "sugar_g": 1.1,
            "sodium_mg": 142.0,
            "saturated_fat_g": 3.3,
            "cholesterol_mg": 372.0,
            "potassium_mg": 138.0,
        },
        "milk": {
            "calories": 61,
            "protein_g": 3.2,
            "carbs_g": 4.8,
            "fat_g": 3.3,
            "fiber_g": 0.0,
            "sugar_g": 4.8,
            "sodium_mg": 44.0,
            "saturated_fat_g": 2.1,
            "cholesterol_mg": 10.0,
            "potassium_mg": 132.0,
        },
        "yogurt": {
            "calories": 59,
            "protein_g": 3.5,
            "carbs_g": 4.7,
            "fat_g": 0.4,
            "fiber_g": 0.0,
            "sugar_g": 4.7,
            "sodium_mg": 46.0,
            "saturated_fat_g": 0.3,
            "cholesterol_mg": 1.0,
            "potassium_mg": 155.0,
        },
        "cheese": {
            "calories": 402,
            "protein_g": 25.0,
            "carbs_g": 1.3,
            "fat_g": 33.0,
            "fiber_g": 0.0,
            "sugar_g": 0.7,
            "sodium_mg": 621.0,
            "saturated_fat_g": 21.0,
            "cholesterol_mg": 95.0,
            "potassium_mg": 98.0,
        },
        "butter": {
            "calories": 717,
            "protein_g": 0.9,
            "carbs_g": 0.1,
            "fat_g": 81.0,
            "fiber_g": 0.0,
            "sugar_g": 0.1,
            "sodium_mg": 11.0,
            "saturated_fat_g": 51.0,
            "cholesterol_mg": 215.0,
            "potassium_mg": 24.0,
        },
        "olive oil": {
            "calories": 884,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 100.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 2.0,
            "saturated_fat_g": 14.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 1.0,
        },
        "vegetable oil": {
            "calories": 884,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 100.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 0.0,
            "saturated_fat_g": 16.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 0.0,
        },
        "all-purpose flour": {
            "calories": 364,
            "protein_g": 10.0,
            "carbs_g": 76.0,
            "fat_g": 1.0,
            "fiber_g": 2.7,
            "sugar_g": 0.3,
            "sodium_mg": 2.0,
            "saturated_fat_g": 0.2,
            "cholesterol_mg": 0.0,
            "potassium_mg": 107.0,
        },
        "sugar": {
            "calories": 387,
            "protein_g": 0.0,
            "carbs_g": 100.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sugar_g": 100.0,
            "sodium_mg": 2.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 2.0,
        },
        "salt": {
            "calories": 0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 38758.0,  # 100g salt = ~38,758mg sodium
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 0.0,
        },
        "water": {
            "calories": 0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sugar_g": 0.0,
            "sodium_mg": 2.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 2.0,
        },
        "broccoli": {
            "calories": 34,
            "protein_g": 2.8,
            "carbs_g": 7.0,
            "fat_g": 0.4,
            "fiber_g": 2.4,
            "sugar_g": 1.4,
            "sodium_mg": 64.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 316.0,
        },
        "spinach": {
            "calories": 23,
            "protein_g": 2.7,
            "carbs_g": 3.6,
            "fat_g": 0.4,
            "fiber_g": 2.2,
            "sugar_g": 0.4,
            "sodium_mg": 79.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 558.0,
        },
        "carrot": {
            "calories": 41,
            "protein_g": 0.9,
            "carbs_g": 10.0,
            "fat_g": 0.2,
            "fiber_g": 2.8,
            "sugar_g": 6.0,
            "sodium_mg": 69.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 320.0,
        },
        "tomato": {
            "calories": 18,
            "protein_g": 0.9,
            "carbs_g": 3.9,
            "fat_g": 0.2,
            "fiber_g": 1.2,
            "sugar_g": 2.6,
            "sodium_mg": 12.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 237.0,
        },
        "garlic": {
            "calories": 149,
            "protein_g": 6.4,
            "carbs_g": 33.0,
            "fat_g": 0.5,
            "fiber_g": 2.1,
            "sugar_g": 1.0,
            "sodium_mg": 17.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 401.0,
        },
        "onion": {
            "calories": 40,
            "protein_g": 1.1,
            "carbs_g": 9.0,
            "fat_g": 0.1,
            "fiber_g": 1.7,
            "sugar_g": 4.2,
            "sodium_mg": 4.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 146.0,
        },
        "rice": {
            "calories": 130,
            "protein_g": 2.7,
            "carbs_g": 28.0,
            "fat_g": 0.3,
            "fiber_g": 0.4,
            "sugar_g": 0.1,
            "sodium_mg": 1.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 55.0,
        },
        "pasta": {
            "calories": 131,
            "protein_g": 5.0,
            "carbs_g": 25.0,
            "fat_g": 1.1,
            "fiber_g": 1.8,
            "sugar_g": 0.6,
            "sodium_mg": 6.0,
            "saturated_fat_g": 0.2,
            "cholesterol_mg": 0.0,
            "potassium_mg": 223.0,
        },
        "bread": {
            "calories": 265,
            "protein_g": 9.0,
            "carbs_g": 49.0,
            "fat_g": 3.3,
            "fiber_g": 2.7,
            "sugar_g": 4.0,
            "sodium_mg": 460.0,
            "saturated_fat_g": 0.6,
            "cholesterol_mg": 0.0,
            "potassium_mg": 100.0,
        },
        "banana": {
            "calories": 89,
            "protein_g": 1.1,
            "carbs_g": 23.0,
            "fat_g": 0.3,
            "fiber_g": 2.6,
            "sugar_g": 12.0,
            "sodium_mg": 1.0,
            "saturated_fat_g": 0.1,
            "cholesterol_mg": 0.0,
            "potassium_mg": 358.0,
        },
        "apple": {
            "calories": 52,
            "protein_g": 0.3,
            "carbs_g": 14.0,
            "fat_g": 0.2,
            "fiber_g": 2.4,
            "sugar_g": 10.0,
            "sodium_mg": 2.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 107.0,
        },
        "lemon": {
            "calories": 29,
            "protein_g": 1.1,
            "carbs_g": 9.3,
            "fat_g": 0.3,
            "fiber_g": 2.8,
            "sugar_g": 2.5,
            "sodium_mg": 1.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 138.0,
        },
        "honey": {
            "calories": 304,
            "protein_g": 0.3,
            "carbs_g": 82.0,
            "fat_g": 0.0,
            "fiber_g": 0.2,
            "sugar_g": 82.0,
            "sodium_mg": 4.0,
            "saturated_fat_g": 0.0,
            "cholesterol_mg": 0.0,
            "potassium_mg": 52.0,
        },
    }
    
    @staticmethod
    def build_and_save(output_path: str = "nutrition_database_100g.json"):
        """Build and save nutrition database."""
        database = {
            "version": "1.0",
            "created_at": "",
            "base_unit": "100g",
            "foods": NutritionDatabaseBuilder.COMMON_INGREDIENTS,
            "metadata": {
                "total_ingredients": len(NutritionDatabaseBuilder.COMMON_INGREDIENTS),
                "source": "USDA FoodData Central + Common approximations",
                "note": "All values normalized to 100g basis",
            },
        }
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(database, f, ensure_ascii=False, indent=2)
        
        logger.info("Nutrition database saved to %s (%d ingredients)", 
                   output_path, len(NutritionDatabaseBuilder.COMMON_INGREDIENTS))


# ========================================================================== #
# Silver Layer Schema Creator
# ========================================================================== #

class SilverLayerSchemaCreator:
    """Creates Silver layer tables in Supabase."""
    
    # SQL for recipes_nutrition_silver table
    RECIPES_NUTRITION_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS recipes_nutrition_silver (
        id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
        recipe_id UUID NOT NULL,
        title TEXT NOT NULL,
        
        -- Total nutrition for entire recipe
        total_nutrition JSONB DEFAULT '{}'::jsonb,
        
        -- Metadata
        servings INT DEFAULT 1,
        per_serving JSONB DEFAULT '{}'::jsonb,
        ingredient_count INT DEFAULT 0,
        
        -- Processing
        calculated_at TIMESTAMP WITH TIME ZONE,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        
        -- Foreign key (optional, if you have a recipes table)
        CONSTRAINT fk_recipe FOREIGN KEY (recipe_id) 
            REFERENCES recipes(id) ON DELETE CASCADE
    );
    
    CREATE INDEX IF NOT EXISTS idx_recipe_id_nutrition ON recipes_nutrition_silver(recipe_id);
    CREATE INDEX IF NOT EXISTS idx_created_at_nutrition ON recipes_nutrition_silver(created_at);
    """
    
    # SQL for recipe_ingredients_nutrition table
    INGREDIENTS_NUTRITION_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS recipe_ingredients_nutrition (
        id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
        recipe_id UUID NOT NULL,
        ingredient_name TEXT NOT NULL,
        
        -- Measurement
        quantity_grams DECIMAL(10, 2) NOT NULL,
        
        -- Nutrition breakdown for this ingredient
        nutrition JSONB DEFAULT '{}'::jsonb,
        
        -- Processing
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        
        -- Foreign key
        CONSTRAINT fk_recipe_ingredients FOREIGN KEY (recipe_id) 
            REFERENCES recipes(id) ON DELETE CASCADE
    );
    
    CREATE INDEX IF NOT EXISTS idx_recipe_id_ing ON recipe_ingredients_nutrition(recipe_id);
    CREATE INDEX IF NOT EXISTS idx_ingredient_name ON recipe_ingredients_nutrition(ingredient_name);
    """
    
    def __init__(self, supabase_url: str, supabase_key: str):
        self.client = create_client(supabase_url, supabase_key)
    
    def create_tables(self):
        """Create Silver layer tables."""
        try:
            # Note: Supabase Python client doesn't directly support raw SQL execution
            # You would typically run these via the Supabase dashboard or use pg8000
            logger.info("Silver layer tables schema:")
            logger.info(self.RECIPES_NUTRITION_TABLE_SQL)
            logger.info(self.INGREDIENTS_NUTRITION_TABLE_SQL)
            logger.warning("Please run the SQL above in your Supabase dashboard (SQL Editor)")
        except Exception as e:
            logger.error("Error creating tables: %s", e)


# ========================================================================== #
# Validation & Testing
# ========================================================================== #

class NutritionDataValidator:
    """Validates nutrition database integrity."""
    
    REQUIRED_FIELDS = {
        "calories", "protein_g", "carbs_g", "fat_g", 
        "fiber_g", "sugar_g", "sodium_mg"
    }
    
    @staticmethod
    def validate_database(db_path: str) -> bool:
        """Validate nutrition database file."""
        try:
            with open(db_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            foods = data.get("foods", {})
            logger.info("Validating %d foods...", len(foods))
            
            invalid_count = 0
            for ingredient, nutrition in foods.items():
                missing = NutritionDataValidator.REQUIRED_FIELDS - set(nutrition.keys())
                if missing:
                    logger.warning("Missing fields for %s: %s", ingredient, missing)
                    invalid_count += 1
                
                # Check value ranges
                if nutrition.get("calories", 0) < 0 or nutrition.get("calories") > 1000:
                    logger.warning("Suspicious calorie value for %s: %s", 
                                 ingredient, nutrition.get("calories"))
                    invalid_count += 1
            
            if invalid_count == 0:
                logger.info("✓ Database validation passed")
                return True
            else:
                logger.warning("✗ Database validation failed: %d issues found", invalid_count)
                return False
        
        except Exception as e:
            logger.error("Error validating database: %s", e)
            return False


# ========================================================================== #
# Main Setup Script
# ========================================================================== #

def setup_nutrition_system(
    nutrition_db_path: str = "nutrition_database_100g.json",
    supabase_url: str = None,
    supabase_key: str = None,
):
    """
    Complete setup for nutrition system.
    
    Args:
        nutrition_db_path: Path to nutrition database file
        supabase_url: Supabase project URL
        supabase_key: Supabase API key
    """
    import os
    
    supabase_url = supabase_url or os.getenv("PROJECT_URL", "")
    supabase_key = supabase_key or os.getenv("PROJECT_API_KEY", "")
    
    # Step 1: Build nutrition database
    logger.info("Step 1: Building nutrition database...")
    NutritionDatabaseBuilder.build_and_save(nutrition_db_path)
    
    # Step 2: Validate database
    logger.info("Step 2: Validating nutrition database...")
    if not NutritionDataValidator.validate_database(nutrition_db_path):
        logger.warning("Database validation had issues, but continuing...")
    
    # Step 3: Show schema for manual creation
    logger.info("Step 3: Silver layer schema (run in Supabase dashboard)...")
    schema_creator = SilverLayerSchemaCreator(supabase_url, supabase_key)
    schema_creator.create_tables()
    
    logger.info("=" * 70)
    logger.info("Setup complete! Next steps:")
    logger.info("1. Copy the SQL above and run in Supabase SQL Editor")
    logger.info("2. Ensure nutrition_database_100g.json exists locally")
    logger.info("3. Set environment variables: PROJECT_URL, PROJECT_API_KEY")
    logger.info("4. Run: python nutrition_silver_v1.py")


if __name__ == "__main__":
    setup_nutrition_system()
