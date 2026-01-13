# MAD Crawler Pipeline - Architecture Document

## 1. 시스템 개요

MAD Crawler는 **mad_landscape_data.csv** 파일의 회사 정보를 기반으로 웹 검색, 링크 선별, 콘텐츠 크롤링을 수행하여 **회사별 LLM-ready 코퍼스**를 구축하는 파이프라인 시스템입니다.

### 1.1 핵심 파이프라인 흐름

```
[CSV Load] → [Search] → [Link Select] → [Crawl] → [Corpus]
     ↓           ↓            ↓            ↓          ↓
  회사목록    Brave API    OpenAI LLM   crawl4ai    저장
```

### 1.2 주요 기술 스택

| 구성요소 | 기술/라이브러리 | 용도 |
|---------|---------------|------|
| 검색 API | Brave Search API | 웹 검색 결과 수집 |
| LLM | OpenAI API (gpt-5-mini) | 링크 선별 및 품질 평가 |
| 크롤러 | crawl4ai (AsyncWebCrawler) | 웹 페이지 본문 추출 |
| 실행 환경 | Python 3.10+ / asyncio | 비동기 처리 |

---

## 2. 디렉토리 구조

```
mad-crawler/
├── src/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py           # 환경변수 및 설정 관리
│   │   ├── models.py           # 데이터 모델 정의 (Pydantic)
│   │   ├── errors.py           # 커스텀 예외 클래스
│   │   └── utils.py            # 유틸리티 함수
│   │
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── brave/
│   │   │   ├── __init__.py
│   │   │   └── client.py       # Brave Search API 클라이언트
│   │   ├── openai/
│   │   │   ├── __init__.py
│   │   │   └── client.py       # OpenAI API 클라이언트 (링크 선별)
│   │   └── crawl/
│   │       ├── __init__.py
│   │       └── client.py       # crawl4ai 래퍼
│   │
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── filesystem.py       # 파일 시스템 저장 로직
│   │   ├── checkpoint.py       # 체크포인트/재개 관리
│   │   └── schemas.py          # 저장 스키마 정의
│   │
│   ├── pipelines/
│   │   ├── __init__.py
│   │   ├── stages/
│   │   │   ├── __init__.py
│   │   │   ├── load_csv.py     # Stage 0: CSV 로드
│   │   │   ├── search.py       # Stage 1: Brave 검색
│   │   │   ├── select.py       # Stage 2: LLM 링크 선별
│   │   │   └── crawl.py        # Stage 3: 크롤링
│   │   ├── run_company.py      # 단일 회사 파이프라인 실행
│   │   └── run_batch.py        # 배치 실행 오케스트레이터
│   │
│   └── observability/
│       ├── __init__.py
│       ├── logger.py           # 구조화 로깅 (JSONL)
│       ├── progress.py         # 터미널 진행률 표시
│       └── summary.py          # 실행 요약 리포트
│
├── data/
│   ├── companies/              # 회사별 코퍼스 저장
│   │   └── {company_id}/
│   │       ├── meta.json
│   │       ├── search_results.jsonl
│   │       ├── candidates.jsonl
│   │       ├── selected_links.json
│   │       ├── crawled/
│   │       │   └── {url_hash}.json
│   │       └── index.json
│   │
│   └── runs/                   # 실행 기록
│       └── {run_id}/
│           ├── run_meta.json
│           ├── logs.jsonl
│           └── checkpoints.json
│
├── tests/                      # 테스트 폴더
│   ├── __init__.py
│   └── test_pipeline.py
│
├── main.py                     # CLI 엔트리포인트
├── requirements.txt            # 의존성 목록
├── .env.example                # 환경변수 템플릿
├── architecture.md             # 이 문서
├── README.md                   # 프로젝트 설명
└── Debug.md                    # 디버깅 기록 (필요시 생성)
```

---

## 3. 데이터 모델 (models.py)

### 3.1 회사 레코드

```python
class CompanyRecord(BaseModel):
    company_id: str              # 해시 기반 고유 ID
    name: str                    # 회사명
    category: str                # 대분류
    subcategory: str             # 소분류
    founded_year: Optional[str]  # 설립연도
    location: Optional[str]      # 본사위치
    funding: Optional[str]       # 투자금
    description: Optional[str]   # 사업내용
    website: Optional[str]       # 웹사이트
```

