"""
AI Solution Advisor - Recommendation Prompts
솔루션 추천 노드용 프롬프트
"""

RECOMMENDATION_PROMPT = """사용자 요구사항에 맞는 최적의 솔루션을 추천하세요.

## 사용자 요구사항
{requirements}

## 후보 솔루션 목록
{candidate_solutions}

## 평가 기준
1. 카테고리/서브카테고리 일치도 (필수)
2. 도입 목적(use_case) 부합도
3. 예산 범위 적합성
4. 도입 시기 충족 가능성
5. 레퍼런스/실적

## 출력 형식 (JSON)
{{
    "recommendations": [
        {{
            "solution_id": "sol_001",
            "rank": 1,
            "match_score": 95,
            "reasons": [
                "PCB 검사 특화 솔루션",
                "예산 범위 내 도입 가능",
                "대기업 레퍼런스 보유"
            ],
            "considerations": [
                "구축 기간 8주로 일정 조율 필요"
            ]
        }}
    ],
    "overall_analysis": "종합 분석 코멘트"
}}
"""

SUMMARY_PROMPT = """수집된 요구사항을 사용자가 확인할 수 있도록 요약하세요.

## 수집된 슬롯
{slots}

## 슬롯 레이블
- category: 적용 분야
- subcategory: 세부 영역
- purpose: 도입 목적
- current_situation: 현재 상황
- budget_range: 예산 범위
- timeline: 도입 시기
- priority: 우선순위

## 출력 형식 (JSON)
{{
    "summary_text": "요약 문구",
    "items": [
        {{"label": "적용 분야", "value": "스마트팩토리 > 머신비전"}},
        {{"label": "도입 목적", "value": "PCB 불량 검출"}}
    ],
    "confirmation_question": "확인 질문 문구"
}}
"""

COMPARISON_PROMPT = """추천된 솔루션들을 비교 분석하세요.

## 추천 솔루션 목록
{solutions}

## 사용자 요구사항
{requirements}

## 비교 항목
- 검출 정확도 / 성능
- 도입 비용
- 구축 기간
- 구축 난이도
- 기술 지원 수준
- 레퍼런스 / 도입 사례

## 출력 형식 (JSON)
{{
    "comparison_table": [
        {{
            "feature": "검출 정확도",
            "solution_1": "99.7%",
            "solution_2": "98.2%",
            "solution_3": "99.1%",
            "best": "solution_1"
        }}
    ],
    "recommendation_summary": "최종 추천 요약",
    "key_differentiators": [
        "CogniVision Pro: PCB 특화, 최고 정확도",
        "AICheck Edge: 빠른 도입, 저비용",
        "QualityVision: 커스터마이징, 유지보수 우수"
    ]
}}
"""
