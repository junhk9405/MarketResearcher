# AI Solution Advisor - Debug Log

## v3.32 (2024-12-30)

### 기능: 관계 기반 검색 추가 (COMPATIBLE_WITH, SIMILAR_TO, COMPETES_WITH)

**문제:**
```
"A100" 검색
[기존] Solution.description에 "A100" 포함된 것만
[원하는 것] Hardware(A100)와 COMPATIBLE_WITH 관계인 Solution들
```

**해결: 하이브리드 검색에 관계 검색 추가**

```
검색 흐름 (v3.32):
1️⃣ 벡터 검색 (의미 기반)
2️⃣ 키워드 검색 (텍스트 매칭)
3️⃣ 🆕 관계 검색!
   - Hardware와 COMPATIBLE_WITH 관계
   - Solution과 SIMILAR_TO 관계
   - Solution과 COMPETES_WITH 관계
4️⃣ RRF 병합 (관계 기반 1.5배 가중치)
```

**관계 검색 쿼리:**
```cypher
// Hardware와 연결된 Solution
MATCH (h:Hardware)
WHERE toLower(h.name) CONTAINS toLower($keyword)
MATCH (s:Solution)-[:COMPATIBLE_WITH]->(h)
RETURN s.name AS solution, h.name AS matched_hardware

// 비슷한/경쟁 솔루션
MATCH (s1:Solution)
WHERE toLower(s1.name) CONTAINS toLower($keyword)
MATCH (s1)-[:SIMILAR_TO|COMPETES_WITH]-(s2:Solution)
RETURN s2.name AS solution, s1.name AS related_to
```

**예상 로그:**
```
[DEBUG] 하이브리드 검색: ['A100']
[DEBUG] 벡터 검색 결과: 5개
[DEBUG] 키워드 검색 결과: 3개
[DEBUG] 관계 검색 결과: 4개  ← 🆕
[DEBUG]   - vLLM (score: 0.045) 
[DEBUG]   - TensorRT-LLM (score: 0.042)
```

---

## v3.31 (2024-12-30)

### 기능: DB 쿼리 단순화 - search_solutions 중심!

**Before (복잡함):**
```
similar_solutions → 관계 기반 검색 (실패 확률 높음)
competitors → 관계 기반 검색
solutions_by_role → 정확한 Role 이름 필요
stack_recommendation → 관계 기반
↓
방어 로직, 폴백... 복잡!
```

**After (단순함):**
```
🎯 3가지만 남김!

search_solutions (99%) → 하이브리드 검색 → LLM이 비교/분석
solution_info → 특정 솔루션 상세
hardware_info → 하드웨어 가격/스펙
```

**execute_query 단순화:**
```python
# 1️⃣ search_solutions (기본!)
# 2️⃣ solution_info (특정 솔루션 상세)
# 3️⃣ hardware_info (하드웨어 가격)
# 4️⃣ 나머지는 모두 search_solutions로 폴백!
```

**핵심 원칙:**
```
"뭔가 찾아야 한다" → search_solutions + keywords
"vLLM이랑 비슷한 거?" → search_solutions (LLM이 분석)
"NPU vs GPU" → search_solutions (LLM이 비교)
"vLLM 가격 알려줘" → solution_info
```

**장점:**
1. 쿼리 타입 잘못 선택하는 문제 원천 차단
2. 코드 단순화
3. 하이브리드 검색이 더 유연함
4. LLM이 결과 해석하는 게 더 자연스러움

---

## v3.30 (2024-12-30)

### 기능: similar_solutions 오용 방지 + 기술 비교 처리

**문제:**
```
사용자: "NPU vs GPU 뭐가 나아?"
[DEBUG] DB 쿼리: similar_solutions / {'solution_name': 'NPU vs GPU'}
                 ↑                              ↑
           쿼리 타입 잘못!               실제 솔루션 아님!
→ 결과: 검색 실패
```

