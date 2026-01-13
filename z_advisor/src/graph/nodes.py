"""
AI Solution Advisor - Graph Nodes
LangGraph 노드 정의 - Intent Router 기반 구조 + Neo4j 연동
"""

import json
import re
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

def _should_use_web_search(user_message: str) -> bool:
    """
    웹 검색이 "필요할 때"만 켜기 위한 휴리스틱.
    - 최신/가격/시장/트렌드/공식문서 등 외부 근거가 필요한 질문에만 True.
    """
    text = (user_message or "").strip().lower()
    if not text:
        return False

    keywords = [
        "최신", "최근", "업데이트", "버전", "릴리즈", "로드맵",
        "가격", "요금", "플랜", "비용", "견적", "과금", "라이선스 비용",
        "시장", "점유율", "트렌드", "동향",
        "공식", "문서", "docs", "documentation", "release note",
        "레퍼런스", "사례", "리뷰", "평가",
        "벤치마크", "성능 비교",
        "한국에서", "국내", "지원", "총판",
    ]
    return any(k in text for k in keywords)


def _reset_requirement_state(state: GraphState) -> None:
    """추천/요구사항 관련 상태만 리셋 (대화 이력은 유지)."""
    state.slots = {}
    state.current_action = None
    state.current_intent = None
    state.search_query = None
    state.needs_db_lookup = False
    state.db_query_type = None
    state.db_query_params = {}
    state.db_context = None
    state.db_sufficient = False
    state.pending_web_search = False
    state.pending_web_search_query = None
    state.pending_web_search_intent = None
    state.web_search_mode = None
    state.form_config = None
    state.recommendations = []
    state.search_results = []
    state.error = None


def _parse_yes_no(user_message: str) -> Optional[bool]:
    """사용자 입력을 네/아니오로 해석. 애매하면 None."""
    text = (user_message or "").strip().lower()
    if not text:
        return None

    yes = {
        "네", "응", "어", "ㅇㅇ", "그래", "좋아", "오케이", "ok", "ㅇㅋ", "진행", "해", "해줘", "해볼래",
        "찾아봐", "검색해", "검색해줘", "웹검색", "웹 검색", "해줘요"
    }
    no = {
        "아니", "아니오", "ㄴㄴ", "no", "안돼", "안 해", "안할래", "하지마", "스킵", "괜찮아", "필요없어"
    }

    if text in yes:
        return True
    if text in no:
        return False

    # 포함 휴리스틱
    if any(k in text for k in ["해줘", "진행", "웹", "검색", "해봐", "찾아봐", "ok", "ㅇㅋ"]):
        if any(k in text for k in ["안", "하지", "말", "필요없", "괜찮"]):
            return False
        return True
    if any(k in text for k in ["아니", "안", "하지마", "필요없", "스킵"]):
        return False

    return None


def _is_greeting_only(user_message: str) -> bool:
    """인사만 있는 메시지인지 판단 (인사+질문은 인사로 보지 않음)."""
    text = (user_message or "").strip().lower()
    if not text:
        return False
    return re.match(r"^(안녕|안녕하세요|안녕하십니까|하이|hello|hi)\s*[!?.~]*\s*$", text) is not None


def _is_thanks_only(user_message: str) -> bool:
    """감사만 있는 메시지인지 판단 (감사+질문은 감사로 보지 않음)."""
    text = (user_message or "").strip().lower()
    if not text:
        return False
    return re.match(r"^(고마워(요)?|감사(합니다)?|땡큐|thank(s)?)\s*[!?.~]*\s*$", text) is not None


def _strip_leading_greeting(user_message: str) -> str:
    """문장 앞 인사말을 제거해 질문/요청만 남김."""
    text = (user_message or "").strip()
    # 예: "안녕하세요, AI 인프라 알려주세요" → "AI 인프라 알려주세요"
    return re.sub(r"^(안녕|안녕하세요|안녕하십니까|하이|hello|hi)\s*[!?.~,]*\s*", "", text, flags=re.IGNORECASE).strip()


def _fallback_response(db_results: list, web_results: str) -> str:
    """LLM 없을 때 단순 나열 응답"""
    response_parts = []
    
    if db_results:
        response_parts.append("📊 **검색 결과**\n")
        for i, r in enumerate(db_results[:3], 1):
            name = r.get('solution', 'N/A')
            desc = r.get('description', '')
            vendor = r.get('vendor', '')
            
            response_parts.append(f"**{i}. {name}**")
            if vendor:
                response_parts.append(f"   • 제공사: {vendor}")
            if desc:
                response_parts.append(f"   • {desc[:100]}...")
            response_parts.append("")
    
    if web_results:
        if db_results:
            response_parts.append("\n🌐 **추가 정보**\n")
        response_parts.append(web_results[:1000])
    
    return "\n".join(response_parts) if response_parts else "검색 결과가 없습니다."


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
# 노드 1.5: DB Lookup (Neo4j 조회) + LLM 판단 + Perplexity 폴백
# ============================================================

