"""
AI Solution Advisor - Graph Nodes
LangGraph 노드 정의 - Intent Router 기반 구조 + Neo4j 연동
"""

import json
from typing import Dict, Any, Optional

from graph.state import (
    GraphState, ConversationPhase, ActionType, IntentType, FormConfig, FormType,
    Message, Recommendation, SlotValue
)
from graph.tools import SolutionDatabase, FormTool, SearchTool, RecommendTool
from llm import LLMClient, PerplexityClient
from db import Neo4jClient, DBQueryResult
from prompts import (
    SYSTEM_PROMPT, GREETING_MESSAGE,
    DYNAMIC_RESPONSE_PROMPT,
    INTENT_ROUTER_PROMPT,
    WEB_SEARCH_REFORMAT_PROMPT
)
from config import settings


# ============================================================
# 헬퍼 함수들
# ============================================================

def _get_conversation_history(state: GraphState, max_messages: int = 8) -> str:
    """대화 이력을 문자열로 변환"""
    history = ""
    for msg in state.messages[-max_messages:]:
        role = "사용자" if msg.role == "user" else "AI"
        history += f"{role}: {msg.content}\n"
    return history


def _get_last_user_message(state: GraphState) -> str:
    """마지막 사용자 메시지 가져오기"""
    for msg in reversed(state.messages):
        if msg.role == "user":
            return msg.content
    return ""


def _get_original_request(state: GraphState) -> str:
    """첫 번째 사용자 메시지(원래 요구사항) 가져오기"""
    for msg in state.messages:
        if msg.role == "user":
            return msg.content
    return "요구사항 없음"


# ============================================================
# 노드 1: Intent Router (의도 분류 + DB 조회 판단)
# ============================================================

def intent_router_node(state: GraphState, llm: LLMClient) -> GraphState:
    """
    사용자 의도 분류 노드
    + DB 조회 필요 여부 판단
    
    Returns:
        state with current_intent, search_query, needs_db_lookup set
    """
    if not llm or not llm.is_available():
        state.current_intent = IntentType.SLOT_FILLING
        return state
    
    user_message = _get_last_user_message(state)
    conversation_history = _get_conversation_history(state, max_messages=6)
    filled_slots = state.get_filled_slots()
    empty_slots = state.get_empty_required_slots(settings.slot.required_slots)
    
    prompt = INTENT_ROUTER_PROMPT.format(
        filled_slots=json.dumps(filled_slots, ensure_ascii=False, indent=2) if filled_slots else "없음",
        empty_slots=json.dumps(empty_slots, ensure_ascii=False),
        conversation_history=conversation_history,
        user_message=user_message
    )
    
    try:
        print(f"[DEBUG] Intent Router 호출...")
        result = llm.complete_json(prompt, system_prompt=SYSTEM_PROMPT)
        
        if result:
            intent_str = result.get("intent", "slot_filling")
            confidence = result.get("confidence", 0.5)
            search_query = result.get("search_query", "")
            extracted_info = result.get("extracted_info", {})
            reason = result.get("reason", "")
            
            # DB 조회 관련
            needs_db_lookup = result.get("needs_db_lookup", False)
            db_query_type = result.get("db_query_type", "")
            db_query_params = result.get("db_query_params", {})
            
            print(f"[DEBUG] 의도 분류: {intent_str} (확신도: {confidence})")
            print(f"[DEBUG] DB 조회 필요: {needs_db_lookup}")
            if needs_db_lookup:
                print(f"[DEBUG] DB 쿼리: {db_query_type} / {db_query_params}")
            print(f"[DEBUG] 분류 이유: {reason}")
            
            # Intent 설정
            try:
                state.current_intent = IntentType(intent_str)
            except ValueError:
                state.current_intent = IntentType.SLOT_FILLING
            
            state.search_query = search_query
            
            # DB 조회 설정
            state.needs_db_lookup = needs_db_lookup
            state.db_query_type = db_query_type if needs_db_lookup else None
            state.db_query_params = db_query_params if needs_db_lookup else {}
            
            # 슬롯 업데이트
            for slot_name, value in extracted_info.items():
                if value and str(value).strip():
                    state.update_slot(slot_name, str(value), source="llm")
            
            return state
            
    except Exception as e:
        print(f"[ERROR] Intent Router 오류: {e}")
        import traceback
        traceback.print_exc()
    
    state.current_intent = IntentType.SLOT_FILLING
    state.needs_db_lookup = False
    return state


