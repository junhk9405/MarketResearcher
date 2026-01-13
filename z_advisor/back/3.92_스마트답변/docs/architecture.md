# AI Solution Advisor - Architecture Document

> **Version**: 3.0.0 (Intent Router)  
> **Last Updated**: 2024-12-24  
> **Status**: Implementation

---

## 🆕 v3.0 변경사항 - Intent Router 구조

### 핵심 변경

| v2.x | v3.0 |
|------|------|
| 모든 입력 → 슬롯 필링 | **의도 분류 후 분기** |
| 웹 검색 없음 | **Perplexity 웹 검색 통합** |
| 단일 LLM 호출 | **Intent Router + 노드별 LLM** |

### 새로운 의도 분류

```
사용자 입력
    │
    ▼
┌─────────────────┐
│  Intent Router  │  (LLM이 분류)
└─────────────────┘
    │
    ├── SLOT_FILLING: 솔루션 탐색 대화
    ├── WEB_SEARCH: Perplexity 검색
    ├── COMPARISON: 솔루션 비교 (→ 웹 검색)
    ├── RECOMMENDATION: 추천 요청
    └── GENERAL_QA: 일반 대화
```

### 새 파일

- `llm/perplexity.py` - Perplexity API 클라이언트
- `prompts/intent_router.py` - 의도 분류 프롬프트

### 환경 변수 (.env)

```env
# 기존
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-5-mini

# 🆕 Perplexity (웹 검색)
PERPLEXITY_API_KEY=pplx-...
PERPLEXITY_MODEL=sonar
```

---

## 1. 프로젝트 개요

### 1.1 목적
B2B 고객의 IT/AI 솔루션 니즈를 대화형으로 파악하고, 최적의 솔루션을 추천하는 챗봇 서비스

### 1.2 핵심 기능
- 자연어 대화를 통한 사용자 니즈 파악 (슬롯 필링)
- MAD Landscape 기술 분류 기반 니즈 매핑
- 조건에 맞는 솔루션 추천 (Top 3)
- 솔루션 상세 비교

### 1.3 주요 사용자 시나리오
```
사용자: "공장에 비전 기술 적용하고 싶어요"
    ↓ (니즈 파악 대화)
AI: 목적, 현황, 예산, 시기 등 질문
    ↓ (슬롯 채움)
AI: 요구사항 요약 및 확인
    ↓ (추천)
AI: Top 3 솔루션 카드 제시
    ↓ (상세)
AI: 비교표 + 분석 의견
```

---

## 2. 기술 스택

| 구분 | 기술 | 비고 |
|------|------|------|
| **Frontend** | Streamlit | 빠른 프로토타이핑 |
| **Backend** | Python 3.10+ | - |
| **LLM** | OpenAI GPT-4 / Claude | 슬롯 추출 + 응답 생성 |
| **데이터** | JSON / Excel | Phase 1: 파일 기반 |
| **상태관리** | Streamlit session_state | - |
| **향후 확장** | LangGraph | 복잡한 멀티턴 관리 시 |

---

## 3. 시스템 아키텍처

```
┌─────────────────────────────────────────────────────────────────┐
│                        Streamlit UI                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │
│  │ Chat     │  │ Summary  │  │ Solution │  │ Compare  │        │
│  │ Interface│  │ Card     │  │ Cards    │  │ Table    │        │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘        │
└───────┼─────────────┼─────────────┼─────────────┼───────────────┘
        │             │             │             │
        └─────────────┴──────┬──────┴─────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────┐
│                    Conversation Engine                           │
│  ┌─────────────────────────┴─────────────────────────┐          │
│  │              Slot Filling Controller               │          │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐           │          │
│  │  │ Slot    │  │ Slot    │  │ Response│           │          │
│  │  │ Extractor│  │ Validator│ │ Generator│          │          │
│  │  └────┬────┘  └────┬────┘  └────┬────┘           │          │
│  └───────┼────────────┼────────────┼────────────────┘          │
│          │            │            │                            │
│  ┌───────┴────────────┴────────────┴───────┐                   │
│  │              LLM Service                 │                   │
│  │         (GPT-4 / Claude API)             │                   │
│  └─────────────────────────────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────┐
│                      Data Layer                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │ Technology   │  │ Solution     │  │ Session      │          │
│  │ Categories   │  │ Database     │  │ State        │          │
│  │ (MAD)        │  │              │  │              │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
```

