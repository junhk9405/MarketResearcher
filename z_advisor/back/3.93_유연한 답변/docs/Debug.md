# AI Solution Advisor - Debug Log

## v3.20 (2024-12-30)

### 기능: 불확실성 감지 + 구체성 판단 + 검색 키워드 정규화

**3가지 개선 (A1 + B1 + C1):**

#### B1: 불확실성 감지 (슬롯 채우는 과정에서)
```
사용자: "5억인데 부족한지 모름"
    ↓
┌─────────────────────────────────┐
│ 불확실성 패턴 감지               │
│ "모름", "부족한지", "대략" 등    │
└─────────────────────────────────┘
    ↓
Perplexity 검색 → 정보 제공 + 추가 질문
"5억이면 이 정도 가능해요... 어떤 용도세요?"
```

**감지 패턴:**
```python
uncertainty_patterns = [
    "모르", "모름", "몰라", "글쎄", "부족한지", "충분한지",
    "대략", "대충", "아마", "정도?", "괜찮을까", "될까"
]
```

#### A1: 구체성 판단 (CONFIRMATION 직전)
```
필수 슬롯 다 채워짐
    ↓
┌─────────────────────────────────┐
│ LLM 판단: "추천하기에 충분한가?"│
│ - 용도 명확?                    │
│ - 워크로드 파악됨?              │
│ - 핵심 제약조건 있음?           │
└─────────────────────────────────┘
    ↓           ↓
 구체적       모호함
    ↓           ↓
CONFIRMATION  추가 질문
              "어떤 용도세요?"
```

#### C1: 검색 키워드 정규화 (Intent Router 개선)
```
Before:
"AI 인프라 비용 얼마?" → hardware_name: "general_gpu_pricing" (❌ 존재 안 함)

After:
"AI 인프라 비용 얼마?" → web_search로 분류 (✅)
"A100 가격 알려줘" → hardware_name: "A100" (✅ 실제 제품명)
```

**프롬프트에 추가된 가이드:**
- ✅ 올바른 키워드: "A100", "H100", "vLLM", "LLM" (짧고 구체적)
- ❌ 잘못된 키워드: "general_gpu_pricing", 긴 설명문 (임의 생성)
- 💡 원칙: 1-2단어, 구체적, 모르면 web_search

---

### 예상 로그

**불확실성 감지:**
```
[DEBUG] 불확실성 감지: budget
[DEBUG] 불확실성 해소를 위한 Perplexity 검색: AI 하드웨어 비용 얼마 필요 예산 범위
```

**구체성 판단:**
```
[DEBUG] 구체성 판단: False, 이유: 용도가 모호함 (AI 하드웨어는 범위가 넓음)
[DEBUG] 요구사항 모호 → 추가 질문
```

---

## v3.19 (2024-12-29)

### 기능: 슬롯(요구사항) 역할 명확화

**슬롯의 3가지 역할:**

| 역할 | 설명 | 상태 |
|------|------|------|
| 1. 대화 흐름 제어 | 필수 슬롯 채울 때까지 질문 | ✅ 유지 |
| 2. 검색 키워드 | 현재 요청에서 LLM이 추출 | ✅ v3.18에서 변경 |
| 3. 응답 정리 | LLM이 슬롯 참고해서 결과 정리 | ✅ v3.19에서 추가 |

**새 로직:**
```
검색 결과 (DB/웹)
    +
슬롯 (요구사항)
    ↓
LLM이 요구사항에 맞게 정리
    ↓
응답 출력
```

**LLM 정리 프롬프트:**
```
[사용자 요구사항]
- 현재 요청: 온프렘 하드웨어 추천해줘
- 목적: RAG 구축
- 예산: 무제한
- 인프라: 클라우드

[검색 결과]
- H100, A100, MI300...

---
위 검색 결과를 사용자의 현재 요청과 요구사항에 맞게 정리해서 추천해주세요.
```

**효과:**
- DB 결과가 불완전해도 LLM이 보완
- 사용자 요구사항에 맞게 필터링/강조
- 비교 표 요청 시 표로 정리

---

## v3.18 (2024-12-29)

### 기능: 대화 맥락 기반 검색 키워드 추출

**변경:**
- Before: 슬롯에서 키워드 추출 (RAG/검색기반응답)
- After: 현재 요청에서 LLM이 추출 (온프렘, 하드웨어, GPU)

---

## v3.17 (2024-12-29)

### 기능: DB 검색 → LLM 판단 → Perplexity 폴백

**새로운 흐름:**
```
┌─────────────────────────────────────────────────┐
│ 사용자 질문: "SambaNova 비슷한 회사 알려줘"      │
└───────────────────┬─────────────────────────────┘
                    ▼
        ┌───────────────────────┐
        │ 1️⃣ Neo4j DB 검색       │
        │   → Groq, Cerebras    │
        └───────────┬───────────┘
                    ▼
        ┌───────────────────────┐
        │ 2️⃣ LLM 판단            │
        │   "이 결과로 답변      │
        │    가능한가?"         │
        └───────────┬───────────┘
                    │
         ┌──────────┴──────────┐
         │                     │
    충분하다              부족하다
         │                     │
         ▼                     ▼
    ┌─────────┐        ┌─────────────┐
    │ DB 결과 │        │ Perplexity  │
    │ 로 답변 │        │ 폴백 검색   │
    └─────────┘        └─────────────┘
```

