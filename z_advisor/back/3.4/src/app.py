"""
AI Solution Advisor - Streamlit App
멀티턴 대화 + 동적 폼 + 솔루션 카드 UI
"""

import streamlit as st
from typing import Optional

# 모듈 import
from config import settings
from graph import (
    SolutionAdvisorAgent, ActionType, FormType, IntentType,
    ConversationPhase, FormConfig
)


# ============================================================
# 페이지 설정
# ============================================================

st.set_page_config(
    page_title=settings.app.name,
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed"
)


# ============================================================
# 스타일
# ============================================================

st.markdown("""
<style>
    /* 기본 - 흰배경 + 검은글씨 */
    .stApp, [data-testid="stSidebar"] {
        background: #ffffff !important;
    }
    
    * { color: #111111 !important; }
    
    /* AI 메시지 - 흰색 */
    .ai-message {
        background: #ffffff !important;
        border: 1px solid #dddddd !important;
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
    }
    
    /* 사용자 메시지 - 옅은 하늘색 */
    .user-message {
        background: #e8f4fd !important;
        border: 1px solid #cce5f7 !important;
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
        margin-left: 15%;
    }
    
    /* 선택지 버튼 */
    .stRadio > div { display: flex !important; flex-wrap: wrap !important; gap: 8px !important; }
    .stRadio > div > label {
        background: #f5f5f5 !important;
        border: 1px solid #dddddd !important;
        border-radius: 6px !important;
        padding: 10px 16px !important;
        cursor: pointer !important;
    }
    .stRadio > div > label:hover { background: #e8f4fd !important; border-color: #2196f3 !important; }
    .stRadio > div > label > div:first-child { display: none !important; }
    
    /* 버튼 */
    .stButton > button {
        background: #2196f3 !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 6px !important;
        padding: 8px 20px !important;
    }
    .stButton > button:hover { background: #1976d2 !important; }
    
    /* 입력창 - 심플 */
    .stTextInput input {
        background: #ffffff !important;
        border: 1px solid #cccccc !important;
        border-radius: 4px !important;
    }
    .stTextInput input::placeholder { color: #999999 !important; }
    
    /* 채팅 입력창 - 심플 (흰배경 + 회색테두리) */
    [data-testid="stBottom"] { background: #ffffff !important; }
    [data-testid="stChatInput"] > div {
        background: #ffffff !important;
        border: 1px solid #cccccc !important;
        border-radius: 4px !important;
    }
    [data-testid="stChatInput"] input { background: transparent !important; color: #111111 !important; }
    [data-testid="stChatInput"] input::placeholder { color: #999999 !important; }
    
    /* 기타 */
    hr { border-color: #eeeeee !important; }
    .tag { background: #f5f5f5 !important; padding: 4px 10px; border-radius: 4px; font-size: 13px; margin-right: 6px; }
    .badge-primary { background: #2196f3 !important; color: #ffffff !important; padding: 4px 10px; border-radius: 10px; font-size: 12px; }
    [data-testid="stSidebar"] { border-right: 1px solid #eeeeee !important; }
</style>
""", unsafe_allow_html=True)



# ============================================================
# 세션 초기화
# ============================================================

def init_session():
    """세션 상태 초기화"""
    if "agent" not in st.session_state:
        st.session_state.agent = SolutionAdvisorAgent()
    
    if "initialized" not in st.session_state:
        # 첫 인사
        st.session_state.agent.get_greeting()
        st.session_state.initialized = True

init_session()


# ============================================================
# 헤더
# ============================================================

def render_header():
    """헤더 렌더링"""
    col1, col2 = st.columns([1, 10])
    with col1:
        st.markdown("# 🎯")
    with col2:
        st.markdown(f"### {settings.app.name}")
        st.caption(settings.app.description)

render_header()
st.divider()


# ============================================================
# 메시지 렌더링
# ============================================================

def render_messages():
    """메시지 렌더링"""
    messages = st.session_state.agent.get_messages()
    
    for msg in messages:
        if msg.role == "user":
            st.markdown(f'<div class="user-message">{msg.content}</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="ai-message">{msg.content}</div>', unsafe_allow_html=True)
            
            # 추천 결과인 경우
            if msg.action_type == ActionType.RECOMMEND:
                render_recommendations()

render_messages()


# ============================================================
# 솔루션 카드 렌더링
# ============================================================