---

## 4. 데이터 구조

### 4.1 Session State (확장 가능 구조)

```python
session_state = {
    # 대화 기록
    "messages": [
        {
            "role": "assistant" | "user",
            "content": str,
            "timestamp": datetime,
            "metadata": {
                "type": "greeting" | "question" | "answer" | "summary" | "recommendation",
                "slots_updated": ["category", "purpose"]  # 이 메시지로 업데이트된 슬롯
            }
        }
    ],
    
    # 니즈 목록 (Phase 1: 항상 1개, Phase 2+: N개 가능)
    "needs": [
        {
            "id": "need_001",
            "status": "active" | "completed" | "paused",
            "created_at": datetime,
            "updated_at": datetime,
            "slots": {
                "category": {"value": "스마트팩토리", "confidence": 0.95},
                "subcategory": {"value": "머신비전", "confidence": 0.90},
                "purpose": {"value": "PCB 불량 검출", "confidence": 0.85},
                "current_situation": {"value": "육안 검사", "confidence": 0.80},
                "budget_range": {"value": "1-2억", "confidence": 0.90},
                "timeline": {"value": "2025년 내", "confidence": 0.85},
                "priority": {"value": ["정확도", "비용", "기간"], "confidence": 0.70}
            },
            "recommendations": []  # 추천 결과 저장
        }
    ],
    
    # 현재 활성 니즈
    "active_need_id": "need_001",
    
    # 대화 상태
    "conversation_phase": "greeting" | "slot_filling" | "confirmation" | "recommendation" | "comparison"
}
```

### 4.2 슬롯 정의

| 슬롯 ID | 이름 | 필수 | 타입 | 예시 값 | 추출 우선순위 |
|---------|------|------|------|---------|--------------|
| `category` | 기술 대분류 | ✅ | string | "스마트팩토리" | 1 |
| `subcategory` | 기술 소분류 | ✅ | string | "머신비전" | 2 |
| `purpose` | 도입 목적 | ✅ | string | "PCB 불량 검출" | 3 |
| `current_situation` | 현재 상황 | ⬜ | string | "육안 검사 중" | 4 |
| `budget_range` | 예산 범위 | ✅ | string | "1-2억" | 5 |
| `timeline` | 도입 시기 | ⬜ | string | "2025년 내" | 6 |
| `priority` | 우선순위 | ⬜ | list | ["정확도", "비용"] | 7 |
| `constraints` | 제약사항 | ⬜ | string | "기존 MES 연동 필수" | 8 |

### 4.3 기술 분류 데이터 (MAD Landscape 연동)

```python
# technology_categories.json
{
    "categories": [
        {
            "id": "cat_001",
            "name": "스마트팩토리",
            "name_en": "Smart Factory",
            "subcategories": [
                {
                    "id": "subcat_001",
                    "name": "머신비전",
                    "name_en": "Machine Vision",
                    "keywords": ["비전", "검사", "불량", "AOI", "카메라", "이미지"],
                    "use_cases": ["불량 검출", "치수 측정", "제품 분류", "바코드 인식"]
                },
                {
                    "id": "subcat_002",
                    "name": "예지보전",
                    "name_en": "Predictive Maintenance",
                    "keywords": ["예지", "보전", "고장", "센서", "진동", "설비"],
                    "use_cases": ["설비 고장 예측", "이상 감지", "잔여 수명 예측"]
                }
            ]
        }
    ]
}
```