### 3.2 검색 결과

```python
class SearchResult(BaseModel):
    company_id: str
    query: str
    keyword: str
    rank: int
    title: str
    url: str
    snippet: str
    domain: str
    fetched_at: datetime
```

### 3.3 후보 링크

```python
class CandidateLink(BaseModel):
    url: str
    title: str
    snippet: str
    domain: str
    source_keywords: List[str]
    best_rank: int
    occurrence_count: int
```

### 3.4 선별된 링크

```python
class SelectedLink(BaseModel):
    url: str
    reason: str
    confidence: float
```

class LinkSelectionResult(BaseModel):
    company_id: str
    company_name: str
    subcategory: str
    selected: List[SelectedLink]
    rejected: List[dict]
    selected_at: datetime
```

### 3.5 크롤링 문서

```python
class CrawledDocument(BaseModel):
    doc_id: str                    # URL 해시 기반
    company_id: str
    url: str
    domain: str
    title: Optional[str]
    cleaned_text: str
    raw_html: Optional[str]        # 선택적
    published_at: Optional[datetime]
    crawled_at: datetime
    source_query: dict             # keyword, query, rank, snippet
    text_length: int
    success: bool
    error_message: Optional[str]
```

---

## 4. 스테이지별 상세 설계

### 4.1 Stage 0: CSV 로드 (load_csv.py)

**입력**: `mad_landscape_data.csv`  
**출력**: `List[CompanyRecord]`

```python
def load_companies(
    csv_path: str,
    limit: Optional[int] = None,
    offset: int = 0,
    shuffle: bool = False,
    seed: Optional[int] = None,
    company_ids: Optional[List[str]] = None
) -> List[CompanyRecord]:
    """
    CSV 파일을 로드하여 CompanyRecord 목록 반환
    
    처리 로직:
    1. CSV 로드 및 파싱
    2. 필수 필드 검증 (회사명 없으면 스킵)
    3. company_id 생성 (회사명 + 소분류 해시)
    4. 중복 처리 (row index로 disambiguate)
    5. 슬라이싱/필터링 적용
    """
```

### 4.2 Stage 1: Brave 검색 (search.py)

**입력**: `CompanyRecord`  
**출력**: `List[SearchResult]` → `search_results.jsonl`

```python
async def search_company(
    company: CompanyRecord,
    brave_client: BraveSearchClient,
    keywords: List[str],
    include_subcategory: bool = False,
    max_results_per_query: int = 10
) -> List[SearchResult]:
    """
    회사별 검색 쿼리 생성 및 실행
    
    쿼리 포맷:
    - 기본: "{회사명} {키워드}"
    - 옵션: "{회사명} {소분류} {키워드}"
    
    Rate Limit: 호출당 1초 간격 강제
    """
```

### 4.3 Stage 2: LLM 링크 선별 (select.py)

**입력**: `List[SearchResult]` → 정제된 `List[CandidateLink]`  
**출력**: `LinkSelectionResult` → `selected_links.json`

```python
async def select_links(
    company: CompanyRecord,
    candidates: List[CandidateLink],
    openai_client: OpenAIClient,
    min_links: int = 3,
    max_links: int = 5
) -> LinkSelectionResult:
    """
    LLM을 통한 크롤링 가치가 높은 링크 선별
    
    선별 기준:
    - 공식 사이트/제품/솔루션 페이지 우선
    - 보도자료/블로그/투자 정보 우선
    - 스팸/광고/로그인벽 제외
    - 도메인 다양성 확보
    
    출력: JSON only (파싱 실패시 재시도)
    """
```

### 4.4 Stage 3: 크롤링 (crawl.py)

**입력**: `List[SelectedLink]`  
**출력**: `List[CrawledDocument]` → `crawled/{hash}.json`

```python
async def crawl_links(
    company: CompanyRecord,
    selected_links: List[SelectedLink],
    crawl_client: Crawl4AIClient,
    concurrency: int = 2,
    timeout: int = 30,
    min_text_chars: int = 800
) -> List[CrawledDocument]:
    """
    선별된 링크 크롤링 및 본문 추출
    
    요구사항:
    - crawl4ai AsyncWebCrawler 사용
    - 타임아웃/재시도 처리
    - 최소 텍스트 길이 미달 시 실패 처리
    """
