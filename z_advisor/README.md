# 🎯 AI Solution Advisor

> B2B 고객의 IT/AI 솔루션 니즈를 대화형으로 파악하고 최적의 솔루션을 추천하는 에이전트 챗봇

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.28+-red.svg)](https://streamlit.io/)
[![OpenAI](https://img.shields.io/badge/OpenAI-GPT--5--mini-green.svg)](https://openai.com/)

---

## 📋 목차

- [주요 기능](#-주요-기능)
- [아키텍처](#-아키텍처)
- [시작하기](#-시작하기)
- [프로젝트 구조](#-프로젝트-구조)
- [설정](#️-설정)
- [확장 가이드](#-확장-가이드)

---

## 🎯 주요 기능

| 기능 | 설명 |
|------|------|
| **LLM 에이전트** | GPT-5-mini 기반 슬롯 추출 + 대화 관리 |
| **동적 폼** | 상황에 따라 선택/입력 폼 자동 생성 |
| **슬롯 필링** | 추상적 요구 → 구체적 니즈 변환 |
| **솔루션 추천** | Top 3 솔루션 카드 + 추천 이유 |
| **모듈화 구조** | LLM/프롬프트/그래프 분리 관리 |

---

## 🏗️ 아키텍처

### 모듈 구조

```
┌─────────────────────────────────────────────────────────┐
│                    Streamlit App                         │
│                      (app.py)                            │
└───────────────────────┬─────────────────────────────────┘
                        │
┌───────────────────────┼─────────────────────────────────┐
│                   Graph Module                           │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐    │
│  │ State   │  │ Nodes   │  │ Tools   │  │ Agent   │    │
│  │ 상태관리 │  │ 노드    │  │ 도구    │  │ 에이전트 │    │
│  └─────────┘  └─────────┘  └─────────┘  └─────────┘    │
└───────────────────────┼─────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│ LLM Module  │  │  Prompts    │  │  Config     │
│ OpenAI SDK  │  │  노드별     │  │  환경설정   │
│ 클라이언트  │  │  프롬프트   │  │  API 키     │
└─────────────┘  └─────────────┘  └─────────────┘
```

### 에이전트 루프 (LangGraph 스타일)

```
사용자 입력
    │
    ▼
┌──────────────┐
│ 슬롯 추출    │ ← LLM 또는 규칙 기반
│ (extract)    │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ 라우터       │ → 다음 액션 결정
│ (router)     │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ 응답 생성    │ → 폼/메시지/추천
│ (response)   │
└──────┬───────┘
       │
       ▼
    응답 반환
```

---

## 🚀 시작하기

### 필수 요구사항

- Python 3.10+
- OpenAI API 키 (GPT-5-mini 접근 권한)

### 설치

```bash
# 1. 프로젝트 클론
git clone <repository-url>
cd ai-solution-advisor

# 2. 가상환경 생성
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. 의존성 설치
pip install -r src/requirements.txt

# 4. 환경변수 설정
cp .env.example .env
# .env 파일에서 OPENAI_API_KEY 설정
```

### 실행

```bash
cd src
streamlit run app.py
```

---

## 📁 프로젝트 구조

```
ai-solution-advisor/
│
├── .env.example              # 환경변수 템플릿
├── .env                      # 환경변수 (생성 필요)
├── .gitignore
├── README.md
│
├── src/
│   ├── app.py                # Streamlit 메인 앱
│   │
│   ├── config/               # 설정 모듈
│   │   ├── __init__.py
│   │   └── settings.py       # API 키, 모델, 슬롯 설정
│   │
│   ├── llm/                  # LLM 모듈
│   │   ├── __init__.py
│   │   └── client.py         # OpenAI SDK 클라이언트
│   │
│   ├── prompts/              # 프롬프트 모듈 (노드별 분리)
│   │   ├── __init__.py
│   │   ├── system.py         # 시스템 프롬프트
│   │   ├── slot_extraction.py# 슬롯 추출 프롬프트
│   │   ├── router.py         # 라우터/응답 프롬프트
│   │   └── recommendation.py # 추천 프롬프트
│   │
│   ├── graph/                # 에이전트 모듈
│   │   ├── __init__.py
│   │   ├── state.py          # 상태 정의
│   │   ├── tools.py          # 도구 (폼, 검색, 추천)
│   │   ├── nodes.py          # 노드 함수
│   │   └── agent.py          # 메인 에이전트
│   │
│   ├── data/
│   │   └── solutions.json    # 솔루션 데이터
│   │
│   └── requirements.txt
│
└── docs/
    └── architecture.md
```

---

## ⚙️ 설정

### 환경변수 (.env)

```bash
# LLM 설정
OPENAI_API_KEY=sk-your-key
OPENAI_MODEL=gpt-5-mini        # gpt-5-mini | gpt-5 | gpt-5-nano
OPENAI_TEMPERATURE=0.7
OPENAI_MAX_TOKENS=4000

# 앱 설정
DEBUG_MODE=true
SHOW_DEBUG_SIDEBAR=true

# 에이전트 설정
MAX_ITERATIONS=10
TOP_N_RECOMMENDATIONS=3
```

### 모델 선택 가이드

| 모델 | 특징 | 권장 용도 |
|------|------|----------|
| `gpt-5-mini` | 빠름, 저비용, 400K context | **기본 추천** |
| `gpt-5` | 고성능, 추론 강화 | 복잡한 니즈 |
| `gpt-5-nano` | 최고속, 최저비용 | 대량 처리 |

---

## 🔌 확장 가이드

### 1. 새 프롬프트 추가

```python
# prompts/my_node.py
MY_NODE_PROMPT = """
...프롬프트 내용...
"""

# prompts/__init__.py에 추가
from .my_node import MY_NODE_PROMPT
```

### 2. 새 도구 추가

```python
# graph/tools.py에 추가
class MyTool:
    def execute(self, params: Dict) -> Any:
        # 도구 로직
        pass
```

### 3. 새 노드 추가

```python
# graph/nodes.py에 추가
def my_node(state: GraphState) -> GraphState:
    # 노드 로직
    return state
```

### 4. MAD Landscape 연동

```python
# config/settings.py
MAD_LANDSCAPE_FILE = "path/to/excel.xlsx"

# graph/tools.py의 SolutionDatabase 수정
def _load_from_excel(self, path: str):
    import pandas as pd
    df = pd.read_excel(path)
    # 데이터 변환 로직
```

---

## 📅 로드맵

- [x] Phase 1: MVP - LLM 에이전트 + 동적 폼
- [ ] Phase 2: MAD Landscape 엑셀 연동
- [ ] Phase 3: 웹 검색 도구 추가
- [ ] Phase 4: 복수 니즈 지원
- [ ] Phase 5: LangGraph 완전 통합

---

*Built with ❤️ using GPT-5-mini + Streamlit*