### 4.4 솔루션 데이터 스키마

```python
# solutions.json
{
    "solutions": [
        {
            "id": "sol_001",
            "name": "CogniVision Pro",
            "vendor": "VisionTech",
            "vendor_type": "external" | "internal",  # 자사/외부
            
            # 분류 매핑
            "category_ids": ["cat_001"],
            "subcategory_ids": ["subcat_001"],
            "use_cases": ["불량 검출", "치수 측정"],
            
            # 스펙
            "specs": {
                "accuracy": 99.7,
                "processing_speed": "0.3초/장",
                "deep_learning": true,
                "real_time": true
            },
            
            # 도입 정보
            "pricing": {
                "range": "1-2억",
                "model": "구축형"  # 구축형 / 구독형
            },
            "implementation": {
                "duration_weeks": 8,
                "difficulty": "중"  # 상/중/하
            },
            
            # 레퍼런스
            "references": [
                {
                    "company": "삼성전자",
                    "industry": "전자",
                    "description": "스마트폰 PCB 라인 적용",
                    "results": "불량률 47% 감소"
                }
            ],
            
            # 메타
            "tags": ["딥러닝", "PCB특화", "실시간"],
            "support_rating": 4,  # 1-5
            "active": true
        }
    ]
}
```

---

## 5. 대화 정책 (Conversation Policy)

### 5.1 슬롯 필링 전략

```
┌─────────────────────────────────────────────────────────┐
│                  Slot Filling Flow                       │
├─────────────────────────────────────────────────────────┤
│                                                          │
│   사용자 입력                                             │
│       │                                                  │
│       ▼                                                  │
│   ┌─────────────────┐                                   │
│   │ LLM Slot Extract│ ← 한 번에 여러 슬롯 추출 가능      │
│   └────────┬────────┘                                   │
│            │                                             │
│            ▼                                             │
│   ┌─────────────────┐                                   │
│   │ 슬롯 업데이트    │                                   │
│   └────────┬────────┘                                   │
│            │                                             │
│            ▼                                             │
│   ┌─────────────────┐     NO    ┌─────────────────┐    │
│   │ 필수 슬롯 충족? │ ─────────▶│ 다음 질문 생성   │    │
│   └────────┬────────┘           └─────────────────┘    │
│            │ YES                                        │
│            ▼                                             │
│   ┌─────────────────┐                                   │
│   │ 요구사항 확인    │                                   │
│   └────────┬────────┘                                   │
│            │ 확인됨                                      │
│            ▼                                             │
│   ┌─────────────────┐                                   │
│   │ 솔루션 추천     │                                   │
│   └─────────────────┘                                   │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

### 5.2 질문 우선순위

```python
QUESTION_PRIORITY = [
    {
        "slot": "category",
        "question_template": "어떤 분야에 관심이 있으신가요?",
        "quick_replies": ["스마트팩토리", "데이터 분석", "AI/ML", "클라우드", "보안"]
    },
    {
        "slot": "purpose", 
        "question_template": "{category}에서 어떤 목적으로 활용하고 싶으신가요?",
        "dynamic_replies": true  # 카테고리에 따라 동적 생성
    },
    {
        "slot": "current_situation",
        "question_template": "현재는 어떻게 하고 계신가요?",
        "quick_replies": ["직접 입력"]
    },
    {
        "slot": "budget_range",
        "question_template": "예상 예산 범위는 어느 정도인가요?",
        "quick_replies": ["1억 미만", "1-3억", "3-5억", "5억 이상"]
    },
    {
        "slot": "timeline",
        "question_template": "도입 희망 시기는 언제인가요?",
        "quick_replies": ["즉시", "3개월 내", "6개월 내", "1년 내"]
    }
]
```

### 5.3 대화 정책 규칙

#### Rule 1: 주제 전환 처리
```python
# 사용자가 다른 주제 언급 시
if detect_topic_change(user_input):
    if current_need.is_mostly_filled():  # 70% 이상 채워짐
        # 현재 니즈 일시 중지, 새 니즈 시작
        current_need.status = "paused"
        create_new_need()
        response = "네, {new_topic}도 함께 검토해드릴게요. 먼저 {new_topic}부터 여쭤볼게요."
    else:
        # 현재 니즈로 통합 시도
        response = "{new_topic}도 관련이 있으시군요. {current_topic}과 함께 고려해서 추천드릴게요."
