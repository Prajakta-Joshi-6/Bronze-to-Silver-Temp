"""
Bronze-to-Silver Transformation Pipeline
=========================================

An agentic data transformation pipeline that converts Bronze layer JSONB payloads
into typed, normalized Silver layer records with data quality tracking, tag inference,
and semantic normalization.

Architecture:
- LangGraph orchestrator with 7 sequential tools
- Think-React pattern for intelligent decision-making
- Supabase integration for Bronze/Silver layer operations
- LLM-powered semantic analysis and enrichment
"""

__version__ = "1.0.0"
__author__ = "Data Engineering Team"

from .state import SilverTransformState, SilverTable

__all__ = ["SilverTransformState", "SilverTable"]