**주요 변경:**
- `db_lookup_node`에 LLM, Perplexity 파라미터 추가
- LLM이 "충분한가?" 판단하는 프롬프트 추가
- `state.db_sufficient` 플래그 추가
- 불충분 시 Perplexity 자동 폴백

**로그 예시:**
```
[DEBUG] Neo4j 조회: competitors / {'solution_name': 'SambaNova'}
[DEBUG] DB 조회 성공: 3건
[DEBUG]   - Groq
[DEBUG]   - Cerebras
[DEBUG]   - GraphCore
[DEBUG] LLM 판단: DB 결과가 질문에 충분한가?
[DEBUG] LLM 판단: 충분=True, 이유=관련 경쟁사 정보 있음
[DEBUG] ✅ DB 결과 사용
```

---

## v3.16 (2024-12-29)

### 문제: 경쟁사/유사 솔루션 검색 실패
**증상**: "SambaNova 비슷한 회사 알려줘" → DB 결과 없음
```
[DEBUG] DB 쿼리: competitors / {'solution_name': 'SambaNova'}
[DEBUG] DB 조회 결과 없음
```

**원인**:
1. `COMPETES_WITH` 관계가 DB에 없음
2. "SambaNova"는 회사명인데 솔루션명으로 검색

**해결**:
`get_competitors` 메서드 개선 - 4가지 방법 순차 시도:
1. COMPETES_WITH 관계
2. 같은 FunctionalRole (비슷한 기능)
3. 같은 TechLayer (같은 계층)
4. 회사명으로 검색 → 같은 레이어 솔루션

```python
# 4가지 쿼리 순차 실행
for query in [query1, query2, query3, query4]:
    result = session.run(query, name=solution_name)
    if result:
        all_results.extend(result)
        if len(all_results) >= 5:
            break
```

---

### 문제: search_solutions 검색 범위 좁음
**증상**: 회사명/역할로 검색하면 결과 없음

**해결**: 검색 필드 확장
- 솔루션 이름/설명
- 회사 이름 (Company)
- FunctionalRole 이름
- TechLayer 이름

---

## v3.15 (2024-12-29)

### 문제 1: RECOMMENDATION 단계 고정
**증상**: 추천 완료 후 새 질문을 해도 계속 추천만 반복
```
[DEBUG] phase: ConversationPhase.RECOMMENDATION
→ 무조건 recommendation_node 호출
→ 새 질문도 무시됨
```

**원인**: RECOMMENDATION 단계에서 Intent Router를 거치지 않음

**해결**: 
- RECOMMENDATION 단계에서도 새 요구사항 키워드 감지
- 새 요구사항이면 슬롯 리셋 + SLOT_FILLING으로 복귀
- 단순 질문이면 Intent Router로 분기

```python
# 새 요구사항 키워드
new_requirement_keywords = [
    "도입", "구축", "만들", "개발", "필요", "하고 싶", ...
]
```

---

### 문제 2: Neo4j 검색 결과 없음
**증상**: DB 검색이 항상 실패하고 Perplexity만 사용됨
```
[DEBUG] Neo4j 추천 검색 시작...
[DEBUG] Perplexity 폴백 검색 시작...
```

**원인**: 
1. 검색 키워드가 슬롯(category/subcategory)에서만 추출됨
2. purpose에서 키워드 분리 안 됨 ("LLM 서빙" → 통째로 검색)

**해결**:
- purpose에서 단어 분리 (`"LLM 서빙"` → `["LLM", "서빙"]`)
- infrastructure 키워드 추가
- 각 키워드로 순차 검색

```python
# 검색 키워드 다양화
if purpose:
    purpose_words = purpose.split()
    for word in purpose_words:
        search_keywords.append(word)
```

---

### 문제 3: LLM 판단이 항상 "부족"으로 반환
**증상**: Neo4j 결과가 있어도 Perplexity로 폴백

**원인**: LLM이 `is_sufficient: false`를 자주 반환

**해결**: LLM 판단 제거, 단순 개수 기반
- DB 결과 2개 이상 → 충분
- 2개 미만 → Perplexity 보완

---

## v3.13.1 (2024-12-29)

### 문제: ModuleNotFoundError: markdown
**증상**: `import markdown` 오류

**원인**: 사용하지 않는 외부 라이브러리 import

**해결**: `import markdown` → `import re` (표준 라이브러리)

---

## 디버그 로그 확인 포인트

### 1. Neo4j 연결 확인
```
[INFO] Neo4j 연결 성공: neo4j+s://xxx
```
→ 없으면 .env의 NEO4J 설정 확인

### 2. 검색 키워드 확인
```
[DEBUG] 검색 키워드 후보: ['LLM', '서빙', 'AI/ML']
```
→ 비어있으면 슬롯 채워지지 않음

### 3. DB 결과 확인
```
[DEBUG] ✅ Neo4j 결과: 5개 (키워드: LLM)
[DEBUG]   - vLLM
[DEBUG]   - TensorRT-LLM
```
→ 없으면 DB에 해당 데이터 없음

### 4. Phase 확인
```
[DEBUG] 현재 phase: ConversationPhase.SLOT_FILLING
```
→ RECOMMENDATION에 고정되어 있으면 리셋 로직 확인
