"""
AI Solution Advisor - Agent
LangGraph 스타일 에이전트 (도구 기반 루프)
"""

from typing import Optional, Callable, Dict, Any, List
from enum import Enum

from graph.state import GraphState, ConversationPhase, ActionType
from graph.nodes import (
    greeting_node, extract_slots_node, router_node, response_node
)
from graph.tools import SolutionDatabase, SearchTool, RecommendTool, FormTool
from llm import LLMClient, get_llm_client
from config import settings


# ============================================================
# 그래프 노드 정의
# ============================================================

class NodeType(str, Enum):
    """노드 타입"""
    GREETING = "greeting"
    EXTRACT_SLOTS = "extract_slots"
    ROUTER = "router"
    EXECUTE_TOOL = "execute_tool"
    RESPONSE = "response"
    END = "end"


# ============================================================
# 에이전트 클래스
# ============================================================

class SolutionAdvisorAgent:
    """
    AI Solution Advisor 에이전트
    
    LangGraph 스타일 도구 기반 루프 에이전트
    - 라우터가 다음 도구 결정
    - 도구 실행 후 다시 라우터로 (필요시)
    - 사용자 입력 필요하면 중단
    - 최종 조건 충족 시 추천 실행
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        db_path: Optional[str] = None
    ):
        """
        에이전트 초기화
        
        Args:
            api_key: OpenAI API 키 (없으면 settings에서 로드)
            model: 모델명 (없으면 settings에서 로드)
            db_path: 솔루션 DB 경로
        """
        # LLM 클라이언트
        self.llm = get_llm_client(api_key=api_key, model=model)
        
        # 솔루션 DB
        self.db = SolutionDatabase(db_path)
        
        # 도구들
        self.tools = {
            "search": SearchTool(self.db),
            "recommend": RecommendTool(self.db),
            "form": FormTool()
        }
        
        # 상태
        self.state = GraphState()
        
        # 설정
        self.max_iterations = settings.graph.max_iterations
    
    def reset(self):
        """상태 초기화"""
        self.state = GraphState()
    
    def get_greeting(self) -> GraphState:
        """
        초기 인사 메시지 반환
        
        Returns:
            인사 메시지가 추가된 상태
        """
        self.state = greeting_node(self.state)
        return self.state
    
    def process(self, user_input: str) -> GraphState:
        """
        사용자 입력 처리 - LLM 중심 단순 구조
        
        Args:
            user_input: 사용자 입력
            
        Returns:
            처리 후 상태
        """
        # 1. 사용자 메시지 추가
        self.state.add_message("user", user_input)
        
        # 2. LLM이 분석 + 응답 생성 (한 번에)
        self.state = response_node(self.state, self.db, self.llm)
        
        return self.state
    
    def _run_graph_loop(self) -> GraphState:
        """레거시 호환용 - 이제 process에서 직접 처리"""
        return response_node(self.state, self.db, self.llm)
    
    def _execute_search(self) -> GraphState:
        """
        검색 도구 실행
        
        - 현재 슬롯 기반으로 솔루션 검색
        - 검색 결과를 state에 저장
        - 검색 후 라우터로 돌아감
        """
        requirements = self.state.get_filled_slots()
        
        # 검색 실행
        search_tool = self.tools["search"]
        results = search_tool.search_solutions(requirements)
        
        # 결과 저장
        self.state.search_results = results
        
        # 검색 완료 메시지 (내부용, 사용자에게 안 보임)
        self.state.add_message(
            "system",
            f"검색 완료: {len(results)}개 솔루션 발견",
            metadata={"search_results": results}
        )
        
        return self.state
    
    def _should_search(self) -> bool:
        """검색이 필요한지 판단"""
        # 검색 결과가 없고, 충분한 슬롯이 채워졌을 때
        filled = self.state.get_filled_slots()
        has_category = "category" in filled
        has_no_results = len(self.state.search_results) == 0
        
        return has_category and has_no_results
    
    def update_slot_from_form(self, slot_name: str, value: str):
        """
        폼 선택으로 슬롯 업데이트
        
        Args:
            slot_name: 슬롯명
            value: 선택된 값
        """
        # 이모지 제거
        clean_value = self._clean_value(value)
        self.state.update_slot(slot_name, clean_value, source="form")
    
    def _clean_value(self, value: str) -> str:
        """값 정리 (이모지 제거 등)"""
        emojis = ["🏭", "📊", "🤖", "☁️", "🔒", "💰", "✅", "🔄", " "]
        result = value
        for emoji in emojis:
            result = result.replace(emoji, "")
        return result.strip()
    
    # ============================================================
    # 상태 조회 메서드
    # ============================================================
    
    def get_state(self) -> Dict[str, Any]:
        """현재 상태 반환"""
        return self.state.to_dict()
    
    def get_filled_slots(self) -> Dict[str, Any]:
        """채워진 슬롯 반환"""
        return self.state.get_filled_slots()
    
    def get_empty_required_slots(self) -> list:
        """비어있는 필수 슬롯 반환"""
        return self.state.get_empty_required_slots(settings.slot.required_slots)
    
    def get_phase(self) -> ConversationPhase:
        """현재 대화 단계"""
        return self.state.phase
    
    def get_current_action(self) -> Optional[ActionType]:
        """현재 액션"""
        return self.state.current_action
    
    def get_form_config(self):
        """현재 폼 설정"""
        return self.state.form_config
    
    def get_recommendations(self):
        """추천 결과"""
        return self.state.recommendations
    
    def get_messages(self):
        """대화 메시지"""
        return self.state.messages
    
    def get_search_results(self) -> List[Dict]:
        """검색 결과"""
        return self.state.search_results
    
    def is_llm_available(self) -> bool:
        """LLM 사용 가능 여부"""
        return self.llm.is_available()
    
    def get_model_name(self) -> str:
        """현재 모델명"""
        return self.llm.model if self.llm else "N/A"