# ============================================================
# 노드 1.5: DB Lookup (Neo4j 조회)
# ============================================================

def db_lookup_node(state: GraphState, neo4j: Neo4jClient) -> GraphState:
    """
    Neo4j DB 조회 노드
    조회 결과를 state.db_context에 저장
    """
    if not state.needs_db_lookup:
        return state
    
    if not neo4j or not neo4j.is_available():
        print("[WARNING] Neo4j 사용 불가 - DB 조회 건너뜀")
        state.db_context = None
        return state
    
    query_type = state.db_query_type
    params = state.db_query_params
    
    print(f"[DEBUG] Neo4j 조회: {query_type} / {params}")
    
    try:
        result = neo4j.query(query_type, params)
        
        if result.results:
            # 결과를 LLM이 이해하기 좋은 형태로 변환
            context = f"[DB 조회 결과: {result.summary}]\n"
            context += json.dumps(result.results, ensure_ascii=False, indent=2)
            state.db_context = context
            print(f"[DEBUG] DB 조회 성공: {len(result.results)}건")
        else:
            state.db_context = f"[DB 조회 결과 없음: {result.summary}]"
            print(f"[DEBUG] DB 조회 결과 없음")
        
    except Exception as e:
        print(f"[ERROR] DB 조회 실패: {e}")
        state.db_context = None
    
    return state


# ============================================================
# 노드 2: Web Search (Perplexity)
# ============================================================

def web_search_node(state: GraphState, perplexity: PerplexityClient, llm: LLMClient) -> GraphState:
    """
    Perplexity를 통한 웹 검색 노드
    검색 후 LLM으로 결과를 자연스럽게 정리
    """
    if not perplexity or not perplexity.is_available():
        state.add_message(
            "assistant",
            "죄송합니다, 웹 검색 서비스에 연결할 수 없습니다. PERPLEXITY_API_KEY를 확인해주세요.\n\n다른 질문을 해주시겠어요?",
            action_type=ActionType.MESSAGE
        )
        return state
    
    user_message = _get_last_user_message(state)
    search_query = state.search_query or user_message
    conversation_context = _get_conversation_history(state, max_messages=4)
    
    try:
        print(f"[DEBUG] Perplexity 검색 시작: {search_query}")
        
        search_result = perplexity.search_for_advisor(
            query=search_query,
            conversation_context=conversation_context
        )
        
        print(f"[DEBUG] Perplexity 검색 완료: {len(search_result.content)}자")
        
        # LLM으로 결과 정리
        if llm and llm.is_available():
            reformat_prompt = WEB_SEARCH_REFORMAT_PROMPT.format(
                conversation_context=conversation_context,
                user_question=user_message,
                search_result=search_result.content
            )
            
            reformatted = llm.complete_json(reformat_prompt, system_prompt=SYSTEM_PROMPT)
            
            if reformatted:
                message = reformatted.get("message", search_result.content)
                follow_up = reformatted.get("follow_up_question", "")
                show_options = reformatted.get("show_options", False)
                options = reformatted.get("options", [])
                
                if follow_up:
                    message += f"\n\n{follow_up}"
                
                form_config = None
                if show_options and options:
                    form_config = FormConfig(
                        form_type=FormType.QUICK_REPLIES,
                        question=follow_up or "더 알고 싶은 것이 있으신가요?",
                        options=options,
                        slot_target=""
                    )
                
                state.form_config = form_config
                state.add_message(
                    "assistant",
                    message,
                    action_type=ActionType.WEB_SEARCH,
                    form_config=form_config,
                    metadata={"search_query": search_query, "citations": search_result.citations}
                )
                return state
        
        # LLM 없으면 원본 그대로
        state.add_message(
            "assistant",
            search_result.content,
            action_type=ActionType.WEB_SEARCH,
            metadata={"search_query": search_query}
        )
        return state
        
    except Exception as e:
        print(f"[ERROR] 웹 검색 오류: {e}")
        import traceback
        traceback.print_exc()
        
        state.add_message(
            "assistant",
            f"검색 중 문제가 발생했습니다. 다시 질문해주시겠어요?",
            action_type=ActionType.MESSAGE
        )
        return state