```

#### Rule 2: 슬롯 수정 처리
```python
# 이전에 입력한 정보 수정 요청 시
if detect_slot_modification(user_input):
    slot_to_modify = extract_slot_from_modification(user_input)
    update_slot(slot_to_modify, new_value)
    
    if conversation_phase == "recommendation":
        # 재추천 트리거
        response = "예산을 {new_value}로 변경했어요. 다시 추천해드릴게요."
        regenerate_recommendations()
    else:
        response = "{slot_name}을 {new_value}로 수정했어요."
```

#### Rule 3: 확인 단계 처리
```python
# 요구사항 확인 응답 처리
if conversation_phase == "confirmation":
    if user_confirms():
        proceed_to_recommendation()
    elif user_requests_modification():
        slot_to_modify = extract_modification_target()
        response = "어떤 부분을 수정하시겠어요?"
        # 특정 슬롯 재질문
    else:
        # 불명확한 응답
        response = "요약한 내용이 맞으시면 '맞습니다'를, 수정이 필요하시면 수정할 부분을 말씀해주세요."
```

---

## 6. LLM 프롬프트 설계

### 6.1 슬롯 추출 프롬프트

```python
SLOT_EXTRACTION_PROMPT = """
당신은 IT/AI 솔루션 추천을 위한 요구사항 분석 전문가입니다.

## 사용자 입력
{user_input}

## 현재 슬롯 상태
{current_slots}

## 기술 분류 체계
{technology_categories}

## 작업
1. 사용자 입력에서 아래 슬롯에 해당하는 정보를 추출하세요.
2. 기존 슬롯 값과 충돌 시, 사용자의 최신 입력을 우선합니다.
3. 확실하지 않은 정보는 추출하지 마세요.

## 슬롯 정의
- category: 기술 대분류 (스마트팩토리, 데이터분석, AI/ML, 클라우드, 보안 등)
- subcategory: 기술 소분류 (머신비전, 예지보전, BI, RPA 등)
- purpose: 구체적인 도입 목적
- current_situation: 현재 상황/문제점
- budget_range: 예산 범위
- timeline: 도입 희망 시기
- priority: 우선순위 (정확도, 비용, 속도 등)
- constraints: 제약사항

## 출력 형식 (JSON)
{
    "extracted_slots": {
        "slot_name": {
            "value": "추출된 값",
            "confidence": 0.0-1.0,
            "evidence": "근거가 된 원문"
        }
    },
    "topic_change_detected": false,
    "modification_request": null,
    "clarification_needed": null
}
"""
```

### 6.2 응답 생성 프롬프트

```python
RESPONSE_GENERATION_PROMPT = """
당신은 친절하고 전문적인 IT/AI 솔루션 컨설턴트입니다.

## 현재 상황
- 대화 단계: {conversation_phase}
- 채워진 슬롯: {filled_slots}
- 비어있는 필수 슬롯: {empty_required_slots}
- 다음 질문할 슬롯: {next_slot}

## 대화 이력
{conversation_history}

## 지침
1. B2B 컨설팅 톤을 유지하세요 (전문적이지만 친근하게)
2. 한 번에 하나의 질문만 하세요
3. 퀵 리플라이 버튼을 제안하세요
4. 사용자가 이미 언급한 정보는 다시 묻지 마세요
5. 자연스러운 대화 흐름을 유지하세요

## 출력 형식 (JSON)
{
    "response_text": "응답 메시지",
    "quick_replies": ["옵션1", "옵션2", "옵션3"],
    "show_summary": false,
    "trigger_recommendation": false
}
"""
```

### 6.3 추천 이유 생성 프롬프트

```python
RECOMMENDATION_REASONING_PROMPT = """
## 사용자 요구사항
{user_requirements}

## 추천 솔루션 목록
{recommended_solutions}

## 작업
각 솔루션이 왜 추천되었는지, 사용자 요구사항과 어떻게 매칭되는지 설명하세요.

## 출력 형식 (JSON)
{
    "top_recommendation": {
        "solution_id": "sol_001",
        "match_score": 95,
        "reasons": [
            "PCB 검사 특화 솔루션으로 요구사항에 정확히 부합",
            "예산 범위(1-2억) 내 도입 가능",
            "검출 정확도 99.7%로 업계 최고 수준"
        ],
        "considerations": [
            "구축 기간 8주로 빠른 도입 희망 시 일정 조율 필요"
        ]
    },
    "alternatives": [...],
    "overall_analysis": "종합 분석 코멘트"
}
"""
```

---

## 7. 추천 로직

### 7.1 매칭 알고리즘

```python
def calculate_match_score(solution: Solution, requirements: Requirements) -> float:
    """
    솔루션과 요구사항의 매칭 점수 계산 (0-100)
    """
    score = 0
    weights = {
        "category_match": 30,      # 필수
        "subcategory_match": 25,   # 필수
        "use_case_match": 20,
        "budget_match": 15,
        "timeline_match": 10
    }
    
    # 1. 카테고리 매칭 (필수)
    if requirements.category in solution.category_ids:
        score += weights["category_match"]
    else:
        return 0  # 카테고리 불일치 시 제외
    
    # 2. 서브카테고리 매칭
    if requirements.subcategory in solution.subcategory_ids:
        score += weights["subcategory_match"]
    
    # 3. Use Case 매칭 (키워드 유사도)
    use_case_similarity = calculate_similarity(
        requirements.purpose, 
        solution.use_cases
    )
    score += weights["use_case_match"] * use_case_similarity
    
    # 4. 예산 매칭
    if is_budget_compatible(requirements.budget_range, solution.pricing.range):
        score += weights["budget_match"]
    
    # 5. 일정 매칭
    if is_timeline_compatible(requirements.timeline, solution.implementation.duration_weeks):
        score += weights["timeline_match"]
    
    return score