```

---

## 5. 실행 제어 (CLI Options)

### 5.1 부분 실행

```bash
# 앞 20개만 실행
python main.py --limit 20

# 중간 슬라이스 실행
python main.py --offset 40 --limit 20

# 랜덤 샘플 (재현 가능)
python main.py --shuffle --seed 42 --limit 20

# 특정 회사만
python main.py --company-ids "abc123,def456"
```

### 5.2 스테이지 실행

```bash
# 특정 스테이지만
python main.py --stage search    # 검색만
python main.py --stage select    # 선별만
python main.py --stage crawl     # 크롤링만
python main.py --stage all       # 전체 (기본값)

# 스테이지 범위
python main.py --from-stage search --to-stage select
```

### 5.3 재개/강제 실행

```bash
# 완료된 단계 스킵하고 재개
python main.py --resume

# 기존 결과 무시하고 강제 재실행
python main.py --force
```

### 5.4 로깅

```bash
# 로그 레벨
python main.py --log-level DEBUG

# 특정 회사 상세 디버깅
python main.py --debug-company "회사명"
```

---

## 6. 환경변수 설정

```env
# === 필수 ===
INPUT_CSV_PATH=./mad_landscape_data.csv
BRAVE_API_KEY=your_brave_api_key
OPENAI_API_KEY=your_openai_api_key

# === 검색/쿼리 ===
KEYWORDS=개요,주요 솔루션,협업 현황,사업현황,투자현황
SEARCH_INCLUDE_SUBCATEGORY=false
BRAVE_RATE_LIMIT_SEC=1.0
BRAVE_MAX_RESULTS=10

# === 네트워크/SSL ===
NETWORK_SSL_VERIFY=false
HTTP_PROXY=
HTTPS_PROXY=

# === LLM ===
LLM_MODEL=gpt-5-mini
LLM_TEMPERATURE=0.0
LINK_SELECT_MIN=3
LINK_SELECT_MAX=5

# === 크롤링 ===
CRAWL_CONCURRENCY=2
CRAWL_TIMEOUT_SEC=30
CRAWL_MIN_TEXT_CHARS=800

# === 실행/저장 ===
OUTPUT_DIR=./data
```

---

## 7. 체크포인트 구조

### 7.1 checkpoints.json

```json
{
  "run_id": "20240108_123456_abc123",
  "started_at": "2024-01-08T12:34:56Z",
  "companies": {
    "company_id_1": {
      "search": {"status": "completed", "completed_at": "..."},
      "select": {"status": "completed", "completed_at": "..."},
      "crawl": {"status": "pending"}
    },
    "company_id_2": {
      "search": {"status": "failed", "error": "rate_limit"},
      "select": {"status": "pending"},
      "crawl": {"status": "pending"}
    }
  }
}
```

---

## 8. 로그 구조 (logs.jsonl)

```json
{
  "timestamp": "2024-01-08T12:34:56.789Z",
  "level": "INFO",
  "company_id": "abc123",
  "company_name": "회사명",
  "stage": "search",
  "status": "completed",
  "latency_ms": 1234,
  "details": {
    "query": "회사명 개요",
    "results_count": 10
  }
}
```

---

## 9. Definition of Done (MVP 체크리스트)

- [ ] `--limit/--offset/--shuffle(--seed)`로 20개 단위 테스트 가능
- [ ] `--stage search/select/crawl`로 단계별 실행 가능
- [ ] `--resume`로 중단 후 재개 가능 (회사 단위 stage 스킵)
- [ ] Brave Search: 1초 간격 준수 + 결과 저장
- [ ] LLM 링크 선별: JSON 스키마 준수 + 3~5개 선별 저장
- [ ] crawl4ai: 본문 추출 + 문서 저장 + 실패 기록
- [ ] 터미널 진행표시 + logs.jsonl 구조화 로그 + summary 출력
- [ ] 저장 구조가 회사별로 정리됨

---

## 10. 확장 고려사항

1. **스케일링**: 현재는 단일 머신 기준, 향후 분산 처리 고려
2. **캐싱**: Brave API 결과 캐싱으로 비용 절감
3. **프록시 풀**: 크롤링 시 IP 차단 방지
4. **메트릭스**: Prometheus/Grafana 연동 가능한 구조

---

*문서 버전: 1.0.0*  
*최종 수정: 2024-01-08*
