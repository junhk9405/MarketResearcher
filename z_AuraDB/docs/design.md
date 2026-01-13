# AI Solution Advisor - Neo4j 온톨로지 설계서 v1.2

## 1. 개요

AI Solution Advisor 챗봇의 지식그래프 데이터베이스 설계 문서입니다.
- **DB 타입**: Neo4j (Graph Database)
- **기술분류 체계**: MAD Landscape 기준
- **목적**: 사용자 요구사항 기반 IT/AI 솔루션 추천

### 변경 이력
| 버전 | 날짜 | 변경 내용 |
|------|------|----------|
| v1.0 | 2024-12-24 | 초안 작성 |
| v1.1 | 2024-12-24 | TechLayer 추가, LLM 연동 방식 추가 |
| v1.2 | 2024-12-24 | **FunctionalRole 추가** (비슷한 제품군 비교 기능) |

---

## 2. 온톨로지 구조 (Graph Schema)

### 2.1 노드 (Nodes) 정의 - 8개

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           NODE TYPES (8개)                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   [TechCategory]        기술 대분류 (MAD Landscape)                         │
│         │                                                                   │
│         ▼                                                                   │
│   [TechSubCategory]     기술 소분류                                         │
│         │                                                                   │
│         ▼                                                                   │
│   [Solution] ◄───────── [Company]        솔루션 ◄── 기업(제공사)            │
│       │ │                                                                   │
│       │ ├──────────────▶ [TechLayer]     기술 계층 (HW/Infra/Platform/App)  │
│       │ │                                                                   │
│       │ └──────────────▶ [FunctionalRole] ⭐ 기능적 역할 (신규)             │
│       │                                                                     │
│       ▼                                                                     │
│   [Industry]            추천 산업군                                         │
│       │                                                                     │
│       ▼                                                                     │
│   [CustomerReference]   도입 고객사례                                       │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### 2.2 TechSubCategory vs FunctionalRole 차이

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    두 개념의 차이점                                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   TechSubCategory (기술 소분류)          FunctionalRole (기능적 역할)        │
│   ─────────────────────────────          ──────────────────────────         │
│   "어떤 기술 영역인가?"                  "실제로 무엇을 하는가?"              │
│   분류학적 관점 (MAD Landscape)          기능적 관점 (실무적)                │
│                                                                             │
│   예시:                                  예시:                               │
│   - LLM/GenAI                           - LLM추론엔진                        │
│   - Container                           - 오케스트레이션                      │
│   - Observability                       - 모니터링                           │
│                                                                             │
│   [vLLM]                                                                    │
│     ├── BELONGS_TO ──▶ [LLM/GenAI]      (기술 영역)                         │
│     └── HAS_ROLE ────▶ [LLM추론엔진]    (하는 일)                           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**활용 예시:**
- "LLM 관련 솔루션 보여줘" → TechSubCategory로 검색
- "vLLM이랑 비슷한 거 뭐 있어?" → FunctionalRole로 검색

---

### 2.3 관계 (Relationships) 정의 - 10개

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         RELATIONSHIPS (10개)                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   TechCategory ──[HAS_SUBCATEGORY]──▶ TechSubCategory                      │
│                                                                             │
│   TechSubCategory ◀──[BELONGS_TO]── Solution                               │
│                                                                             │
│   Company ──[PROVIDES]──▶ Solution                                         │
│                                                                             │
│   Solution ──[IN_LAYER]──▶ TechLayer                                       │
│                                                                             │
│   Solution ──[HAS_ROLE]──▶ FunctionalRole            ⭐ 신규                │
│                                                                             │
│   Solution ──[RECOMMENDED_FOR]──▶ Industry                                 │
│                                                                             │
│   Solution ──[COMPETES_WITH]──▶ Solution        (경쟁 솔루션)              │
│                                                                             │
│   Solution ──[COMPLEMENTS]──▶ Solution          (보완 솔루션/스택)         │
│                                                                             │
│   CustomerReference ──[IMPLEMENTED]──▶ Solution  (도입 사례)               │
│                                                                             │
│   CustomerReference ──[IN_INDUSTRY]──▶ Industry  (고객사 산업군)           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### 2.4 시각적 온톨로지 다이어그램