```

### 7.2 추천 파이프라인

```python
def generate_recommendations(requirements: Requirements) -> List[Solution]:
    """
    요구사항 기반 솔루션 추천
    """
    # 1. 1차 필터링: 카테고리/서브카테고리
    candidates = filter_by_category(all_solutions, requirements)
    
    # 2. 매칭 점수 계산
    scored_solutions = [
        (solution, calculate_match_score(solution, requirements))
        for solution in candidates
    ]
    
    # 3. 점수순 정렬
    scored_solutions.sort(key=lambda x: x[1], reverse=True)
    
    # 4. Top 3 선택
    top_3 = scored_solutions[:3]
    
    # 5. 자사 솔루션 부스팅 (있으면 포함)
    top_3 = boost_internal_solutions(top_3, scored_solutions)
    
    # 6. LLM으로 추천 이유 생성
    recommendations = generate_reasoning(top_3, requirements)
    
    return recommendations
```

---

## 8. UI 컴포넌트 명세

### 8.1 컴포넌트 목록

| 컴포넌트 | 파일 | 설명 |
|---------|------|------|
| `ChatHeader` | `components/chat_header.py` | 로고 + 서비스명 |
| `ChatMessage` | `components/chat_message.py` | AI/User 메시지 버블 |
| `QuickReplies` | `components/quick_replies.py` | 퀵 리플라이 버튼 |
| `SummaryCard` | `components/summary_card.py` | 요구사항 요약 카드 |
| `SolutionCard` | `components/solution_card.py` | 솔루션 추천 카드 |
| `ComparisonTable` | `components/comparison_table.py` | 솔루션 비교표 |
| `ChatInput` | `components/chat_input.py` | 입력창 |

### 8.2 Streamlit 페이지 구조

```python
# app.py
import streamlit as st

