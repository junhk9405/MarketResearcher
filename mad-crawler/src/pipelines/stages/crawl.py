"""
Stage 3: 크롤링
"""
import time
from typing import List, Tuple

from src.core.config import Config
from src.core.models import CompanyRecord, CrawledDocument
from src.adapters.crawl import Crawl4AIClient
from src.storage import FileSystemStorage
from src.observability.logger import PipelineLogger


async def run_crawl_stage(
    company: CompanyRecord,
    config: Config,
    storage: FileSystemStorage,
    logger: PipelineLogger,
    crawl_client: Crawl4AIClient = None
) -> Tuple[List[CrawledDocument], float]:
    """
    크롤링 스테이지 실행
    
    Args:
        company: 회사 정보
        config: 설정
        storage: 저장소
        logger: 로거
        crawl_client: 재사용할 크롤 클라이언트 (옵션)
        
    Returns:
        (크롤링 문서 목록, 소요시간)
    """
    start_time = time.time()
    
    # 선별된 링크 로드
    selection_result = storage.load_selected_links(company.company_id)
    
    if not selection_result or not selection_result.selected:
        logger.log_event(
            level="WARNING",
            company_id=company.company_id,
            company_name=company.name,
            stage="crawl",
            status="no_selected_links"
        )
        return [], 0.0
    
    selected_links = selection_result.selected
    
    logger.log_event(
        level="DEBUG",
        company_id=company.company_id,
        company_name=company.name,
        stage="crawl",
        status="starting",
        details={"links_count": len(selected_links)}
    )
    
    # 크롤러 생성 또는 재사용
    own_client = crawl_client is None
    if own_client:
        crawl_client = Crawl4AIClient(config)
    
    try:
        # 크롤링 실행
        documents = await crawl_client.crawl_links(
            company=company,
            selected_links=selected_links
        )
        
        # 결과 저장
        storage.save_crawled_documents(company.company_id, documents)
        
        # 성공/실패 분리
        success_docs = [d for d in documents if d.success]
        failed_docs = [d for d in documents if not d.success]
        
        # 인덱스 생성
        storage.build_company_index(company.company_id)
        
        elapsed = time.time() - start_time
        
        logger.log_event(
            level="INFO",
            company_id=company.company_id,
            company_name=company.name,
            stage="crawl",
            status="completed",
            latency_ms=int(elapsed * 1000),
            details={
                "total": len(documents),
                "success": len(success_docs),
                "failed": len(failed_docs),
                "total_text_length": sum(d.text_length for d in success_docs)
            }
        )
        
        # 개별 실패 로깅
        for doc in failed_docs:
            logger.log_event(
                level="WARNING",
                company_id=company.company_id,
                company_name=company.name,
                stage="crawl",
                status="url_failed",
                details={
                    "url": doc.url,
                    "error": doc.error_message
                }
            )
        
        return documents, elapsed
        
    except Exception as e:
        elapsed = time.time() - start_time
        
        logger.log_event(
            level="ERROR",
            company_id=company.company_id,
            company_name=company.name,
            stage="crawl",
            status="failed",
            latency_ms=int(elapsed * 1000),
            error_type=type(e).__name__,
            error_message=str(e)
        )
        raise
        
    finally:
        # 자체 생성한 클라이언트만 종료
        if own_client and crawl_client:
            await crawl_client.close()
