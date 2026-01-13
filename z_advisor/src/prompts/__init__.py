"""
AI Solution Advisor - Prompts Module
노드별 프롬프트 통합 관리
"""

from .system import SYSTEM_PROMPT
from .slot_extraction import SLOT_EXTRACTION_PROMPT, SLOT_VALIDATION_PROMPT
from .router import ROUTER_PROMPT, RESPONSE_GENERATION_PROMPT, FORM_GENERATION_PROMPT
from .recommendation import RECOMMENDATION_PROMPT, SUMMARY_PROMPT, COMPARISON_PROMPT as REC_COMPARISON_PROMPT
from .response_generation import (
    DYNAMIC_RESPONSE_PROMPT, 
    GREETING_MESSAGE,
    SUMMARY_GENERATION_PROMPT
)
from .intent_router_v2 import (
    INTENT_ROUTER_PROMPT,
    WEB_SEARCH_REFORMAT_PROMPT,
    COMPARISON_PROMPT
)

__all__ = [
    # System
    "SYSTEM_PROMPT",
    "GREETING_MESSAGE",
    
    # Slot Extraction
    "SLOT_EXTRACTION_PROMPT",
    "SLOT_VALIDATION_PROMPT",
    
    # Router
    "ROUTER_PROMPT",
    "RESPONSE_GENERATION_PROMPT",
    "FORM_GENERATION_PROMPT",
    
    # Recommendation
    "RECOMMENDATION_PROMPT",
    "SUMMARY_PROMPT",
    "REC_COMPARISON_PROMPT",
    
    # Dynamic Response
    "DYNAMIC_RESPONSE_PROMPT",
    "SUMMARY_GENERATION_PROMPT",
    
    # Intent Router
    "INTENT_ROUTER_PROMPT",
    "WEB_SEARCH_REFORMAT_PROMPT",
    "COMPARISON_PROMPT"
]