def main():
    # 페이지 설정
    st.set_page_config(
        page_title="AI Solution Advisor",
        page_icon="🎯",
        layout="centered"
    )
    
    # 세션 초기화
    initialize_session()
    
    # 헤더
    render_chat_header()
    
    # 메시지 영역
    render_messages()
    
    # 입력 영역
    user_input = render_chat_input()
    
    if user_input:
        process_user_input(user_input)
        st.rerun()

if __name__ == "__main__":
    main()
```

---

## 9. 폴더 구조

### 9.1 현재 구조 (Phase 1 - MVP)

```
ai-solution-advisor/
│
├── .env.example                # 환경변수 템플릿
├── .env                        # 환경변수 (gitignore)
├── README.md                   # 프로젝트 메인 문서
│
├── src/                        # 소스 코드
│   ├── app.py                  # Streamlit 메인 앱 (UI + 대화 흐름)
│   ├── agent.py                # 에이전트 로직 (슬롯 관리, 추천)
│   ├── prompts.py              # LLM 프롬프트 템플릿
│   ├── requirements.txt        # Python 의존성
│   │
│   ├── config/                 # 설정 모듈
│   │   ├── __init__.py
│   │   └── settings.py         # 환경설정 관리
│   │
│   └── data/                   # 데이터 파일
│       └── solutions.json      # 솔루션 샘플 데이터
│
├── docs/                       # 문서
│   └── architecture.md         # 아키텍처 설계서 (이 문서)
│
└── prototypes/                 # UI 시안
    ├── scenario-prototype.html
    └── scenario-continuous.html
```

### 9.2 확장 구조 (Phase 3+)

```
ai-solution-advisor/
│
├── .env.example
├── .env
├── README.md
├── docker-compose.yml          # 컨테이너 배포용
├── Dockerfile
│
├── src/
│   ├── app.py                  # Streamlit 메인 앱
│   ├── requirements.txt
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py
│   │
│   ├── core/                   # 핵심 로직 (분리)
│   │   ├── __init__.py
│   │   ├── agent.py            # 에이전트 (from root)
│   │   ├── slot_filler.py      # 슬롯 추출 전용
│   │   ├── recommender.py      # 추천 로직 전용
│   │   └── llm_service.py      # LLM API 래퍼
│   │
│   ├── components/             # UI 컴포넌트 (분리)
│   │   ├── __init__.py
│   │   ├── chat_message.py
│   │   ├── dynamic_form.py
│   │   ├── solution_card.py
│   │   └── summary_card.py
│   │
│   ├── tools/                  # 에이전트 도구
│   │   ├── __init__.py
│   │   ├── search_tool.py      # 검색 도구
│   │   ├── form_tool.py        # 폼 도구
│   │   └── recommend_tool.py   # 추천 도구
│   │
│   ├── data/
│   │   ├── solutions.json
│   │   └── categories.json
│   │
│   └── prompts/
│       ├── __init__.py
│       ├── system.py
│       ├── slot_extraction.py
│       └── recommendation.py
│
├── tests/
│   ├── __init__.py
│   ├── test_agent.py
│   ├── test_slot_filler.py
│   └── test_recommender.py
│
├── docs/
│   ├── architecture.md
│   ├── api.md
│   └── deployment.md
│
└── scripts/
    ├── setup.sh
    └── deploy.sh
