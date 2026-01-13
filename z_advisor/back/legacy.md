# AI Solution Advisor - 프로젝트 레거시 문서

> **Version**: 3.32  
> **Last Updated**: 2024-12-30  
> **작성 목적**: 대화 내용이 날아가더라도 작업 연속성 유지를 위한 백업 문서

---

## 📋 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [핵심 목표 및 설계 원칙](#2-핵심-목표-및-설계-원칙)
3. [버전 히스토리](#3-버전-히스토리)
4. [현재 아키텍처 (v3.32)](#4-현재-아키텍처-v332)
5. [핵심 기능 상세](#5-핵심-기능-상세)
6. [주요 문제 해결 기록](#6-주요-문제-해결-기록)
7. [현재 상태 및 알려진 이슈](#7-현재-상태-및-알려진-이슈)
8. [파일 구조](#8-파일-구조)
9. [환경 설정](#9-환경-설정)
10. [트랜스크립트 참조](#10-트랜스크립트-참조)

---

## 1. 프로젝트 개요

### 1.1 프로젝트 목적

B2B 고객의 IT/AI 솔루션 니즈를 대화형으로 파악하고, 최적의 솔루션을 추천하는 **AI 컨설턴트 챗봇**.

### 1.2 사용자 시나리오

```
사용자: "사내 챗봇 도입하려고요"
    ↓
AI: 목적, 현황, 예산 등 자연스러운 대화로 파악
    ↓
AI: Neo4j DB에서 관련 솔루션 검색
    ↓
AI: 부족하면 Perplexity 웹 검색으로 보완
    ↓
AI: Top 3 솔루션 추천 + 비교 분석
```

### 1.3 핵심 차별점

- **Search-First 원칙**: 질문하기 전에 먼저 DB에서 검색
- **Dual/Triple LLM 구조**: Router(빠름) + Main(상세) + Summary(추천)
- **하이브리드 검색**: 벡터 + 키워드 + 관계 기반 검색
- **Perplexity 폴백**: DB 결과 불충분 시 웹 검색으로 보완

---

## 2. 핵심 목표 및 설계 원칙

### 2.1 사용자 경험 목표

| 목표 | 설명 |
|------|------|
| **IT 컨설턴트처럼** | 단순 Q&A가 아닌, 깊이 있는 니즈 파악 |
| **자연스러운 대화** | 폼 작성이 아닌 대화로 정보 수집 |
| **빠른 응답** | Router LLM 분리로 의도 분류 속도 개선 |
| **정확한 추천** | DB + 웹 검색 하이브리드로 풍부한 정보 |

### 2.2 설계 원칙

```
1️⃣ Search-First (검색 먼저!)
   - 모호해 보여도 일단 DB 검색
   - LLM이 결과 분석해서 적절히 응답
   - 정말 부족하면 Perplexity 폴백

2️⃣ 슬롯은 "검색 + 응답 생성" 참고용
   - 슬롯 채우기가 목표가 아님
   - 슬롯 정보로 더 좋은 검색/응답 생성

3️⃣ 단순화 우선
   - 쿼리 타입: search_solutions 중심 (99%)
   - 복잡한 관계 쿼리 → 하이브리드 검색으로 대체

4️⃣ LLM 역할 분리
   - Router: 의도 분류 (빠름, reasoning_effort: low)
   - Main: 대화 생성 (상세, reasoning_effort: low)
   - Summary: 추천 (깊이, reasoning_effort: medium)
```

---

## 3. 버전 히스토리

### Phase 1: 초기 설계 (v1.x ~ v2.6)

| 버전 | 날짜 | 주요 변경 |
|------|------|----------|
| v1.0 | 12/24 | 초기 UI 시안, 슬롯 필링 설계 |
| v2.0 | 12/24 | LangGraph 스타일 에이전트 구조 |
| v2.1 | 12/24 | 도구 기반 반복 루프 구조 |
| v2.2 | 12/24 | 하이브리드 UI (선택형 → 대화형) |
| v2.3 | 12/24 | 컨설턴트 수준 질문 확장 |
| v2.4~2.6 | 12/24 | LLM 중심 동적 구조, SSL 우회, 스피너 |

### Phase 2: Intent Router 도입 (v2.7 ~ v3.10)

| 버전 | 날짜 | 주요 변경 |
|------|------|----------|
| v2.7 | 12/29 | GPT-5 호환, temperature 미지원 대응 |
| v2.8 | 12/29 | Intent Router + Perplexity 통합 |
| **v3.0** | 12/29 | **Intent Router 구조 완성** |
| v3.1 | 12/29 | 선택지 버튼 동작 수정 |
| v3.3 | 12/29 | Neo4j AuraDB 연동 |
| v3.5 | 12/29 | 슬롯 추론 로직 개선, 짧은 응답 처리 |
| v3.6 | 12/29 | FunctionalRole 노드, Perplexity 모델 수정 |
| v3.8 | 12/29 | Router/Main LLM 분리, 대화 탈선 방지 |
| v3.10 | 12/29 | Neo4j+Perplexity 하이브리드 추천 |

### Phase 3: 검색 고도화 (v3.11 ~ v3.32)

| 버전 | 날짜 | 주요 변경 |
|------|------|----------|
| v3.11~3.13 | 12/30 | 대화 톤 개선, CSS, Triple LLM |
| v3.14~3.16 | 12/30 | DB 우선 검색, RECOMMENDATION 리셋 |
| v3.17~3.19 | 12/30 | DB 결과 LLM 판단 + Perplexity 폴백 |
| v3.20~3.21 | 12/30 | 불확실성 감지, 구체성 판단 |
| v3.23 | 12/30 | **Search-First 원칙 도입** |
| v3.24~3.25 | 12/30 | solution_keyword 슬롯, 일반화된 모호함 판단 |
| v3.26 | 12/30 | hardware_info 레이어 제한 제거 |
| **v3.27** | 12/30 | **하이브리드 검색 (벡터 + 키워드 + RRF)** |
| v3.28 | 12/30 | 복수 키워드 + context_type (continue/switch/specify) |
| v3.29 | 12/30 | LLM 기반 관련성 판단 (score + 의도) |
| v3.30 | 12/30 | similar_solutions 폴백 로직 |
| v3.31 | 12/30 | **DB 쿼리 단순화 (search_solutions 중심)** |
| **v3.32** | 12/30 | **관계 기반 검색 추가 (COMPATIBLE_WITH, SIMILAR_TO)** |

---

## 4. 현재 아키텍처 (v3.32)

### 4.1 전체 흐름

```
사용자 입력
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  Intent Router (Router LLM - gpt-5-nano)                    │
│  ├── 의도 분류: slot_filling / web_search / comparison /    │
│  │             recommendation / general_qa                  │
│  ├── context_type: continue / switch / specify / simple     │
│  ├── keywords: ["키워드1", "키워드2"]                        │
│  └── db_query_type: search_solutions (99%) / solution_info  │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  DB Lookup Node                                             │
│  ├── 1️⃣ 하이브리드 검색 (search_solutions)                 │
│  │     ├── 벡터 검색 (OpenAI embedding)                     │
│  │     ├── 키워드 검색 (텍스트 매칭)                        │
│  │     ├── 관계 검색 (COMPATIBLE_WITH, SIMILAR_TO)          │
│  │     └── RRF 병합 (관계 기반 1.5배 가중치)                │
│  ├── 2️⃣ LLM 관련성 판단 (사용자 의도에 맞는가?)            │
│  └── 3️⃣ 불충분 시 → Perplexity 폴백                        │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  Response Node (Main LLM - gpt-5-mini)                      │
│  ├── slot_filling_node: 대화 생성                           │
│  ├── web_search_node: Perplexity 결과 정리                  │
│  ├── recommendation_node: Top 3 추천 (Summary LLM - gpt-5)  │
│  └── general_qa_node: 일반 대화                             │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
Streamlit UI 렌더링
```

### 4.2 Triple LLM 구조

| LLM | 모델 | 역할 | reasoning_effort |
|-----|------|------|-----------------|
| **Router** | gpt-5-nano | 의도 분류, 빠른 판단 | low |
| **Main** | gpt-5-mini | 대화 생성, 슬롯 필링 | low |
| **Summary** | gpt-5 | 추천 생성, 요약 | medium |

### 4.3 하이브리드 검색 (v3.27+)

```
search_solutions("LLM 추론")
    │
    ├── 1️⃣ 벡터 검색 (의미 기반)
    │     └── OpenAI text-embedding-3-large
    │     └── 코사인 유사도 > 0.3
    │
    ├── 2️⃣ 키워드 검색 (텍스트 매칭)
    │     └── Solution.name CONTAINS "LLM"
    │     └── Solution.description CONTAINS "추론"
    │
    ├── 3️⃣ 관계 검색 (v3.32 추가!)
    │     └── Hardware ←[COMPATIBLE_WITH]─ Solution
    │     └── Solution ─[SIMILAR_TO]─ Solution
    │     └── Solution ─[COMPETES_WITH]─ Solution
    │
    └── 4️⃣ RRF 병합
          └── score = Σ 1/(60 + rank)
          └── 관계 기반: 1.5배 가중치
```

### 4.4 DB 쿼리 단순화 (v3.31+)

```
[Before - 복잡함]
similar_solutions → 관계 기반 (실패 확률 높음)
competitors → 관계 기반
solutions_by_role → 정확한 Role 이름 필요
stack_recommendation → 관계 기반

[After - 단순함]
🎯 3가지만!

1. search_solutions (99%) → 하이브리드 검색 → LLM이 분석/비교
2. solution_info → 특정 솔루션 상세 ("vLLM 알려줘")
3. hardware_info → 하드웨어 가격 ("A100 가격")

나머지 쿼리 타입 → 자동으로 search_solutions로 폴백!
```

---

## 5. 핵심 기능 상세

### 5.1 Intent Router

**위치**: `src/prompts/intent_router.py`

**의도 분류**:
- `slot_filling`: 솔루션 탐색 대화 (기본)
- `web_search`: Perplexity 검색 필요
- `comparison`: 솔루션 비교 (→ Perplexity 호출)
- `recommendation`: 추천 요청
- `general_qa`: 일반 대화

**context_type (v3.28+)**:
| 타입 | 설명 | keywords 처리 |
|------|------|--------------|
| `continue` | 맥락 유지 + 새 키워드 | 이전 + 현재 조합 |
| `switch` | 완전히 새로운 주제 | 현재만 |
| `specify` | 이전 요청 구체화 | 이전 + 구체화 |
| `simple_response` | 단순 응답 ("네", "좋아요") | 검색 불필요 |

### 5.2 Neo4j 연동

**위치**: `src/db/neo4j_client.py`

**주요 함수**:
```python
# 하이브리드 검색 (메인!)
hybrid_search(query, keywords, limit) → DBQueryResult

# 특정 솔루션 상세
get_solution_by_name(name) → DBQueryResult

# 하드웨어 정보
get_hardware_info(name) → DBQueryResult

# 통합 실행 (쿼리 타입별 분기)
execute_query(query_type, params) → DBQueryResult
```

**DB 스키마**:
```
(:Solution) -[:IN_LAYER]-> (:TechLayer)
(:Company) -[:PROVIDES]-> (:Solution)
(:Solution) -[:HAS_ROLE]-> (:FunctionalRole)
(:Solution) -[:COMPATIBLE_WITH]-> (:Hardware)  # 아직 미구현
(:Solution) -[:SIMILAR_TO]-> (:Solution)       # 아직 미구현
(:Solution) -[:COMPETES_WITH]-> (:Solution)    # 아직 미구현
```

### 5.3 Perplexity 웹 검색

**위치**: `src/llm/perplexity.py`

**사용 시점**:
1. DB 결과가 불충분할 때 (LLM 판단)
2. `web_search` 의도일 때
3. `comparison` 의도일 때 (무조건)
4. 최신 정보가 필요할 때

### 5.4 슬롯 시스템

**필수 슬롯**:
- `category`: 기술 대분류
- `subcategory`: 기술 소분류
- `purpose`: 도입 목적
- `budget_range`: 예산 범위

**참고 슬롯**:
- `solution_keyword`: DB 검색용 키워드 (v3.24+)
- `current_situation`: 현재 상황
- `timeline`: 도입 시기
- `scale`: 규모
- `constraints`: 제약사항

**중요**: 슬롯은 "검색 + 응답 생성" 참고용이지, 채우는 것이 목표가 아님!

---

## 6. 주요 문제 해결 기록

### 6.1 "검색 없이 질문만 하는" 문제 (v3.23)

**문제**: AI가 모호하다고 판단하면 DB 검색 안 하고 질문만 함
```
사용자: "사내 챗봇 도입하려고요"
AI: "어떤 목적으로 도입하시려고요?" ← DB 검색 안 함!
```

**해결**: Search-First 원칙
```
1. 모호해 보여도 일단 DB 검색!
2. LLM이 결과 분석해서 적절히 응답
3. "챗봇" 키워드로 검색 → 관련 솔루션 찾음 → 맥락 있는 질문
```

### 6.2 이전 키워드에 고정되는 문제 (v3.27.2)

**문제**:
```
[1턴] "사내 챗봇" → keyword: "챗봇" ✅
[2턴] "서버 증설" → keyword: "챗봇" ❌ (고정!)
```

**해결**: "현재 메시지 우선" 규칙
```
- 현재 메시지에 새 키워드 있으면 → 그걸 사용
- 단순 응답("네", "좋아요")이면 → 이전 키워드 유지
```

### 6.3 단일 키워드로 맥락 유지 불가 (v3.28)

**문제**:
```
"챗봇 도입하려고요" → ["챗봇"]
"챗봇에 서버 몇 개 필요해?" → ["챗봇"] ❌ (서버 무시!)
```

**해결**: context_type + 복수 키워드
```
[continue] "챗봇에 서버 몇 개 필요해?" 
  → keywords: ["챗봇", "서버"]  ✅
```

### 6.4 similar_solutions 오용 (v3.30~3.31)

**문제**:
```
사용자: "NPU vs GPU 뭐가 나아?"
→ similar_solutions + solution_name: "NPU vs GPU" ❌
   (NPU는 솔루션 이름이 아님!)
```

**해결**: 
1. 프롬프트에 명확한 가이드 추가
2. 코드에서 모든 쿼리를 search_solutions로 폴백

### 6.5 관계 데이터 활용 안 됨 (v3.32)

**문제**:
```
"A100" 검색 → Solution.description에서만 찾음
           → Hardware(A100)와 COMPATIBLE_WITH 관계 활용 안 함!
```

**해결**: hybrid_search에 관계 검색 추가
```python
# Hardware와 연결된 Solution
MATCH (h:Hardware)
WHERE h.name CONTAINS $keyword
MATCH (s:Solution)-[:COMPATIBLE_WITH]->(h)

# 비슷한/경쟁 솔루션
MATCH (s1:Solution)-[:SIMILAR_TO|COMPETES_WITH]-(s2:Solution)
```

---

## 7. 현재 상태 및 알려진 이슈

### 7.1 정상 작동하는 기능

- ✅ Intent Router (의도 분류)
- ✅ 하이브리드 검색 (벡터 + 키워드 + RRF)
- ✅ Perplexity 폴백
- ✅ LLM 관련성 판단
- ✅ 복수 키워드 + context_type
- ✅ Triple LLM 구조

### 7.2 알려진 이슈

| 이슈 | 상태 | 설명 |
|------|------|------|
| 관계 검색 warning | 정상 | DB에 Hardware, SIMILAR_TO 등 미구현 → warning 발생 (에러 아님) |
| COMPARISON → Perplexity 무조건 | 의도적 | 비교는 상세 정보 필요하다는 가정 |
| 선택지 UI 제거됨 | 의도적 | v3.10에서 대화형 우선으로 변경 |

### 7.3 향후 개선 가능 사항

1. **DB 스키마 확장**: Hardware, SIMILAR_TO, COMPETES_WITH 관계 추가
2. **COMPARISON 최적화**: DB 충분하면 Perplexity 호출 안 하기
3. **캐싱**: 임베딩 캐싱으로 API 비용 절감
4. **멀티 니즈**: 한 세션에서 여러 니즈 처리

---

## 8. 파일 구조

```
ai-solution-advisor/
│
├── src/
│   ├── app.py                    # Streamlit 메인 앱
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py           # 환경설정, 슬롯 정의
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   └── neo4j_client.py       # Neo4j 클라이언트 (하이브리드 검색)
│   │
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── client.py             # OpenAI LLM 클라이언트
│   │   └── perplexity.py         # Perplexity 웹 검색
│   │
│   ├── prompts/
│   │   ├── __init__.py
│   │   ├── intent_router.py      # 의도 분류 프롬프트 ⭐
│   │   ├── slot_extraction.py    # 슬롯 추출 프롬프트
│   │   ├── recommendation.py     # 추천 생성 프롬프트
│   │   ├── response_generation.py # 응답 생성 프롬프트
│   │   ├── router.py             # 라우터 프롬프트
│   │   └── system.py             # 시스템 프롬프트
│   │
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── agent.py              # LangGraph 에이전트
│   │   ├── nodes.py              # 노드 함수들 ⭐
│   │   ├── state.py              # GraphState 정의
│   │   └── tools.py              # 도구 정의
│   │
│   ├── data/
│   │   └── solutions.json        # 솔루션 샘플 데이터
│   │
│   └── requirements.txt
│
├── docs/
│   ├── architecture.md           # 아키텍처 문서
│   ├── Debug.md                  # 버전별 디버그 로그 ⭐
│   └── PROJECT_LEGACY.md         # 이 문서!
│
└── .env                          # 환경변수 (gitignore)
```

### 8.1 핵심 파일 설명

| 파일 | 설명 |
|------|------|
| `prompts/intent_router.py` | Intent Router 프롬프트. context_type, keywords, 예시 등 |
| `db/neo4j_client.py` | Neo4j 클라이언트. hybrid_search, execute_query 등 |
| `graph/nodes.py` | 모든 노드 함수. response_node, db_lookup_node 등 |
| `config/settings.py` | 설정 관리. 슬롯 정의, LLM 설정 등 |
| `docs/Debug.md` | 버전별 문제 해결 기록 |

---

## 9. 환경 설정

### 9.1 .env 파일

```env
# OpenAI (필수)
OPENAI_API_KEY=sk-...

# LLM 모델 (Triple LLM)
LLM_MAIN_MODEL=gpt-5-mini          # 대화 생성
LLM_ROUTER_MODEL=gpt-5-nano        # 의도 분류 (빠름)
LLM_SUMMARY_MODEL=gpt-5            # 추천 생성

# Perplexity (웹 검색)
PERPLEXITY_API_KEY=pplx-...
PERPLEXITY_MODEL=sonar

# Neo4j AuraDB
NEO4J_URI=neo4j+s://xxx.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=...
```

### 9.2 실행 방법

```bash
cd ai-solution-advisor/src
pip install -r requirements.txt
streamlit run app.py
```

### 9.3 SSL 인증서 문제 (회사 네트워크)

회사 프록시/방화벽으로 인한 SSL 오류 시:
```python
# neo4j_client.py에 이미 적용됨
ssl_verify=False
httpx.Client(verify=False)
urllib3.disable_warnings()
```

---

## 10. 트랜스크립트 참조

### 10.1 주요 트랜스크립트

| 파일명 | 내용 |
|--------|------|
| `2025-12-24-06-48-42-ai-solution-advisor-design.txt` | 초기 설계, UI 시안 |
| `2025-12-24-07-04-54-ai-advisor-langgraph-gpt5mini-rebuild.txt` | LangGraph 구조 전환 |
| `2025-12-29-01-12-47-v3-intent-router-ui-optimization.txt` | v3.0 Intent Router |
| `2025-12-29-02-01-10-neo4j-integration-v3.3.txt` | Neo4j 연동 |
| `2025-12-29-07-55-05-dual-llm-focus-mode-v3.8.txt` | Dual LLM 분리 |
| `2025-12-30-01-09-58-v3.11-v3.13-ux-improvements-triple-llm.txt` | Triple LLM |
| `2025-12-30-04-46-22-v3-23-search-first-prompt-adjustment.txt` | Search-First |
| `2025-12-30-06-10-25-v3-26-27-hybrid-search-implementation.txt` | 하이브리드 검색 |
| `2025-12-30-06-23-12-v3-27-29-hybrid-search-multi-keyword-relevance.txt` | 복수 키워드, LLM 판단 |

### 10.2 journal.txt

모든 세션의 요약이 기록됨:
```
/mnt/transcripts/journal.txt
```

---

## Appendix A: 의도별 처리 흐름

```
┌─────────────────────────────────────────────────────────────┐
│                     Intent Router                            │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
  ┌──────────┐         ┌──────────┐         ┌──────────┐
  │SLOT_FILL │         │WEB_SEARCH│         │COMPARISON│
  └────┬─────┘         └────┬─────┘         └────┬─────┘
       │                    │                    │
       ▼                    ▼                    ▼
  ┌──────────┐         ┌──────────┐         ┌──────────┐
  │DB Lookup │         │DB Lookup │         │DB Lookup │
  │+ LLM판단 │         │+ LLM판단 │         │+ LLM판단 │
  └────┬─────┘         └────┬─────┘         └────┬─────┘
       │                    │                    │
       │ 충분?              │ 충분?              │
       │                    │                    │
   ┌───┴───┐            ┌───┴───┐            ┌───┴───┐
   │       │            │       │            │       │
   ▼       ▼            ▼       ▼            ▼       ▼
┌────┐  ┌────┐      ┌────┐  ┌────┐      ┌────────────┐
│Slot│  │PPX │      │QA  │  │PPX │      │ Perplexity │
│Fill│  │폴백│      │Node│  │Node│      │ (무조건!)  │
└────┘  └────┘      └────┘  └────┘      └────────────┘
```

---

## Appendix B: 하이브리드 검색 점수 계산

```
RRF Score = Σ 1/(k + rank)

k = 60 (표준 상수)

예시:
- 벡터 검색 1위: 1/(60+1) = 0.0164
- 키워드 검색 3위: 1/(60+3) = 0.0159
- 관계 검색 2위: 1.5 × 1/(60+2) = 0.0242 (1.5배!)

최종 점수 = 0.0164 + 0.0159 + 0.0242 = 0.0565
```

---

## Appendix C: 주요 프롬프트 핵심

### Intent Router 핵심 규칙

```
1️⃣ Search-First!
   - 모호해 보여도 일단 검색
   - needs_db_lookup: true가 기본!

2️⃣ context_type 판단
   - continue: 맥락 유지 + 새 키워드
   - switch: 완전히 새로운 주제
   - specify: 이전 요청 구체화
   - simple_response: 단순 응답

3️⃣ keywords 배열
   - 1~3개 키워드
   - 현재 메시지 우선!

4️⃣ db_query_type
   - search_solutions (99%)
   - solution_info (특정 솔루션 상세만)
   - hardware_info (하드웨어 가격만)
```

---

*문서 끝 - 작업 연속성을 위해 주기적으로 업데이트 필요*