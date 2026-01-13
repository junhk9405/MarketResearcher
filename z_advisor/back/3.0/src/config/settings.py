"""
AI Solution Advisor - Settings
환경설정, API 키, 모델 설정 통합 관리
"""

import os
from pathlib import Path
from typing import Optional, Literal
from dataclasses import dataclass, field
from dotenv import load_dotenv

# ============================================================
# 경로 설정
# ============================================================

ROOT_DIR = Path(__file__).parent.parent.parent
SRC_DIR = Path(__file__).parent.parent
DATA_DIR = SRC_DIR / "data"

# .env 로드
load_dotenv(ROOT_DIR / ".env")
load_dotenv(SRC_DIR / ".env")


# ============================================================
# LLM 설정
# ============================================================

@dataclass
class LLMConfig:
    """LLM 모델 설정"""
    
    # API Provider
    provider: Literal["openai", "anthropic"] = "openai"
    
    # OpenAI 설정
    openai_api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    openai_temperature: float = field(default_factory=lambda: float(os.getenv("OPENAI_TEMPERATURE", "0.7")))
    openai_max_tokens: int = field(default_factory=lambda: int(os.getenv("OPENAI_MAX_TOKENS", "4000")))
    
    # Anthropic 설정 (확장용)
    anthropic_api_key: Optional[str] = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY"))
    anthropic_model: str = field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-3-sonnet-20240229"))
    
    # Perplexity 설정 (웹 검색)
    perplexity_api_key: Optional[str] = field(default_factory=lambda: os.getenv("PERPLEXITY_API_KEY"))
    perplexity_model: str = field(default_factory=lambda: os.getenv("PERPLEXITY_MODEL", "sonar"))
    
    def is_configured(self) -> bool:
        """API가 설정되어 있는지 확인"""
        if self.provider == "openai":
            return self.openai_api_key is not None and len(self.openai_api_key) > 0
        elif self.provider == "anthropic":
            return self.anthropic_api_key is not None and len(self.anthropic_api_key) > 0
        return False
    
    def is_perplexity_configured(self) -> bool:
        """Perplexity API가 설정되어 있는지 확인"""
        return self.perplexity_api_key is not None and len(self.perplexity_api_key) > 0
    
    def get_model_name(self) -> str:
        """현재 사용 중인 모델명 반환"""
        if self.provider == "openai":
            return self.openai_model
        return self.anthropic_model


# ============================================================
# 앱 설정
# ============================================================

@dataclass
class AppConfig:
    """앱 관련 설정"""
    
    name: str = "AI Solution Advisor"
    version: str = "2.0.0"
    description: str = "최적의 IT/AI 솔루션을 찾아드립니다"
    
    debug_mode: bool = field(default_factory=lambda: os.getenv("DEBUG_MODE", "false").lower() == "true")
    show_debug_sidebar: bool = field(default_factory=lambda: os.getenv("SHOW_DEBUG_SIDEBAR", "true").lower() == "true")


# ============================================================
# 슬롯 설정
# ============================================================