```
                    ┌──────────────────┐
                    │  TechCategory    │
                    │  (기술 대분류)    │
                    └────────┬─────────┘
                             │ HAS_SUBCATEGORY
                             ▼
                    ┌──────────────────┐
                    │ TechSubCategory  │
                    │  (기술 소분류)    │
                    └────────┬─────────┘
                             │ BELONGS_TO
                             │
┌──────────────┐             ▼                        ┌──────────────┐
│   Company    │ ─PROVIDES─▶ ┌────────────┐ ─IN_LAYER─▶│  TechLayer   │
│   (기업)     │             │  Solution  │           │  (기술계층)   │
└──────────────┘             │  (솔루션)   │           └──────────────┘
                             └──────┬─────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         │                          │                          │
         ▼                          ▼                          ▼
   ┌───────────┐             ┌─────────────┐            ┌───────────┐
   │HAS_ROLE   │             │COMPETES_WITH│            │COMPLEMENTS│
   │    ▼      │             │RECOMMENDED  │            │           │
   │┌─────────┐│             │    FOR      │            │           │
   ││Functional││             └─────────────┘            └───────────┘
   ││  Role   ││
   │└─────────┘│
   └───────────┘
        ⭐ 신규: 비슷한 제품군 검색 가능
```

---

## 3. 노드별 속성 (Properties) 상세

### 3.1 TechCategory (기술 대분류)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "cat_ai_ml" |
| name | String | ✅ | 카테고리명 | "AI/ML" |
| name_ko | String | ✅ | 한글명 | "인공지능/머신러닝" |
| description | String | | 설명 | "인공지능 및 머신러닝 관련 기술" |

---

### 3.2 TechSubCategory (기술 소분류)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "subcat_llm" |
| name | String | ✅ | 서브카테고리명 | "LLM/GenAI" |
| name_ko | String | ✅ | 한글명 | "LLM/생성형AI" |
| description | String | | 설명 | "대규모 언어모델 및 생성형 AI" |

---

### 3.3 TechLayer (기술 계층)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "layer_hardware" |
| name | String | ✅ | 계층명 | "Hardware" |
| name_ko | String | ✅ | 한글명 | "하드웨어" |
| order | Integer | ✅ | 계층 순서 (낮을수록 기반) | 1 |
| description | String | | 설명 | "물리적 서버, GPU, 스토리지 등" |

**기본 TechLayer 값:**
| order | name | name_ko | 예시 |
|-------|------|---------|------|
| 1 | Hardware | 하드웨어 | 서버, GPU, 스토리지 |
| 2 | Infrastructure | 인프라 | OS, 가상화, 컨테이너 |
| 3 | Platform | 플랫폼 | DB, 미들웨어, 오케스트레이션 |
| 4 | Application | 애플리케이션 | LLM, BI, 분석툴 |

---

### 3.4 FunctionalRole (기능적 역할) ⭐ 신규

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "role_llm_inference" |
| name | String | ✅ | 역할명 | "LLM추론엔진" |
| name_ko | String | ✅ | 한글명 | "LLM 추론 엔진" |
| description | String | | 설명 | "LLM 모델 추론/서빙 담당" |

