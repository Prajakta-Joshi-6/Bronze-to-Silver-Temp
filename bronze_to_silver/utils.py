"""
Utility Functions for Bronze-to-Silver Transformation
======================================================

Helper functions for Supabase connections, JSONB parsing, type conversions,
and LLM interactions.
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)


def load_yaml_config(config_path: Path) -> Dict[str, Any]:
    """
    Load a YAML configuration file.
    
    Args:
        config_path: Path to YAML file
        
    Returns:
        Dictionary with config data
    """
    if not config_path.exists():
        logger.warning(f"Config file not found: {config_path}")
        return {}
    
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_all_configs() -> Dict[str, Any]:
    """
    Load all configuration files from the config directory.
    
    Returns:
        Dictionary with all configs keyed by config name
    """
    config_dir = Path(__file__).parent / "config"
    
    configs = {
        "field_mappings": load_yaml_config(config_dir / "silver_field_mappings.yaml"),
        "dq_rules": load_yaml_config(config_dir / "dq_rules.yaml"),
        "tag_rules": load_yaml_config(config_dir / "tag_inference_rules.yaml"),
        "normalization": load_yaml_config(config_dir / "normalization_rules.yaml"),
    }
    
    logger.info(f"Loaded {len(configs)} configuration files")
    return configs


def create_supabase_client(url: str, key: str) -> Any:
    """
    Create a Supabase client instance.
    
    Args:
        url: Supabase project URL
        key: Supabase service role key or anon key
        
    Returns:
        Supabase client
    """
    try:
        from supabase import Client, create_client
        
        client: Client = create_client(url, key)
        logger.info("Supabase client created successfully")
        return client
    except ImportError:
        raise ImportError("supabase package not installed. Run: pip install supabase")
    except Exception as e:
        raise RuntimeError(f"Failed to create Supabase client: {e}")


def safe_json_parse(json_str: str, default: Any = None) -> Any:
    """
    Safely parse JSON string with fallback.
    
    Args:
        json_str: JSON string to parse
        default: Default value if parsing fails
        
    Returns:
        Parsed JSON or default value
    """
    if not json_str:
        return default
    
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        logger.debug(f"Failed to parse JSON: {json_str[:100]}...")
        return default


def safe_json_dumps(data: Any) -> str:
    """
    Safely serialize data to JSON string.
    
    Args:
        data: Data to serialize
        
    Returns:
        JSON string
    """
    try:
        return json.dumps(data, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as e:
        logger.warning(f"JSON serialization failed: {e}")
        return "{}"


def extract_from_jsonb(payload: Dict[str, Any], path: str, default: Any = None) -> Any:
    """
    Extract value from nested JSONB payload using dot notation path.
    
    Args:
        payload: JSONB dictionary
        path: Dot-separated path (e.g., "nutrition.protein")
        default: Default value if path doesn't exist
        
    Returns:
        Extracted value or default
    """
    if not payload:
        return default
    
    keys = path.split(".")
    current = payload
    
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    
    return current


def convert_to_type(value: Any, target_type: str) -> Any:
    """
    Convert value to target type with error handling.
    
    Args:
        value: Value to convert
        target_type: Target type ("int", "float", "str", "bool")
        
    Returns:
        Converted value or None if conversion fails
    """
    if value is None or value == "":
        return None
    
    try:
        if target_type == "int":
            return int(float(value))
        elif target_type == "float":
            return float(value)
        elif target_type == "str":
            return str(value)
        elif target_type == "bool":
            if isinstance(value, bool):
                return value
            return str(value).lower() in ("true", "1", "yes", "y")
        else:
            return value
    except (ValueError, TypeError):
        logger.debug(f"Type conversion failed: {value} -> {target_type}")
        return None


def normalize_text(text: str) -> str:
    """
    Normalize text: lowercase, trim, remove extra spaces.
    
    Args:
        text: Text to normalize
        
    Returns:
        Normalized text
    """
    if not text:
        return ""
    
    # Convert to lowercase
    text = text.lower().strip()
    
    # Replace multiple spaces with single space
    text = re.sub(r'\s+', ' ', text)
    
    return text


def slugify(text: str) -> str:
    """
    Convert text to slug format (lowercase, underscores).
    
    Args:
        text: Text to slugify
        
    Returns:
        Slugified text
    """
    if not text:
        return ""
    
    # Replace special chars with underscores
    text = re.sub(r'[^\w\s-]', '', text.lower())
    text = re.sub(r'[-\s]+', '_', text)
    
    return text.strip('_')


def llm_invoke_with_retry(
    llm: Any,
    prompt: str,
    max_retries: int = 3,
    default: Optional[str] = None
) -> Optional[str]:
    """
    Invoke LLM with exponential backoff retry logic.
    
    Args:
        llm: LangChain LLM instance
        prompt: Prompt text
        max_retries: Maximum retry attempts
        default: Default response if all retries fail
        
    Returns:
        LLM response content or default
    """
    if not llm:
        return default
    
    delay = 1.0
    max_delay = 10.0
    
    for attempt in range(max_retries):
        try:
            response = llm.invoke(prompt)
            content = getattr(response, "content", str(response))
            return content
        except Exception as e:
            logger.warning(f"LLM invoke failed (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(delay)
                delay = min(max_delay, delay * 2)
    
    logger.error(f"LLM invoke exhausted all retries, returning default")
    return default


def llm_parse_json_response(
    llm_response: Optional[str],
    default: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Parse JSON from LLM response, handling markdown code blocks.
    
    Args:
        llm_response: LLM response string
        default: Default dict if parsing fails
        
    Returns:
        Parsed JSON dictionary
    """
    if not llm_response:
        return default or {}
    
    # Try direct JSON parse
    parsed = safe_json_parse(llm_response)
    if parsed is not None:
        return parsed
    
    # Try extracting JSON from markdown code blocks
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', llm_response, re.DOTALL)
    if json_match:
        parsed = safe_json_parse(json_match.group(1))
        if parsed is not None:
            return parsed
    
    # Try finding JSON object in text
    json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
    if json_match:
        parsed = safe_json_parse(json_match.group(0))
        if parsed is not None:
            return parsed
    
    logger.warning("Failed to extract JSON from LLM response")
    return default or {}