**해결 1: 프롬프트 명확화**
```
### comparison 의도 정의
- ⚠️ 실제 솔루션/제품 이름이 2개 이상 있을 때만!
- 🔴 기술/카테고리 비교는 comparison이 아님!
  - "NPU vs GPU" → slot_filling + search_solutions

### similar_solutions 사용 조건
✅ "vLLM이랑 비슷한 거?" → solution_name: "vLLM"
❌ "NPU vs GPU" → solution_name: "NPU vs GPU" (잘못!)
```

**해결 2: 코드 방어 로직**
```python
# execute_query에서 similar_solutions 호출 전 체크
invalid_patterns = ["vs", "VS", "대", "비교"]
is_invalid = (
    len(solution_name.split()) > 3 or  # 단어 3개 초과
    any(p in solution_name for p in invalid_patterns)
)

if is_invalid and keywords:
    # → search_solutions로 폴백!
    return self.search_solutions(keywords=keywords)
```

**예상 로그 (개선 후):**
```
[DEBUG] similar_solutions 폴백 → search_solutions (invalid: 'NPU vs GPU')
[DEBUG] 하이브리드 검색: ['NPU', 'GPU', '추론']
[DEBUG] 벡터 검색 결과: 5개
```

---

## v3.29 (2024-12-30)

### 기능: LLM 기반 관련성 판단 (score + 의도 기반)

**Before (관대한 판단):**
```
[DEBUG] 키워드 검색 결과: 2개
[DEBUG]   - 뉴로(NURO) (score: 0.016)  ← 매우 낮음!
[DEBUG] ✅ DB 결과 10개 - 충분 (개수 기준)  ← 개수만 봄
```

**After (의도 기반 판단):**
```
[DEBUG] LLM 판단: DB 결과가 사용자 의도에 맞는가?
[DEBUG] LLM 판단: 관련성=false, 이유=검색 결과가 챗봇과 무관함
[DEBUG] DB 결과 불충분 → Perplexity 검색...
```

**판단 기준:**
```
✅ 관련 있음 (is_relevant: true)
- 사용자가 찾는 유형의 솔루션이 결과에 있음
- relevance_score >= 0.3 (보통 관련성 있음)

❌ 관련 없음 (is_relevant: false)  
- 검색 결과가 사용자 의도와 완전히 다른 분야
- relevance_score <= 0.02 (우연 키워드 매칭)
```

**폴백 로직:**
```python
# LLM 판단 실패 시
max_score = max([r.get("final_score", 0) for r in db_results])
is_sufficient = max_score >= 0.1  # score 0.1 이상이면 관련
```

**핵심 변경:**
- 기본값: True → False (더 엄격)
- 판단 기준: 개수 → 의도 + score
- score 정보를 LLM에게 제공

---

## v3.28 (2024-12-30)

### 기능: 복수 키워드 + 맥락 유형 (context_type)

**문제:**
```
[1턴] "사내 챗봇 도입하려고요" → keyword: ["챗봇"]
[2턴] "챗봇에 서버 몇 개 필요해?" → keyword: ["챗봇"] ❌ (서버 무시!)
```

**해결: context_type으로 맥락 판단 + keywords 배열**

| context_type | 설명 | keywords 처리 |
|--------------|------|--------------|
| `continue` | 맥락 유지 + 새 키워드 | 이전 + 현재 조합 |
| `switch` | 완전히 새로운 주제 | 현재만 |
| `specify` | 이전 요청 구체화 | 이전 + 구체화 |
| `simple_response` | 단순 응답 | 검색 불필요 |

**예시:**
```
[continue] "챗봇에 서버 몇 개 필요해?"
  → keywords: ["챗봇", "서버"]
  
[switch] "아 근데 GPU 가격이 궁금해"
  → keywords: ["GPU"]
  
[specify] "LLM 서빙용이요"
  → keywords: ["LLM", "서빙", "인프라"]
```

**로그 예시:**
```
[DEBUG] 하이브리드 검색: ['챗봇', '서버']
[DEBUG] 벡터 검색 결과: 8개
[DEBUG] 키워드 검색: ['챗봇', 'chatbot', '서버', 'server']
[DEBUG] 키워드 검색 결과: 12개
```