# ============================================================
# 노드 3: Slot Filling (기존 대화형 + DB Context)
# ============================================================

def slot_filling_node(state: GraphState, llm: LLMClient, db: SolutionDatabase) -> GraphState:
    """슬롯 필링 대화 노드 (DB 조회 결과 포함)"""
    if not llm or not llm.is_available():
        state.add_message(
            "assistant",
            "죄송합니다, AI 서비스에 연결할 수 없습니다.",
            action_type=ActionType.MESSAGE
        )
        return state
    
    conversation_history = _get_conversation_history(state)
    last_user_msg = _get_last_user_message(state)
    original_request = _get_original_request(state)  # 원래 요구사항
    filled_slots = state.get_filled_slots()
    required_slots = settings.slot.required_slots
    important_slots = getattr(settings.slot, 'important_slots', [])
    empty_required = state.get_empty_required_slots(required_slots)
    
    # DB Context가 있으면 프롬프트에 추가
    db_context_section = ""
    if state.db_context:
        db_context_section = f"\n\n## 참고 정보 (DB 조회 결과)\n{state.db_context}\n"
        print(f"[DEBUG] DB Context 포함됨")
    
    prompt = DYNAMIC_RESPONSE_PROMPT.format(
        original_request=original_request,  # 원래 요구사항 전달!
        filled_slots=json.dumps(filled_slots, ensure_ascii=False, indent=2) if filled_slots else "없음",
        empty_slots=json.dumps(empty_required + important_slots, ensure_ascii=False),
        conversation_history=conversation_history,
        user_message=last_user_msg
    )
    
    # DB Context 추가
    if db_context_section:
        prompt = prompt + db_context_section + "\n위 DB 조회 결과를 참고하여 정확한 정보로 응답하세요."
    
    try:
        print(f"[DEBUG] Slot Filling LLM 호출...")
        result = llm.complete_json(prompt, system_prompt=SYSTEM_PROMPT)
        
        if result:
            extracted = result.get("extracted_info", {})
            for slot_name, value in extracted.items():
                if value and str(value).strip():
                    state.update_slot(slot_name, str(value), source="llm")
            
            message = result.get("message", "좀 더 자세히 알려주시겠어요?")
            
            form_config = None
            if result.get("show_options"):
                options = result.get("options", [])
                target_slot = result.get("target_slot", "")
                
                if options:
                    form_config = FormConfig(
                        form_type=FormType.QUICK_REPLIES,
                        question=message,
                        options=options,
                        slot_target=target_slot
                    )
            
            if result.get("ready_for_summary"):
                state.phase = ConversationPhase.CONFIRMATION
                return _generate_summary_response(state)
            
            state.form_config = form_config
            state.add_message(
                "assistant",
                message,
                action_type=ActionType.SHOW_FORM if form_config else ActionType.MESSAGE,
                form_config=form_config
            )
            
            # DB context 사용 후 초기화
            state.db_context = None
            state.needs_db_lookup = False
            
            return state
            
    except Exception as e:
        print(f"[ERROR] Slot Filling 오류: {e}")
        import traceback
        traceback.print_exc()
    
    state.add_message(
        "assistant",
        "죄송합니다, 잠시 문제가 생겼어요. 다시 말씀해주시겠어요?",
        action_type=ActionType.MESSAGE
    )
    return state


# ============================================================
# 노드 4: Recommendation (추천)
# ============================================================

def recommendation_node(state: GraphState, db: SolutionDatabase) -> GraphState:
    """추천 응답 생성"""
    requirements = state.get_filled_slots()
    
    recommend_tool = RecommendTool(db)
    results = recommend_tool.recommend(requirements, top_n=3)
    
    state.recommendations = [
        Recommendation(
            solution_id=r["solution"]["id"],
            rank=r["rank"],
            match_score=r["match_score"],
            reasons=r["reasons"],
            considerations=r["considerations"],
            solution_data=r["solution"]
        )
        for r in results
    ]
    
    response = "🎉 요구사항에 맞는 **Top 3 솔루션**을 찾았어요!\n\n"
    
    state.add_message(
        "assistant",
        response,
        action_type=ActionType.RECOMMEND,
        metadata={"recommendations": results}
    )
    
    state.phase = ConversationPhase.RECOMMENDATION
    return state