def calculate_quality_score(issues: List[Dict[str, Any]]) -> float:
    """
    Calculate quality score (0-100) based on data quality issues.
    
    Args:
        issues: List of DQ issue dictionaries with severity
        
    Returns:
        Quality score from 0 to 100
    """
    if not issues:
        return 100.0
    
    severity_weights = {
        "error": 20.0,
        "warning": 10.0,
        "info": 2.0,
    }
    
    total_penalty = 0.0
    for issue in issues:
        severity = issue.get("severity", "info")
        penalty = severity_weights.get(severity, 2.0)
        total_penalty += penalty
    
    # Score decreases with penalties, minimum 0
    score = max(0.0, 100.0 - total_penalty)
    
    return round(score, 2)


def convert_time_to_minutes(value: Any, unit: str = "minute") -> Optional[int]:
    """
    Convert time value to minutes.
    
    Args:
        value: Time value
        unit: Time unit (minute, hour, day)
        
    Returns:
        Time in minutes or None
    """
    if value is None:
        return None
    
    try:
        numeric_value = float(value)
        
        if unit in ("minute", "minutes", "min", "mins", "m"):
            return int(numeric_value)
        elif unit in ("hour", "hours", "hr", "hrs", "h"):
            return int(numeric_value * 60)
        elif unit in ("day", "days", "d"):
            return int(numeric_value * 1440)
        else:
            logger.warning(f"Unknown time unit: {unit}, assuming minutes")
            return int(numeric_value)
    except (ValueError, TypeError):
        return None


def convert_weight_to_grams(value: Any, unit: str = "gram") -> Optional[float]:
    """
    Convert weight value to grams.
    
    Args:
        value: Weight value
        unit: Weight unit (gram, kilogram, ounce, pound)
        
    Returns:
        Weight in grams or None
    """
    if value is None:
        return None
    
    try:
        numeric_value = float(value)
        
        conversion_factors = {
            "gram": 1.0,
            "kilogram": 1000.0,
            "ounce": 28.35,
            "pound": 453.59,
        }
        
        # Normalize unit name
        unit_normalized = slugify(unit)
        for standard_unit, factor in conversion_factors.items():
            if standard_unit in unit_normalized:
                return round(numeric_value * factor, 2)
        
        # Default to grams
        logger.warning(f"Unknown weight unit: {unit}, assuming grams")
        return round(numeric_value, 2)
    except (ValueError, TypeError):
        return None


def generate_schema_diff_report(
    detected_fields: List[str],
    expected_fields: List[str]
) -> Dict[str, Any]:
    """
    Generate a schema diff report showing new/missing fields.
    
    Args:
        detected_fields: Fields found in payload
        expected_fields: Fields expected in schema
        
    Returns:
        Diff report with new_fields and missing_fields
    """
    detected_set = set(detected_fields)
    expected_set = set(expected_fields)
    
    new_fields = sorted(detected_set - expected_set)
    missing_fields = sorted(expected_set - detected_set)
    
    return {
        "new_fields": new_fields,
        "missing_fields": missing_fields,
        "new_count": len(new_fields),
        "missing_count": len(missing_fields),
    }


def ensure_directory(path: Path) -> None:
    """
    Ensure directory exists, create if needed.
    
    Args:
        path: Directory path
    """
    path.mkdir(parents=True, exist_ok=True)


__all__ = [
    "load_yaml_config",
    "load_all_configs",
    "create_supabase_client",
    "safe_json_parse",
    "safe_json_dumps",
    "extract_from_jsonb",
    "convert_to_type",
    "normalize_text",
    "slugify",
    "llm_invoke_with_retry",
    "llm_parse_json_response",
    "calculate_quality_score",
    "convert_time_to_minutes",
    "convert_weight_to_grams",
    "generate_schema_diff_report",
    "ensure_directory",
]