def db_lookup_node(
    state: GraphState, 
    neo4j: Neo4jClient,
    llm: Optional[LLMClient] = None,
    perplexity: Optional[PerplexityClient] = None
) -> GraphState:
    """
    Neo4j DB 조회 노드 + LLM 판단 + Perplexity 폴백
    
    흐름:
    1. DB 조회
    2. LLM이 "이 결과로 답변 가능한가?" 판단
    3. 가능하면 → db_context에 저장
    4. 불가능하면 → Perplexity 검색 후 저장
    """
    if not state.needs_db_lookup:
        return state
    
    user_message = _get_last_user_message(state)
    db_results = None
    
    # ============================================
    # 1️⃣ DB 조회
    # ============================================
    if neo4j and neo4j.is_available():
        query_type = state.db_query_type
        params = state.db_query_params
        
        print(f"[DEBUG] Neo4j 조회: {query_type} / {params}")
        
        try:
            result = neo4j.query(query_type, params)
            
            if result.results:
                db_results = result.results
                print(f"[DEBUG] DB 조회 성공: {len(db_results)}건")
                for r in db_results[:3]:
                    sol = r.get('solution') or r.get('name') or r.get('competitor', 'N/A')
                    print(f"[DEBUG]   - {sol}")
            else:
                print(f"[DEBUG] DB 조회 결과 없음")
                
        except Exception as e:
            print(f"[ERROR] DB 조회 실패: {e}")
    else:
        print("[WARNING] Neo4j 사용 불가 - DB 조회 건너뜀")
    
    # ============================================
    # 2️⃣ LLM이 결과 관련성 판단 (사용자 의도 기반!)
    # ============================================
    is_sufficient = False
    
    if db_results and llm and llm.is_available():
        print(f"[DEBUG] LLM 판단: DB 결과가 사용자 의도에 맞는가?")
        
        # 🆕 score 정보 포함한 결과 문자열
        results_with_score = []
        for r in db_results[:5]:
            item = {
                "solution": r.get("solution", r.get("name", "N/A")),
                "description": (r.get("description", "")[:100] + "...") if r.get("description") else "설명 없음",
                "relevance_score": r.get("final_score", r.get("vector_score", 0))
            }
            results_with_score.append(item)
        
        results_str = json.dumps(results_with_score, ensure_ascii=False, indent=2)
        
        # 🆕 사용자 의도 기반 판단 프롬프트
        judge_prompt = f"""## 사용자 질문
{user_message}

## 대화 맥락
{_get_conversation_history(state, max_messages=3)}

## DB 검색 결과 (relevance_score: 0~1, 높을수록 관련성 높음)
{results_str}

## 🎯 판단 기준: 사용자가 원하는 게 이 결과에 있는가?

### ✅ 관련 있음 (is_relevant: true)
- 사용자가 찾는 **유형의 솔루션**이 결과에 있음
- 예: "챗봇 솔루션 찾아줘" → 챗봇 관련 솔루션이 있음
- 예: "서버 증설" → 서버/인프라 관련 솔루션이 있음

### ❌ 관련 없음 (is_relevant: false)
- 검색 결과가 사용자 의도와 **완전히 다른 분야**
- 예: "챗봇 솔루션 찾아줘" → 위성 이미지 분석 솔루션만 나옴
- 예: "서버 증설" → 마케팅 자동화 솔루션만 나옴
- relevance_score가 모두 0.02 이하로 매우 낮음

### 💡 힌트
- relevance_score가 0.3 이상이면 보통 관련성 있음
- relevance_score가 0.02 이하면 거의 관련 없음 (키워드 우연 매칭)
- 결과 개수보다 **관련성**이 중요!

## JSON 응답
{{"is_relevant": true/false, "reason": "판단 이유", "best_match": "가장 관련 있는 솔루션명 (없으면 null)"}}
"""
        
        try:
            result = llm.complete_json(judge_prompt)
            if result:
                is_sufficient = result.get("is_relevant", False)  # 🆕 기본값 False!
                reason = result.get("reason", "")
                best_match = result.get("best_match", "")
                print(f"[DEBUG] LLM 판단: 관련성={is_sufficient}, 이유={reason}")
                if best_match:
                    print(f"[DEBUG]   최적 매칭: {best_match}")
        except Exception as e:
            print(f"[ERROR] LLM 판단 실패: {e}")
            # 🆕 폴백: score 기반 판단
            max_score = max([r.get("final_score", r.get("vector_score", 0)) for r in db_results], default=0)
            is_sufficient = max_score >= 0.1  # score 0.1 이상이면 관련 있다고 가정
            print(f"[DEBUG] 폴백 판단: max_score={max_score:.3f}, 충분={is_sufficient}")
    else:
        # DB 결과 없으면 불충분
        is_sufficient = False
    
    # ============================================
    # 3️⃣ 결과 저장 (+ 필요할 때만 웹 폴백)
    # ============================================
    if is_sufficient and db_results:
        # DB 결과로 충분! → 저장
        state.db_context = f"[DB 조회 결과]\n{json.dumps(db_results, ensure_ascii=False, indent=2)}"
        state.db_sufficient = True
        print(f"[DEBUG] ✅ DB 결과 사용")
    else:
        # 제품 Q&A 기본 정책: DB가 불충분하더라도 '무조건' 웹 검색으로 가지 않는다.
        # - WEB_SEARCH 의도이거나, 외부 근거가 필요한 질문만 웹 검색을 허용한다.
        allow_web_fallback = (
            state.current_intent == IntentType.WEB_SEARCH or _should_use_web_search(user_message)
        )
        print(f"[DEBUG] DB 결과 불충분 (allow_web_fallback={allow_web_fallback})")

        if allow_web_fallback and perplexity and perplexity.is_available():
            try:
                web_result = perplexity.search_for_advisor(
                    query=user_message,
                    conversation_context=_get_conversation_history(state, max_messages=4)
                )

                context = ""
                if db_results:
                    context += "[DB 조회 결과 (참고용)]\n"
                    context += json.dumps(db_results[:3], ensure_ascii=False, indent=2)
                    context += "\n\n"
                else:
                    context += "[DB 조회 결과]\n(없음)\n\n"

                context += f"[웹 검색 결과]\n{web_result.content}"
                state.db_context = context
                state.db_sufficient = False
                print(f"[DEBUG] ✅ Perplexity 결과 추가됨")
            except Exception as e:
                print(f"[ERROR] Perplexity 검색 실패: {e}")
                # 웹 폴백이 실패하면 DB 결과/없음을 그대로 전달
                if db_results:
                    state.db_context = f"[DB 조회 결과]\n{json.dumps(db_results, ensure_ascii=False, indent=2)}"
                else:
                    state.db_context = "[DB 조회 결과 없음]"
                state.db_sufficient = False
        else:
            # 웹 폴백을 쓰지 않거나(또는 불가) → DB 결과/없음을 그대로 전달
            if db_results:
                state.db_context = f"[DB 조회 결과]\n{json.dumps(db_results, ensure_ascii=False, indent=2)}"
            else:
                state.db_context = "[DB 조회 결과 없음]"
            state.db_sufficient = False
    
    # 한 턴에서만 사용 (다음 턴 오염 방지)
    state.needs_db_lookup = False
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
        
        # LLM으로 결과 정리 (비교 모드면 표 형태 우선)
        if llm and llm.is_available():
            if getattr(state, "web_search_mode", None) == IntentType.COMPARISON:
                compare_prompt = COMPARISON_PROMPT.format(
                    comparison_targets=search_query,
                    search_result=search_result.content,
                    user_context=conversation_context
                )
                response = llm.complete(compare_prompt, system_prompt=SYSTEM_PROMPT)

                message = response.content if response else search_result.content
                state.form_config = None
                state.add_message(
                    "assistant",
                    message,
                    action_type=ActionType.MESSAGE,
                    metadata={"search_query": search_query, "citations": search_result.citations}
                )
                state.db_context = None
                state.db_sufficient = False
                state.needs_db_lookup = False
                state.search_query = None
                state.web_search_mode = None
                return state

            reformat_prompt = WEB_SEARCH_REFORMAT_PROMPT.format(
                conversation_context=conversation_context,
                user_question=user_message,
                search_result=search_result.content
            )
            
            reformatted = llm.complete_json(reformat_prompt, system_prompt=SYSTEM_PROMPT)
            
            if reformatted:
                message = reformatted.get("message", search_result.content)
                follow_up = reformatted.get("follow_up_question", "")
                
                if follow_up:
                    message += f"\n\n{follow_up}"
                
                # CONFIRMATION 상태면 추천 진행 여부 리마인더 추가
                if state.phase == ConversationPhase.CONFIRMATION:
                    message += "\n\n---\n💡 준비되시면 솔루션 추천해드릴게요!"
                
                # 선택지 표시 안함 (대화형)
                state.form_config = None
                state.add_message(
                    "assistant",
                    message,
                    action_type=ActionType.MESSAGE,
                    metadata={"search_query": search_query, "citations": search_result.citations}
                )
                # 컨텍스트는 1회성으로 사용 후 비움 (다음 턴 오염 방지)
                state.db_context = None
                state.db_sufficient = False
                state.needs_db_lookup = False
                state.search_query = None
                state.web_search_mode = None
                return state
        
        # LLM 없으면 원본 그대로
        state.add_message(
            "assistant",
            search_result.content,
            action_type=ActionType.WEB_SEARCH,
            metadata={"search_query": search_query}
        )
        state.db_context = None
        state.db_sufficient = False
        state.needs_db_lookup = False
        state.search_query = None
        state.web_search_mode = None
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
        state.web_search_mode = None
        return state


