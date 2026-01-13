PRD: Web Document Normalization & Chunking Module (for Ontology/KG RAG)
1) 배경과 문제

현재 크롤링 결과물은 사이트마다 구조가 달라서 다음 문제가 반복적으로 발생한다.

메뉴/푸터/사이드바/검색/사이트맵 등 보일러플레이트가 본문과 섞임

표/리스트/헤딩 구조가 깨지거나 한 덩어리로 붙어 증거(quote/offset) 재현이 불안정

고정 길이 청킹 시 문장/표가 중간에서 잘려 관계 추출 누락/오탐 발생

증거 기반 KG를 만들려면 “원문 그대로 발췌한 청크”가 필요한데, 현재는 이를 위한 **표준 중간 표현(IR)**이 없다

2) 목표(Goals)

다양한 웹사이트의 크롤링 결과를 **동일한 중간 표현(Blocks)**으로 표준화한다.

KG 추출에 적합한 **증거 청크(Chunk)**를 안정적으로 생성한다.

“리라이팅”이 아니라 발췌(extractive) + 정규화(normalize) 기반으로,
이후 단계에서 exact_quotes/오프셋 검증이 가능하도록 한다.

파이프라인이 결정적(deterministic) 으로 동작하여 재처리/회귀 테스트가 가능하도록 한다.

3) 비목표(Non-goals)

문서 내용을 요약/재작성하여 새로운 텍스트를 만드는 기능(리라이팅)은 하지 않는다.

엔터티/관계 추출(LLM 단계)은 이 모듈의 범위가 아니다. (단, 테스트용 샘플링/계측은 가능)

완벽한 본문 추출을 100% 보장하지 않는다(대신 품질 지표/경고/폴백을 제공).

4) 사용자/이해관계자

데이터 파이프라인/크롤링 담당자: ingest 품질, 회귀 테스트

KG/온톨로지 담당자: evidence 재현성, 표/가격/조건 같은 구조 보존

검색/RAG 담당자: 청크 품질(적절한 길이/토픽 응집도), 노이즈 최소화

5) 입력/출력
5.1 입력(Input)

문서 단위 JSON (예시 필드)

doc_id (필수)

url, domain, crawled_at, published_at (선택/권장)

raw_html (있으면 최상 / 없을 수도 있음)

cleaned_text (필수로 가정 가능)

기타 메타: source_query, title 등

원칙: raw_html이 있으면 활용하고, 없으면 cleaned_text만으로도 동작해야 함.

5.2 출력(Output) — “정규화된 문서 객체”

최소 출력 스키마(권장)

{
  "doc_id": "...",
  "url": "...",
  "crawled_at": "...",
  "title": "...",
  "language": "en|ko|mixed|unknown",

  "main_text": "...", 
  "main_text_hash": "sha256:...",

  "blocks": [
    {
      "block_id": "block-0001",
      "block_type": "heading|paragraph|list|table|code|quote|other",
      "text": "원문 발췌",
      "text_normalized": "정규화 버전(선택)",
      "heading_level": 1,
      "heading_path": ["...", "..."],

      "source_ref": {
        "paragraph_index": 12,
        "dom_path": null
      },

      "char_start": 1234,
      "char_end": 1567,
      "hash": "sha256:..."
    }
  ],

  "chunks": [
    {
      "chunk_id": "chunk-001",
      "block_ids": ["block-0007", "block-0008", "block-0009"],
      "heading_path": ["...", "..."],
      "text": "원문 발췌(블록 concat)",
      "text_normalized": "정규화 버전(선택)",
      "char_start": 5000,
      "char_end": 8200,
      "hash": "sha256:...",
      "why_index": "가격 표 + 조건 문단이 함께 존재"
    }
  ],

  "quality_report": {
    "boilerplate_removed_ratio": 0.0,
    "duplicate_blocks_removed": 0,
    "avg_link_density": 0.0,
    "chunk_count": 0,
    "warnings": []
  }
}

6) 기능 요구사항(Functional Requirements)
FR-1. 본문 후보 추출(Main content extraction)

입력에 raw_html이 있으면 DOM 기반으로 본문을 우선 추출한다.

raw_html이 없거나 추출 실패 시 cleaned_text 기반 휴리스틱으로 본문 구간을 추출한다.

출력: main_text (발췌 텍스트) + 품질 지표(제거 비율, 경고)

본문 점수(휴리스틱) — 범용

블록/라인을 대상으로 점수를 매겨 “본문일 확률이 높은 연속 구간”을 선택한다.

링크 밀도(link density) 높음 → nav/푸터일 가능성 ↑ (패널티)

짧은 라인 반복, “로그인/문의/쿠키/사이트맵/All rights reserved” 류 패턴 → 패널티

연속된 긴 자연어 문단, 표/가격/단위/FAQ 등 정보 밀집 구간 → 보너스

동일/유사 문단 반복 → 중복 제거 후보

목표는 사이트별 규칙이 아니라 “확률/점수 기반”으로 일반화.

FR-2. 블록화(Blocks 생성)

main_text를 다음 블록으로 분해한다.

heading: #, ##, ### / 또는 HTML 헤딩 기반

paragraph: 문단 단위

list: 리스트 항목 묶음

