"""
AI Solution Advisor - Graph State
LangGraph 상태 정의
"""

from typing import Dict, List, Optional, Any, Annotated
from dataclasses import dataclass, field
from enum import Enum
import operator


# ============================================================
# Enums
# ============================================================

class ConversationPhase(str, Enum):
    """대화 단계"""
    GREETING = "greeting"
    SLOT_FILLING = "slot_filling"
    CONFIRMATION = "confirmation"
    RECOMMENDATION = "recommendation"
    COMPARISON = "comparison"
    COMPLETED = "completed"


class ActionType(str, Enum):
    """에이전트 액션 타입"""
    MESSAGE = "message"
    SHOW_FORM = "show_form"
    SHOW_SUMMARY = "show_summary"
    RECOMMEND = "recommend"
    SEARCH = "search"
    COMPARE = "compare"
    WEB_SEARCH = "web_search"  # 웹 검색 결과 표시


class IntentType(str, Enum):
    """사용자 의도 타입"""
    SLOT_FILLING = "slot_filling"      # 솔루션 탐색 대화
    WEB_SEARCH = "web_search"          # 외부 정보 검색 필요
    COMPARISON = "comparison"          # 솔루션 비교
    RECOMMENDATION = "recommendation"   # 추천 요청
    GENERAL_QA = "general_qa"          # 일반 대화


class FormType(str, Enum):
    """동적 폼 타입"""
    SINGLE_SELECT = "single_select"
    MULTI_SELECT = "multi_select"
    QUICK_REPLIES = "quick_replies"
    TEXT_INPUT = "text_input"
    SLIDER = "slider"


# ============================================================
# Data Classes
# ============================================================

@dataclass
class SlotValue:
    """슬롯 값"""
    value: Any
    confidence: float = 1.0
    source: str = "user"  # user, llm, system


@dataclass
class FormConfig:
    """폼 설정"""
    form_type: FormType
    question: str
    options: List[str] = field(default_factory=list)
    slot_target: str = ""
    allow_custom_input: bool = False
    min_value: float = 0
    max_value: float = 100


@dataclass
class Message:
    """대화 메시지"""
    role: str  # user, assistant, system
    content: str
    action_type: Optional[ActionType] = None
    form_config: Optional[FormConfig] = None
    metadata: Dict = field(default_factory=dict)


@dataclass
class Recommendation:
    """솔루션 추천"""
    solution_id: str
    rank: int
    match_score: float
    reasons: List[str]
    considerations: List[str]
    solution_data: Dict = field(default_factory=dict)


# ============================================================
# Graph State (TypedDict 스타일)
# ============================================================

class GraphState:
    """
    LangGraph 에이전트 상태
    
    Attributes:
        messages: 대화 이력
        slots: 현재 슬롯 상태
        phase: 대화 단계
        current_action: 현재 실행 중인 액션
        current_intent: 현재 사용자 의도
        search_query: 웹 검색 쿼리
        needs_db_lookup: DB 조회 필요 여부
        db_query_type: DB 쿼리 타입
        db_query_params: DB 쿼리 파라미터
        db_context: DB 조회 결과 (LLM context로 전달)
        recommendations: 추천 결과
        iteration: 반복 횟수 (무한 루프 방지)
        error: 오류 메시지
    """
    
    def __init__(self):
        self.messages: List[Message] = []
        self.slots: Dict[str, SlotValue] = {}
        self.phase: ConversationPhase = ConversationPhase.GREETING
        self.current_action: Optional[ActionType] = None
        self.current_intent: Optional[IntentType] = None
        self.search_query: Optional[str] = None
        # DB 조회 관련
        self.needs_db_lookup: bool = False
        self.db_query_type: Optional[str] = None
        self.db_query_params: Dict[str, Any] = {}
        self.db_context: Optional[str] = None  # DB 조회 결과 (문자열로)
        self.db_sufficient: bool = False  # DB 결과가 충분한지 여부
        # 웹 검색 확인(사용자 동의) 상태
        self.pending_web_search: bool = False
        self.pending_web_search_query: Optional[str] = None
        self.pending_web_search_intent: Optional[IntentType] = None  # comparison/recommendation 등
        self.web_search_mode: Optional[IntentType] = None  # 실제 웹검색 응답 포맷 결정용
        # 기타
        self.form_config: Optional[FormConfig] = None
        self.recommendations: List[Recommendation] = []
        self.iteration: int = 0
        self.error: Optional[str] = None
        self.search_results: List[Dict] = []
    
    def to_dict(self) -> Dict:
        """딕셔너리로 변환"""
        return {
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "action_type": m.action_type.value if m.action_type else None,
                    "form_config": {
                        "form_type": m.form_config.form_type.value,
                        "question": m.form_config.question,
                        "options": m.form_config.options,
                        "slot_target": m.form_config.slot_target
                    } if m.form_config else None
                }
                for m in self.messages
            ],
            "slots": {
                k: {"value": v.value, "confidence": v.confidence}
                for k, v in self.slots.items()
            },
            "phase": self.phase.value,
            "current_action": self.current_action.value if self.current_action else None,
            "pending_web_search": self.pending_web_search,
            "recommendations": [
                {
                    "solution_id": r.solution_id,
                    "rank": r.rank,
                    "match_score": r.match_score,
                    "reasons": r.reasons
                }
                for r in self.recommendations
            ],
            "iteration": self.iteration,
            "error": self.error
        }
    
    def get_filled_slots(self) -> Dict[str, Any]:
        """채워진 슬롯 반환"""
        return {k: v.value for k, v in self.slots.items()}
    
    def get_empty_required_slots(self, required: List[str]) -> List[str]:
        """비어있는 필수 슬롯 반환"""
        return [slot for slot in required if slot not in self.slots]
    
    def is_ready_for_recommendation(self, required: List[str]) -> bool:
        """추천 가능 여부"""
        return len(self.get_empty_required_slots(required)) == 0
    
    def add_message(self, role: str, content: str, **kwargs):
        """메시지 추가"""
        self.messages.append(Message(role=role, content=content, **kwargs))
    
    def update_slot(self, name: str, value: Any, confidence: float = 1.0, source: str = "user"):
        """슬롯 업데이트"""
        self.slots[name] = SlotValue(value=value, confidence=confidence, source=source)
    
    def get_conversation_history(self, limit: int = 10) -> str:
        """대화 이력 문자열로 반환"""
        recent = self.messages[-limit:]
        return "\n".join([
            f"{m.role}: {m.content}"
            for m in recent
        ])