```

---

## 10. Phase별 개발 로드맵

### Phase 1: MVP (현재)
- [x] UI 시안 (HTML)
- [ ] 기본 채팅 UI (Streamlit)
- [ ] 슬롯 필링 (단일 니즈)
- [ ] 하드코딩된 샘플 솔루션 추천
- [ ] 요구사항 요약 카드
- **범위**: 1세션 1니즈

### Phase 2: 데이터 연동
- [ ] MAD Landscape 엑셀 연동
- [ ] 솔루션 DB 구축
- [ ] 실제 매칭 알고리즘
- [ ] 추천 이유 생성 (LLM)

### Phase 3: 고도화
- [ ] 복수 니즈 지원 (1세션 N니즈)
- [ ] 대화 이력 저장
- [ ] 피드백 수집
- [ ] LangGraph 도입 검토

### Phase 4: 확장
- [ ] 관리자 페이지 (솔루션 관리)
- [ ] 분석 대시보드
- [ ] API 제공

---

## 11. 개발 시 참고사항

### 11.1 환경 변수
```bash
# .env
OPENAI_API_KEY=sk-xxx
MODEL_NAME=gpt-4-turbo-preview
DEBUG_MODE=true
```

### 11.2 주요 의존성
```
# requirements.txt
streamlit>=1.28.0
openai>=1.0.0
pandas>=2.0.0
python-dotenv>=1.0.0
pydantic>=2.0.0
```

### 11.3 코딩 컨벤션
- Type Hints 필수
- Docstring (Google Style)
- 함수당 50줄 이하
- 테스트 커버리지 80% 이상 목표

---

## Appendix A: 상태 전이 다이어그램

```
                    ┌──────────────┐
                    │   GREETING   │
                    └──────┬───────┘
                           │ 사용자 첫 입력
                           ▼
                    ┌──────────────┐
         ┌─────────│ SLOT_FILLING │◀────────┐
         │         └──────┬───────┘         │
         │                │                 │
         │ 주제전환       │ 필수슬롯 충족    │ 수정요청
         │                ▼                 │
         │         ┌──────────────┐         │
         │         │ CONFIRMATION │─────────┘
         │         └──────┬───────┘
         │                │ 확인됨
         │                ▼
         │         ┌──────────────┐
         └────────▶│RECOMMENDATION│◀────────┐
                   └──────┬───────┘         │
                          │                 │
                          │ 상세비교 요청    │ 슬롯수정 후 재추천
                          ▼                 │
                   ┌──────────────┐         │
                   │  COMPARISON  │─────────┘
                   └──────────────┘
```

---

## Appendix B: 샘플 대화 시나리오

### B.1 Happy Path
```
User: 공장에 비전 기술 적용하고 싶어요
  → slots: {category: "스마트팩토리", subcategory: "머신비전"}
AI: 어떤 목적으로 비전 기술을 도입하려고 하시나요?

User: PCB 불량 검출이요
  → slots: {purpose: "PCB 불량 검출"}
AI: 현재 검사 방식은 어떻게 되나요?

User: 육안 검사인데 놓치는 게 많아요
  → slots: {current_situation: "육안 검사, 불량 누락 이슈"}
AI: 예산과 도입 시기는요?

User: 1-2억, 올해 안에요
  → slots: {budget_range: "1-2억", timeline: "2025년 내"}
AI: [요구사항 요약 카드] 맞으시면 추천해드릴게요

User: 네 맞아요
AI: [Top 3 솔루션 카드]
```

### B.2 슬롯 수정 시나리오
```
User: 예산을 3억으로 바꾸면 어떤 게 있어요?
  → slot_modification: {budget_range: "3억 이상"}
AI: 예산을 3억으로 변경했어요. 다시 추천해드릴게요.
   [새로운 Top 3 솔루션 카드]
```

### B.3 주제 전환 시나리오
```
[예지보전 관련 슬롯 70% 채워진 상태]
User: 아 근데 인프라 쪽도 궁금해요
AI: 네, 인프라도 함께 검토해드릴게요. 
    먼저 진행 중이던 예지보전 요구사항 정리해드릴까요, 
    아니면 인프라 먼저 보실까요?
```

---

*End of Document*
