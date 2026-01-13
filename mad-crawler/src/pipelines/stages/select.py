"""
Stage 2: LLM 링크 선별
"""
import time
from typing import List, Dict, Tuple
from collections import defaultdict

from src.core.config import Config
from src.core.models import (
    CompanyRecord, 
    SearchResult, 
    CandidateLink,
    LinkSelectionResult
)
from src.core.utils import normalize_url, extract_domain
from src.core.errors import OpenAIAPIError
from src.adapters.openai import OpenAIClient
from src.storage import FileSystemStorage
from src.observability.logger import PipelineLogger


def consolidate_candidates(
    search_results: List[SearchResult],
    blacklist_domains: List[str] = None
) -> List[CandidateLink]:
    """
    검색 결과를 후보 링크로 통합/정제
    
    - URL 정규화
    - 중복 URL 제거
    - 도메인 블랙리스트 필터링
    - 메타데이터 통합
    """
    blacklist = set(blacklist_domains or [])
    
    # URL별 결과 그룹핑
    url_groups: Dict[str, List[SearchResult]] = defaultdict(list)
    
    for result in search_results:
        normalized = normalize_url(result.url)
        
        # 블랙리스트 도메인 필터
        domain = extract_domain(result.url)
        if domain in blacklist:
            continue
        
        url_groups[normalized].append(result)
    
    # 후보 링크 생성
    candidates: List[CandidateLink] = []
    
    for url, results in url_groups.items():
        # 최초 결과에서 기본 정보 가져오기
        first = results[0]
        
        # 키워드 목록 (중복 제거)
        keywords = list(set(r.keyword for r in results))
        
        # 최고 순위
        best_rank = min(r.rank for r in results)
        
        candidate = CandidateLink(
            url=first.url,  # 원본 URL 유지
            title=first.title,
            snippet=first.snippet,
            domain=extract_domain(first.url),
            source_keywords=keywords,
            best_rank=best_rank,
            occurrence_count=len(results)
        )
        candidates.append(candidate)
    
    # 순위/등장횟수로 정렬
    candidates.sort(key=lambda c: (c.best_rank, -c.occurrence_count))
    
    return candidates


async def run_select_stage(
    company: CompanyRecord,
    config: Config,
    storage: FileSystemStorage,
    logger: PipelineLogger
) -> Tuple[LinkSelectionResult, float]:
    """
    링크 선별 스테이지 실행
    
    Args:
        company: 회사 정보
        config: 설정
        storage: 저장소
        logger: 로거
        
    Returns:
        (선별 결과, 소요시간)
    """
    start_time = time.time()
    
    # 검색 결과 로드
    search_results = storage.load_search_results(company.company_id)
    
    if not search_results:
        logger.log_event(
            level="WARNING",
            company_id=company.company_id,
            company_name=company.name,
            stage="select",
            status="no_search_results"
        )
        
        empty_result = LinkSelectionResult(
            company_id=company.company_id,
            company_name=company.name,
            subcategory=company.subcategory,
            selected=[],
            rejected=[],
            total_candidates=0
        )
        storage.save_selected_links(company.company_id, empty_result)
        return empty_result, 0.0
    
    # 후보 통합
    candidates = consolidate_candidates(search_results)
    
    # 후보 저장
    storage.save_candidates(company.company_id, candidates)
    
    logger.log_event(
        level="DEBUG",
        company_id=company.company_id,
        company_name=company.name,
        stage="select",
        status="candidates_ready",
        details={
            "search_results": len(search_results),
            "unique_candidates": len(candidates)
        }
    )
    
    # LLM 선별
    openai_client = OpenAIClient(config)
    
    try:
        result = await openai_client.select_links(
            company=company,
            candidates=candidates
        )
        
        # 결과 저장
        storage.save_selected_links(company.company_id, result)
        
        elapsed = time.time() - start_time
        
        logger.log_event(
            level="INFO",
            company_id=company.company_id,
            company_name=company.name,
            stage="select",
            status="completed",
            latency_ms=int(elapsed * 1000),
            details={
                "candidates": len(candidates),
                "selected": len(result.selected),
                "rejected": len(result.rejected)
            }
        )
        
        return result, elapsed
        
    except Exception as e:
        elapsed = time.time() - start_time
        details = None
        if isinstance(e, OpenAIAPIError) and e.details:
            details = {"error_details": e.details}
        
        logger.log_event(
            level="ERROR",
            company_id=company.company_id,
            company_name=company.name,
            stage="select",
            status="failed",
            latency_ms=int(elapsed * 1000),
            details=details,
            error_type=type(e).__name__,
            error_message=str(e)
        )
        raise