**기본 FunctionalRole 값:**
| name | name_ko | 설명 | 예시 솔루션 |
|------|---------|------|-------------|
| LLM추론엔진 | LLM 추론 엔진 | LLM 모델 추론/서빙 | vLLM, TGI, Triton |
| 오케스트레이션 | 오케스트레이션 | 컨테이너/서비스 관리 | Kubernetes, Docker Swarm |
| 모니터링 | 모니터링 | 시스템/앱 모니터링 | Prometheus, Datadog |
| AI서버 | AI 서버 | AI 워크로드용 서버 | DGX, PowerEdge |
| 운영체제 | 운영 체제 | 서버 OS | Ubuntu, RHEL |
| 벡터DB | 벡터 데이터베이스 | 벡터 임베딩 저장/검색 | Pinecone, Milvus |
| LLM학습 | LLM 학습 프레임워크 | 모델 학습/파인튜닝 | DeepSpeed, Megatron |

---

### 3.5 Company (기업)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "comp_nvidia" |
| name | String | ✅ | 기업명 | "NVIDIA" |
| headquarters | String | | 본사 위치 | "Santa Clara, USA" |
| founded_year | Integer | | 설립연도 | 2013 |
| company_size | String | | 기업규모 | "Enterprise" / "Startup" / "SMB" |
| has_korea_office | Boolean | | 한국지사 유무 | true |
| website | String | | 공식 웹사이트 | "https://nvidia.com" |
| description | String | | 기업 설명 | "GPU 및 AI 컴퓨팅 기업" |

---

### 3.6 Solution (솔루션) ⭐ 핵심 노드

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| **기본 정보** |
| id | String | ✅ | 고유 식별자 | "sol_vllm" |
| name | String | ✅ | 솔루션명 | "vLLM" |
| description | String | ✅ | 솔루션 설명 | "고성능 LLM 추론 서빙 엔진" |
| **기능 관련** |
| features | List<String> | | 주요 기능 태그 | ["LLM서빙", "고속추론", "PagedAttention"] |
| deployment_type | List<String> | ✅ | 도입 형태 | ["SaaS", "On-premise", "Hybrid"] |
| **라이선스** |
| license_type | String | ✅ | 라이선스 유형 | "오픈소스" / "상용" / "프리미엄" |
| **도입 관련** |
| pricing_model | String | | 과금 방식 | "무료" / "사용량기반" / "구독형" / "라이선스" |
| price_range_monthly | String | | 월 비용 범위 | "무료" / "100만원~500만원" |
| price_range_annual | String | | 연 비용 범위 | "무료" / "1,000만원~5,000만원" |
| implementation_period | String | | 도입 기간 | "1주 이내" / "1~3개월" |
| min_users | Integer | | 최소 사용자 수 | 1 |
| **기술 지원** |
| support_level | String | | 기술지원 수준 | "커뮤니티" / "비즈니스시간" / "24/7" |
| support_korean | Boolean | | 한국어 지원 | false |
| has_api | Boolean | | API 제공 여부 | true |
| **적합성** |
| target_company_size | List<String> | | 추천 기업규모 | ["SMB", "Enterprise"] |
| required_tech_stack | List<String> | | 필요 기술스택 | ["Python", "CUDA"] |
| integration_systems | List<String> | | 연동가능 시스템 | ["Kubernetes", "Docker"] |
| **인증/보안** |
| certifications | List<String> | | 보안 인증 | ["SOC2", "ISO27001"] |

---

### 3.7 Industry (산업군)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "ind_finance" |
| name | String | ✅ | 산업군명 | "Finance" |
| name_ko | String | ✅ | 한글명 | "금융" |
| description | String | | 설명 | "은행, 보험, 증권 등 금융 산업" |

---

### 3.8 CustomerReference (고객 레퍼런스)

| 속성명 | 타입 | 필수 | 설명 | 예시 |
|--------|------|------|------|------|
| id | String | ✅ | 고유 식별자 | "ref_samsung_vllm" |
| customer_name | String | ✅ | 고객사명 | "삼성전자" |
| customer_size | String | | 고객사 규모 | "Enterprise" |
| implementation_year | Integer | | 도입연도 | 2024 |
| use_case | String | | 활용 사례 | "사내 LLM 서비스 구축" |
| results | String | | 도입 성과 | "추론 속도 3배 향상" |
| is_public | Boolean | | 공개 가능 여부 | true |

