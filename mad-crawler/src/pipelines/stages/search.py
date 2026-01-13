"""
Stage 1: Brave 검색
"""
import time
from typing import List, Tuple

from src.core.config import Config
from src.core.models import CompanyRecord, SearchResult
from src.adapters.brave import BraveSearchClient
from src.storage import FileSystemStorage
from src.observability.logger import PipelineLogger


async def run_search_stage(
    company: CompanyRecord,
    config: Config,
    storage: FileSystemStorage,
    logger: PipelineLogger
) -> Tuple[List[SearchResult], float]:
    """
    회사에 대한 검색 스테이지 실행
    
    Args:
        company: 회사 정보
        config: 설정
        storage: 저장소
        logger: 로거
        
    Returns:
        (검색 결과 목록, 소요시간)
    """
    start_time = time.time()
    
    # Brave 클라이언트 생성
    brave_client = BraveSearchClient(config)
    
    all_results: List[SearchResult] = []
    
    # 키워드별 검색
    for keyword in config.keywords:
        try:
            results = await brave_client.search(
                company_id=company.company_id,
                company_name=company.name,
                keyword=keyword,
                subcategory=company.subcategory,
                include_subcategory=config.search_include_subcategory
            )
            all_results.extend(results)
            
            logger.log_event(
                level="DEBUG",
                company_id=company.company_id,
                company_name=company.name,
                stage="search",
                status="keyword_complete",
                details={
                    "keyword": keyword,
                    "results_count": len(results)
                }
            )
            
        except Exception as e:
            logger.log_event(
                level="WARNING",
                company_id=company.company_id,
                company_name=company.name,
                stage="search",
                status="keyword_failed",
                error_type=type(e).__name__,
                error_message=str(e),
                details={"keyword": keyword}
            )
            # 개별 키워드 실패는 계속 진행
            continue
    
    # 결과 저장
    if all_results:
        storage.save_search_results(company.company_id, all_results)
        storage.save_company_meta(company)
    
    elapsed = time.time() - start_time
    
    logger.log_event(
        level="INFO",
        company_id=company.company_id,
        company_name=company.name,
        stage="search",
        status="completed",
        latency_ms=int(elapsed * 1000),
        details={
            "total_results": len(all_results),
            "keywords_count": len(config.keywords)
        }
    )
    
    return all_results, elapsed
