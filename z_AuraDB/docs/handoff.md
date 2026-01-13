# AI Solution Advisor - Neo4j 연동 핸드오프 문서 v1.2

## 📌 요약
AI Solution Advisor에 Neo4j 그래프 DB를 연결하기 위한 작업.
**v1.2에서 FunctionalRole 추가** → 비슷한 제품군 비교 기능 가능.

---

## ✅ 완료된 작업

| 단계 | 상태 | 내용 |
|------|------|------|
| 온톨로지 설계 | ✅ | 8개 노드, 10개 관계 (v1.2) |
| Neo4j AuraDB | ✅ | 클라우드 인스턴스 Running |
| 샘플 데이터 | ✅ | 5개 솔루션 + 관계 |
| Python 연동 | ✅ | 테스트 완료 |
| FunctionalRole | ⚠️ | **Cypher 실행 필요** (파일 제공) |

---

## 🔐 Neo4j 연결 정보

```python
URI = "neo4j+s://0c2a9963.databases.neo4j.io"
USERNAME = "neo4j"
PASSWORD = "bNHlTfS4pdGeFPVlQJy1lYVnE9TMybRvjkTdTdphbOs"
```

---

## 📊 온톨로지 구조 (v1.2)

### 노드 8개
```
TechCategory      (기술 대분류) - MAD Landscape 기준
TechSubCategory   (기술 소분류)
TechLayer         (기술 계층: Hardware/Infra/Platform/App)
FunctionalRole    (기능적 역할) ⭐ 신규
Company           (기업)
Solution          (솔루션) - 핵심
Industry          (산업군)
CustomerReference (고객 레퍼런스)
```

### 관계 10개
```
TechCategory -[HAS_SUBCATEGORY]-> TechSubCategory
Solution -[BELONGS_TO]-> TechSubCategory
Solution -[IN_LAYER]-> TechLayer
Solution -[HAS_ROLE]-> FunctionalRole          ⭐ 신규
Company -[PROVIDES]-> Solution
Solution -[RECOMMENDED_FOR]-> Industry
Solution -[COMPETES_WITH]-> Solution (경쟁)
Solution -[COMPLEMENTS]-> Solution (보완/스택)
CustomerReference -[IMPLEMENTED]-> Solution
CustomerReference -[IN_INDUSTRY]-> Industry
```

### TechSubCategory vs FunctionalRole 차이
| 구분 | TechSubCategory | FunctionalRole |
|------|-----------------|----------------|
| 의미 | "어떤 기술 영역?" | "실제로 뭘 해?" |
| 예시 | LLM/GenAI | LLM추론엔진 |
| 용도 | 기술 분류 검색 | **비슷한 제품 비교** |

---

## ⭐ 핵심 기능: 비슷한 솔루션 찾기

### 작동 방식
```
사용자: "vLLM이랑 비슷한 거 뭐 있어?"

1. vLLM의 FunctionalRole 찾기 → "LLM추론엔진"
2. 같은 Role 가진 다른 솔루션 찾기
3. 결과: TGI, Triton, TensorRT-LLM
```

### Cypher 쿼리
```cypher
MATCH (s:Solution {name: "vLLM"})-[:HAS_ROLE]->(r:FunctionalRole)
MATCH (similar:Solution)-[:HAS_ROLE]->(r)
WHERE similar.name <> "vLLM"
RETURN similar.name, similar.license_type, similar.price_range_monthly
```

### 필터링 조합
| 질문 | 쿼리 조합 |
|------|----------|
| "추론엔진 비교해줘" | Role: LLM추론엔진 |
| "인프라 모니터링 뭐 있어?" | Role: 모니터링 + Layer: Infrastructure |
| "오픈소스 추론엔진만" | Role: LLM추론엔진 + license: 오픈소스 |

---

## 🐍 Python 주요 메서드

