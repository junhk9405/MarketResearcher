"""
Brave Search API 클라이언트
"""
import asyncio
import time
from datetime import datetime
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.core.config import Config
from src.core.models import SearchResult
from src.core.errors import BraveAPIError, RateLimitError
from src.core.utils import extract_domain


class BraveSearchClient:
    """Brave Search API 클라이언트"""
    
    BASE_URL = "https://api.search.brave.com/res/v1/web/search"
    
    def __init__(self, config: Config):
        self.config = config
        self.api_key = config.brave_api_key
        self.rate_limit_sec = config.brave_rate_limit_sec
        self.max_results = config.brave_max_results
        self.ssl_verify = config.network_ssl_verify
        
        self._last_request_time: float = 0
        self._lock = asyncio.Lock()
    
    async def _rate_limit(self) -> None:
        """레이트 리밋 적용"""
        async with self._lock:
            now = time.time()
            elapsed = now - self._last_request_time
            
            if elapsed < self.rate_limit_sec:
                wait_time = self.rate_limit_sec - elapsed
                await asyncio.sleep(wait_time)
            
            self._last_request_time = time.time()
    
    def _build_headers(self) -> Dict[str, str]:
        """API 요청 헤더 생성"""
        return {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": self.api_key,
            "Cache-Control": "no-cache",  # ← 이거 추가!
        }
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError))
    )
    async def _search_request(
        self, 
        query: str, 
        count: int = 10
    ) -> Dict[str, Any]:
        """단일 검색 요청"""
        await self._rate_limit()
        
        params = {
            "q": query,
            "count": count,
        }
        
        async with httpx.AsyncClient(verify=self.ssl_verify) as client:
            try:
                response = await client.get(
                    self.BASE_URL,
                    params=params,
                    headers=self._build_headers(),
                    timeout=30.0
                )
                
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", 60))
                    raise RateLimitError(
                        f"Rate limit exceeded for query: {query}",
                        retry_after=retry_after
                    )
                
                response.raise_for_status()
                return response.json()
                
            except httpx.HTTPStatusError as e:
                raise BraveAPIError(
                    f"HTTP error {e.response.status_code}",
                    status_code=e.response.status_code,
                    query=query,
                    cause=e
                )
            except httpx.TimeoutException as e:
                raise BraveAPIError(
                    f"Request timeout for query: {query}",
                    query=query,
                    cause=e
                )
    
    def _parse_results(
        self, 
        response_data: Dict[str, Any],
        company_id: str,
        query: str,
        keyword: str
    ) -> List[SearchResult]:
        """API 응답을 SearchResult 목록으로 변환"""
        results = []
        
        web_results = response_data.get("web", {}).get("results", [])
        
        for rank, item in enumerate(web_results[:self.max_results], start=1):
            url = item.get("url", "")
            
            result = SearchResult(
                company_id=company_id,
                query=query,
                keyword=keyword,
                rank=rank,
                title=item.get("title", ""),
                url=url,
                snippet=item.get("description", ""),
                domain=extract_domain(url),
                fetched_at=datetime.utcnow()
            )
            results.append(result)
        
        return results
    
    async def search(
        self,
        company_id: str,
        company_name: str,
        keyword: str,
        subcategory: Optional[str] = None,
        include_subcategory: bool = False
    ) -> List[SearchResult]:
        """
        회사 키워드 기반 검색 수행
        
        Args:
            company_id: 회사 ID
            company_name: 회사명
            keyword: 검색 키워드
            subcategory: 소분류 (옵션)
            include_subcategory: 쿼리에 소분류 포함 여부
            
        Returns:
            검색 결과 목록
        """
        # 쿼리 생성
        if include_subcategory and subcategory:
            query = f"{company_name} {subcategory} {keyword}"
        else:
            query = f"{company_name} {keyword}"
        
        try:
            response_data = await self._search_request(query, self.max_results)
            return self._parse_results(response_data, company_id, query, keyword)
            
        except RateLimitError:
            raise
        except BraveAPIError:
            raise
        except Exception as e:
            raise BraveAPIError(
                f"Unexpected error during search: {str(e)}",
                query=query,
                cause=e
            )
    
    async def search_company(
        self,
        company_id: str,
        company_name: str,
        keywords: List[str],
        subcategory: Optional[str] = None,
        include_subcategory: bool = False
    ) -> List[SearchResult]:
        """
        회사에 대해 모든 키워드로 검색 수행
        
        Args:
            company_id: 회사 ID
            company_name: 회사명
            keywords: 검색 키워드 목록
            subcategory: 소분류
            include_subcategory: 쿼리에 소분류 포함 여부
            
        Returns:
            모든 키워드 검색 결과 통합 목록
        """
        all_results = []
        
        for keyword in keywords:
            try:
                results = await self.search(
                    company_id=company_id,
                    company_name=company_name,
                    keyword=keyword,
                    subcategory=subcategory,
                    include_subcategory=include_subcategory
                )
                all_results.extend(results)
                
            except Exception as e:
                # 개별 키워드 실패는 로깅하고 계속 진행
                # 로깅은 호출자가 처리
                raise
        
        return all_results