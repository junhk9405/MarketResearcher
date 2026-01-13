"""
AI Solution Advisor - Graph Nodes
LangGraph 노드 정의 - LLM 중심 동적 구조
"""

import json
from typing import Dict, Any, Optional

from graph.state import (
    GraphState, ConversationPhase, ActionType, FormConfig, FormType,
    Message, Recommendation, SlotValue
)
from graph.tools import SolutionDatabase, FormTool, SearchTool, RecommendTool
from llm import get_default_client, LLMClient
from prompts import (
    SYSTEM_PROMPT, GREETING_MESSAGE,
    SLOT_EXTRACTION_PROMPT, ROUTER_PROMPT, 
    RESPONSE_GENERATION_PROMPT, SUMMARY_PROMPT,
    DYNAMIC_RESPONSE_PROMPT
)
from config import settings


# ============================================================
# 통합 노드: LLM이 분석 + 응답 생성 한 번에
# ============================================================

def process_with_llm(state: GraphState, llm: LLMClient, db: SolutionDatabase) -> GraphState:
    """
    LLM이 모든 것을 처리:
    1. 사용자 입력 분석 (슬롯 추출)
    2. 맥락에 맞는 다음 질문 생성
    3. 필요시 선택지 동적 생성
    """
    
    # 대화 이력 구성
    conversation_history = ""
    for msg in state.messages[-8:]:  # 최근 8개
        role = "사용자" if msg.role == "user" else "AI"
        conversation_history += f"{role}: {msg.content}\n"
    
    # 마지막 사용자 메시지
    last_user_msg = ""
    for msg in reversed(state.messages):
        if msg.role == "user":
            last_user_msg = msg.content
            break
    
    # 현재 슬롯 상태
    filled_slots = state.get_filled_slots()
    required_slots = settings.slot.required_slots
    important_slots = getattr(settings.slot, 'important_slots', [])
    empty_required = state.get_empty_required_slots(required_slots)
    
    # 프롬프트 구성
    prompt = DYNAMIC_RESPONSE_PROMPT.format(
        filled_slots=json.dumps(filled_slots, ensure_ascii=False, indent=2) if filled_slots else "없음",
        empty_slots=json.dumps(empty_required + important_slots, ensure_ascii=False),
        conversation_history=conversation_history,
        user_message=last_user_msg
    )
    
    try:
        print(f"[DEBUG] LLM 호출 시작...")
        print(f"[DEBUG] 사용자 메시지: {last_user_msg}")
        
        result = llm.complete_json(prompt, system_prompt=SYSTEM_PROMPT)
        
        print(f"[DEBUG] LLM 응답: {result}")
        
        if result:
            # 1. 추출된 정보로 슬롯 업데이트
            extracted = result.get("extracted_info", {})
            for slot_name, value in extracted.items():
                if value and str(value).strip():
                    state.update_slot(slot_name, str(value), source="llm")
            
            # 2. 응답 메시지
            message = result.get("message", "좀 더 자세히 알려주시겠어요?")
            
            # 3. 선택지 처리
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
            
            # 4. 요약/추천 준비 확인
            if result.get("ready_for_summary"):
                state.phase = ConversationPhase.CONFIRMATION
                state.current_action = ActionType.SHOW_SUMMARY
                return _generate_summary_response(state)
            
            # 5. 상태 업데이트 및 메시지 추가
            state.form_config = form_config
            state.add_message(
                "assistant",
                message,
                action_type=ActionType.SHOW_FORM if form_config else ActionType.MESSAGE,
                form_config=form_config
            )
            
            return state
        else:
            print("[DEBUG] LLM 결과가 None입니다")
            
    except Exception as e:
        print(f"[ERROR] LLM 처리 오류: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
    
    # 폴백: 간단한 안내 메시지
    state.add_message(
        "assistant",
        f"죄송합니다, 잠시 문제가 생겼어요. 다시 한 번 말씀해주시겠어요?\n\n(디버그: LLM 응답 처리 실패)",
        action_type=ActionType.MESSAGE
    )
    
    return state


# ============================================================
# 노드: 인사 (자유 입력 유도)
# ============================================================

def greeting_node(state: GraphState) -> GraphState:
    """초기 인사 메시지 - 선택지 없이 자유 대화 유도"""
    
    state.add_message(
        "assistant",
        GREETING_MESSAGE,
        action_type=ActionType.MESSAGE
    )
    
    state.form_config = None
    state.phase = ConversationPhase.SLOT_FILLING
    
    return state


# ============================================================
# 노드: 요약 응답 생성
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
# 노드: 추천 응답 생성
# ============================================================

def _generate_recommendation_response(state: GraphState, db: SolutionDatabase) -> GraphState:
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
# 메인 응답 노드 (라우팅 포함)
# ============================================================

def response_node(state: GraphState, db: SolutionDatabase, llm: Optional[LLMClient] = None) -> GraphState:
    """
    메인 응답 노드 - LLM 중심
    """
    print(f"[DEBUG] response_node 호출됨")
    print(f"[DEBUG] LLM 객체: {llm}")
    print(f"[DEBUG] LLM 사용 가능: {llm.is_available() if llm else 'LLM 없음'}")
    print(f"[DEBUG] 현재 phase: {state.phase}")
    
    # 확인 단계 처리
    if state.phase == ConversationPhase.CONFIRMATION:
        last_msg = ""
        for msg in reversed(state.messages):
            if msg.role == "user":
                last_msg = msg.content.lower()
                break
        
        if any(word in last_msg for word in ["맞", "네", "확인", "추천", "좋아", "✅"]):
            return _generate_recommendation_response(state, db)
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
        return _generate_recommendation_response(state, db)
    
    # LLM으로 처리 (슬롯 필링 단계)
    if llm and llm.is_available():
        print("[DEBUG] LLM 사용 가능 - process_with_llm 호출")
        return process_with_llm(state, llm, db)
    else:
        # LLM 없으면 안내 메시지 + 이유 표시
        error_detail = ""
        if llm is None:
            error_detail = "LLM 클라이언트가 None입니다."
        elif not llm.is_available():
            error_detail = f"LLM 클라이언트 초기화 실패. API 키: {'설정됨' if llm.api_key else '없음'}"
        
        print(f"[ERROR] LLM 사용 불가: {error_detail}")
        
        state.add_message(
            "assistant",
            f"죄송합니다, AI 서비스에 연결할 수 없습니다.\n\n**원인**: {error_detail}\n\n`.env` 파일에 `OPENAI_API_KEY`가 설정되어 있는지 확인해주세요.",
            action_type=ActionType.MESSAGE
        )
        return state


# ============================================================
# 레거시 호환용 (기존 코드에서 호출하는 경우)
# ============================================================

def extract_slots_node(state: GraphState, llm: Optional[LLMClient] = None) -> GraphState:
    """레거시 호환 - 이제 response_node에서 통합 처리"""
    return state

def router_node(state: GraphState) -> GraphState:
    """레거시 호환 - 라우팅도 response_node에서 처리"""
    state.current_action = ActionType.SHOW_FORM
    return state
