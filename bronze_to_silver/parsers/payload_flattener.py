"""
Payload Flattener
==================

Extracts typed columns from Bronze JSONB payloads for Silver layer.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from ..utils import (
    convert_to_type,
    convert_time_to_minutes,
    convert_weight_to_grams,
    extract_from_jsonb,
    safe_json_parse,
)

logger = logging.getLogger(__name__)


class PayloadFlattener:
    """
    Flattens Bronze JSONB payloads into typed Silver columns based on field mappings.
    """
    
    def __init__(self, field_mappings: Dict[str, Any]):
        """
        Initialize flattener with field mapping configuration.
        
        Args:
            field_mappings: Configuration from silver_field_mappings.yaml
        """
        self.field_mappings = field_mappings
        self.type_conversions = {}
        self.unmapped_fields = set()
    
    def flatten_record(
        self,
        bronze_record: Dict[str, Any],
        target_table: str
    ) -> Tuple[Dict[str, Any], List[str]]:
        """
        Flatten a single bronze record to silver format.
        
        Args:
            bronze_record: Bronze record with raw_payload, nutrition_payload, etc.
            target_table: Target silver table name (e.g., "recipes")
            
        Returns:
            Tuple of (flattened_dict, unmapped_field_list)
        """
        if target_table not in self.field_mappings:
            logger.warning(f"No field mappings found for table: {target_table}")
            return {}, []
        
        table_mappings = self.field_mappings[target_table]
        flattened = {}
        unmapped = []
        
        # Preserve bronze_id for lineage
        flattened["bronze_id"] = bronze_record.get("id")
        flattened["vendor_id"] = bronze_record.get("vendor_id")
        flattened["source_name"] = bronze_record.get("source_name")
        flattened["source_record_id"] = bronze_record.get("source_record_id")
        
        # Parse raw_payload
        raw_payload = bronze_record.get("raw_payload")
        if isinstance(raw_payload, str):
            raw_payload = safe_json_parse(raw_payload, {})
        elif not isinstance(raw_payload, dict):
            raw_payload = {}
        
        # Parse nutrition_payload
        nutrition_payload = bronze_record.get("nutrition_payload")
        if isinstance(nutrition_payload, str):
            nutrition_payload = safe_json_parse(nutrition_payload, {})
        elif not isinstance(nutrition_payload, dict):
            nutrition_payload = {}
        
        # Map raw_payload fields
        if "raw_payload" in table_mappings:
            for json_key, silver_col in table_mappings["raw_payload"].items():
                value = raw_payload.get(json_key)
                
                # DEBUG: Log title-related mappings
                if silver_col == "title" and value is not None:
                    logger.debug(f"Mapping {json_key} -> {silver_col}: {value[:50] if value else None}")
                
                # Include ALL fields, even if None (for LLM inference to fill later)
                # BUT: Only overwrite if new value is not None (preserve first non-None value)
                if value is not None:
                    # Skip integer counts for ingredients/instructions - these should be arrays
                    if silver_col in ("ingredients", "instructions") and isinstance(value, int):
                        logger.debug(f"Skipping {json_key} -> {silver_col}: integer count ({value}), not actual array")
                        continue
                    
                    # Apply type conversion for specific fields
                    value = self._apply_type_conversion(silver_col, value, target_table)
                    
                    # Track type conversion
                    if silver_col not in self.type_conversions:
                        self.type_conversions[silver_col] = 0
                    self.type_conversions[silver_col] += 1
                    
                    # Set non-None value (may overwrite previous None)
                    flattened[silver_col] = value
                elif silver_col not in flattened:
                    # Only set None if field doesn't exist yet
                    flattened[silver_col] = None
        
        # Handle nested raw_data (e.g., Open Food Facts products)
        # Extract fields from raw_data if top-level fields are missing
        raw_data = raw_payload.get("raw_data")
        if raw_data:
            if isinstance(raw_data, str):
                raw_data = safe_json_parse(raw_data, {})
            
            # For products: extract name from nested raw_data if name is missing
            if target_table == "products" and not flattened.get("name"):
                name_candidates = [
                    raw_data.get("product_name_en"),
                    raw_data.get("product_name"),
                    raw_data.get("product_name_fr"),
                    raw_data.get("generic_name_en"),
                    raw_data.get("generic_name"),
                    raw_data.get("abbreviated_product_name"),
                ]
                for candidate in name_candidates:
                    if candidate:
                        flattened["name"] = candidate
                        logger.debug(f"Extracted product name from raw_data: {candidate[:50]}")
                        break
            
            # Extract brand from raw_data if missing
            if target_table == "products" and not flattened.get("brand"):
                brand = raw_data.get("brands") or raw_data.get("brand_owner")
                if brand:
                    flattened["brand"] = brand
            
            # Extract image_url from raw_data if missing
            if target_table == "products" and not flattened.get("image_url"):
                image_candidates = [
                    raw_data.get("image_url"),
                    raw_data.get("image_front_url"),
                    raw_data.get("image_front_small_url"),
                    raw_data.get("image_small_url"),
                ]
                for candidate in image_candidates:
                    if candidate:
                        flattened["image_url"] = candidate
                        logger.debug(f"Extracted image_url from raw_data: {candidate[:50]}")
                        break
            
            # Extract ingredients_parsed from raw_data if missing
            if target_table == "products" and not flattened.get("ingredients_parsed"):
                ingredients_parsed = raw_data.get("ingredients")
                if ingredients_parsed and isinstance(ingredients_parsed, list):
                    flattened["ingredients_parsed"] = ingredients_parsed
                    logger.debug(f"Extracted ingredients_parsed from raw_data: {len(ingredients_parsed)} items")
        
        # Map nutrition_payload fields
        if "nutrition_payload" in table_mappings and nutrition_payload:
            # Handle nutrition array format: {"nutrition": [calories, protein_g, total_carbs_g, total_fat_g, dietary_fiber_g, total_sugars_g, sodium_mg]}
            if "nutrition" in nutrition_payload and isinstance(nutrition_payload["nutrition"], list):
                nutrition_array = nutrition_payload["nutrition"]
                if len(nutrition_array) >= 7:
                    # Map array positions to nutrition fields
                    nutrition_mapping = {
                        "calories": 0,
                        "protein_g": 1,
                        "total_carbs_g": 2,
                        "total_fat_g": 3,
                        "dietary_fiber_g": 4,
                        "total_sugars_g": 5,
                        "sodium_mg": 6,
                    }
                    for silver_col, index in nutrition_mapping.items():
                        value = nutrition_array[index]
                        if value is not None:
                            value = convert_to_type(value, "float")
                            if value is not None:
                                flattened[silver_col] = value
                    logger.debug(f"Parsed nutrition array: {len(nutrition_array)} values")
            
            # Also handle named fields (standard format)
            for json_key, silver_col in table_mappings["nutrition_payload"].items():
                # Skip if already set from array parsing
                if silver_col in flattened:
                    continue
                value = nutrition_payload.get(json_key)
                if value is not None:
                    # Nutrition values are typically numeric
                    value = convert_to_type(value, "float")
                    if value is not None:
                        flattened[silver_col] = value
        
        # Handle asset_payload
        asset_payload = bronze_record.get("asset_payload")
        if asset_payload:
            if isinstance(asset_payload, str):
                asset_payload = safe_json_parse(asset_payload, {})
            flattened["asset_storage_uri"] = asset_payload.get("storage_uri")
        
        # Detect unmapped fields in raw_payload
        if raw_payload:
            mapped_keys = set(table_mappings.get("raw_payload", {}).keys())
            actual_keys = set(raw_payload.keys())
            unmapped = list(actual_keys - mapped_keys)
            self.unmapped_fields.update(unmapped)
        
        # Preserve JSONB fields (instructions, ingredients)
        # Handle instructions - may be nested as list containing string representation of list
        if "instructions" in raw_payload:
            instructions = raw_payload["instructions"]
            if isinstance(instructions, list) and len(instructions) > 0:
                # Check if first item is a string that looks like a Python list
                first_item = instructions[0]
                if isinstance(first_item, str) and first_item.strip().startswith('['):
                    try:
                        import ast
                        parsed = ast.literal_eval(first_item)
                        if isinstance(parsed, list):
                            # Number the instructions: "1. step text", "2. step text", etc.
                            numbered = [f"{i+1}. {step}" if not step.strip().startswith(f"{i+1}.") else step 
                                       for i, step in enumerate(parsed)]
                            flattened["instructions"] = numbered
                            logger.debug(f"Parsed and numbered instructions from nested string-list format: {len(numbered)} steps")
                        else:
                            flattened["instructions"] = instructions
                    except:
                        flattened["instructions"] = instructions
                else:
                    # Number the instructions if they're already a proper list
                    numbered = [f"{i+1}. {step}" if isinstance(step, str) and not step.strip().startswith(f"{i+1}.") else step 
                               for i, step in enumerate(instructions)]
                    flattened["instructions"] = numbered
                    logger.debug(f"Numbered instructions: {len(numbered)} steps")
            else:
                flattened["instructions"] = instructions
        
        # Handle ingredients - skip if it's just a count (integer)
        # Only set ingredients if it's an actual array, not just a count
        if "ingredients" in raw_payload:
            ingredients = raw_payload["ingredients"]
            # Only set if it's actually an array/list, not just a count
            if isinstance(ingredients, (list, dict)):
                # Check if it's a nested list with string representation (like instructions)
                if isinstance(ingredients, list) and len(ingredients) > 0:
                    first_item = ingredients[0]
                    if isinstance(first_item, str) and first_item.strip().startswith('['):
                        try:
                            import ast
                            parsed = ast.literal_eval(first_item)
                            if isinstance(parsed, list):
                                flattened["ingredients"] = parsed
                                logger.debug(f"Parsed ingredients from nested string-list format: {len(parsed)} items")
                            else:
                                logger.debug(f"Skipping ingredients: not a valid array after parsing")
                        except:
                            logger.debug(f"Skipping ingredients: could not parse nested string-list")
                    else:
                        # It's a proper list
                        flattened["ingredients"] = ingredients
                else:
                    flattened["ingredients"] = ingredients
            elif isinstance(ingredients, str):
                # Try to parse if it's a string representation of a list
                if ingredients.strip().startswith('['):
                    try:
                        import ast
                        parsed = ast.literal_eval(ingredients)
                        if isinstance(parsed, list):
                            flattened["ingredients"] = parsed
                            logger.debug(f"Parsed ingredients from string format: {len(parsed)} items")
                        else:
                            logger.debug(f"Skipping ingredients: parsed value is not a list")
                    except:
                        logger.debug(f"Skipping ingredients: could not parse string")
                else:
                    logger.debug(f"Skipping ingredients: string does not look like a list")
            else:
                # It's an integer count - don't set it, leave as None
                logger.debug(f"Skipping ingredients: integer count ({ingredients}), not actual array. Prebronze-to-bronze needs to extract actual arrays.")
        
        # Look for alternative ingredient fields if ingredients is still missing or is just a count
        if not flattened.get("ingredients") or (isinstance(flattened.get("ingredients"), int)):
            # Search for fields that might contain ingredient arrays
            ingredient_candidates = [
                "ingredient_list",
                "ingredients_list", 
                "ingredients_array",
                "ingredient_array",
                "items",
                "ingredients_parsed"
            ]
            for candidate_key in ingredient_candidates:
                if candidate_key in raw_payload:
                    candidate_val = raw_payload[candidate_key]
                    if isinstance(candidate_val, list):
                        flattened["ingredients"] = candidate_val
                        logger.debug(f"Found ingredients in alternative field '{candidate_key}': {len(candidate_val)} items")
                        break
                    elif isinstance(candidate_val, str) and candidate_val.strip().startswith('['):
                        try:
                            import ast
                            parsed = ast.literal_eval(candidate_val)
                            if isinstance(parsed, list):
                                flattened["ingredients"] = parsed
                                logger.debug(f"Parsed ingredients from '{candidate_key}': {len(parsed)} items")
                                break
                        except:
                            pass
        
        # Extract image_url_original from top-level Bronze record if image_url is still missing
        if not flattened.get("image_url"):
            image_url_original = bronze_record.get("image_url_original")
            if image_url_original:
                flattened["image_url"] = image_url_original
                logger.debug(f"Extracted image_url from top-level image_url_original: {image_url_original[:50]}")
        
        # Generate proper ingredients_parsed from clean ingredients array if available
        # This fixes malformed ingredients_parsed from prebronze-to-bronze
        if target_table == "recipes":
            ingredients = flattened.get("ingredients")
            if isinstance(ingredients, list) and len(ingredients) > 0:
                # Check if ingredients_parsed is malformed (has brackets/quotes in names)
                ingredients_parsed = flattened.get("ingredients_parsed")
                is_malformed = False
                if isinstance(ingredients_parsed, list) and len(ingredients_parsed) > 0:
                    first_item = ingredients_parsed[0]
                    if isinstance(first_item, dict) and "name" in first_item:
                        # Check if name has brackets/quotes (malformed)
                        if any(char in first_item["name"] for char in ["[", "]", "'"]):
                            is_malformed = True
                
                # Regenerate if missing or malformed
                if not ingredients_parsed or is_malformed:
                    ingredients_parsed = [
                        {
                            "name": ing if isinstance(ing, str) else str(ing),
                            "quantity": None,
                            "unit": None,
                            "original": ing if isinstance(ing, str) else str(ing)
                        }
                        for ing in ingredients
                    ]
                    flattened["ingredients_parsed"] = ingredients_parsed
                    logger.debug(f"Generated proper ingredients_parsed from ingredients array: {len(ingredients_parsed)} items")
        
        return flattened, unmapped
    
    def flatten_batch(
        self,
        bronze_records: List[Dict[str, Any]],
        target_table: str
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Flatten multiple bronze records.
        
        Args:
            bronze_records: List of bronze records
            target_table: Target silver table name
            
        Returns:
            Tuple of (flattened_records, summary_dict)
        """
        flattened_records = []
        all_unmapped = set()
        
        for record in bronze_records:
            flattened, unmapped = self.flatten_record(record, target_table)
            flattened_records.append(flattened)
            all_unmapped.update(unmapped)
        
        summary = {
            "records_flattened": len(flattened_records),
            "unmapped_fields": sorted(all_unmapped),
            "type_conversions": dict(self.type_conversions),
        }
        
        logger.info(
            f"Flattened {len(flattened_records)} records for {target_table}. "
            f"Unmapped fields: {len(all_unmapped)}"
        )
        
        return flattened_records, summary
    
    def _apply_type_conversion(
        self,
        field_name: str,
        value: Any,
        target_table: str
    ) -> Any:
        """
        Apply type conversion based on field name and table context.
        
        Args:
            field_name: Silver column name
            value: Value to convert
            target_table: Target table name
            
        Returns:
            Converted value
        """
        # Time fields -> integer minutes
        if "time_minutes" in field_name:
            if isinstance(value, str):
                # Try to extract number and unit
                import re
                match = re.search(r'(\d+\.?\d*)\s*(min|mins|minute|minutes|hour|hours|hr|hrs)?', value, re.IGNORECASE)
                if match:
                    num = float(match.group(1))
                    unit = match.group(2) or "minute"
                    return convert_time_to_minutes(num, unit)
            return convert_to_type(value, "int")
        
        # Weight fields -> grams
        elif field_name.endswith("_g"):
            return convert_weight_to_grams(value, "gram")
        
        # Numeric fields
        elif field_name in ("servings", "calories", "price", "age", "total_members"):
            return convert_to_type(value, "int")
        
        elif field_name.endswith("_mg") or field_name.endswith("_mcg"):
            return convert_to_type(value, "float")
        
        # Boolean fields
        elif field_name.startswith("is_") or field_name.startswith("has_"):
            return convert_to_type(value, "bool")
        
        # Default: preserve as-is
        return value
    
    def get_schema_diff(
        self,
        expected_columns: List[str]
    ) -> Dict[str, Any]:
        """
        Generate schema diff report.
        
        Args:
            expected_columns: Expected silver column names
            
        Returns:
            Diff report
        """
        from ..utils import generate_schema_diff_report
        
        actual_fields = list(self.type_conversions.keys())
        return generate_schema_diff_report(actual_fields, expected_columns)


__all__ = ["PayloadFlattener"]

