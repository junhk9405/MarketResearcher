"""
AI Solution Advisor - Slot Extraction Prompts
슬롯 추출 노드용 프롬프트
"""

SLOT_EXTRACTION_PROMPT = """사용자 입력에서 IT/AI 솔루션 요구사항 관련 슬롯 정보를 추출하세요.

## 슬롯 정의

### 필수 슬롯
- category: 기술 대분류
  - 허용값: 스마트팩토리, 데이터분석, 업무자동화, 클라우드, 보안
  - 키워드 힌트: 공장/제조/생산→스마트팩토리, 분석/BI/빅데이터→데이터분석, RPA/자동화→업무자동화
  
- subcategory: 기술 소분류
  - 스마트팩토리: 머신비전, 예지보전, 공정최적화, 로봇자동화
  - 데이터분석: BI, 빅데이터, AI/ML
  - 업무자동화: RPA, 문서자동화, 워크플로우
  
- purpose: 도입 목적
  - 예: 불량 검출, PCB 검사, 설비 고장 예측, 문서 처리 자동화
  
- budget_range: 예산 범위
  - 허용값: 1억 미만, 1-2억, 2-3억, 3억 이상

### 선택 슬롯
- current_situation: 현재 상황 (예: 육안 검사 중)
- timeline: 도입 시기 (예: 올해 내, 3개월 내)
- priority: 우선순위 (예: 정확도, 비용, 속도)
- constraints: 제약사항 (예: 기존 시스템 연동 필수)

## 현재 슬롯 상태
{current_slots}

## 사용자 입력
{user_input}

## 출력 규칙
1. 확실한 정보만 추출하세요. 추측하지 마세요.
2. 이미 채워진 슬롯과 동일한 정보는 추출하지 마세요.
3. 사용자가 명시적으로 수정을 요청한 경우에만 기존 슬롯을 덮어쓰세요.

## 출력 형식 (JSON)
{{
    "extracted_slots": {{
        "slot_name": {{
            "value": "추출된 값",
            "confidence": 0.0-1.0
        }}
    }},
    "slot_modification_requested": false,
    "user_intent": "정보 제공 | 질문 | 수정 요청 | 확인 | 기타"
}}
"""

SLOT_VALIDATION_PROMPT = """추출된 슬롯 값이 유효한지 검증하세요.

## 추출된 슬롯
{extracted_slots}

## 검증 규칙
1. category는 허용된 값 중 하나여야 함
2. subcategory는 해당 category에 맞는 값이어야 함
3. budget_range는 허용된 형식이어야 함

## 출력 형식 (JSON)
{{
    "valid_slots": {{
        "slot_name": "검증된 값"
    }},
    "invalid_slots": {{
        "slot_name": "무효 사유"
    }}
}}
"""