---

## v3.27 (2024-12-30)

### 기능: 하이브리드 검색 (벡터 + 키워드 + RRF)

**Before (키워드 검색만):**
```
"엣지 AI 사례" 
    ↓
CONTAINS "엣지 AI 사례" → 매칭 안 됨
CONTAINS "AI 사례" → Dataiku 매칭됨 (잘못된 결과!)
```

**After (하이브리드 검색):**
```
"엣지 AI 사례"
    ↓
┌─────────────────────────────────────┐
│ 1️⃣ 벡터 검색 (의미 기반)              │
│   - 임베딩 유사도 계산                 │
│   - "edge computing" 관련 솔루션 찾음 │
├─────────────────────────────────────┤
│ 2️⃣ 키워드 검색 (정확한 매칭)          │
│   - "엣지", "edge" 분리 검색          │
│   - Vercel Edge, AWS Lambda@Edge    │
├─────────────────────────────────────┤
│ 3️⃣ RRF (Reciprocal Rank Fusion)     │
│   - 두 결과 병합                      │
│   - 최종 랭킹 결정                    │
└─────────────────────────────────────┘
```

**RRF 알고리즘:**
```
score = Σ 1/(k + rank)
- k=60 (표준 상수)
- 벡터와 키워드 둘 다 매칭되면 점수 높음
```

**로그 예시:**
```
[DEBUG] 하이브리드 검색: '엣지 AI 사례'
[DEBUG] 벡터 검색 결과: 5개
[DEBUG] 키워드 검색: ['엣지', 'edge']
[DEBUG] 키워드 검색 결과: 7개
[DEBUG]   - Vercel Edge Functions (score: 0.032)
[DEBUG]   - AWS Lambda@Edge (score: 0.031)
[DEBUG]   - 세렌스AI CaLLM Edge (score: 0.030)
```

**사전 조건:**
- 솔루션에 `description_embedding` 필드 필요
- 벡터 인덱스 생성 필요 (`solution_embedding_index`)
- 임베딩 없으면 키워드 검색만 사용 (폴백)

---

## v3.25 (2024-12-30)

### 기능: 일반화된 모호함 판단 + solution_keyword 슬롯 + DB 쿼리 수정

#### 1. solution_keyword 슬롯 추가
**목적:** DB 검색 가능한 키워드를 명시적으로 수집

```
"AI 인프라 사야해요" (모호함)
    ↓
solution_keyword = ❌ 없음
    ↓
AI: "어떤 용도의 인프라가 필요하세요?
     학습용인가요, 추론/서빙용인가요?"
    ↓
"추론용이요"
    ↓
solution_keyword = "LLM추론엔진" ✅
    ↓
DB 검색 가능!
```

#### 2. 일반화된 모호함 판단
**Before (하드코딩):**
```
"AI 인프라" → [Hardware, Infrastructure] 중 선택
"의료 AI" → ??? (정의 안 됨!)
```

**After (일반화된 원칙):**
```
LLM이 스스로 판단:
"이 요청으로 2개 이상 다른 솔루션이 나올 수 있는가?"
→ Yes → 모호함! 가능한 용도들 나열 후 질문
→ No → 구체적! 바로 검색
```

#### 3. hardware_info 쿼리 수정 (v1.3)
**문제:** 
- Hardware 레이어에 5개만 있음
- GPU 관련 솔루션이 Infrastructure, Platform 등에 분산
- `keyword` 파라미터가 비어있어 검색 실패

**해결:**
```cypher
-- Before: Hardware 레이어만 + 이름만 검색
MATCH (s:Solution)-[:IN_LAYER]->(l:TechLayer {name: "Hardware"})
WHERE toLower(s.name) CONTAINS toLower($keyword)

-- After: 전체 레이어 + 이름/설명 검색
MATCH (s:Solution)
WHERE toLower(s.name) CONTAINS toLower($keyword)
   OR toLower(s.description) CONTAINS toLower($keyword)
OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
```

---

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