@dataclass
class SlotConfig:
    """슬롯 필링 설정 - IT 컨설턴트 수준"""
    
    # 필수 슬롯 (최소한 이것들은 파악해야 추천 가능)
    required_slots: list = field(default_factory=lambda: [
        "category",           # 기술 분야
        "purpose",            # 도입 목적/해결하려는 문제
        "user_scale",         # 사용 규모
        "budget_range"        # 예산 범위
    ])
    
    # 중요 슬롯 (추천 품질 향상)
    important_slots: list = field(default_factory=lambda: [
        "subcategory",        # 세부 기술 영역
        "data_integration",   # 데이터 연동 대상
        "infrastructure",     # 인프라 환경
        "timeline"            # 도입 시기
    ])
    
    # 선택 슬롯 (있으면 좋은 정보)
    optional_slots: list = field(default_factory=lambda: [
        "current_system",     # 현재 사용 중인 시스템
        "tech_capability",    # 내부 기술 역량
        "security_level",     # 보안 요구 수준
        "operation_model",    # 운영 방식
        "success_criteria",   # 성공 기준/KPI
        "constraints",        # 제약사항
        "priority"            # 우선순위
    ])
    
    # 슬롯 레이블 (한국어)
    slot_labels: dict = field(default_factory=lambda: {
        # 필수
        "category": "기술 분야",
        "purpose": "도입 목적",
        "user_scale": "사용 규모",
        "budget_range": "예산 범위",
        # 중요
        "subcategory": "세부 영역",
        "data_integration": "데이터 연동",
        "infrastructure": "인프라 환경",
        "timeline": "도입 시기",
        # 선택
        "current_system": "현재 시스템",
        "tech_capability": "기술 역량",
        "security_level": "보안 요구",
        "operation_model": "운영 방식",
        "success_criteria": "성공 기준",
        "constraints": "제약사항",
        "priority": "우선순위"
    })
    
    # 슬롯별 질문 가이드 (LLM이 참고)
    slot_questions: dict = field(default_factory=lambda: {
        "category": "어떤 분야의 솔루션을 찾고 계신가요?",
        "subcategory": "구체적으로 어떤 기술/영역에 관심 있으신가요?",
        "purpose": "이 솔루션으로 어떤 문제를 해결하고 싶으신가요? / 도입 목적이 무엇인가요?",
        "user_scale": "몇 명 정도가 사용할 예정인가요? / 어떤 규모로 적용하실 건가요?",
        "data_integration": "연동해야 할 시스템이나 데이터가 있나요? (ERP, DB, API 등)",
        "infrastructure": "클라우드와 온프레미스 중 어떤 환경을 선호하시나요?",
        "tech_capability": "내부에 개발자나 IT 담당자가 있으신가요?",
        "current_system": "현재 사용 중인 관련 시스템이 있나요?",
        "security_level": "보안 요구사항이 있으신가요? (망분리, 인증 등)",
        "operation_model": "직접 운영하실 건가요, 외주 운영을 고려하시나요?",
        "budget_range": "예산은 대략 어느 정도로 생각하고 계신가요?",
        "timeline": "언제까지 도입을 완료하고 싶으신가요?",
        "success_criteria": "도입 후 어떤 성과를 기대하시나요?",
        "constraints": "도입 시 특별히 고려해야 할 제약사항이 있나요?"
    })
    
    # 카테고리 옵션
    category_options: list = field(default_factory=lambda: [
        "스마트팩토리",
        "데이터분석/BI",
        "업무자동화/RPA",
        "AI/ML",
        "클라우드",
        "보안",
        "협업/커뮤니케이션",
        "고객관리/CRM"
    ])
    
    # 예산 옵션
    budget_options: list = field(default_factory=lambda: [
        "5천만원 미만",
        "5천만원 ~ 1억",
        "1억 ~ 2억",
        "2억 ~ 5억",
        "5억 이상",
        "아직 미정"
    ])
    
    # 규모 옵션
    scale_options: list = field(default_factory=lambda: [
        "소규모 (10명 이하)",
        "중규모 (10~50명)",
        "대규모 (50~200명)",
        "전사 (200명 이상)"
    ])
    
    # 인프라 옵션
    infrastructure_options: list = field(default_factory=lambda: [
        "클라우드 (AWS/Azure/GCP)",
        "온프레미스 (자체 서버)",
        "하이브리드",
        "잘 모르겠음"
    ])
    
    # 타임라인 옵션
    timeline_options: list = field(default_factory=lambda: [
        "즉시 (1개월 내)",
        "3개월 내",
        "6개월 내",
        "1년 내",
        "아직 미정"
    ])


# ============================================================
# 그래프 설정
# ============================================================

@dataclass
class GraphConfig:
    """LangGraph 에이전트 설정"""
    
    # 최대 반복 횟수 (무한 루프 방지)
    max_iterations: int = field(default_factory=lambda: int(os.getenv("MAX_ITERATIONS", "10")))
    
    # 추천 개수
    top_n_recommendations: int = field(default_factory=lambda: int(os.getenv("TOP_N_RECOMMENDATIONS", "3")))
    
    # 검색 설정
    enable_web_search: bool = field(default_factory=lambda: os.getenv("ENABLE_WEB_SEARCH", "false").lower() == "true")


# ============================================================
# 통합 설정
# ============================================================

@dataclass
class Settings:
    """전체 설정 통합"""
    
    llm: LLMConfig = field(default_factory=LLMConfig)
    app: AppConfig = field(default_factory=AppConfig)
    slot: SlotConfig = field(default_factory=SlotConfig)
    graph: GraphConfig = field(default_factory=GraphConfig)
    
    # 경로
    root_dir: Path = ROOT_DIR
    src_dir: Path = SRC_DIR
    data_dir: Path = DATA_DIR


# 전역 설정 인스턴스
settings = Settings()
