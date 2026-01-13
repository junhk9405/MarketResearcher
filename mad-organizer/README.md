# mad-organizer

`mad-crawler/data/companies/*/crawled/*.json` 파일들을 회사별로 모아서, **800자 이상 문서만** LLM으로 파일별 요약을 만든 뒤 회사별 결과 JSON으로 저장합니다.

## 빠른 시작

1) 환경 변수 준비

- `mad-organizer/.env.example`을 복사해서 `mad-organizer/.env`로 만든 뒤 값 설정
  - 사내망 SSL 문제 시: `OPENAI_CA_BUNDLE`(권장) 또는 `OPENAI_SSL_VERIFY=false`(비권장)
  - `MAD_INPUT_DIR`를 `.env`에 넣어두면 매번 `--input`을 안 줘도 됩니다.
  - 필요 시 `OPENAI_REASONING_EFFORT`로 추론 강도를 조절할 수 있습니다(`none|minimal|low|medium|high|xhigh`).

2) 실행

```powershell
cd C:\Users\user\AI_PJT\mad-organizer
python -m mad_organizer run --input ..\mad-crawler\data\companies
```

## 옵션 예시

- 특정 회사만

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --company-id 8065fb94b111
```

- 문서 개수 제한

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --company-id 8065fb94b111 --limit-docs 3
```

- 드라이런(LLM 호출 없음)

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --dry-run
```

- 진행상황 출력(기본 켬)

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --verbose
```

- 진행상황 끄기

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --no-verbose
```

- 재실행 시 중복 요약 방지(기존 결과 있으면 건너뜀)

```powershell
python -m mad_organizer run --input ..\mad-crawler\data\companies --resume
```

## 출력

- 기본 출력 폴더: `mad-organizer/output/companies/<소분류__회사명__company_id>.json` (기본값: `MAD_OUTPUT_NAMING=subcategory_name_id`)
- 각 회사 결과에는 `documents[]`(문서별 요약)와 `company_summary`(여러 문서를 합친 회사 요약)가 포함됩니다.
  - `company_summary.key_insights_kr`의 `[n]`은 `documents[n-1]` 문서를 의미합니다.

## 메모(백로그)

- `mad-organizer/NOTES.md`
