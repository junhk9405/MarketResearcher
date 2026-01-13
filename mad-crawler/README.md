# MAD Crawler Pipeline

**MAD Landscape 회사 정보 기반 웹 코퍼스 구축 파이프라인**

CSV 파일의 회사 목록을 기반으로 웹 검색, 링크 선별, 콘텐츠 크롤링을 자동화하여 **회사별 LLM-ready 코퍼스**를 구축합니다.

## 🏗️ 아키텍처

```
[CSV Load] → [Brave Search] → [LLM Link Select] → [crawl4ai Crawl] → [Corpus]
     ↓             ↓                 ↓                  ↓               ↓
  회사목록     웹 검색결과       3~5개 선별           본문 추출       JSON 저장
```

### 주요 기술 스택

| 구성요소 | 기술 | 용도 |
|---------|------|------|
| 검색 API | Brave Search API | 웹 검색 결과 수집 |
| LLM | OpenAI API (gpt-5-mini) | 링크 품질 평가 및 선별 |
| 크롤러 | crawl4ai | 웹 페이지 본문 추출 (Markdown) |
| 실행 환경 | Python 3.10+ / asyncio | 비동기 처리 |

## 📦 설치

```bash
# 저장소 클론 또는 파일 복사
cd mad-crawler

# 가상환경 생성 (권장)
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 의존성 설치
pip install -r requirements.txt

# crawl4ai 브라우저 설정
crawl4ai-setup
```

## ⚙️ 설정

`.env.example`을 `.env`로 복사하고 API 키를 설정합니다:

```bash
cp .env.example .env
```

**.env 필수 설정:**

```env
# 필수
INPUT_CSV_PATH=./mad_landscape_data.csv
BRAVE_API_KEY=your_brave_api_key
OPENAI_API_KEY=your_openai_api_key

# 네트워크 (사내망의 경우)
NETWORK_SSL_VERIFY=false
```

### CSV 파일 형식

CSV 파일은 다음 컬럼을 포함해야 합니다:

```
대분류,소분류,회사명,설립연도,본사위치,투자금,사업내용,웹사이트
```

- **필수**: `대분류`, `소분류`, `회사명`
- **선택**: `설립연도`, `본사위치`, `투자금`, `사업내용`, `웹사이트`

## 🚀 사용법

### 기본 실행

```bash
# 전체 파이프라인 실행
python main.py

# 20개 회사만 테스트
python main.py --limit 20

# 특정 범위 처리
python main.py --offset 40 --limit 20
```

### 랜덤 샘플링

```bash
# 랜덤 20개 (재현 가능)
python main.py --shuffle --seed 42 --limit 20
```

### 스테이지별 실행

```bash
# 검색만 실행
python main.py --stage search

# 선별만 실행 (이전 검색 결과 사용)
python main.py --stage select

# 크롤링만 실행 (이전 선별 결과 사용)
python main.py --stage crawl

# 검색부터 선별까지만
python main.py --from-stage search --to-stage select
```

### 재개 및 강제 실행

```bash
# 중단 후 재개 (완료된 스테이지 스킵)
python main.py --resume

# 강제 재실행 (기존 결과 무시)
python main.py --force

# 특정 실행 ID로 재개
python main.py --resume --run-id 20240108_123456_abc123
```

### 디버깅

```bash
# 상세 로그
python main.py --log-level DEBUG

# 특정 회사 상세 디버깅
python main.py --debug-company "테스트회사"

# Dry run (실제 실행 없이 대상만 확인)
python main.py --dry-run --limit 50
```

## 📁 출력 구조

```
data/
├── companies/
│   └── {company_id}/  (기본)
│   └── {company_name__company_id}/  (옵션: COMPANY_DIR_NAMING=name_id)
│       ├── meta.json           # 회사 메타정보
│       ├── search_results.jsonl # 검색 결과
│       ├── candidates.jsonl     # 통합된 후보 링크
│       ├── selected_links.json  # LLM이 선별한 링크
│       ├── crawled/            # 크롤링된 문서
│       │   └── {doc_id}.json
│       └── index.json          # 회사별 인덱스
│
└── runs/
    └── {run_id}/
        ├── run_meta.json       # 실행 메타정보
        ├── logs.jsonl          # 구조화 로그
        └── checkpoints.json    # 재개용 체크포인트
```

### 크롤링 문서 형식

```json
{
  "doc_id": "abc123def456",
  "company_id": "xyz789",
  "url": "https://example.com/about",
  "domain": "example.com",
  "title": "회사 소개",
  "cleaned_text": "# 회사 소개\n\n...(마크다운 본문)...",
  "text_length": 5432,
  "crawled_at": "2024-01-08T12:34:56Z",
  "success": true
}
```

## 🔧 주요 설정 옵션

| 환경변수 | 기본값 | 설명 |
|---------|--------|------|
| `KEYWORDS` | 개요,주요 솔루션,... | 검색 키워드 (쉼표 구분) |
| `BRAVE_RATE_LIMIT_SEC` | 1.0 | API 호출 간격 (초) |
| `BRAVE_MAX_RESULTS` | 10 | 쿼리당 최대 결과 |
| `LLM_MODEL` | gpt-5-mini | OpenAI 모델 |
| `LINK_SELECT_MIN` | 3 | 최소 선별 링크 수 |
| `LINK_SELECT_MAX` | 5 | 최대 선별 링크 수 |
| `CRAWL_CONCURRENCY` | 2 | 동시 크롤링 수 |
| `CRAWL_TIMEOUT_SEC` | 30 | 크롤링 타임아웃 |
| `CRAWL_MIN_TEXT_CHARS` | 800 | 최소 본문 길이 |
| `SAVE_RAW_HTML` | false | raw_html ?? ?? (?? off) |
| `COMPANY_DIR_NAMING` | id | 회사 폴더명 규칙: `id` \| `name` \| `name_id` \| `subcategory_name_id` |

## 🧪 테스트

```bash
# 테스트 실행
pytest tests/ -v

# 특정 테스트만
pytest tests/test_pipeline.py::TestUtils -v
```

## 📊 모니터링

실행 중 터미널에 진행률이 표시됩니다:

```
╭──────────────────────────────────────────────────────────╮
│ MAD Crawler Pipeline                                      │
│ 처리 대상: 100개 회사 | 스테이지: search, select, crawl   │
╰──────────────────────────────────────────────────────────╯

[1/100] 테스트회사A...
  ✓ 테스트회사A | 완료: search, select, crawl
[2/100] 테스트회사B...
  ✗ 테스트회사B | 오류: Rate limit exceeded

─────────────────────────────────────────────────────────────
실행 요약
─────────────────────────────────────────────────────────────
전체 회사: 100
성공: 98
실패: 2
성공률: 98.0%
소요 시간: 1234.5초
```

## ⚠️ 주의사항

1. **Rate Limiting**: Brave Search API는 1초 간격으로 호출됩니다
2. **비용**: OpenAI API 호출 비용이 발생합니다 (회사당 약 1회)
3. **저장 공간**: 크롤링된 문서는 상당한 용량을 차지할 수 있습니다
4. **네트워크**: 일부 사이트는 크롤링을 차단할 수 있습니다

## 📝 라이선스

MIT License

## 🤝 기여

이슈 및 PR 환영합니다!

---

*개발: KBN | 버전: 1.0.0*
