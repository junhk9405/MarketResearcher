"""
커스텀 예외 클래스 정의
"""
from typing import Optional, Dict, Any


class MADCrawlerError(Exception):
    """기본 예외 클래스"""
    
    def __init__(
        self, 
        message: str, 
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None
    ):
        super().__init__(message)
        self.message = message
        self.details = details or {}
        self.cause = cause
    
    def __str__(self) -> str:
        result = self.message
        if self.details:
            result += f" | Details: {self.details}"
        if self.cause:
            result += f" | Cause: {self.cause}"
        return result


class ConfigError(MADCrawlerError):
    """설정 관련 에러"""
    pass


class ValidationError(MADCrawlerError):
    """데이터 검증 에러"""
    pass


class BraveAPIError(MADCrawlerError):
    """Brave Search API 에러"""
    
    def __init__(
        self, 
        message: str, 
        status_code: Optional[int] = None,
        query: Optional[str] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.status_code = status_code
        self.query = query


class OpenAIAPIError(MADCrawlerError):
    """OpenAI API 에러"""
    
    def __init__(
        self, 
        message: str, 
        model: Optional[str] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.model = model


class CrawlError(MADCrawlerError):
    """크롤링 에러"""
    
    def __init__(
        self, 
        message: str, 
        url: Optional[str] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.url = url


class StorageError(MADCrawlerError):
    """저장소 에러"""
    
    def __init__(
        self, 
        message: str, 
        path: Optional[str] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.path = path


class RateLimitError(MADCrawlerError):
    """레이트 리밋 에러"""
    
    def __init__(
        self, 
        message: str, 
        retry_after: Optional[int] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class PipelineError(MADCrawlerError):
    """파이프라인 실행 에러"""
    
    def __init__(
        self, 
        message: str, 
        stage: Optional[str] = None,
        company_id: Optional[str] = None,
        **kwargs
    ):
        super().__init__(message, **kwargs)
        self.stage = stage
        self.company_id = company_id
