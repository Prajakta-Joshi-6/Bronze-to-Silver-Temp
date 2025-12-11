"""
Nutrition Extractor
===================

Extracts nutrition facts from Silver records to populate nutrition_facts tables.
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

logger = logging.getLogger(__name__)


class NutritionExtractor:
    """
    Extracts nutrition facts from silver records into normalized nutrition_facts format.
    """
    
    # Standard nutrient mapping: silver_column -> (nutrient_name, unit)
    NUTRIENT_MAPPINGS = {
        "calories": ("calories", "kcal"),
        "protein_g": ("protein", "g"),
        "total_carbs_g": ("total_carbohydrates", "g"),
        "total_fat_g": ("total_fat", "g"),
        "saturated_fat_g": ("saturated_fat", "g"),
        "trans_fat_g": ("trans_fat", "g"),
        "polyunsaturated_fat_g": ("polyunsaturated_fat", "g"),
        "monounsaturated_fat_g": ("monounsaturated_fat", "g"),
        "cholesterol_mg": ("cholesterol", "mg"),
        "sodium_mg": ("sodium", "mg"),
        "dietary_fiber_g": ("dietary_fiber", "g"),
        "total_sugars_g": ("total_sugars", "g"),
        "added_sugars_g": ("added_sugars", "g"),
        "sugar_alcohols_g": ("sugar_alcohols", "g"),
        "vitamin_a_mcg": ("vitamin_a", "mcg"),
        "vitamin_c_mg": ("vitamin_c", "mg"),
        "vitamin_d_mcg": ("vitamin_d", "mcg"),
        "vitamin_e_mg": ("vitamin_e", "mg"),
        "vitamin_k_mcg": ("vitamin_k", "mcg"),
        "calcium_mg": ("calcium", "mg"),
        "iron_mg": ("iron", "mg"),
        "magnesium_mg": ("magnesium", "mg"),
        "potassium_mg": ("potassium", "mg"),
        "zinc_mg": ("zinc", "mg"),
        "phosphorus_mg": ("phosphorus", "mg"),
        "copper_mg": ("copper", "mg"),
        "selenium_mcg": ("selenium", "mcg"),
        "thiamin_mg": ("thiamin", "mg"),
        "riboflavin_mg": ("riboflavin", "mg"),
        "niacin_mg": ("niacin", "mg"),
        "vitamin_b6_mg": ("vitamin_b6", "mg"),
        "folate_mcg": ("folate", "mcg"),
        "vitamin_b12_mcg": ("vitamin_b12", "mcg"),
    }
    
    def __init__(self, target_table: str):
        """
        Initialize nutrition extractor.
        
        Args:
            target_table: Target table type (recipes, products, ingredients)
        """
        self.target_table = target_table
        self.records_processed = 0
    
    def extract_from_record(
        self,
        silver_record: Dict[str, Any],
        per_amount: str = "per_serving"
    ) -> List[Dict[str, Any]]:
        """
        Extract nutrition facts from a single silver record.
        
        Args:
            silver_record: Flattened silver record with nutrition columns
            per_amount: Per amount descriptor (per_serving, per_100g, per_recipe)
            
        Returns:
            List of nutrition fact dictionaries
        """
        silver_id = silver_record.get("id")
        if not silver_id:
            logger.warning("Silver record missing ID, skipping nutrition extraction")
            return []
        
        nutrition_facts = []
        
        for silver_col, (nutrient_name, unit) in self.NUTRIENT_MAPPINGS.items():
            value = silver_record.get(silver_col)
            
            if value is not None and value != "":
                # Convert to float
                try:
                    amount = float(value)
                except (ValueError, TypeError):
                    logger.debug(f"Invalid nutrition value for {silver_col}: {value}")
                    continue
                
                # Create nutrition fact record
                fact = {
                    "id": str(uuid4()),
                    f"silver_{self.target_table[:-1]}_id": silver_id,  # e.g., silver_recipe_id
                    "nutrient_name": nutrient_name,
                    "amount": amount,
                    "unit": unit,
                    "per_amount": per_amount,
                    "data_source": silver_record.get("source_name", "vendor"),
                }
                
                nutrition_facts.append(fact)
        
        # Also extract percentage macros if available
        for pct_field in ["percent_calories_protein", "percent_calories_fat", "percent_calories_carbs"]:
            value = silver_record.get(pct_field)
            if value is not None:
                try:
                    amount = float(value)
                    nutrient_name = pct_field.replace("percent_calories_", "") + "_percentage"
                    
                    fact = {
                        "id": str(uuid4()),
                        f"silver_{self.target_table[:-1]}_id": silver_id,
                        "nutrient_name": nutrient_name,
                        "amount": amount,
                        "unit": "%",
                        "per_amount": per_amount,
                        "data_source": silver_record.get("source_name", "vendor"),
                    }
                    nutrition_facts.append(fact)
                except (ValueError, TypeError):
                    continue
        
        self.records_processed += 1
        return nutrition_facts
    
    def extract_from_batch(
        self,
        silver_records: List[Dict[str, Any]],
        per_amount: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract nutrition facts from multiple silver records.
        
        Args:
            silver_records: List of flattened silver records
            per_amount: Per amount descriptor (auto-detected if None)
            
        Returns:
            List of all nutrition fact dictionaries
        """
        all_facts = []
        
        # Auto-detect per_amount based on table
        if per_amount is None:
            if self.target_table == "recipes":
                per_amount = "per_serving"
            elif self.target_table == "products":
                per_amount = "per_serving"
            elif self.target_table == "ingredients":
                per_amount = "per_100g"
            else:
                per_amount = "per_serving"
        
        for record in silver_records:
            facts = self.extract_from_record(record, per_amount)
            all_facts.extend(facts)
        
        logger.info(
            f"Extracted {len(all_facts)} nutrition facts from "
            f"{self.records_processed} {self.target_table} records"
        )
        
        return all_facts
    
    def validate_nutrition_completeness(
        self,
        silver_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate nutrition completeness for a record.
        
        Args:
            silver_record: Silver record to validate
            
        Returns:
            Validation result with completeness score and missing nutrients
        """
        required_nutrients = [
            "calories", "protein_g", "total_carbs_g", "total_fat_g"
        ]
        
        optional_nutrients = [
            "saturated_fat_g", "dietary_fiber_g", "total_sugars_g", "sodium_mg"
        ]
        
        present_required = sum(
            1 for nut in required_nutrients 
            if silver_record.get(nut) is not None
        )
        
        present_optional = sum(
            1 for nut in optional_nutrients 
            if silver_record.get(nut) is not None
        )
        
        required_completeness = (present_required / len(required_nutrients)) * 100
        optional_completeness = (present_optional / len(optional_nutrients)) * 100
        
        overall_completeness = (
            (required_completeness * 0.7) + (optional_completeness * 0.3)
        )
        
        missing_required = [
            nut for nut in required_nutrients 
            if silver_record.get(nut) is None
        ]
        
        missing_optional = [
            nut for nut in optional_nutrients 
            if silver_record.get(nut) is None
        ]
        
        return {
            "overall_completeness": round(overall_completeness, 2),
            "required_completeness": round(required_completeness, 2),
            "optional_completeness": round(optional_completeness, 2),
            "missing_required": missing_required,
            "missing_optional": missing_optional,
        }


__all__ = ["NutritionExtractor"]

