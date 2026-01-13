"""
Perplexity 검색 테스트 스크립트

사용법:
python test_search.py Pinecone
python test_search.py "LangChain"
python test_search.py vLLM --category "LLM Inference"
"""

import os
import sys
import requests
import urllib3
from dotenv import load_dotenv

# SSL 경고 비활성화
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# .env 로드
load_dotenv()

API_KEY = os.getenv("PERPLEXITY_API_KEY", "")
MODEL = os.getenv("PERPLEXITY_MODEL", "sonar-pro")
SSL_VERIFY = os.getenv("SSL_VERIFY", "false").lower() == "true"

PROMPT_TEMPLATE = """
"{solution_name}" 솔루션에 대해 상세히 검색해서 정리해줘.

## 컨텍스트
- 대분류: {parent_category}
- 소분류: {sub_category}

---

## 1. 솔루션 개요
- 솔루션명 (회사명과 다를 경우)
- 상세 설명 (3~5문장, 이 솔루션이 무엇이고, 어떤 문제를 해결하는지, 핵심 가치가 무엇인지)

## 2. 기술 계층 (1개 선택)
| 계층 | 설명 |
|------|------|
| Hardware | GPU 서버, 물리 장비, 스토리지 하드웨어 |
| Infrastructure | OS, 컨테이너 런타임, 가상화, 네트워크 |
| Platform | Kubernetes, DB, 메시징, 모니터링, 미들웨어 |
| Application | ML/AI 도구, 분석 도구, 최종 사용 앱 |

## 3. 라이선스
- 오픈소스 / 상용 중 선택

## 4. 가격 정책
- 무료 티어 유무
- 유료 시 가격대 (월간 기준)
- 과금 방식 (사용량/시트/고정 등)

## 5. 핵심 기능 및 특징 (5~7개)
- 각 기능별로 구체적으로 설명 (단순 키워드 X)
- 예: "실시간 벡터 검색 - 밀리초 단위 응답으로 대규모 임베딩 검색 지원"

## 6. 강점 (3~4개)
- 경쟁사 대비 이 솔루션만의 차별화 포인트
- 기술적 우위, 성능, 사용성 등

## 7. 약점 및 한계 (2~3개)
- 알려진 단점이나 제약사항
- 어떤 상황에서 적합하지 않은지

## 8. 적합한 사용 사례
- 어떤 규모의 기업에 적합한지 (스타트업/중소기업/대기업)
- 어떤 유즈케이스에 최적인지

## 9. 배포 방식
- On-premise / Cloud / SaaS / Hybrid 중 해당하는 것

## 10. 경쟁 솔루션 (2~3개)
- 솔루션명 각각 따로 작성
- 간단한 비교 포인트 포함

## 11. 함께 사용하면 좋은 솔루션 (2~3개)
- 다른 계층에서 연동되는 것
- 형식: "솔루션명 - 연동 용도"

## 12. 기타
- 한국어 지원 여부
- API 제공 여부

---
불확실한 정보는 "확인필요" 표시.
"""


def search(solution_name: str, parent_category: str = "Unknown", sub_category: str = "Unknown"):
    """Perplexity 검색 실행"""
    
    if not API_KEY:
        print("ERROR: PERPLEXITY_API_KEY가 .env에 없습니다!")
        return None
    
    prompt = PROMPT_TEMPLATE.format(
        solution_name=solution_name,
        parent_category=parent_category,
        sub_category=sub_category
    )
    
    print(f"\n{'='*60}")
    print(f"검색: {solution_name}")
    print(f"모델: {MODEL}")
    print(f"카테고리: {parent_category} > {sub_category}")
    print(f"{'='*60}\n")
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant. Answer in Korean."},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 8000
    }
    
    try:
        print("검색 중...")
        response = requests.post(
            "https://api.perplexity.ai/chat/completions",
            headers=headers,
            json=payload,
            timeout=60,
            verify=SSL_VERIFY
        )
        response.raise_for_status()
        
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        
        print("\n" + "="*60)
        print("검색 결과")
        print("="*60 + "\n")
        print(content)
        print("\n" + "="*60)
        
        return content
        
    except requests.exceptions.HTTPError as e:
        print(f"ERROR: {e}")
        print(f"상세: {response.text}")
        return None
    except Exception as e:
        print(f"ERROR: {e}")
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python test_search.py <솔루션명> [--category <소분류>] [--parent <대분류>]")
        print("예시:")
        print("  python test_search.py Pinecone")
        print("  python test_search.py vLLM --category 'LLM Inference'")
        print("  python test_search.py Kafka --parent 'Infrastructure' --category 'Streaming'")
        sys.exit(1)
    
    solution = sys.argv[1]
    parent = "Unknown"
    category = "Unknown"
    
    # 옵션 파싱
    i = 2
    while i < len(sys.argv):
        if sys.argv[i] == "--category" and i + 1 < len(sys.argv):
            category = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == "--parent" and i + 1 < len(sys.argv):
            parent = sys.argv[i + 1]
            i += 2
        else:
            i += 1
    
    search(solution, parent, category)