# ============================================================
# 노드 5: General QA (일반 대화)
# ============================================================

def general_qa_node(state: GraphState, llm: LLMClient) -> GraphState:
    """일반 대화 처리"""
    user_message = _get_last_user_message(state)
    
    # 대화가 이미 진행 중인지 확인 (메시지가 4개 이상이면 진행 중)
    is_conversation_ongoing = len(state.messages) > 4
    
    # 짧은 응답은 이전 대화 계속으로 처리 (Intent Router가 잘못 분류했을 수 있음)
    short_responses = ["어", "어어", "응", "네", "ㅇㅇ", "그래", "좋아", "됐어", "ㅇㅋ", "오키", "해줘"]
    if any(user_message.strip() == word for word in short_responses):
        # 대화 중간이면 slot_filling으로 처리해야 함 → 여기서는 자연스럽게 이어가기
        state.add_message(
            "assistant",
            "네, 알겠습니다! 계속 진행할게요.",
            action_type=ActionType.MESSAGE
        )
        return state
    
    # 인사 처리 - 대화 시작 시만
    if any(word in user_message.lower() for word in ["안녕", "하이", "hello", "hi"]):
        if is_conversation_ongoing:
            # 대화 중간에 "안녕"은 인사가 아니라 다른 의미일 수 있음
            state.add_message(
                "assistant",
                "네! 무엇을 더 도와드릴까요?",
                action_type=ActionType.MESSAGE
            )
        else:
            state.add_message(
                "assistant",
                "안녕하세요! 무엇을 도와드릴까요? 😊",
                action_type=ActionType.MESSAGE
            )
        return state
    
    # 감사 처리
    if any(word in user_message.lower() for word in ["고마워", "감사", "땡큐", "thank"]):
        state.add_message(
            "assistant",
            "도움이 되셨다니 기쁩니다! 더 궁금한 것이 있으시면 언제든 물어보세요. 😊",
            action_type=ActionType.MESSAGE
        )
        return state
    
    # 대화 중간의 일반 응답 - LLM으로 자연스럽게 처리
    if llm and llm.is_available():
        try:
            conversation_context = _get_conversation_history(state, max_messages=6)
            
            response = llm.complete(
                prompt=f"대화 이력:\n{conversation_context}\n\n사용자: {user_message}\n\n자연스럽게 대화를 이어가세요. 인사로 리셋하지 마세요.",
                system_prompt="당신은 친절한 IT/AI 솔루션 어드바이저입니다. 대화 맥락을 유지하며 자연스럽게 답변하세요."
            )
            state.add_message(
                "assistant",
                response.content,
                action_type=ActionType.MESSAGE
            )
            return state
        except:
            pass
    
    state.add_message(
        "assistant",
        "네, 더 필요하신 것이 있으시면 말씀해주세요!",
        action_type=ActionType.MESSAGE
    )
    return state


# ============================================================
# 노드 6: Summary (요약)
# ============================================================

def _generate_summary_response(state: GraphState) -> GraphState:
    """요약 응답 생성"""
    filled = state.get_filled_slots()
    slot_labels = settings.slot.slot_labels
    
    summary_lines = []
    for slot, value in filled.items():
        label = slot_labels.get(slot, slot)
        summary_lines.append(f"- **{label}**: {value}")
    
    response = "📋 **요구사항 정리**\n\n"
    response += "\n".join(summary_lines)
    response += "\n\n위 내용이 맞으시면 솔루션을 추천해드릴게요!"
    
    form = FormConfig(
        form_type=FormType.QUICK_REPLIES,
        question="확인해주세요",
        options=["✅ 맞아요, 추천해주세요", "✏️ 수정할게요"],
        slot_target="confirmation"
    )
    
    state.form_config = form
    state.add_message(
        "assistant",
        response,
        action_type=ActionType.SHOW_SUMMARY,
        form_config=form,
        metadata={"summary": filled}
    )
    
    return state


# ============================================================
# 노드 7: Greeting (인사)
# ============================================================

