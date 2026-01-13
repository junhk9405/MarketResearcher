# AI Solution Advisor - 데이터 설계 가이드

## 1. 개요

이 문서는 AI Solution Advisor의 Neo4j 데이터베이스에 솔루션 정보를 입력할 때 따라야 할 규칙과 가이드라인입니다.

---

## 2. 데이터 수집 → 입력 워크플로우

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  1. Perplexity  │ ──▶ │  2. Excel 정리  │ ──▶ │  3. Neo4j 입력  │
│  솔루션 검색    │     │  템플릿에 작성   │     │  Python 자동화  │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

---

## 3. 노드 타입별 입력 규칙

### 3.1 Solution (솔루션) - 핵심

| 필드명 | 필수 | 입력 규칙 | 예시 |
|--------|------|----------|------|
| id | ✅ | `sol_` + 소문자영문 | `sol_vllm`, `sol_kubernetes` |
| name | ✅ | 공식 제품명 그대로 | `vLLM`, `Kubernetes` |
| description | ✅ | 한글 1~2문장 | `고성능 LLM 추론 서빙 엔진` |
| features | ✅ | 주요 기능 3~5개 | `["LLM서빙", "고속추론", "오픈소스"]` |
| deployment_type | ✅ | 아래 값 중 선택 | `On-premise`, `Cloud`, `SaaS`, `Hybrid` |
| license_type | ✅ | 아래 값 중 선택 | `오픈소스`, `상용`, `프리미엄` |
| price_range_monthly | ✅ | 표준 형식 사용 | 아래 참고 |
| target_company_size | ✅ | 아래 값 중 선택 | `SMB`, `Enterprise` |

#### license_type 값 정의
| 값 | 의미 | 예시 |
|---|------|------|
| `오픈소스` | 무료 사용 가능, 소스 공개 | vLLM, Kubernetes |
| `상용` | 유료 라이선스 필요 | Red Hat, NVIDIA 제품 |
| `프리미엄` | 무료 티어 + 유료 고급 기능 | Grafana, Seldon |

#### price_range_monthly 표준 형식
| 형식 | 사용 경우 |
|------|----------|
| `무료` | 완전 무료 |
| `무료 (Enterprise 별도)` | 기본 무료, 기업용 유료 |
| `사용량 기반` | 클라우드 종량제 |
| `50만원~` | 최소 금액만 아는 경우 |
| `100만원~500만원` | 범위를 아는 경우 |
| `별도문의` | 가격 비공개 |
| `호스트당 5만원~` | 단위당 과금 |

#### deployment_type 값 정의
| 값 | 의미 |
|---|------|
| `On-premise` | 자체 서버에 설치 |
| `Cloud` | 클라우드에 직접 설치 (IaaS) |
| `SaaS` | 완전 관리형 서비스 |
| `Hybrid` | On-premise + Cloud 혼합 |

---

### 3.2 Company (기업)

| 필드명 | 필수 | 입력 규칙 | 예시 |
|--------|------|----------|------|
| id | ✅ | `comp_` + 소문자영문 | `comp_nvidia` |
| name | ✅ | 공식 기업명 | `NVIDIA` |
| headquarters | | 도시, 국가 | `Santa Clara, USA` |
| has_korea_office | | true/false | `true` |
| description | | 한글 1문장 | `GPU 및 AI 컴퓨팅 기업` |

---

### 3.3 FunctionalRole (기능적 역할)

| 필드명 | 필수 | 입력 규칙 | 예시 |
|--------|------|----------|------|
| id | ✅ | `role_` + 소문자영문 | `role_llm_inference` |
| name | ✅ | 한글, 간결하게 | `LLM추론엔진` |
| name_ko | ✅ | name과 동일 또는 풀네임 | `LLM 추론 엔진` |
| description | | 역할 설명 | `LLM 모델 추론/서빙 담당` |

#### 기본 FunctionalRole 목록 (추가 가능)
| name | 설명 |
|------|------|
| LLM추론엔진 | LLM 모델 추론/서빙 |
| LLM학습 | LLM 학습/파인튜닝 |
| 오케스트레이션 | 컨테이너/서비스 관리 |
| 컨테이너런타임 | 컨테이너 실행 환경 |
| 모니터링 | 시스템/앱 모니터링 |
| AI서버 | AI 워크로드용 서버 |
| 운영체제 | 서버 OS |
| 벡터DB | 벡터 임베딩 저장/검색 |
| ML플랫폼 | ML 개발/운영 플랫폼 |
| 모델서빙 | ML 모델 배포/서빙 |
| 스토리지 | 데이터 저장소 |
| 네트워킹 | 네트워크 관리 |
| 보안 | 보안 솔루션 |
| 데이터파이프라인 | 데이터 ETL/처리 |

---

### 3.4 TechLayer (기술 계층) - 고정값