---

## 4. 관계별 속성

### 4.1 HAS_ROLE (역할 관계) ⭐ 신규

| 속성명 | 타입 | 설명 |
|--------|------|------|
| is_primary | Boolean | 주요 역할 여부 (복수 역할 가능시) |

### 4.2 COMPETES_WITH (경쟁 관계)

| 속성명 | 타입 | 설명 |
|--------|------|------|
| competition_level | String | "직접경쟁" / "간접경쟁" |
| comparison_note | String | 비교 참고사항 |

### 4.3 COMPLEMENTS (보완 관계)

| 속성명 | 타입 | 설명 | 예시 |
|--------|------|------|------|
| integration_type | String | 연동 방식 | "Native" / "API" / "Manual" |
| stack_direction | String | 스택 방향 | "upstream" / "downstream" / "parallel" |
| use_case | String | 연동 활용 사례 | "LLM 서빙 인프라 구성시" |
| compatibility_score | Float | 호환성 점수 (0~1) | 0.95 |

### 4.4 IMPLEMENTED (도입 관계)

| 속성명 | 타입 | 설명 |
|--------|------|------|
| implementation_year | Integer | 도입연도 |
| scale | String | 도입 규모 ("PoC" / "부서" / "전사") |

### 4.5 IN_LAYER (계층 소속)

| 속성명 | 타입 | 설명 |
|--------|------|------|
| is_primary | Boolean | 주요 계층 여부 (복수 계층 가능시) |

---

## 5. 주요 쿼리 패턴

### 5.1 비슷한 솔루션 찾기 ⭐ 신규

```cypher
// "vLLM이랑 비슷한 거 뭐 있어?"
MATCH (s:Solution {name: "vLLM"})-[:HAS_ROLE]->(r:FunctionalRole)
MATCH (similar:Solution)-[:HAS_ROLE]->(r)
WHERE similar.name <> "vLLM"
OPTIONAL MATCH (c:Company)-[:PROVIDES]->(similar)
RETURN similar.name AS solution,
       similar.description AS description,
       similar.license_type AS license,
       similar.price_range_monthly AS price,
       c.name AS vendor,
       r.name AS role
```

### 5.2 특정 역할 + 계층 필터링

```cypher
// "인프라 계층 모니터링 솔루션"
MATCH (s:Solution)-[:HAS_ROLE]->(r:FunctionalRole {name: "모니터링"})
MATCH (s)-[:IN_LAYER]->(l:TechLayer {name: "Infrastructure"})
RETURN s.name, s.description, s.license_type
```

### 5.3 오픈소스만 필터링

```cypher
// "오픈소스 LLM 추론엔진"
MATCH (s:Solution)-[:HAS_ROLE]->(r:FunctionalRole {name: "LLM추론엔진"})
WHERE s.license_type = "오픈소스"
RETURN s.name, s.description, s.price_range_monthly
```

### 5.4 스택 추천

```cypher
// vLLM 스택 (하위 계층들)
MATCH path = (app:Solution {name: "vLLM"})-[:COMPLEMENTS*1..3]->(lower:Solution)
MATCH (lower)-[:IN_LAYER]->(layer:TechLayer)
OPTIONAL MATCH (comp:Company)-[:PROVIDES]->(lower)
RETURN lower.name AS solution,
       layer.name_ko AS layer,
       comp.name AS vendor
ORDER BY layer.order DESC
```

### 5.5 경쟁 솔루션 비교

```cypher
// Ubuntu 경쟁제품
MATCH (s1:Solution {name: "Ubuntu Server 22.04 LTS"})-[r:COMPETES_WITH]-(s2:Solution)
RETURN s1.name, s2.name, 
       s1.license_type, s2.license_type,
       s1.price_range_monthly, s2.price_range_monthly
```

