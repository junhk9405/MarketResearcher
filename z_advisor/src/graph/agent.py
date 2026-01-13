"""
AI Solution Advisor - Agent
LangGraph 스타일 에이전트 (Intent Router 기반 + Neo4j)
"""

from typing import Optional, Callable, Dict, Any, List
from enum import Enum

from graph.state import GraphState, ConversationPhase, ActionType, IntentType
from graph.nodes import (
    greeting_node, response_node
)
from graph.tools import SolutionDatabase, SearchTool, RecommendTool, FormTool
from llm import LLMClient, get_llm_client, PerplexityClient, get_perplexity_client
from db import Neo4jClient, get_neo4j_client
from config import settings


# ============================================================
# 그래프 노드 정의
# ============================================================

class NodeType(str, Enum):
    """노드 타입"""
    GREETING = "greeting"
    INTENT_ROUTER = "intent_router"
    DB_LOOKUP = "db_lookup"  # 신규
    SLOT_FILLING = "slot_filling"
    WEB_SEARCH = "web_search"
    RECOMMENDATION = "recommendation"
    GENERAL_QA = "general_qa"
    END = "end"


# ============================================================
# 에이전트 클래스
# ============================================================

class SolutionAdvisorAgent:
    """
    AI Solution Advisor 에이전트
    
    Intent Router 기반 구조:
    1. 사용자 입력 → Intent 분류 (Router LLM - 빠른 모델)
    2. DB 조회 필요 시 → Neo4j 조회
    3. Intent에 따라 분기:
       - SLOT_FILLING: 솔루션 탐색 대화 (Main LLM)
       - WEB_SEARCH: Perplexity 검색
       - RECOMMENDATION: 솔루션 추천
       - GENERAL_QA: 일반 대화 (Main LLM)
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        router_model: Optional[str] = None,  # 신규: Router용 모델
        perplexity_api_key: Optional[str] = None,
        perplexity_model: str = "sonar",
        neo4j_uri: Optional[str] = None,
        neo4j_username: Optional[str] = None,
        neo4j_password: Optional[str] = None,
        db_path: Optional[str] = None
    ):
        """
        에이전트 초기화
        
        Args:
            api_key: OpenAI API 키
            model: 메인 모델명 (응답 생성용)
            router_model: Router 모델명 (의도 분류용, 빠른 모델)
            perplexity_api_key: Perplexity API 키
            perplexity_model: Perplexity 모델
            neo4j_uri: Neo4j URI
            neo4j_username: Neo4j 사용자명
            neo4j_password: Neo4j 비밀번호
            db_path: 솔루션 DB 경로 (JSON)
        """
        # 메인 LLM 클라이언트 (일반 대화/슬롯필링용 - gpt-5-mini)
        main_model = model or settings.llm.openai_model
        self.llm = get_llm_client(
            api_key=api_key, 
            model=main_model,
            reasoning_effort=settings.llm.openai_reasoning_effort
        )
        
        # Router LLM 클라이언트 (의도 분류용 - gpt-5-nano, 빠름)
        router_model_name = router_model or settings.llm.openai_router_model
        self.router_llm = get_llm_client(
            api_key=api_key,
            model=router_model_name,
            reasoning_effort=settings.llm.openai_router_reasoning_effort
        )
        
        # Summary LLM 클라이언트 (요약/추천용 - gpt-5, 고성능)
        summary_model_name = settings.llm.openai_summary_model
        self.summary_llm = get_llm_client(
            api_key=api_key,
            model=summary_model_name,
            reasoning_effort=settings.llm.openai_summary_reasoning_effort
        )
        
        # Perplexity 클라이언트 (웹 검색)
        pplx_key = perplexity_api_key or settings.llm.perplexity_api_key
        pplx_model = perplexity_model or settings.llm.perplexity_model
        self.perplexity = get_perplexity_client(api_key=pplx_key, model=pplx_model)
        
        # Neo4j 클라이언트 (그래프 DB - 하이브리드 검색)
        n4j_uri = neo4j_uri or settings.neo4j.uri
        n4j_user = neo4j_username or settings.neo4j.username
        n4j_pass = neo4j_password or settings.neo4j.password
        openai_key = api_key or settings.llm.openai_api_key  # 하이브리드 검색용
        self.neo4j = get_neo4j_client(
            uri=n4j_uri, 
            username=n4j_user, 
            password=n4j_pass,
            openai_api_key=openai_key,
            ssl_verify=False
        )
        
        # 솔루션 DB (JSON 파일)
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
        
        # 로그
        print(f"[INFO] Agent 초기화 완료")
        print(f"[INFO] Main LLM: {self.llm.model if self.llm else 'N/A'} (대화/슬롯필링)")
        print(f"[INFO] Router LLM: {self.router_llm.model if self.router_llm else 'N/A'} (의도분류)")
        print(f"[INFO] Summary LLM: {self.summary_llm.model if self.summary_llm else 'N/A'} (요약/추천)")
        print(f"[INFO] Perplexity: {self.perplexity.model if self.perplexity else 'N/A'}")
    
    def reset(self):
        """상태 초기화"""
        self.state = GraphState()
    
    def get_greeting(self) -> GraphState:
        """초기 인사 메시지 반환"""
        self.state = greeting_node(self.state)
        return self.state
    
    def process(self, user_input: str) -> GraphState:
        """
        사용자 입력 처리 - Intent Router 기반
        
        Args:
            user_input: 사용자 입력
            
        Returns:
            처리 후 상태
        """
        # 1. 사용자 메시지 추가
        self.state.add_message("user", user_input)
        
        # 2. Intent Router + DB 조회 + 분기 처리
        self.state = response_node(
            self.state, 
            self.db, 
            self.llm,           # 메인 LLM (대화/슬롯필링)
            self.router_llm,    # Router LLM (의도 분류)
            self.perplexity,
            self.neo4j,
            self.summary_llm    # Summary LLM (요약/추천)
        )
        
        return self.state
    
    def update_slot_from_form(self, slot_name: str, value: str):
        """폼 선택으로 슬롯 업데이트"""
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
    
    def get_current_intent(self) -> Optional[IntentType]:
        """현재 의도"""
        return self.state.current_intent
    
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
        return self.llm.is_available() if self.llm else False
    
    def is_perplexity_available(self) -> bool:
        """Perplexity 사용 가능 여부"""
        return self.perplexity.is_available() if self.perplexity else False
    
    def is_neo4j_available(self) -> bool:
        """Neo4j 사용 가능 여부"""
        return self.neo4j.is_available() if self.neo4j else False
    
    def get_model_name(self) -> str:
        """현재 모델명"""
        return self.llm.model if self.llm else "N/A"