def render_recommendations():
    """추천 솔루션 카드 렌더링"""
    recommendations = st.session_state.agent.get_recommendations()
    
    if not recommendations:
        return
    
    for rec in recommendations:
        sol = rec.solution_data
        is_top = rec.rank == 1
        
        with st.container():
            # 상단 배지
            if is_top:
                st.markdown('<span class="badge badge-primary">🏆 최적 추천</span>', unsafe_allow_html=True)
            
            # 솔루션 정보
            col1, col2 = st.columns([3, 1])
            
            with col1:
                st.markdown(f"### {sol['name']}")
                st.caption(f"by {sol['vendor']}")
                st.write(sol.get('description', ''))
                
                # 태그
                tags = sol.get('tags', [])
                tag_html = " ".join([f'<span class="tag">{tag}</span>' for tag in tags])
                st.markdown(tag_html, unsafe_allow_html=True)
                
                # 추천 이유
                if rec.reasons:
                    st.markdown("**추천 이유:**")
                    for reason in rec.reasons:
                        st.markdown(f"- {reason}")
            
            with col2:
                st.metric("도입비용", sol['pricing']['range'])
                st.metric("구축기간", f"{sol['implementation_weeks']}주")
                st.metric("난이도", sol['difficulty'])
            
            # 레퍼런스
            refs = sol.get('references', [])
            if refs:
                st.caption(f"📌 도입 기업: {', '.join(refs)}")
            
            st.divider()


# ============================================================
# 폼 렌더링 (선택지 + 직접 입력)
# ============================================================

def render_form():
    """동적 폼 렌더링 - 선택지와 직접 입력 동시 제공"""
    form_config = st.session_state.agent.get_form_config()
    
    if form_config is None:
        return None
    
    form_type = form_config.form_type
    options = form_config.options
    slot_target = form_config.slot_target
    
    # 폼 ID (고유 식별자)
    form_id = f"{slot_target}_{len(st.session_state.agent.get_messages())}"
    
    # 선택 상태 초기화
    if "selected_option" not in st.session_state:
        st.session_state.selected_option = {}
    
    st.markdown("---")
    
    # 퀵 리플라이 (버튼형 선택지 + 직접 입력)
    if form_type == FormType.QUICK_REPLIES:
        st.markdown("**선택하거나 직접 입력하세요:**")
        
        # 현재 폼에서 선택된 옵션
        current_selected = st.session_state.selected_option.get(form_id)
        
        # 버튼 배치 (최대 4개씩 한 줄)
        num_cols = min(len(options), 4)
        rows = [options[i:i+num_cols] for i in range(0, len(options), num_cols)]
        
        selected_value = None
        
        for row_idx, row in enumerate(rows):
            cols = st.columns(len(row))
            for col_idx, option in enumerate(row):
                with cols[col_idx]:
                    # 버튼 key는 절대 위치로 (row_idx * 4 + col_idx)
                    btn_key = f"quick_{form_id}_{row_idx}_{col_idx}"
                    
                    # 선택 완료 상태면 버튼 비활성화
                    is_selected = (current_selected == option)
                    is_disabled = (current_selected is not None and not is_selected)
                    
                    if current_selected is not None:
                        # 선택 완료된 상태: 선택된 것만 강조
                        if is_selected:
                            st.markdown(
                                f'<div style="background:#2196f3; color:white !important; '
                                f'padding:10px; border-radius:6px; text-align:center; '
                                f'font-weight:bold;">✓ {option}</div>',
                                unsafe_allow_html=True
                            )
                        else:
                            st.markdown(
                                f'<div style="background:#f0f0f0; color:#999 !important; '
                                f'padding:10px; border-radius:6px; text-align:center;">'
                                f'{option}</div>',
                                unsafe_allow_html=True
                            )
                    else:
                        # 아직 선택 안 된 상태: 클릭 가능한 버튼
                        if st.button(option, key=btn_key, use_container_width=True):
                            st.session_state.selected_option[form_id] = option
                            selected_value = option
        
        # 선택된 값이 있으면 반환
        if selected_value:
            return (slot_target, selected_value)
        
        # 직접 입력 영역 (선택 완료 안 됐을 때만)
        if current_selected is None:
            st.markdown("")
            col1, col2 = st.columns([4, 1])
            with col1:
                direct_input = st.text_input(
                    "직접 입력", 
                    key=f"direct_{form_id}",
                    placeholder="다른 내용을 입력하세요...",
                    label_visibility="collapsed"
                )
            with col2:
                if st.button("입력", key=f"submit_{form_id}", use_container_width=True):
                    if direct_input.strip():
                        st.session_state.selected_option[form_id] = direct_input.strip()
                        return (slot_target, direct_input.strip())
    
    # 단일 선택 (라디오 + 직접 입력)
    elif form_type == FormType.SINGLE_SELECT:
        st.markdown(f"**{form_config.question}**")
        
        current_selected = st.session_state.selected_option.get(form_id)
        
        if current_selected is None:
            selected = st.radio(
                "선택",
                options,
                key=f"select_{form_id}",
                horizontal=True,
                label_visibility="collapsed"
            )
            
            col1, col2 = st.columns([1, 3])
            with col1:
                if st.button("선택 완료", key=f"confirm_{form_id}"):
                    st.session_state.selected_option[form_id] = selected
                    return (slot_target, selected)
            
            st.markdown("")
            st.markdown("*또는 직접 입력:*")
            col1, col2 = st.columns([4, 1])
            with col1:
                direct_input = st.text_input(
                    "직접 입력",
                    key=f"direct_select_{form_id}",
                    placeholder="다른 내용을 입력하세요...",
                    label_visibility="collapsed"
                )
            with col2:
                if st.button("입력", key=f"submit_select_{form_id}", use_container_width=True):
                    if direct_input.strip():
                        st.session_state.selected_option[form_id] = direct_input.strip()
                        return (slot_target, direct_input.strip())
        else:
            # 선택 완료 표시
            st.markdown(f'✓ 선택됨: **{current_selected}**')
    
    # 다중 선택
    elif form_type == FormType.MULTI_SELECT:
        current_selected = st.session_state.selected_option.get(form_id)
        
        if current_selected is None:
            selected = st.multiselect(
                form_config.question,
                options,
                key=f"multi_{form_id}"
            )
            if st.button("선택 완료", key=f"confirm_multi_{form_id}"):
                result = ", ".join(selected)
                st.session_state.selected_option[form_id] = result
                return (slot_target, result)
        else:
            st.markdown(f'✓ 선택됨: **{current_selected}**')
    
    # 텍스트 입력
    elif form_type == FormType.TEXT_INPUT:
        current_selected = st.session_state.selected_option.get(form_id)
        
        if current_selected is None:
            col1, col2 = st.columns([4, 1])
            with col1:
                value = st.text_input(
                    form_config.question, 
                    key=f"text_{form_id}",
                    placeholder="입력하세요..."
                )
            with col2:
                st.markdown("")
                st.markdown("")
                if st.button("입력", key=f"confirm_text_{form_id}", use_container_width=True):
                    if value.strip():
                        st.session_state.selected_option[form_id] = value.strip()
                        return (slot_target, value.strip())
        else:
            st.markdown(f'✓ 입력됨: **{current_selected}**')
    
    # 슬라이더
    elif form_type == FormType.SLIDER:
        current_selected = st.session_state.selected_option.get(form_id)
        
        if current_selected is None:
            value = st.slider(
                form_config.question,
                min_value=int(form_config.min_value),
                max_value=int(form_config.max_value),
                key=f"slider_{form_id}"
            )
            if st.button("선택 완료", key=f"confirm_slider_{form_id}"):
                st.session_state.selected_option[form_id] = str(value)
                return (slot_target, str(value))
        else:
            st.markdown(f'✓ 선택됨: **{current_selected}**')
    
    return None


