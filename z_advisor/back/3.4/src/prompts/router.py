"""
AI Solution Advisor - Router & Response Prompts
라우터 및 응답 생성 노드용 프롬프트
"""

ROUTER_PROMPT = """현재 대화 상태를 분석하고 다음 행동을 결정하세요.

## 현재 상태
- 채워진 슬롯: {filled_slots}
- 비어있는 필수 슬롯: {empty_required_slots}
- 대화 단계: {conversation_phase}
- 마지막 사용자 입력: {last_user_input}

## 결정 규칙
1. 필수 슬롯이 비어있으면 → 질문 또는 폼 표시
2. 필수 슬롯이 모두 채워지면 → 요약 확인
3. 사용자가 확인하면 → 추천 실행
4. 사용자가 수정 요청하면 → 해당 슬롯 재질문

## 가능한 행동
- ask_question: 텍스트로 질문
- show_form: 동적 폼 표시 (선택지가 명확할 때)
- show_summary: 요구사항 요약 표시
- recommend: 솔루션 추천 실행
- search: 추가 정보 검색

## 출력 형식 (JSON)
{{
    "next_action": "ask_question | show_form | show_summary | recommend | search",
    "target_slot": "다음에 채울 슬롯 (해당 시)",
    "reasoning": "이 결정을 내린 이유"
}}
"""

RESPONSE_GENERATION_PROMPT = """다음 상황에 맞는 응답을 생성하세요.

## 상황
- 행동 유형: {action_type}
- 대상 슬롯: {target_slot}
- 채워진 슬롯: {filled_slots}
- 대화 이력: {conversation_history}

## 지침
1. B2B 컨설팅 톤 유지 (전문적이지만 친근하게)
2. 한 번에 하나의 질문만
3. 이미 알고 있는 정보는 다시 묻지 않기
4. 자연스러운 대화 흐름 유지

## 출력 형식 (JSON)
{{
    "response_text": "응답 메시지",
    "show_form": true | false,
    "form_config": {{
        "form_type": "single_select | multi_select | quick_replies | text_input | slider",
        "question": "폼 질문",
        "options": ["옵션1", "옵션2"],
        "slot_target": "채울 슬롯명"
    }}
}}
"""

FORM_GENERATION_PROMPT = """특정 슬롯을 채우기 위한 동적 폼 설정을 생성하세요.

## 대상 슬롯
슬롯명: {slot_name}
슬롯 설명: {slot_description}

## 현재 맥락
- 채워진 슬롯: {filled_slots}
- 관련 카테고리: {category}

## 폼 타입 선택 기준
- single_select: 선택지가 명확하고 하나만 선택
- multi_select: 여러 개 선택 가능
- quick_replies: 간단한 버튼 형태
- text_input: 자유 입력 필요
- slider: 숫자 범위 선택

## 출력 형식 (JSON)
{{
    "form_type": "single_select",
    "question": "사용자에게 보여줄 질문",
    "options": ["옵션1", "옵션2", "옵션3"],
    "allow_custom_input": true | false,
    "slot_target": "{slot_name}"
}}
"""
