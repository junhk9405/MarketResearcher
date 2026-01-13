"""
crawl4ai 래퍼 클라이언트
"""
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any

from src.core.config import Config
from src.core.models import (
    CompanyRecord,
    SelectedLink,
    CrawledDocument
)
from src.core.errors import CrawlError
from src.core.utils import extract_domain


class Crawl4AIClient:
    """crawl4ai 래퍼 클라이언트"""
    
    def __init__(self, config: Config):
        self.config = config
        self.concurrency = config.crawl_concurrency
        self.timeout = config.crawl_timeout_sec
        self.min_text_chars = config.crawl_min_text_chars
        self.ssl_verify = config.network_ssl_verify
        
        self._crawler = None
        self._browser_config = None
        self._run_config = None
    
    async def _get_crawler(self):
        """크롤러 인스턴스 가져오기 (lazy init)"""
        if self._crawler is None:
            try:
                from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
                
                self._browser_config = BrowserConfig(
                    headless=True,
                    verbose=False,
                )
                
                self._run_config = CrawlerRunConfig(
                    cache_mode=CacheMode.BYPASS,
                    # SSL 검증 우회는 BrowserConfig에서 설정
                )
                
                self._crawler = AsyncWebCrawler(config=self._browser_config)
                await self._crawler.start()
                
            except ImportError as e:
                raise CrawlError(
                    "crawl4ai is not installed. Run: pip install crawl4ai && crawl4ai-setup",
                    cause=e
                )
        
        return self._crawler
    
    async def close(self):
        """크롤러 종료"""
        if self._crawler is not None:
            try:
                await self._crawler.close()
            except Exception:
                pass
            self._crawler = None
    
    async def crawl_url(
        self,
        url: str,
        company_id: str,
        source_info: Optional[Dict[str, Any]] = None
    ) -> CrawledDocument:
        """
        단일 URL 크롤링
        
        Args:
            url: 크롤링할 URL
            company_id: 회사 ID
            source_info: 출처 정보 (keyword, query, rank, snippet)
            
        Returns:
            크롤링 결과 문서
        """
        doc_id = CrawledDocument.generate_doc_id(url)
        domain = extract_domain(url)
        
        try:
            crawler = await self._get_crawler()
            
            # 크롤링 실행
            result = await asyncio.wait_for(
                crawler.arun(url=url, config=self._run_config),
                timeout=self.timeout
            )
            
            if not result.success:
                return CrawledDocument(
                    doc_id=doc_id,
                    company_id=company_id,
                    url=url,
                    domain=domain,
                    cleaned_text="",
                    crawled_at=datetime.utcnow(),
                    source_query=source_info or {},
                    text_length=0,
                    success=False,
                    error_message=result.error_message or "Unknown crawl error"
                )
            
            # 마크다운 추출
            markdown_text = ""
            if hasattr(result, 'markdown'):
                if hasattr(result.markdown, 'raw_markdown'):
                    markdown_text = result.markdown.raw_markdown or ""
                elif isinstance(result.markdown, str):
                    markdown_text = result.markdown
            
            # 최소 텍스트 길이 검증
            text_length = len(markdown_text)
            if text_length < self.min_text_chars:
                return CrawledDocument(
                    doc_id=doc_id,
                    company_id=company_id,
                    url=url,
                    domain=domain,
                    title=getattr(result, 'title', None),
                    cleaned_text=markdown_text,
                    crawled_at=datetime.utcnow(),
                    source_query=source_info or {},
                    text_length=text_length,
                    success=False,
                    error_message=f"Text too short: {text_length} chars (min: {self.min_text_chars})"
                )
            
            return CrawledDocument(
                doc_id=doc_id,
                company_id=company_id,
                url=url,
                domain=domain,
                title=getattr(result, 'title', None),
                cleaned_text=markdown_text,
                raw_html=result.html if hasattr(result, 'html') else None,
                crawled_at=datetime.utcnow(),
                source_query=source_info or {},
                text_length=text_length,
                success=True
            )
            
        except asyncio.TimeoutError:
            return CrawledDocument(
                doc_id=doc_id,
                company_id=company_id,
                url=url,
                domain=domain,
                cleaned_text="",
                crawled_at=datetime.utcnow(),
                source_query=source_info or {},
                text_length=0,
                success=False,
                error_message=f"Timeout after {self.timeout}s"
            )
        except Exception as e:
            return CrawledDocument(
                doc_id=doc_id,
                company_id=company_id,
                url=url,
                domain=domain,
                cleaned_text="",
                crawled_at=datetime.utcnow(),
                source_query=source_info or {},
                text_length=0,
                success=False,
                error_message=str(e)
            )
    
    async def crawl_links(
        self,
        company: CompanyRecord,
        selected_links: List[SelectedLink]
    ) -> List[CrawledDocument]:
        """
        선별된 링크들 크롤링 (동시성 제한)
        
        Args:
            company: 회사 정보
            selected_links: 선별된 링크 목록
            
        Returns:
            크롤링된 문서 목록
        """
        if not selected_links:
            return []
        
        # 세마포어로 동시성 제한
        semaphore = asyncio.Semaphore(self.concurrency)
        
        async def crawl_with_limit(link: SelectedLink) -> CrawledDocument:
            async with semaphore:
                source_info = {
                    "reason": link.reason,
                    "confidence": link.confidence
                }
                return await self.crawl_url(
                    url=link.url,
                    company_id=company.company_id,
                    source_info=source_info
                )
        
        # 병렬 크롤링
        tasks = [crawl_with_limit(link) for link in selected_links]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 결과 처리
        documents = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # 예외를 실패 문서로 변환
                link = selected_links[i]
                documents.append(CrawledDocument(
                    doc_id=CrawledDocument.generate_doc_id(link.url),
                    company_id=company.company_id,
                    url=link.url,
                    domain=extract_domain(link.url),
                    cleaned_text="",
                    crawled_at=datetime.utcnow(),
                    source_query={"reason": link.reason},
                    text_length=0,
                    success=False,
                    error_message=str(result)
                ))
            else:
                documents.append(result)
        
        return documents