# ============================================================
# 노드 3: Slot Filling (기존 대화형 + DB Context)
# ============================================================

def _detect_uncertainty(user_message: str, extracted_info: dict) -> tuple[bool, str]:
    """
    사용자 메시지에서 불확실성 감지
    Returns: (불확실한가?, 불확실한 슬롯 이름)
    """
    uncertainty_patterns = [
        "모르", "모름", "몰라", "글쎄", "부족한지", "충분한지",
        "대략", "대충", "아마", "정도?", "괜찮을까", "될까",
        "잘 모르", "확실하지", "불확실"
    ]
    
    msg_lower = user_message.lower()
    
    for pattern in uncertainty_patterns:
        if pattern in msg_lower:
            # 어떤 슬롯이 불확실한지 추정
            if "예산" in msg_lower or "비용" in msg_lower or "억" in msg_lower:
                return True, "budget"
            elif "규모" in msg_lower or "명" in msg_lower or "사용자" in msg_lower:
                return True, "scale"
            elif "용도" in msg_lower or "목적" in msg_lower:
                return True, "purpose"
            else:
                return True, "general"
    
    return False, ""


def _check_specificity(state: GraphState, llm: LLMClient) -> tuple[bool, str]:
    """
    요구사항이 추천하기에 충분히 구체적인지 판단
    Returns: (구체적인가?, 추가 질문)
    """
    filled_slots = state.get_filled_slots()
    original_request = _get_original_request(state)
    
    prompt = f"""사용자가 솔루션 추천을 요청했습니다. 현재까지 수집된 정보로 **구체적인 추천이 가능한지** 판단해주세요.

[원래 요청]
{original_request}

[수집된 정보]
{json.dumps(filled_slots, ensure_ascii=False, indent=2)}

판단 기준:
1. 용도/목적이 명확한가? (예: "AI 하드웨어" → 모호 / "LLM 추론 서빙용" → 명확)
2. 워크로드가 파악되는가? (예: 모델 크기, 추론/학습 여부)
3. 핵심 제약조건이 있는가? (예: 예산, 인프라, 보안 요구 등)

JSON으로 답변:
{{
    "is_specific": true/false,
    "reason": "판단 이유",
    "missing_info": "부족한 정보 (있다면)",
    "clarifying_question": "추가로 물어볼 질문 (모호할 경우)"
}}
"""
    
    try:
        result = llm.complete_json(prompt)
        if result:
            is_specific = result.get("is_specific", True)
            question = result.get("clarifying_question", "")
            print(f"[DEBUG] 구체성 판단: {is_specific}, 이유: {result.get('reason', '')}")
            return is_specific, question
    except Exception as e:
        print(f"[ERROR] 구체성 판단 실패: {e}")
    
    return True, ""  # 실패 시 기본값: 구체적


