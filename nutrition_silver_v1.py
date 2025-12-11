"""
Nutrition Silver Layer Calculator
==================================

Processes recipes from Bronze layer (Supabase) and:
1. Normalizes ingredients and measurements
2. Looks up nutrition data (local file + API fallback)
3. Aggregates nutrition for total recipe
4. Writes to Silver layer tables

Architecture:
  Bronze Layer: Raw recipes with parsed ingredients {ingredient: grams}
  ↓
  Silver Layer: Recipes with ingredient nutrition + aggregated totals
  ↓
  Gold Layer: Enhanced nutritional insights (per 100g, per serving, etc.)
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd
import requests
from supabase import Client, create_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# ========================================================================== #
# Configuration & Constants
# ========================================================================== #

@dataclass
class NutritionConfig:
    """Configuration for nutrition calculation pipeline."""
    
    # Supabase
    SUPABASE_URL: str = os.getenv("PROJECT_URL", "")
    SUPABASE_KEY: str = os.getenv("PROJECT_API_KEY", "")
    BRONZE_RECIPES_TABLE: str = "recipes"  # Source table (parsed ingredients)
    SILVER_RECIPES_TABLE: str = "recipes_nutrition_silver"
    SILVER_INGREDIENTS_TABLE: str = "recipe_ingredients_nutrition"
    
    # Nutrition data sources
    NUTRITION_FILE: str = "nutrition_database_100g.json"  # Local nutrition reference
    SPOONACULAR_API_KEY: str = os.getenv("SPOONACULAR_API_KEY", "")
    USDA_API_KEY: str = os.getenv("USDA_API_KEY", "")
    
    # Processing
    BATCH_SIZE: int = 50
    CACHE_LOOKUPS: bool = True
    FALLBACK_DENSITY: float = 1.0  # g/ml for unknown liquids
    
    # Nutritional fields to aggregate
    NUTRITION_FIELDS: List[str] = field(default_factory=lambda: [
        "calories",
        "protein_g",
        "carbs_g",
        "fat_g",
        "fiber_g",
        "sugar_g",
        "sodium_mg",
        "saturated_fat_g",
        "cholesterol_mg",
        "potassium_mg",
    ])


# ========================================================================== #
# Nutrition Data Layer
# ========================================================================== #

class NutritionDatabase:
    """Manages nutrition lookups from local file + API fallbacks."""
    
    def __init__(self, config: NutritionConfig):
        self.config = config
        self.local_db: Dict[str, Dict[str, float]] = {}
        self.cache: Dict[str, Dict[str, float]] = {}
        self._load_local_database()
    
    def _load_local_database(self):
        """Load nutrition database from JSON file (100g base)."""
        if not self.config.NUTRITION_FILE or not Path(self.config.NUTRITION_FILE).exists():
            logger.warning("Nutrition file not found: %s", self.config.NUTRITION_FILE)
            return
        
        try:
            with open(self.config.NUTRITION_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.local_db = data.get("foods", {})
                logger.info("Loaded %d foods from nutrition database", len(self.local_db))
        except Exception as e:
            logger.error("Failed to load nutrition database: %s", e)
    
    def lookup_nutrition(self, ingredient_name: str, grams: float = 100.0) -> Optional[Dict[str, float]]:
        """
        Lookup nutrition data for ingredient.
        
        Returns nutrition dict scaled to provided gram amount.
        Base assumption: local_db contains 100g values.
        """
        ingredient_key = ingredient_name.lower().strip()
        
        # Check cache
        if self.config.CACHE_LOOKUPS and ingredient_key in self.cache:
            return self._scale_nutrition(self.cache[ingredient_key], grams)
        
        # Check local database
        if ingredient_key in self.local_db:
            nutrition = self.local_db[ingredient_key].copy()
            self.cache[ingredient_key] = nutrition
            return self._scale_nutrition(nutrition, grams)
        
        # Fuzzy match in local database
        fuzzy_match = self._fuzzy_match_ingredient(ingredient_key)
        if fuzzy_match:
            nutrition = self.local_db[fuzzy_match].copy()
            self.cache[ingredient_key] = nutrition
            return self._scale_nutrition(nutrition, grams)
        
        # API fallback
        api_nutrition = self._fetch_from_api(ingredient_name, grams)
        if api_nutrition:
            self.cache[ingredient_key] = api_nutrition
            return api_nutrition
        
        logger.warning("No nutrition data found for: %s", ingredient_name)
        return None
    
    def _fuzzy_match_ingredient(self, ingredient_key: str) -> Optional[str]:
        """Simple fuzzy match for similar ingredients."""
        for db_key in self.local_db.keys():
            # Exact substring match
            if ingredient_key in db_key or db_key in ingredient_key:
                return db_key
            
            # Word overlap
            ingredient_words = set(ingredient_key.split())
            db_words = set(db_key.split())
            if len(ingredient_words & db_words) >= max(1, len(ingredient_words) // 2):
                return db_key
        
        return None
    
    def _fetch_from_api(self, ingredient_name: str, grams: float) -> Optional[Dict[str, float]]:
        """Fallback to Spoonacular or USDA API."""
        if self.config.SPOONACULAR_API_KEY:
            return self._fetch_spoonacular(ingredient_name, grams)
        if self.config.USDA_API_KEY:
            return self._fetch_usda(ingredient_name, grams)
        return None
    
    def _fetch_spoonacular(self, ingredient_name: str, grams: float) -> Optional[Dict[str, float]]:
        """Fetch from Spoonacular API (requires API key)."""
        try:
            url = "https://api.spoonacular.com/recipes/parseIngredients"
            params = {
                "apiKey": self.config.SPOONACULAR_API_KEY,
                "number": 1,
                "includeNutrition": True,
            }
            payload = [{"name": ingredient_name, "amount": grams, "unit": "g"}]
            
            response = requests.post(url, json=payload, params=params, timeout=5)
            response.raise_for_status()
            
            data = response.json()
            if data and len(data) > 0 and "nutrition" in data[0]:
                nutrition = data[0]["nutrition"]
                return {
                    "calories": nutrition.get("calories", 0),
                    "protein_g": nutrition.get("protein", {}).get("value", 0),
                    "carbs_g": nutrition.get("carbohydrates", {}).get("value", 0),
                    "fat_g": nutrition.get("fat", {}).get("value", 0),
                    "fiber_g": nutrition.get("fiber", {}).get("value", 0),
                    "sugar_g": nutrition.get("sugar", {}).get("value", 0),
                    "sodium_mg": nutrition.get("sodium", {}).get("value", 0),
                }
        except Exception as e:
            logger.debug("Spoonacular API error for %s: %s", ingredient_name, e)
        
        return None
    
    def _fetch_usda(self, ingredient_name: str, grams: float) -> Optional[Dict[str, float]]:
        """Fetch from USDA FoodData Central API."""
        try:
            url = "https://fdc.nal.usda.gov/api/foods/search"
            params = {
                "query": ingredient_name,
                "pageSize": 1,
                "api_key": self.config.USDA_API_KEY,
            }
            
            response = requests.get(url, params=params, timeout=5)
            response.raise_for_status()
            
            data = response.json()
            if data.get("foods") and len(data["foods"]) > 0:
                food = data["foods"][0]
                nutrients = {n["nutrientName"]: n["value"] for n in food.get("foodNutrients", [])}
                
                # USDA values are per 100g, scale to requested grams
                scale = grams / 100.0
                return {
                    "calories": nutrients.get("Energy", 0) * scale,
                    "protein_g": nutrients.get("Protein", 0) * scale,
                    "carbs_g": nutrients.get("Carbohydrate, by difference", 0) * scale,
                    "fat_g": nutrients.get("Total lipid (fat)", 0) * scale,
                    "fiber_g": nutrients.get("Fiber, total dietary", 0) * scale,
                    "sugar_g": nutrients.get("Sugars, total including NLEA", 0) * scale,
                    "sodium_mg": nutrients.get("Sodium, Na", 0) * scale,
                }
        except Exception as e:
            logger.debug("USDA API error for %s: %s", ingredient_name, e)
        
        return None
    
    @staticmethod
    def _scale_nutrition(nutrition: Dict[str, float], grams: float) -> Dict[str, float]:
        """Scale nutrition values from 100g base to target grams."""
        if not nutrition:
            return {}
        
        scale = grams / 100.0
        return {
            key: round(value * scale, 2)
            for key, value in nutrition.items()
        }


# ========================================================================== #
# Ingredient Measurement Normalizer
# ========================================================================== #

class MeasurementNormalizer:
    """Handles conversion of various measurement units to grams."""
    
    # Volume to grams conversions (approximate for water)
    VOLUME_TO_GRAMS = {
        "cup": 240.0,
        "cups": 240.0,
        "tablespoon": 15.0,
        "tablespoons": 15.0,
        "tbsp": 15.0,
        "tsp": 5.0,
        "teaspoon": 5.0,
        "ml": 1.0,
        "milliliter": 1.0,
        "l": 1000.0,
        "liter": 1000.0,
    }
    
    # Mass units to grams
    MASS_TO_GRAMS = {
        "g": 1.0,
        "gram": 1.0,
        "oz": 28.35,
        "ounce": 28.35,
        "lb": 453.6,
        "pound": 453.6,
        "kg": 1000.0,
        "kilogram": 1000.0,
    }
    
    @staticmethod
    def normalize(quantity: Union[int, float, str], unit: Optional[str] = None) -> float:
        """
        Convert quantity + unit to grams (best guess).
        
        Args:
            quantity: Number or "20.5", "1.5", etc.
            unit: "cup", "tbsp", "g", "oz", etc.
        
        Returns:
            Quantity in grams
        """
        try:
            qty = float(quantity)
        except (ValueError, TypeError):
            return 0.0
        
        if not unit:
            return qty
        
        unit_lower = str(unit).lower().strip()
        
        # Check mass units first
        for mass_unit, multiplier in MeasurementNormalizer.MASS_TO_GRAMS.items():
            if unit_lower.startswith(mass_unit):
                return qty * multiplier
        
        # Check volume units
        for vol_unit, grams in MeasurementNormalizer.VOLUME_TO_GRAMS.items():
            if unit_lower.startswith(vol_unit):
                return qty * grams
        
        # If no match, assume it's already in grams
        logger.debug("Unknown unit '%s', assuming grams", unit)
        return qty


# ========================================================================== #
# Recipe Nutrition Calculator
# ========================================================================== #

class RecipeNutritionCalculator:
    """Calculates total nutrition profile for a recipe."""
    
    def __init__(self, config: NutritionConfig, nutrition_db: NutritionDatabase):
        self.config = config
        self.nutrition_db = nutrition_db
        self.normalizer = MeasurementNormalizer()
    
    def calculate_recipe_nutrition(
        self,
        recipe_id: str,
        recipe_title: str,
        ingredients_dict: Dict[str, Union[int, float, str]],
        servings: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str]]:
        """
        Calculate total nutrition for recipe.
        
        Returns:
            (recipe_nutrition, ingredient_nutrition_list, warnings)
        """
        warnings: List[str] = []
        ingredient_nutrition_list: List[Dict[str, Any]] = []
        recipe_totals: Dict[str, float] = {field: 0.0 for field in self.config.NUTRITION_FIELDS}
        
        if not ingredients_dict:
            warnings.append("No ingredients found")
            return recipe_totals, ingredient_nutrition_list, warnings
        
        for ingredient_name, quantity in ingredients_dict.items():
            try:
                # Normalize quantity to grams
                grams = self.normalizer.normalize(quantity)
                
                if grams <= 0:
                    warnings.append(f"Skipped {ingredient_name}: invalid quantity")
                    continue
                
                # Look up nutrition
                nutrition = self.nutrition_db.lookup_nutrition(ingredient_name, grams)
                
                if not nutrition:
                    warnings.append(f"No nutrition data for: {ingredient_name}")
                    nutrition = {field: 0.0 for field in self.config.NUTRITION_FIELDS}
                
                # Record ingredient-level nutrition
                ingredient_record = {
                    "ingredient_name": ingredient_name,
                    "quantity_grams": grams,
                    "nutrition": {k: nutrition.get(k, 0.0) for k in self.config.NUTRITION_FIELDS},
                }
                ingredient_nutrition_list.append(ingredient_record)
                
                # Accumulate to recipe totals
                for field in self.config.NUTRITION_FIELDS:
                    recipe_totals[field] += nutrition.get(field, 0.0)
            
            except Exception as e:
                warnings.append(f"Error processing {ingredient_name}: {str(e)}")
                logger.error("Error processing ingredient %s: %s", ingredient_name, e)
        
        # Calculate per-serving if available
        per_serving = {}
        if servings and servings > 0:
            per_serving = {
                field: round(recipe_totals[field] / servings, 2)
                for field in self.config.NUTRITION_FIELDS
            }
        
        # Build recipe nutrition record
        recipe_nutrition = {
            "recipe_id": recipe_id,
            "title": recipe_title,
            "total_nutrition": {k: round(v, 2) for k, v in recipe_totals.items()},
            "servings": servings or 1,
            "per_serving": per_serving,
            "ingredient_count": len(ingredient_nutrition_list),
            "calculated_at": datetime.utcnow().isoformat(),
        }
        
        return recipe_nutrition, ingredient_nutrition_list, warnings


# ========================================================================== #
# Data Access Layer
# ========================================================================== #

class SilverLayerWriter:
    """Writes nutrition data to Silver layer tables."""
    
    def __init__(self, client: Client, config: NutritionConfig):
        self.client = client
        self.config = config
    
    def ensure_tables(self):
        """Verify Silver layer tables exist."""
        try:
            self.client.table(self.config.SILVER_RECIPES_TABLE).select("*").limit(1).execute()
            logger.info("Silver recipes table verified")
        except Exception as e:
            logger.warning("Could not verify silver recipes table: %s", e)
        
        try:
            self.client.table(self.config.SILVER_INGREDIENTS_TABLE).select("*").limit(1).execute()
            logger.info("Silver ingredients table verified")
        except Exception as e:
            logger.warning("Could not verify silver ingredients table: %s", e)
    
    def write_recipe_nutrition(self, recipe_nutrition: Dict[str, Any]) -> Tuple[bool, str]:
        """Write recipe nutrition record."""
        try:
            self.client.table(self.config.SILVER_RECIPES_TABLE).insert(recipe_nutrition).execute()
            return True, f"Inserted nutrition for: {recipe_nutrition.get('title', 'Unknown')}"
        except Exception as e:
            return False, f"Failed to insert nutrition: {str(e)}"
    
    def write_ingredient_nutrition(self, recipe_id: str, ingredient_list: List[Dict[str, Any]]) -> Tuple[bool, str]:
        """Write ingredient-level nutrition records."""
        try:
            records = [
                {
                    "recipe_id": recipe_id,
                    **ingredient,
                    "created_at": datetime.utcnow().isoformat(),
                }
                for ingredient in ingredient_list
            ]
            
            if records:
                self.client.table(self.config.SILVER_INGREDIENTS_TABLE).insert(records).execute()
            
            return True, f"Inserted {len(records)} ingredient records"
        except Exception as e:
            return False, f"Failed to insert ingredients: {str(e)}"


# ========================================================================== #
# Main Pipeline
# ========================================================================== #

class NutritionSilverPipeline:
    """Orchestrates Bronze → Silver nutrition calculation."""
    
    def __init__(self, config: NutritionConfig):
        self.config = config
        self.client = create_client(config.SUPABASE_URL, config.SUPABASE_KEY)
        self.nutrition_db = NutritionDatabase(config)
        self.calculator = RecipeNutritionCalculator(config, self.nutrition_db)
        self.writer = SilverLayerWriter(self.client, config)
    
    def run(self, limit: Optional[int] = None):
        """
        Process all recipes from Bronze layer.
        
        Args:
            limit: Maximum recipes to process (None = all)
        """
        logger.info("Starting Nutrition Silver Layer Pipeline")
        
        # Verify tables
        self.writer.ensure_tables()
        
        # Load Bronze recipes
        try:
            query = self.client.table(self.config.BRONZE_RECIPES_TABLE).select("*")
            if limit:
                query = query.limit(limit)
            
            response = query.execute()
            recipes = response.data or []
            logger.info("Loaded %d recipes from Bronze layer", len(recipes))
        except Exception as e:
            logger.error("Failed to load recipes: %s", e)
            return
        
        # Process recipes
        processed = 0
        errors = 0
        total_warnings = []
        
        for idx, recipe in enumerate(recipes, 1):
            recipe_id = recipe.get("id")
            title = recipe.get("title", f"Recipe {idx}")
            
            try:
                # Parse ingredients from Bronze layer
                ingredients_raw = recipe.get("ingredients", {})
                
                if isinstance(ingredients_raw, str):
                    ingredients_dict = json.loads(ingredients_raw)
                else:
                    ingredients_dict = ingredients_raw or {}
                
                servings = recipe.get("servings")
                
                # Calculate nutrition
                recipe_nutrition, ingredient_list, warnings = self.calculator.calculate_recipe_nutrition(
                    recipe_id, title, ingredients_dict, servings
                )
                
                total_warnings.extend(warnings)
                
                # Write to Silver layer
                success, message = self.writer.write_recipe_nutrition(recipe_nutrition)
                if not success:
                    logger.error("Recipe %s: %s", recipe_id, message)
                    errors += 1
                    continue
                
                # Write ingredient-level nutrition
                success, message = self.writer.write_ingredient_nutrition(recipe_id, ingredient_list)
                if not success:
                    logger.error("Ingredients for %s: %s", recipe_id, message)
                    errors += 1
                    continue
                
                processed += 1
                if processed % 10 == 0:
                    logger.info("Processed %d recipes...", processed)
            
            except Exception as e:
                logger.error("Error processing recipe %s: %s", recipe_id, e)
                errors += 1
        
        # Summary
        logger.info("=" * 70)
        logger.info("PIPELINE COMPLETE")
        logger.info("  Processed: %d recipes", processed)
        logger.info("  Errors: %d", errors)
        logger.info("  Total warnings: %d", len(total_warnings))
        if total_warnings:
            logger.info("  Sample warnings: %s", total_warnings[:5])


# ========================================================================== #
# Entry Points
# ========================================================================== #

def main():
    """Main entry point."""
    config = NutritionConfig()
    pipeline = NutritionSilverPipeline(config)
    pipeline.run(limit=100)  # Process first 100 for testing


if __name__ == "__main__":
    main()