# 폼 처리
form_result = render_form()
if form_result:
    slot_target, value = form_result
    if slot_target:
        st.session_state.agent.update_slot_from_form(slot_target, value)
    
    # 스피너 표시하며 처리
    with st.spinner("💭 답변을 생성하고 있습니다..."):
        st.session_state.agent.process(value)
    
    # 선택 상태 초기화 (다음 폼을 위해)
    st.session_state.selected_option = {}
    st.rerun()


# ============================================================
# 입력창
# ============================================================

st.markdown("---")
user_input = st.chat_input("메시지를 입력하세요...")

if user_input:
    # 스피너 표시하며 처리
    with st.spinner("💭 답변을 생성하고 있습니다..."):
        st.session_state.agent.process(user_input)
    st.rerun()


# ============================================================
# 사이드바 (디버그)
# ============================================================

if settings.app.show_debug_sidebar:
    with st.sidebar:
        st.markdown("### 🔧 디버그 정보")
        
        # 모델 정보
        st.markdown("**LLM 설정**")
        st.write(f"- 모델: `{st.session_state.agent.get_model_name()}`")
        st.write(f"- 사용 가능: `{st.session_state.agent.is_llm_available()}`")
        
        # Perplexity 정보
        st.markdown("**Perplexity (웹검색)**")
        st.write(f"- 사용 가능: `{st.session_state.agent.is_perplexity_available()}`")
        
        # Neo4j 정보
        st.markdown("**Neo4j (그래프DB)**")
        st.write(f"- 사용 가능: `{st.session_state.agent.is_neo4j_available()}`")
        
        st.divider()
        
        # 슬롯 상태
        st.markdown("**채워진 슬롯**")
        for slot, value in st.session_state.agent.get_filled_slots().items():
            st.write(f"- {slot}: `{value}`")
        
        st.markdown("**비어있는 필수 슬롯**")
        for slot in st.session_state.agent.get_empty_required_slots():
            st.write(f"- {slot}")
        
        st.divider()
        
        # 검색 결과
        search_results = st.session_state.agent.get_search_results()
        st.markdown(f"**검색 결과**: {len(search_results)}개")
        
        st.divider()
        
        # 상태
        st.markdown(f"**대화 단계**: `{st.session_state.agent.get_phase().value}`")
        
        action = st.session_state.agent.get_current_action()
        st.markdown(f"**현재 액션**: `{action.value if action else 'None'}`")
        
        intent = st.session_state.agent.get_current_intent()
        st.markdown(f"**현재 의도**: `{intent.value if intent else 'None'}`")
        
        st.divider()
        
        # 초기화 버튼
        if st.button("🔄 대화 초기화"):
            st.session_state.agent.reset()
            st.session_state.initialized = False
            st.session_state.selected_option = {}
            st.rerun()
