"""
데이터 모델 정의 (Pydantic 기반)
"""
import hashlib
from datetime import datetime
from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field, computed_field

from src.core.utils import extract_domain, hash_string


class StageStatus(str, Enum):
    """스테이지 실행 상태"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class CompanyRecord(BaseModel):
    """회사 레코드"""
    company_id: str = Field(description="해시 기반 고유 ID")
    name: str = Field(description="회사명")
    category: str = Field(description="대분류")
    subcategory: str = Field(description="소분류")
    founded_year: Optional[str] = Field(default=None, description="설립연도")
    location: Optional[str] = Field(default=None, description="본사위치")
    funding: Optional[str] = Field(default=None, description="투자금")
    description: Optional[str] = Field(default=None, description="사업내용")
    website: Optional[str] = Field(default=None, description="웹사이트")
    row_index: int = Field(default=0, description="원본 CSV 행 번호")
    source_row_indices: List[int] = Field(default_factory=list, description="CSV row indices merged")
    
    @classmethod
    def generate_id(
        cls,
        name: str,
        subcategory: str,
        website: Optional[str] = None,
        salt: Optional[str] = None
    ) -> str:
        """?? ID ?? (??? + ??? + ??? ?? ??)"""
        def normalize(value: str) -> str:
            return " ".join(str(value).strip().lower().split()) if value else ""

        domain = extract_domain(website) if website else ""
        base = "|".join([
            normalize(name),
            normalize(subcategory),
            normalize(domain)
        ])
        if salt:
            base = f"{base}|{salt}"
        return hash_string(base, length=12)
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "company_id": "abc123def456",
                "name": "테스트회사",
                "category": "AI/ML",
                "subcategory": "자연어처리",
                "founded_year": "2020",
                "location": "서울",
                "funding": "100억",
                "description": "AI 기반 솔루션 제공",
                "website": "https://example.com",
            }
        }
    }


class SearchResult(BaseModel):
    """Brave 검색 결과"""
    company_id: str
    query: str = Field(description="검색 쿼리 전문")
    keyword: str = Field(description="사용된 키워드")
    rank: int = Field(description="검색 결과 순위 (1부터)")
    title: str = Field(description="검색 결과 제목")
    url: str = Field(description="검색 결과 URL")
    snippet: str = Field(description="검색 결과 스니펫")
    domain: str = Field(description="도메인")
    fetched_at: datetime = Field(default_factory=datetime.utcnow)
    
    model_config = {"extra": "allow"}


class CandidateLink(BaseModel):
    """후보 링크 (중복 제거 및 통합 후)"""
    url: str
    title: str
    snippet: str
    domain: str
    source_keywords: List[str] = Field(default_factory=list, description="이 링크가 나온 키워드 목록")
    best_rank: int = Field(description="가장 높은 순위")
    occurrence_count: int = Field(default=1, description="등장 횟수")
    
    @computed_field
    @property
    def normalized_url(self) -> str:
        """정규화된 URL (utm 파라미터 등 제거)"""
        from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
        
        parsed = urlparse(self.url)
        params = parse_qs(parsed.query)
        
        # UTM 파라미터 제거
        filtered_params = {
            k: v for k, v in params.items() 
            if not k.startswith("utm_")
        }
        
        new_query = urlencode(filtered_params, doseq=True)
        return urlunparse(parsed._replace(query=new_query))


class SelectedLink(BaseModel):
    """LLM이 선별한 링크"""
    url: str
    reason: str = Field(description="선별 이유")
    confidence: float = Field(ge=0.0, le=1.0, description="신뢰도 점수")


class RejectedLink(BaseModel):
    """LLM이 거부한 링크"""
    url: str
    reason: str = Field(description="거부 이유")


class LinkSelectionResult(BaseModel):
    """LLM 링크 선별 결과"""
    company_id: str
    company_name: str
    subcategory: str
    selected: List[SelectedLink] = Field(default_factory=list)
    rejected: List[RejectedLink] = Field(default_factory=list)
    selected_at: datetime = Field(default_factory=datetime.utcnow)
    total_candidates: int = Field(default=0, description="총 후보 수")
    
    model_config = {"extra": "allow"}


class CrawledDocument(BaseModel):
    """크롤링된 문서"""
    doc_id: str = Field(description="URL 해시 기반 ID")
    company_id: str
    url: str
    domain: str
    title: Optional[str] = None
    cleaned_text: str = Field(default="", description="정제된 본문 텍스트")
    raw_html: Optional[str] = Field(default=None, description="원본 HTML (선택)")
    published_at: Optional[datetime] = None
    crawled_at: datetime = Field(default_factory=datetime.utcnow)
    source_query: Dict[str, Any] = Field(
        default_factory=dict, 
        description="출처 정보 (keyword, query, rank, snippet)"
    )
    text_length: int = Field(default=0, description="본문 길이")
    success: bool = Field(default=True)
    error_message: Optional[str] = None
    
    @classmethod
    def generate_doc_id(cls, url: str) -> str:
        """문서 ID 생성 (URL 해시)"""
        return hashlib.md5(url.encode()).hexdigest()[:16]
    
    model_config = {"extra": "allow"}


class StageCheckpoint(BaseModel):
    """스테이지별 체크포인트"""
    status: StageStatus = StageStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    result_count: int = 0


class CompanyCheckpoint(BaseModel):
    """회사별 체크포인트"""
    company_id: str
    company_name: str
    search: StageCheckpoint = Field(default_factory=StageCheckpoint)
    select: StageCheckpoint = Field(default_factory=StageCheckpoint)
    crawl: StageCheckpoint = Field(default_factory=StageCheckpoint)


class RunCheckpoint(BaseModel):
    """실행 전체 체크포인트"""
    run_id: str
    started_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    total_companies: int = 0
    completed_companies: int = 0
    failed_companies: int = 0
    companies: Dict[str, CompanyCheckpoint] = Field(default_factory=dict)
    
    def get_company_checkpoint(self, company_id: str, company_name: str) -> CompanyCheckpoint:
        """회사 체크포인트 가져오기 또는 생성"""
        if company_id not in self.companies:
            self.companies[company_id] = CompanyCheckpoint(
                company_id=company_id,
                company_name=company_name
            )
        return self.companies[company_id]


class LogEntry(BaseModel):
    """로그 엔트리"""
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    level: str = Field(default="INFO")
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    stage: Optional[str] = None
    status: Optional[str] = None
    latency_ms: Optional[int] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class RunSummary(BaseModel):
    """실행 요약"""
    run_id: str
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    total_companies: int
    successful_companies: int
    failed_companies: int
    stages: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    errors: List[Dict[str, str]] = Field(default_factory=list)
