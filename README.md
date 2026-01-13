# MarketResearcher

시장/경쟁사 리서치를 위해 여러 파이프라인을 모듈 단위로 묶어둔 모노레포입니다. 각 모듈은 독립 실행이 가능하며, 필요에 따라 “회사 웹 코퍼스 구축” 또는 “솔루션 지식그래프(KG) + 추천 UI” 흐름으로 조합해서 사용합니다.

## 모듈 구성

- `mad-crawler/` : 회사 리스트(CSV) 기반으로 웹 검색/크롤링을 수행해 “회사별 문서 코퍼스(JSON)”를 생성
  - 자세히: `mad-crawler/README.md`
- `mad-normalizer/` : 크롤링 문서를 정규화/블록화/청크화(결정적 처리)해 KG/RAG 친화 포맷으로 변환
  - 기획/스펙: `mad-normalizer/PRD.md`
  - 실행(프리뷰): `mad-normalizer/preview.py`
- `mad-organizer/` : `mad-crawler` 산출물에서 회사별 문서를 모아 LLM 요약/정리 후 “회사별 결과 JSON” 생성
  - 자세히: `mad-organizer/README.md`
- `z_AuraDB/` : (Perplexity → LLM 변환 → Neo4j 입력)으로 “솔루션 지식그래프”를 구축하는 스크립트 모음
  - 설계 문서: `z_AuraDB/docs/design.md`, `z_AuraDB/docs/data_design_guide.md`
- `z_advisor/` : Neo4j 지식그래프를 조회해 추천/답변을 제공하는 Streamlit 앱
  - 실행 코드: `z_advisor/src/app.py`

## 전체 흐름(요약)

### A) 회사 웹 코퍼스 파이프라인

`mad-crawler` → (선택) `mad-normalizer` → (선택) `mad-organizer`

- 입력: 회사 목록 CSV (예: `mad-crawler/mad_landscape_data.csv`)
- 출력 예시
  - 크롤링 코퍼스: `mad-crawler/data/companies/*/crawled/*.json`
  - 정규화/청크 결과(선택): `mad-normalizer` 실행 시 지정한 `--output-dir`
  - 회사별 요약 결과(선택): `mad-organizer/output/companies/*.json`

### B) 솔루션 지식그래프(KG) + 추천 UI 파이프라인

`z_AuraDB` → Neo4j AuraDB → `z_advisor`

- 입력: Perplexity/LLM을 통해 수집한 솔루션 정보(JSON)
- 출력: Neo4j에 노드/관계 적재 + `z_advisor`가 조회/추천

## 빠른 시작(Windows / PowerShell 기준)

### 공통 준비물

- Python 3.10+
- API 키(사용하는 모듈에 따라)
  - `OPENAI_API_KEY`
  - `PERPLEXITY_API_KEY` (KG 파이프라인에서 사용)
  - `BRAVE_API_KEY` (mad-crawler에서 사용)
- (선택) Neo4j AuraDB 인스턴스 (KG 파이프라인에서 사용)

모듈별로 의존성이 달라서, **모듈마다 가상환경(venv)을 분리**해서 쓰는 방식을 권장합니다.

### 1) mad-crawler 실행

```powershell
cd mad-crawler
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py --limit 20
```

상세 옵션/출력 구조는 `mad-crawler/README.md`를 참고하세요.

### 2) mad-normalizer 실행(선택)

`mad-crawler`의 크롤링 산출물을 입력으로 프리뷰/정규화 결과를 확인할 수 있습니다.

```powershell
cd ..\mad-normalizer
python -m venv venv
.\venv\Scripts\activate

# 크롤링 결과 중 일부만 미리보기
python preview.py --input ..\mad-crawler\data\companies --glob **\crawled\*.json --limit 3
```

### 3) mad-organizer 실행(선택)

`mad-crawler` 산출물에서 회사별 요약 JSON을 생성합니다.

```powershell
cd ..\mad-organizer
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python -m mad_organizer run --input ..\mad-crawler\data\companies
```

### 4) z_AuraDB로 Neo4j KG 구축(선택)

`z_AuraDB`는 Perplexity로 솔루션 정보를 수집하고, LLM으로 구조화(JSON 변환)한 뒤 Neo4j에 적재하는 흐름을 제공합니다.

- 환경변수 예시: `z_AuraDB/.env.example` (복사해서 `z_AuraDB/.env`로 사용)
- 설계/스키마: `z_AuraDB/docs/design.md`

### 5) z_advisor 실행(선택)

```powershell
cd ..\z_advisor\src
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

`OPENAI_API_KEY`, `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`는 `z_advisor/.env` 또는 `z_advisor/src/.env`에 넣으면 로드됩니다(`z_advisor/src/config/settings.py` 참고).

## 보안/키 관리(중요)

- `.env` 파일/키는 Git에 커밋하지 않는 것을 원칙으로 합니다.
- 이 레포는 `**/.env`, `**/.env.*`를 무시하도록 설정되어 있습니다(`.gitignore`).
- API 키/DB 비밀번호가 한번이라도 외부에 노출되었다면, 즉시 폐기/재발급(로테이션) 후 교체하세요.