def slot_filling_node(
    state: GraphState, 
    llm: LLMClient, 
    db: SolutionDatabase,
    perplexity: Optional[PerplexityClient] = None
) -> GraphState:
    """슬롯 필링 대화 노드 (불확실성 감지 + 구체성 판단 포함)"""
    if not llm or not llm.is_available():
        state.add_message(
            "assistant",
            "죄송합니다, AI 서비스에 연결할 수 없습니다.",
            action_type=ActionType.MESSAGE
        )
        return state
    
    conversation_history = _get_conversation_history(state)
    last_user_msg = _get_last_user_message(state)
    original_request = _get_original_request(state)
    filled_slots = state.get_filled_slots()
    required_slots = settings.slot.required_slots
    important_slots = getattr(settings.slot, 'important_slots', [])
    empty_required = state.get_empty_required_slots(required_slots)
    
    # ============================================
    # 🆕 B1: 불확실성 감지
    # ============================================
    is_uncertain, uncertain_slot = _detect_uncertainty(last_user_msg, filled_slots)
    
    if is_uncertain:
        print(f"[DEBUG] 불확실성 감지: {uncertain_slot}")
        
        # 불확실한 부분에 대해 정보 제공
        # - 기본은 LLM 자체 지식으로 안내하고,
        # - "외부 근거(최신/가격/시장 등)"가 필요할 때만 웹 검색을 사용한다.
        use_web = (
            perplexity
            and perplexity.is_available()
            and _should_use_web_search(last_user_msg)
        )

        if use_web:
            # 검색 쿼리 생성
            if uncertain_slot == "budget":
                search_query = f"{original_request} 비용 얼마 필요 예산 범위"
            elif uncertain_slot == "scale":
                search_query = f"{original_request} 규모별 필요 사양"
            else:
                search_query = f"{original_request} 일반적인 요구사항 가이드"
            
            try:
                print(f"[DEBUG] 불확실성 해소를 위한 Perplexity 검색: {search_query}")
                web_result = perplexity.search_for_advisor(
                    query=search_query,
                    conversation_context=conversation_history
                )
                
                # 정보 제공 + 추가 질문 생성
                info_prompt = f"""사용자가 "{last_user_msg}"라고 했습니다. 불확실해하는 것 같아요.

[검색 결과]
{web_result.content[:2000]}

[현재까지 정보]
{json.dumps(filled_slots, ensure_ascii=False, indent=2)}

위 정보를 바탕으로:
1. 사용자가 궁금해하는 부분에 대해 간단히 설명해주세요 (3-5문장)
2. 그 다음 자연스럽게 추가 정보를 요청하세요

친근하고 전문적인 톤으로 작성해주세요.
"""
                
                response = llm.complete(info_prompt, system_prompt=SYSTEM_PROMPT)
                
                if response and response.content:
                    state.add_message(
                        "assistant",
                        response.content,  # LLMResponse.content로 문자열 추출
                        action_type=ActionType.MESSAGE
                    )
                    return state
                    
            except Exception as e:
                print(f"[ERROR] 불확실성 해소 검색 실패: {e}")
        else:
            try:
                info_prompt = f"""사용자가 "{last_user_msg}"라고 했습니다. 불확실해하는 것 같아요.

외부 검색 없이, 일반적으로 도움이 되는 범위를 안내해주세요.

[원래 요청]
{original_request}

[현재까지 정보]
{json.dumps(filled_slots, ensure_ascii=False, indent=2)}

규칙:
1) 설명은 3~5문장으로 간단히
2) 그 다음에 딱 1개의 질문만 해서 다음 단계로 진행
3) 사용자가 '모르겠다'고 했으면 선택지를 주거나 예시를 들어서 답변하기 쉽게
"""
                response = llm.complete(info_prompt, system_prompt=SYSTEM_PROMPT)
                if response and response.content:
                    state.add_message(
                        "assistant",
                        response.content,
                        action_type=ActionType.MESSAGE
                    )
                    return state
            except Exception:
                pass
    
    # DB Context가 있으면 프롬프트에 추가 (명시적으로 상태 전달!)
    db_context_section = ""
    if state.db_context:
        db_context_section = f"\n\n## ✅ DB 조회 결과 (실제 데이터)\n{state.db_context}\n"
        print(f"[DEBUG] DB Context 포함됨")
    else:
        # DB 조회 안 했거나 결과 없음을 명시!
        db_context_section = "\n\n## ❌ DB 조회 결과: 없음\n**주의: DB 조회를 하지 않았거나 결과가 없습니다. 절대로 'DB에서 찾았다'거나 'DB 기반 후보'라고 말하지 마세요!**\n"
        print(f"[DEBUG] DB Context 없음 - 명시적으로 전달")
    
    prompt = DYNAMIC_RESPONSE_PROMPT.format(
        original_request=original_request,
        filled_slots=json.dumps(filled_slots, ensure_ascii=False, indent=2) if filled_slots else "없음",
        empty_slots=json.dumps(empty_required + important_slots, ensure_ascii=False),
        conversation_history=conversation_history,
        user_message=last_user_msg
    )
    
    # DB Context 추가 (항상 추가 - 있든 없든 명시!)
    if state.db_context:
        prompt = prompt + db_context_section + "\n위 DB 조회 결과를 참고하여 정확한 정보로 응답하세요."
    else:
        prompt = prompt + db_context_section
    
    try:
        print(f"[DEBUG] Slot Filling LLM 호출...")
        result = llm.complete_json(prompt, system_prompt=SYSTEM_PROMPT)
        
        if result:
            # 유효한 슬롯 이름만 필터링
            valid_slots = {
                "purpose", "solution_keyword", "user_scale", "budget_range", "timeline",
                "category", "subcategory", "infrastructure", "scale_type",
                "data_integration", "tech_capability"
            }
            
            extracted = result.get("extracted_info", {})
            for slot_name, value in extracted.items():
                if slot_name in valid_slots and value and str(value).strip():
                    if isinstance(value, dict):
                        continue
                    state.update_slot(slot_name, str(value), source="llm")
            
            message = result.get("message", "좀 더 자세히 알려주시겠어요?")
            
            # 필수 슬롯 확인
            empty_required = state.get_empty_required_slots(required_slots)
            
            if len(empty_required) == 0 or result.get("ready_for_summary"):
                # ============================================
                # 🆕 A1: 구체성 판단 (CONFIRMATION 직전)
                # ============================================
                is_specific, clarifying_question = _check_specificity(state, llm)
                
                if is_specific:
                    state.phase = ConversationPhase.CONFIRMATION
                    return _generate_summary_response(state)
                else:
                    # 모호함 → 추가 질문
                    print(f"[DEBUG] 요구사항 모호 → 추가 질문")
                    if clarifying_question:
                        message = clarifying_question
                    else:
                        message = "조금 더 구체적으로 알려주시면 더 정확한 추천이 가능해요. 어떤 용도로 사용하실 예정인가요?"
            
            state.form_config = None
            state.add_message(
                "assistant",
                message,
                action_type=ActionType.MESSAGE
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
# 노드 4: Recommendation (추천) - Neo4j + Perplexity 폴백
# ============================================================

RELEVANCE_CHECK_PROMPT = """당신은 IT/AI 솔루션 전문가입니다.
사용자의 요구사항과 검색된 솔루션들이 얼마나 관련있는지 판단해주세요.

## 사용자 요구사항
{user_requirements}

## 원래 요청
{original_request}

## 검색된 솔루션들
{search_results}

## 판단 기준
- 사용자가 원하는 **목적**을 달성할 수 있는가?
- 사용자의 **규모/예산**에 적합한가?
- 기술적으로 **관련성**이 있는가?

## 응답 (JSON)
```json
{{
    "is_sufficient": true/false,
    "reason": "판단 이유 (간단히)",
    "missing_info": "부족한 정보가 있다면 무엇인지"
}}
```
"""


def recommendation_node(
    state: GraphState, 
    db: SolutionDatabase,
    neo4j: Optional[Neo4jClient] = None,
    perplexity: Optional[PerplexityClient] = None,
    llm: Optional[LLMClient] = None
) -> GraphState:
    """
    추천 응답 생성 - DB 우선, Perplexity는 보조
    
    흐름:
    1. Neo4j에서 요구사항 기반 검색
    2. DB 결과가 있으면 표시
    3. DB 결과가 부족하면 Perplexity로 보완
    """
    requirements = state.get_filled_slots()
    original_request = _get_original_request(state)
    
    db_results = []
    web_results = None
    
    print(f"[DEBUG] ========== 추천 시작 ==========")
    print(f"[DEBUG] 요구사항: {requirements}")
    print(f"[DEBUG] Neo4j 사용 가능: {neo4j.is_available() if neo4j else False}")
    print(f"[DEBUG] Perplexity 사용 가능: {perplexity.is_available() if perplexity else False}")
    
    # 마지막 사용자 메시지 (현재 요청)
    last_user_message = _get_last_user_message(state)
    print(f"[DEBUG] 마지막 사용자 요청: {last_user_message[:50]}...")
    
    # ============================================
    # 1️⃣ LLM에게 검색 키워드 추출 요청 (현재 대화 맥락 기반)
    # ============================================
    search_keywords = []
    
    if llm and llm.is_available():
        keyword_prompt = f"""사용자의 현재 요청을 분석해서 DB 검색에 적합한 키워드를 추출하세요.

[사용자 요청]
{last_user_message}

[대화 맥락 - 수집된 정보]
- 목적: {requirements.get('purpose', 'N/A')}
- 인프라: {requirements.get('infrastructure', 'N/A')}
- 분야: {requirements.get('category', 'N/A')} / {requirements.get('subcategory', 'N/A')}

[검색 키워드 추출 규칙]
1. 사용자의 **현재 요청**에서 핵심 키워드 추출 (최우선)
2. 제품/솔루션/기술 이름이 있으면 포함
3. 일반적인 단어(추천, 비교, 해줘 등)는 제외
4. 키워드는 2-3개, 구체적일수록 좋음

JSON으로 답변:
{{"keywords": ["키워드1", "키워드2", "키워드3"], "reason": "추출 이유"}}
"""
        try:
            result = llm.complete_json(keyword_prompt)
            if result and result.get("keywords"):
                search_keywords = result["keywords"]
                print(f"[DEBUG] LLM 추출 키워드: {search_keywords} (이유: {result.get('reason', '')})")
        except Exception as e:
            print(f"[ERROR] 키워드 추출 실패: {e}")
    
    # 폴백: 슬롯에서 키워드 추출
    if not search_keywords:
        print(f"[DEBUG] 슬롯에서 키워드 추출 (폴백)")
        category = requirements.get("category", "")
        subcategory = requirements.get("subcategory", "")
        purpose = requirements.get("purpose", "")
        infrastructure = requirements.get("infrastructure", "")
        
        for val in [subcategory, category, purpose]:
            if val and isinstance(val, str) and len(val) > 1:
                search_keywords.append(val)
        
        # purpose에서 단어 분리
        if purpose and isinstance(purpose, str):
            for word in purpose.replace(",", " ").split():
                if len(word) >= 2 and word not in search_keywords:
                    search_keywords.append(word)
    
    print(f"[DEBUG] 최종 검색 키워드: {search_keywords}")
    
    # ============================================
    # 2️⃣ Neo4j 검색
    # ============================================
    if neo4j and neo4j.is_available() and search_keywords:
        print(f"[DEBUG] Neo4j 검색 시작...")
        
        for keyword in search_keywords:
            print(f"[DEBUG] '{keyword}'로 Neo4j 검색 중...")
            try:
                result = neo4j.search_solutions(keyword)
                if result and result.results:
                    db_results = result.results
                    print(f"[DEBUG] ✅ Neo4j 결과: {len(db_results)}개 (키워드: {keyword})")
                    for r in db_results[:3]:
                        print(f"[DEBUG]   - {r.get('solution', 'N/A')}")
                    break
                else:
                    print(f"[DEBUG] '{keyword}' 결과 없음")
            except Exception as e:
                print(f"[ERROR] Neo4j 검색 오류 ({keyword}): {e}")
        
        if not db_results:
            print(f"[DEBUG] ⚠️ 모든 키워드로 검색 실패")
    else:
        print(f"[DEBUG] ⚠️ Neo4j 사용 불가 또는 키워드 없음")
    
    # ============================================
    # 2.5️⃣ DB 0건 정책: 웹검색 여부 사용자에게 묻기 (C 전략)
    # ============================================
    if len(db_results) == 0:
        if perplexity and perplexity.is_available():
            state.pending_web_search = True
            state.pending_web_search_query = last_user_message
            state.pending_web_search_intent = IntentType.RECOMMENDATION
            state.web_search_mode = None

            state.form_config = None
            state.add_message(
                "assistant",
                "내부 DB(Neo4j)에서는 지금 요청과 직접 매칭되는 후보를 찾지 못했어요.\n\n웹 검색으로 후보를 찾아서 추천을 이어갈까요? (네/아니오)",
                action_type=ActionType.MESSAGE
            )
            state.phase = ConversationPhase.RECOMMENDATION
            return state

        state.form_config = None
        state.add_message(
            "assistant",
            "내부 DB(Neo4j)에서는 후보를 찾지 못했고, 현재 웹 검색도 사용할 수 없어요.\n\n어떤 **카테고리/용도** 기준으로 추천받고 싶으세요? (예: 고객문의/라이브채팅/헬프데스크/CRM/협업툴)",
            action_type=ActionType.MESSAGE
        )
        state.phase = ConversationPhase.SLOT_FILLING
        return state

    # ============================================
    # 3️⃣ DB 결과가 부족하면 Perplexity 보완
    # ============================================
    # 주의: DB 0건은 위에서 사용자 동의(네/아니오)를 받고 처리한다.
    use_perplexity = 0 < len(db_results) < 2  # 1개만 있을 때만 보완
    
    if use_perplexity and perplexity and perplexity.is_available():
        print(f"[DEBUG] DB 결과 부족 ({len(db_results)}개) → Perplexity 보완 검색...")
        
        # 현재 요청 기반 검색 (슬롯 X)
        search_query = last_user_message
        if search_keywords:
            search_query = f"{' '.join(search_keywords[:3])} 솔루션 추천 비교"
        
        print(f"[DEBUG] Perplexity 쿼리: {search_query}")
        
        try:
            web_result = perplexity.search_for_advisor(
                query=search_query,
                conversation_context=f"현재 요청: {last_user_message}"
            )
            web_results = web_result.content
            print(f"[DEBUG] ✅ Perplexity 결과: {len(web_results)}자")
        except Exception as e:
            print(f"[ERROR] Perplexity 검색 실패: {e}")
    
    # ============================================
    # 4️⃣ LLM이 슬롯(요구사항) 참고해서 결과 정리
    # ============================================
    
    # 검색 결과가 있으면 LLM이 정리
    if (db_results or web_results) and llm and llm.is_available():
        print(f"[DEBUG] LLM이 요구사항 참고해서 결과 정리 중...")
        
        # 검색 결과 합치기
        search_results = ""
        if db_results:
            search_results += "[DB 검색 결과]\n"
            for r in db_results[:5]:
                search_results += f"- {r.get('solution', 'N/A')}: {r.get('description', '')[:100]}\n"
                search_results += f"  제공사: {r.get('vendor', 'N/A')}, 라이선스: {r.get('license', 'N/A')}\n"
        
        if web_results:
            search_results += f"\n[웹 검색 결과]\n{web_results[:2000]}"
        
        # 슬롯(요구사항) 정리
        req_summary = f"""[사용자 요구사항]
- 현재 요청: {last_user_message}
- 목적: {requirements.get('purpose', '미정')}
- 예산: {requirements.get('budget_range', requirements.get('budget', '미정'))}
- 인프라: {requirements.get('infrastructure', '미정')}
- 규모: {requirements.get('user_scale', '미정')}
- 분야: {requirements.get('category', '미정')} / {requirements.get('subcategory', '미정')}
"""
        
        # LLM에게 정리 요청
        organize_prompt = f"""{req_summary}

{search_results}

---

위 검색 결과를 사용자의 **현재 요청**과 **요구사항**에 맞게 정리해서 추천해주세요.

규칙:
1. 현재 요청(예: "온프렘 하드웨어 추천")에 가장 관련 있는 결과 우선
2. 요구사항(예산, 인프라, 규모)에 맞지 않으면 언급하거나 제외
3. 2-3개 추천, 각각 장단점 간단히
4. 비교 표 요청 시 표로 정리
5. 친근하고 전문적인 톤

참고: 검색 결과에 정확한 정보가 없으면 솔직히 말하고, 있는 정보만 정리해주세요.
"""
        
        try:
            organized_response = llm.complete(
                organize_prompt,
                system_prompt="당신은 AI 솔루션 어드바이저입니다. 검색 결과를 사용자 요구사항에 맞게 정리해서 추천해주세요."
            )
            
            if organized_response and organized_response.content:
                response = organized_response.content  # LLMResponse.content로 문자열 추출
                print(f"[DEBUG] ✅ LLM 정리 완료")
            else:
                # LLM 실패 시 폴백
                response = _fallback_response(db_results, web_results)
        except Exception as e:
            print(f"[ERROR] LLM 정리 실패: {e}")
            response = _fallback_response(db_results, web_results)
    
    elif db_results or web_results:
        # LLM 없으면 단순 나열
        response = _fallback_response(db_results, web_results)
    
    else:
        # 결과가 아예 없으면 JSON DB로 폴백
        recommend_tool = RecommendTool(db)
        json_results = recommend_tool.recommend(requirements, top_n=3)
        
        if json_results:
            response_parts = ["🎉 **추천 솔루션**\n"]
            for r in json_results:
                sol = r.get("solution", {})
                response_parts.append(f"**{r['rank']}. {sol.get('name', 'N/A')}**")
                response_parts.append(f"   • 매칭: {r['match_score']}%")
                response_parts.append(f"   • {', '.join(r.get('reasons', []))}")
                response_parts.append("")
            
            state.recommendations = [
                Recommendation(
                    solution_id=r["solution"]["id"],
                    rank=r["rank"],
                    match_score=r["match_score"],
                    reasons=r["reasons"],
                    considerations=r["considerations"],
                    solution_data=r["solution"]
                )
                for r in json_results
            ]
            response = "\n".join(response_parts)
        else:
            response = "😅 현재 요구사항에 딱 맞는 솔루션을 찾지 못했어요.\n조건을 조금 조정하거나, 더 자세한 정보를 알려주시면 다시 찾아볼게요!"
    response += "\n\n더 자세한 정보가 필요하시면 말씀해주세요!"
    
    # 대화형으로 출력 (카드 렌더링 안 함)
    state.add_message(
        "assistant",
        response,
        action_type=ActionType.MESSAGE
    )
    
    state.phase = ConversationPhase.RECOMMENDATION
    return state


# ============================================================
# 노드 5: General QA (일반 대화)
# ============================================================

def general_qa_node(state: GraphState, llm: LLMClient) -> GraphState:
    """일반 대화 처리"""
    user_message = _get_last_user_message(state)
    cleaned_user_message = _strip_leading_greeting(user_message)
    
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
    if _is_greeting_only(user_message):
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
        # 인사 응답으로 턴을 끝낼 때는 DB 컨텍스트 오염을 막기 위해 비움
        state.db_context = None
        state.db_sufficient = False
        state.needs_db_lookup = False
        state.search_query = None
        return state
    
    # 감사 처리
    if _is_thanks_only(user_message):
        state.add_message(
            "assistant",
            "도움이 되셨다니 기쁩니다! 더 궁금한 것이 있으시면 언제든 물어보세요. 😊",
            action_type=ActionType.MESSAGE
        )
        state.db_context = None
        state.db_sufficient = False
        state.needs_db_lookup = False
        state.search_query = None
        return state
    
    # 대화 중간의 일반 응답 - LLM으로 자연스럽게 처리
    if llm and llm.is_available():
        try:
            conversation_context = _get_conversation_history(state, max_messages=6)
            filled_slots = state.get_filled_slots()
            db_context = state.db_context or ""
            
            # CONFIRMATION 상태면 컨텍스트에 요구사항 정보 추가
            context_info = ""
            if state.phase == ConversationPhase.CONFIRMATION:
                context_info = f"""
현재 파악된 요구사항:
- 목적: {filled_slots.get('purpose', '미정')}
- 규모: {filled_slots.get('user_scale', '미정')}
- 예산: {filled_slots.get('budget_range', '미정')}
- 인프라: {filled_slots.get('infrastructure', '미정')}

질문에 답변한 후, 자연스럽게 "이 정보로 솔루션 추천해드릴까요?" 또는 "더 궁금한 거 있으시면 말씀해주세요!" 같이 마무리하세요.
"""
            db_info = ""
            if db_context:
                db_info = f"""
[DB/검색 참고 데이터]
{db_context}

규칙:
- 위 데이터에 근거해서 답변하고, 없는 내용은 추측하지 마세요.
- 데이터가 "[DB 조회 결과 없음]"이면, DB에 없다고 솔직히 말하고 정확한 제품명/키워드를 물어보세요.
"""
            
            response = llm.complete(
                prompt=f"대화 이력:\n{conversation_context}\n{db_info}\n{context_info}\n사용자: {cleaned_user_message or user_message}\n\n자연스럽게 답변하세요.",
                system_prompt="당신은 친절한 IT/AI 솔루션 어드바이저입니다. 전문적이지만 편한 말투로 답변하세요. 문단 사이에 빈 줄을 넣어 가독성을 높이세요."
            )
            
            state.add_message(
                "assistant",
                response.content,
                action_type=ActionType.MESSAGE
            )
            # DB 컨텍스트는 1회성으로 사용 후 비움 (다음 턴 오염 방지)
            state.db_context = None
            state.db_sufficient = False
            state.needs_db_lookup = False
            state.search_query = None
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
    """요약 응답 생성 - 핵심 정보만 깔끔하게"""
    filled = state.get_filled_slots()
    
    # 표시할 핵심 슬롯만 필터링 (내부 변수 제외)
    display_slots = {
        "purpose": "도입 목적",
        "user_scale": "사용 규모", 
        "budget_range": "예산 범위",
        "timeline": "도입 시기",
        "infrastructure": "인프라",
        "data_integration": "연동 시스템",
    }
    
    summary_lines = []
    for slot, label in display_slots.items():
        if slot in filled and filled[slot]:
            value = filled[slot]
            # dict인 경우 문자열로 변환하지 않고 스킵
            if isinstance(value, dict):
                continue
            summary_lines.append(f"• **{label}**: {value}")
    
    # 추론된 기술 분야 추가 (있으면)
    if filled.get("category"):
        cat = filled.get("category", "")
        subcat = filled.get("subcategory", "")
        if subcat:
            summary_lines.insert(0, f"• **분야**: {cat} > {subcat}")
        elif cat:
            summary_lines.insert(0, f"• **분야**: {cat}")
    
    response = "📋 **요구사항 정리**\n\n"
    response += "\n".join(summary_lines)
    response += "\n\n이대로 추천해드릴까요?\n\n💬 궁금한 게 더 있으시면 편하게 물어보세요!"
    
    # 선택지 없이 자연스러운 대화로
    state.form_config = None
    state.add_message(
        "assistant",
        response,
        action_type=ActionType.SHOW_SUMMARY,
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
    router_llm: Optional[LLMClient] = None,
    perplexity: Optional[PerplexityClient] = None,
    neo4j: Optional[Neo4jClient] = None,
    summary_llm: Optional[LLMClient] = None  # 요약/추천용 고성능 LLM
) -> GraphState:
    """
    메인 응답 노드 - Intent 기반 라우팅 + Neo4j 연동
    
    Args:
        state: 현재 상태
        db: 솔루션 DB
        llm: 메인 LLM (대화/슬롯필링)
        router_llm: Router LLM (의도 분류용, 빠른 모델)
        perplexity: Perplexity 클라이언트
        neo4j: Neo4j 클라이언트
        summary_llm: Summary LLM (요약/추천용, 고성능 모델)
    """
    # router_llm이 없으면 llm 사용 (fallback)
    intent_llm = router_llm if router_llm and router_llm.is_available() else llm
    # summary_llm이 없으면 llm 사용 (fallback)
    recommend_llm = summary_llm if summary_llm and summary_llm.is_available() else llm
    
    print(f"[DEBUG] response_node 호출됨")
    print(f"[DEBUG] Main LLM: {llm.model if llm else 'N/A'}")
    print(f"[DEBUG] Router LLM: {intent_llm.model if intent_llm else 'N/A'}")
    print(f"[DEBUG] Summary LLM: {recommend_llm.model if recommend_llm else 'N/A'}")
    print(f"[DEBUG] 현재 phase: {state.phase}")

    # ============================================
    # 웹 검색 동의(네/아니오) 대기 처리
    # ============================================
    if getattr(state, "pending_web_search", False):
        user_reply = _get_last_user_message(state)
        decision = _parse_yes_no(user_reply)

        if decision is True:
            # 동의 → 저장된 쿼리로 웹 검색 실행
            state.search_query = state.pending_web_search_query or state.search_query
            state.web_search_mode = state.pending_web_search_intent
            state.pending_web_search = False
            state.pending_web_search_query = None
            state.pending_web_search_intent = None
            return web_search_node(state, perplexity, llm)

        if decision is False:
            # 거절 → 비교 기준 제시 + 질문 1개
            pending_intent = state.pending_web_search_intent
            state.pending_web_search = False
            state.pending_web_search_query = None
            state.pending_web_search_intent = None
            state.web_search_mode = None

            criteria = (
                "**비교 기준(체크리스트)**\n"
                "- 기능 범위(티켓/라이브채팅/챗봇/지식베이스)\n"
                "- 가격/과금(좌석/MAU/건수/애드온)\n"
                "- 연동(Slack/Jira/CRM/SSO)\n"
                "- 보안/권한/감사로그(SOC2/ISO, RBAC)\n"
                "- 운영/확장(멀티채널, SLA, 관리자 기능)\n"
            )

            if pending_intent == IntentType.COMPARISON:
                question = "웹 검색 없이 내부 DB 기준으로만 비교하려면, 어떤 **용도/카테고리** 기준으로 보면 될까요? (예: 고객문의/헬프데스크/CRM/협업툴)"
            else:
                question = "웹 검색 없이 내부 DB 후보로 추천하려면, 어떤 **용도/카테고리** 기준으로 추천받고 싶으세요? (예: 고객문의/헬프데스크/CRM/협업툴)"

            state.add_message(
                "assistant",
                f"알겠습니다. 내부 DB에 없는 제품은 근거 없이 비교/추천하지 않을게요.\n\n{criteria}\n\n{question}",
                action_type=ActionType.MESSAGE
            )
            return state

        # 애매한 답 → 다시 한 번만 확인
        state.add_message(
            "assistant",
            "웹 검색으로 후보를 찾아볼까요? (네/아니오)",
            action_type=ActionType.MESSAGE
        )
        return state
    
    # 확인 단계 처리
    if state.phase == ConversationPhase.CONFIRMATION:
        last_msg = _get_last_user_message(state).strip().lower()
        
        # 1. 확정 → 추천 진행 (Summary LLM 사용)
        # - "?"(물음표)만으로 확정 처리하지 않음 (질문과 오인 방지)
        # - 짧은 동의 표현/명시적 진행 의사만 확정으로 간주
        yes_tokens = {
            "네", "응", "어", "ㅇㅇ", "그래", "좋아", "확인", "진행", "진행해", "진행해줘",
            "추천", "추천해", "추천해줘", "해줘", "부탁", "맞아", "맞습니다"
        }
        is_question = "?" in last_msg
        is_confirmation = (
            (last_msg in yes_tokens)
            or (last_msg.startswith("추천") and not is_question)
            or (last_msg.startswith("진행") and not is_question)
            or ("추천" in last_msg and len(last_msg) <= 12 and not is_question)
            or ("맞" in last_msg and len(last_msg) <= 12 and not is_question)
        )
        if is_confirmation:
            return recommendation_node(state, db, neo4j, perplexity, recommend_llm)
        
        # 2. 수정 요청 → 슬롯 필링으로
        elif any(word in last_msg for word in ["수정", "바꿔", "변경", "아니", "✏️", "다시"]):
            state.phase = ConversationPhase.SLOT_FILLING
            state.add_message(
                "assistant",
                "어떤 부분을 수정하시겠어요? 말씀해주세요.",
                action_type=ActionType.MESSAGE
            )
            return state
        
        # 3. 그 외 (질문) → Intent Router로 처리, phase 유지
        else:
            print(f"[DEBUG] CONFIRMATION 단계에서 질문 감지: {last_msg}")
            
            if intent_llm and intent_llm.is_available():
                state = intent_router_node(state, intent_llm)
                intent = state.current_intent
                print(f"[DEBUG] 질문 의도: {intent}")
                
                # DB 조회 필요 시 (LLM 판단 + Perplexity 폴백 포함)
                if state.needs_db_lookup and neo4j and neo4j.is_available():
                    state = db_lookup_node(state, neo4j, llm, perplexity)
                
                # 질문 유형에 따라 처리 (phase는 CONFIRMATION 유지!)
                if intent == IntentType.WEB_SEARCH or intent == IntentType.COMPARISON:
                    return web_search_node(state, perplexity, llm)
                else:
                    # 일반 질문 처리
                    return general_qa_node(state, llm)
            
            # LLM 없으면 일반 응답
            state.add_message(
                "assistant",
                "질문에 대해 답변드리고 싶은데, 조금 더 구체적으로 말씀해주시겠어요?",
                action_type=ActionType.MESSAGE
            )
            return state
    
    # ============================================
    # 추천 완료 후 새 질문 처리
    # ============================================
    if state.phase == ConversationPhase.RECOMMENDATION:
        last_msg = _get_last_user_message(state).lower()
        
        # 새로운 요구사항 키워드 감지
        new_requirement_keywords = [
            "도입", "구축", "만들", "개발", "필요", "하고 싶", "하려", "검토",
            "다른", "새로", "또", "추가로", "이번에는"
        ]
        
        is_new_requirement = any(kw in last_msg for kw in new_requirement_keywords)
        
        if is_new_requirement:
            print(f"[DEBUG] 새 요구사항 감지 → 슬롯 리셋")
            # 요구사항/추천 상태만 초기화하고 새로 시작 (대화 이력은 유지)
            _reset_requirement_state(state)
            state.phase = ConversationPhase.SLOT_FILLING
            # Intent Router로 분기
        else:
            # 단순 질문이면 Intent Router로 처리
            print(f"[DEBUG] RECOMMENDATION 단계에서 추가 질문 감지")
    
    # Intent Router 실행 (Router LLM 사용 - 빠른 모델)
    if intent_llm and intent_llm.is_available():
        state = intent_router_node(state, intent_llm)  # Router LLM 사용!
        intent = state.current_intent
        user_message = _get_last_user_message(state).strip()
        user_lower = user_message.lower()

        # 안전장치: 라우터가 slot_filling으로 과하게 분류하는 경우가 있어,
        # "제품 Q&A 질문"으로 보이면 general_qa로 되돌린다.
        if intent == IntentType.SLOT_FILLING and state.phase == ConversationPhase.SLOT_FILLING:
            recommendation_hints = ["추천", "도입", "선정", "골라", "견적", "도움", "검토"]
            looks_like_question = (
                "?" in user_message
                or any(k in user_lower for k in ["뭐야", "무엇", "알려줘", "설명", "장단점", "차이", "비교"])
            )
            if looks_like_question and not any(k in user_message for k in recommendation_hints):
                print("[DEBUG] slot_filling 오분류로 보임 → general_qa로 보정")
                intent = IntentType.GENERAL_QA
                state.current_intent = intent
        
        print(f"[DEBUG] 분류된 의도: {intent}")
        
        # DB 조회 필요 시 실행 (LLM 판단 + Perplexity 폴백 포함)
        if state.needs_db_lookup and neo4j and neo4j.is_available():
            print(f"[DEBUG] DB 조회 실행...")
            state = db_lookup_node(state, neo4j, llm, perplexity)

        # 비교 요청 + DB 0건이면: 웹 검색 여부를 사용자에게 먼저 물어본다 (C 전략)
        if intent == IntentType.COMPARISON:
            if (state.db_context or "").strip() == "[DB 조회 결과 없음]":
                if perplexity and perplexity.is_available():
                    state.pending_web_search = True
                    state.pending_web_search_query = _get_last_user_message(state)
                    state.pending_web_search_intent = IntentType.COMPARISON
                    state.form_config = None
                    state.add_message(
                        "assistant",
                        "내부 DB(Neo4j)에는 요청하신 비교 대상이 없어요.\n\n웹 검색으로 제품 정보를 찾아서 비교해볼까요? (네/아니오)",
                        action_type=ActionType.MESSAGE
                    )
                    return state
                else:
                    state.add_message(
                        "assistant",
                        "내부 DB(Neo4j)에는 요청하신 비교 대상이 없고, 현재 웹 검색도 사용할 수 없어요.\n\n제품명 철자/공식명 또는 비교 기준(용도)을 하나만 더 알려주실래요?",
                        action_type=ActionType.MESSAGE
                    )
                    return state
        
        # Intent에 따라 분기
        if intent == IntentType.WEB_SEARCH:
            # DB 결과가 충분하면 그걸로 답변, 아니면 웹 검색
            if state.db_context and getattr(state, 'db_sufficient', False):
                return general_qa_node(state, llm)
            else:
                return web_search_node(state, perplexity, llm)
        
        elif intent == IntentType.COMPARISON:
            # 비교도 기본은 제품 Q&A 흐름으로 처리 (DB 우선).
            # 최신 정보가 필요하면 intent_router가 WEB_SEARCH로 분류하도록 유도한다.
            return general_qa_node(state, llm)
        
        elif intent == IntentType.RECOMMENDATION:
            empty_required = state.get_empty_required_slots(settings.slot.required_slots)
            if len(empty_required) == 0:
                return recommendation_node(state, db, neo4j, perplexity, recommend_llm)  # Summary LLM!
            else:
                return slot_filling_node(state, llm, db, perplexity)  # 메인 LLM + Perplexity
        
        elif intent == IntentType.GENERAL_QA:
            return general_qa_node(state, llm)  # 메인 LLM
        
        else:
            return slot_filling_node(state, llm, db, perplexity)  # 메인 LLM + Perplexity
    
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