```python
from neo4j_solution_advisor import SolutionAdvisorDB

db = SolutionAdvisorDB(URI, USERNAME, PASSWORD)

# 1. 비슷한 솔루션 찾기 ⭐
similar = db.get_similar_solutions("vLLM")
# → TGI, Triton, TensorRT-LLM

# 2. 역할 기반 검색 (필터 가능)
solutions = db.get_solutions_by_role(
    role_name="LLM추론엔진",
    layer_name="Application",      # 선택
    license_type="오픈소스"        # 선택
)

# 3. 스택 추천
stack = db.get_stack_recommendation("vLLM")
# → Kubernetes → Ubuntu → DGX

# 4. 경쟁 솔루션
competitors = db.get_competing_solutions("vLLM")
# → TGI, TensorRT-LLM

# 5. 키워드 검색
results = db.search_solutions("GPU")

db.close()
```

---

## 📁 제공 파일

| 파일 | 용도 | 실행 필요 |
|------|------|----------|
| `neo4j_ontology_design_v1.2.md` | 상세 설계서 | - |
| `cypher_add_functional_role.cypher` | FunctionalRole 데이터 추가 | ⚠️ **Neo4j에서 실행** |
| `neo4j_solution_advisor.py` | Python 연동 클래스 | 로컬에서 실행 |
| `neo4j_handoff_v1.2.md` | 이 문서 | - |

---

## ⚠️ 다음 작업 (에이전트 채팅방에서)

### 1) Cypher 실행 (먼저!)
`cypher_add_functional_role.cypher` 파일 내용을 Neo4j Browser에서 실행:
- Step 1: FunctionalRole 노드 생성 (7개)
- Step 2: 기존 솔루션에 HAS_ROLE 연결
- Step 3: license_type 속성 추가
- Step 4: TGI, Triton, TensorRT-LLM 추가
- Step 5: 경쟁 관계 추가

### 2) 에이전트 연결
- `neo4j_solution_advisor.py`를 에이전트에 통합
- 의도 파악 → 적절한 메서드 호출 → 답변 생성

### 3) 데이터 수집 (선택)
- Perplexity로 실제 솔루션 정보 수집
- 최소 20~30개 솔루션 권장

---

## 🔄 에이전트 쿼리 흐름

```
┌─────────────────────────────────────────────────────────────────┐
│ 사용자: "vLLM이랑 비슷한 오픈소스 추론엔진 뭐 있어?"            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [AI Agent - 의도 파악]                                         │
│    - 기준 솔루션: vLLM                                          │
│    - 찾기: 유사 제품 (FunctionalRole 기반)                      │
│    - 필터: 오픈소스                                             │
│                                                                 │
│           ↓                                                     │
│                                                                 │
│  [Neo4j 쿼리]                                                   │
│    db.get_similar_solutions("vLLM")                            │
│    + license_type = "오픈소스" 필터                             │
│                                                                 │
│           ↓                                                     │
│                                                                 │
│  [결과]                                                         │
│    - TGI (HuggingFace, 무료)                                   │
│    - Triton (NVIDIA, 무료)                                     │
│                                                                 │
│           ↓                                                     │
│                                                                 │
│  [AI Agent - 답변 생성]                                         │
│    "vLLM과 비슷한 오픈소스 추론엔진으로는..."                   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🗂️ 의도별 메서드 매핑

| 사용자 질문 패턴 | 의도 | 호출 메서드 |
|------------------|------|-------------|
| "vLLM 알려줘" | 단일 조회 | `get_solution_by_name()` |
| "vLLM이랑 비슷한 거?" | 유사 제품 | `get_similar_solutions()` |
| "추론엔진 뭐 있어?" | 역할 검색 | `get_solutions_by_role()` |
| "오픈소스만 보여줘" | 필터링 | `get_solutions_by_role(license_type=)` |
| "vLLM 스택 추천" | 스택 | `get_stack_recommendation()` |
| "vLLM 경쟁제품?" | 경쟁 | `get_competing_solutions()` |
| "GPU 검색" | 키워드 | `search_solutions()` |

---