| order | name | name_ko | 포함 솔루션 예시 |
|-------|------|---------|-----------------|
| 1 | Hardware | 하드웨어 | 서버, GPU, 스토리지 |
| 2 | Infrastructure | 인프라 | OS, 컨테이너 런타임 |
| 3 | Platform | 플랫폼 | K8s, 모니터링, DB |
| 4 | Application | 애플리케이션 | LLM, ML플랫폼, 분석툴 |

**주의**: 솔루션이 어느 계층인지 판단 기준
- 물리적 장비 → Hardware
- OS, 가상화, 컨테이너 런타임 → Infrastructure  
- 미들웨어, 오케스트레이션, DB → Platform
- 최종 사용 앱/서비스 → Application

---

### 3.5 TechCategory/TechSubCategory - MAD Landscape 기준

**대분류 (TechCategory) 예시**:
- AI/ML
- Data Infrastructure
- Cloud Infrastructure
- Developer Tools
- Security

**소분류 (TechSubCategory) 예시**:
- LLM/GenAI
- MLOps
- Vector Database
- Container/Kubernetes
- Monitoring/Observability

---

## 4. 관계 입력 규칙

### 4.1 HAS_ROLE (솔루션 → 역할)

```
모든 솔루션은 반드시 1개 이상의 FunctionalRole과 연결
```

| 속성 | 설명 |
|------|------|
| is_primary | 주요 역할 여부 (true/false) |

---

### 4.2 COMPETES_WITH (경쟁 관계)

| 속성 | 값 | 설명 |
|------|-----|------|
| competition_level | `직접경쟁` | 같은 용도, 직접 대체 가능 |
| | `간접경쟁` | 비슷하지만 약간 다른 용도 |
| comparison_note | 자유 입력 | 비교 포인트 설명 |

**경쟁 관계 판단 기준**:
- 같은 FunctionalRole → 직접경쟁 후보
- 같은 TechLayer + 비슷한 기능 → 간접경쟁 후보

---

### 4.3 COMPLEMENTS (보완/스택 관계)

| 속성 | 값 | 설명 |
|------|-----|------|
| stack_direction | `upstream` | 이 솔루션이 상대방의 기반 |
| | `downstream` | 이 솔루션이 상대방 위에서 동작 |
| | `parallel` | 같은 레이어에서 함께 사용 |
| use_case | 자유 입력 | 어떤 상황에서 함께 쓰는지 |

**보완 관계 예시**:
- vLLM → Kubernetes (downstream): vLLM이 K8s 위에서 동작
- Prometheus → Grafana (parallel): 함께 사용
- Ubuntu → DGX (downstream): Ubuntu가 DGX 위에서 동작

---

## 5. Perplexity 검색 가이드

### 5.1 솔루션 정보 수집 프롬프트

```
[솔루션명]에 대해 다음 정보를 알려줘:
1. 공식 설명 (1-2문장)
2. 주요 기능 (3-5개)
3. 배포 방식 (On-premise/Cloud/SaaS)
4. 라이선스 (오픈소스/상용)
5. 가격 정보
6. 개발사/제공사
7. 적합한 기업 규모
8. 경쟁 솔루션
9. 함께 사용하면 좋은 솔루션
```

### 5.2 카테고리별 솔루션 검색

```
[기술 영역]의 주요 솔루션 목록을 알려줘.
오픈소스와 상용 솔루션을 구분해서 정리해줘.
각 솔루션의 특징과 장단점을 간략히 설명해줘.
```

---

## 6. 데이터 품질 체크리스트

### 6.1 필수 확인 사항

- [ ] 모든 필수 필드가 채워져 있는가?
- [ ] id 형식이 규칙에 맞는가? (`sol_`, `comp_`, `role_`)
- [ ] license_type이 정의된 값인가?
- [ ] deployment_type이 정의된 값인가?
- [ ] TechLayer가 올바르게 지정되었는가?
- [ ] FunctionalRole이 1개 이상 연결되었는가?

### 6.2 관계 확인 사항

- [ ] 같은 FunctionalRole 솔루션 간 경쟁 관계 검토
- [ ] 스택으로 함께 사용되는 솔루션 간 보완 관계 설정
- [ ] 기업(Company)과 솔루션 연결 확인

---

## 7. 버전 관리

| 버전 | 날짜 | 변경 내용 |
|------|------|----------|
| v1.0 | 2024-12-24 | 초안 작성 |

---

*작성: Claude (AI Solution Advisor 프로젝트)*


# 1. 노드 생성
python json_to_neo4j.py -d converted_data/ --nodes-only

# 2. Placeholder 생성
python json_to_neo4j.py -d converted_data/ --create-placeholders

# 3. 관계 연결
python json_to_neo4j.py -d converted_data/ --relations-only

# 4. 임베딩 추가 (NEW!)
python add_embeddings.py --all