table: 표(가능하면 행 단위/표 전체를 한 블록)

code/quote/other

각 블록은 반드시 다음을 가진다:

block_id (문서 내 순서 기반 결정적)

block_type

text (원문 발췌)

char_start/end (main_text 기준)

hash

FR-3. 정규화(Normalization) — “보조 텍스트”로만 제공

text(원문 발췌)는 최대한 그대로 유지

text_normalized는 선택:

공백/줄바꿈 정리, 유니코드 정규화, HTML entity 디코딩 등

증거 매칭(quote/offset)은 원칙적으로 text 기준으로 가능해야 함

FR-4. 중복 제거(Dedup)

완전히 동일한 블록/문단이 반복되면 하나만 남긴다.

단, 제거된 블록 수/패턴을 quality_report에 기록한다.

FR-5. 청킹(Chunks 생성) — 블록 묶기 방식

고정 글자 수 커팅 대신 “블록 묶기”로 청크 생성

목표 길이: (권장) 120~350 토큰 수준 (설정 가능)

최대 길이 초과 시: 문단/블록 단위로만 분할(문장 중간 자르지 않기)

overlap: 고정 200자 대신 마지막 1~2개 블록을 다음 청크에 포함 (설정 가능)

청크 메타데이터:

block_ids, heading_path, char_start/end, hash, why_index

FR-6. 표(Table) 처리(중요)

표가 깨지면 가격/플랜 추출이 크게 하락하므로:

최소 요구: 표 전체를 원문 그대로 보존하는 table 블록 생성

권장: table_rows 같은 구조화 필드(선택)도 제공

추후 PriceSpec 생성 시 유용

FR-7. 결정성(Determinism)

동일 입력 + 동일 config → 동일 출력이 보장되어야 한다.

block_id: 문서 내 순서 기반(block-0001…)

chunk_id: (문서ID + block_ids + config)로 해시하여 결정적 생성

해시: sha256 권장

FR-8. 품질 리포트(Quality report)

각 문서에 대해 최소 지표/경고 생성

제거 비율(전체 대비 main_text 비중)

링크 밀도 평균/최대

중복 제거 수

청크 길이 분포(너무 짧음/김 경고)

표 인식 실패/문서가 거의 링크뿐인 경우 등 경고

7) 구성/인터페이스
7.1 모듈 API(예)

normalize_document(doc: dict, config: dict) -> normalized_doc: dict

배치 처리: normalize_corpus(docs: list, config) -> list

7.2 설정(Config) (예시)

target_chunk_tokens: 250

max_chunk_tokens: 450

overlap_blocks: 1

enable_table_structuring: true/false

boilerplate_keywords: 기본 리스트 + 커스텀 추가 가능

min_paragraph_chars: 40

link_density_threshold: 0.3

language_detect: true/false

8) 테스트/검증 요구사항(Test Requirements)
8.1 테스트 데이터셋(샘플)

도메인 다양성을 보장하는 “골든셋” 필요

최소 50~200 문서

유형별 커버리지:

가격표(표 많음)

문서/매뉴얼(헤딩 많음)

블로그(본문 중심)

랜딩페이지(CTA/버튼 많음)

FAQ(질문/답 구조)

로그인/쿠키/스크립트 노이즈 많은 페이지

8.2 정답 라벨(최소)

main_text가 “본문 위주로 추출되었는지” (Pass/Fail)

표/리스트/헤딩이 적절히 보존됐는지 (Pass/Fail)

청크가 너무 짧거나 토픽이 섞이지 않았는지 (Pass/Fail)

8.3 자동 지표(회귀 테스트)

main_text 비율이 너무 낮으면 Fail(예: < 10%)

링크 밀도 평균이 너무 높으면 Fail(예: > 0.35)

청크 길이 분포에서 너무 짧은 청크 비율 경고(예: < 60 tokens가 30% 이상)

중복 제거가 과도/부족한지 경고

8.4 수동 검토 UI/리포트(테스트 편의)

테스트 모듈은 다음 결과를 “한 문서씩” 빠르게 확인 가능해야 함

main_text 미리보기

blocks 목록(타입/길이/헤딩 경로)

chunks 미리보기(why_index 포함)

quality_report

9) 리스크와 대응
R1. 과도한 제거(본문 손실)

대응: “보일러플레이트 제거 confidence”를 보고, 낮으면 더 보수적으로 추출

폴백: 본문을 못 찾으면 “최대 연속 텍스트 구간” 선택 + 경고

R2. 제거 부족(메뉴/푸터 잔존)

대응: 링크 밀도/짧은 반복 라인 패널티 강화 + 중복 제거

R3. 표 파싱 실패

대응: 구조화(table_rows) 실패해도 “표 원문 텍스트 블록”은 반드시 남김

R4. evidence 오프셋 깨짐

대응: 정규화 텍스트는 별도 보관, 원문 발췌(text) 기준 오프셋 유지

10) 산출물(Deliverables)

정규화 모듈(라이브러리/배치 함수)

골든셋 및 테스트 러너(문서별 리포트 생성)

품질 지표/경고 기준 문서(튜닝 가이드)

샘플 출력(JSON) + 실패 케이스 예시 모음