---

## 6. LLM 에이전트 연동 흐름

### 6.1 쿼리 의도별 처리

| 사용자 질문 | 의도 | 쿼리 패턴 |
|-------------|------|----------|
| "vLLM 알려줘" | 단일 조회 | 이름으로 검색 |
| "vLLM이랑 비슷한 거?" | 유사 제품 | FunctionalRole로 검색 |
| "LLM 추론엔진 비교해줘" | 역할 기반 | FunctionalRole 직접 검색 |
| "인프라 모니터링 뭐 있어?" | 역할+계층 | FunctionalRole + TechLayer |
| "오픈소스만 보여줘" | 필터링 | license_type 조건 추가 |
| "vLLM 스택 추천" | 스택 | COMPLEMENTS 탐색 |

### 6.2 데이터 흐름

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        사용자 질문 처리 흐름                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   사용자: "vLLM이랑 비슷한 오픈소스 추론엔진 뭐 있어?"                       │
│      │                                                                      │
│      ▼                                                                      │
│   ┌──────────────────┐                                                      │
│   │  AI Agent (LLM)  │  의도 파악:                                          │
│   │                  │  - 기준 솔루션: vLLM                                  │
│   │                  │  - 찾기: 유사 제품                                    │
│   │                  │  - 필터: 오픈소스                                     │
│   └────────┬─────────┘                                                      │
│            │                                                                │
│            │ Cypher 쿼리:                                                   │
│            │ MATCH (s {name:"vLLM"})-[:HAS_ROLE]->(r)                       │
│            │ MATCH (similar)-[:HAS_ROLE]->(r)                               │
│            │ WHERE similar.license_type = "오픈소스"                        │
│            ▼                                                                │
│   ┌──────────────────┐                                                      │
│   │    Neo4j DB      │  결과: TGI, Triton 등                                │
│   └────────┬─────────┘                                                      │
│            │                                                                │
│            │ JSON 결과                                                      │
│            ▼                                                                │
│   ┌──────────────────┐                                                      │
│   │  AI Agent (LLM)  │  자연어 답변 생성                                    │
│   └────────┬─────────┘                                                      │
│            │                                                                │
│            ▼                                                                │
│   "vLLM과 비슷한 오픈소스 추론엔진으로는 TGI, Triton이 있어요..."           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. 데이터 수집 계획

### 7.1 수집 순서

```
1. TechCategory, TechSubCategory (MAD Landscape 기준)
2. TechLayer (4개 고정)
3. FunctionalRole (역할 정의)
4. Company (기업)
5. Solution (솔루션 + 속성)
6. 관계 연결 (BELONGS_TO, IN_LAYER, HAS_ROLE, PROVIDES)
7. 경쟁/보완 관계 (COMPETES_WITH, COMPLEMENTS)
8. Industry, CustomerReference
```

### 7.2 예상 데이터 규모

| 노드 타입 | 예상 수량 |
|-----------|----------|
| TechCategory | ~15개 |
| TechSubCategory | ~60개 |
| TechLayer | 4개 |
| FunctionalRole | ~20개 |
| Company | ~200개 |
| Solution | ~300개 |
| Industry | ~15개 |
| CustomerReference | ~500개 |
| **총합** | **~1,120개** |

---

## 8. 파일 명명 규칙

| 파일 종류 | 명명 규칙 | 예시 |
|-----------|----------|------|
| 온톨로지 설계 | `ontology_design_v{버전}.md` | `ontology_design_v1.2.md` |
| 데이터 스키마 | `schema_{영역}.json` | `schema_solution.json` |
| 수집 데이터 | `data_{노드타입}_{날짜}.json` | `data_solutions_20241224.json` |
| Import 스크립트 | `import_{노드타입}.py` | `import_solutions.py` |
| 쿼리 템플릿 | `queries_{기능}.cypher` | `queries_similar_solutions.cypher` |

---