def greeting_node(state: GraphState) -> GraphState:
    """초기 인사 메시지"""
    state.add_message(
        "assistant",
        GREETING_MESSAGE,
        action_type=ActionType.MESSAGE
    )
    state.form_config = None
    state.phase = ConversationPhase.SLOT_FILLING
    return state


# ============================================================
# 메인 응답 노드 (라우팅 통합)
# ============================================================

def response_node(
    state: GraphState, 
    db: SolutionDatabase, 
    llm: Optional[LLMClient] = None,
    router_llm: Optional[LLMClient] = None,  # 신규: Router용 LLM
    perplexity: Optional[PerplexityClient] = None,
    neo4j: Optional[Neo4jClient] = None
) -> GraphState:
    """
    메인 응답 노드 - Intent 기반 라우팅 + Neo4j 연동
    
    Args:
        state: 현재 상태
        db: 솔루션 DB
        llm: 메인 LLM (응답 생성용)
        router_llm: Router LLM (의도 분류용, 빠른 모델)
        perplexity: Perplexity 클라이언트
        neo4j: Neo4j 클라이언트
    """
    # router_llm이 없으면 llm 사용 (fallback)
    intent_llm = router_llm if router_llm and router_llm.is_available() else llm
    
    print(f"[DEBUG] response_node 호출됨")
    print(f"[DEBUG] Main LLM: {llm.model if llm else 'N/A'}")
    print(f"[DEBUG] Router LLM: {intent_llm.model if intent_llm else 'N/A'}")
    print(f"[DEBUG] Perplexity 사용 가능: {perplexity.is_available() if perplexity else False}")
    print(f"[DEBUG] Neo4j 사용 가능: {neo4j.is_available() if neo4j else False}")
    print(f"[DEBUG] 현재 phase: {state.phase}")
    
    # 확인 단계 처리
    if state.phase == ConversationPhase.CONFIRMATION:
        last_msg = _get_last_user_message(state).lower()
        
        if any(word in last_msg for word in ["맞", "네", "확인", "추천", "좋아", "✅"]):
            return recommendation_node(state, db)
        elif any(word in last_msg for word in ["수정", "바꿔", "변경", "아니", "✏️"]):
            state.phase = ConversationPhase.SLOT_FILLING
            state.add_message(
                "assistant",
                "어떤 부분을 수정하시겠어요? 말씀해주세요.",
                action_type=ActionType.MESSAGE
            )
            return state
    
    # 추천 단계
    if state.phase == ConversationPhase.RECOMMENDATION:
        return recommendation_node(state, db)
    
    # Intent Router 실행 (Router LLM 사용 - 빠른 모델)
    if intent_llm and intent_llm.is_available():
        state = intent_router_node(state, intent_llm)  # Router LLM 사용!
        intent = state.current_intent
        
        print(f"[DEBUG] 분류된 의도: {intent}")
        
        # DB 조회 필요 시 실행
        if state.needs_db_lookup and neo4j and neo4j.is_available():
            state = db_lookup_node(state, neo4j)
        
        # Intent에 따라 분기 (메인 LLM 사용)
        if intent == IntentType.WEB_SEARCH:
            return web_search_node(state, perplexity, llm)  # 메인 LLM
        
        elif intent == IntentType.COMPARISON:
            return web_search_node(state, perplexity, llm)  # 메인 LLM
        
        elif intent == IntentType.RECOMMENDATION:
            empty_required = state.get_empty_required_slots(settings.slot.required_slots)
            if len(empty_required) == 0:
                return recommendation_node(state, db)
            else:
                return slot_filling_node(state, llm, db)  # 메인 LLM
        
        elif intent == IntentType.GENERAL_QA:
            return general_qa_node(state, llm)  # 메인 LLM
        
        else:
            return slot_filling_node(state, llm, db)  # 메인 LLM
    
    else:
        state.add_message(
            "assistant",
            "죄송합니다, AI 서비스에 연결할 수 없습니다. API 키를 확인해주세요.",
            action_type=ActionType.MESSAGE
        )
        return state


# ============================================================
# 레거시 호환용
# ============================================================

def extract_slots_node(state: GraphState, llm: Optional[LLMClient] = None) -> GraphState:
    return state

def router_node(state: GraphState) -> GraphState:
    state.current_action = ActionType.SHOW_FORM
    return state
