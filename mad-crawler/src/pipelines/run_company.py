"""
단일 회사 파이프라인 실행
"""
import time
from typing import Optional, Set
from dataclasses import dataclass

from src.core.config import Config
from src.core.models import CompanyRecord, StageStatus
from src.storage import FileSystemStorage, CheckpointManager
from src.observability.logger import PipelineLogger
from src.adapters.crawl import Crawl4AIClient

from .stages import run_search_stage, run_select_stage, run_crawl_stage


@dataclass
class CompanyPipelineResult:
    """회사 파이프라인 실행 결과"""
    company_id: str
    company_name: str
    success: bool
    stages_completed: Set[str]
    stages_failed: Set[str]
    stages_skipped: Set[str]
    total_time: float
    error: Optional[str] = None


async def run_company_pipeline(
    company: CompanyRecord,
    config: Config,
    storage: FileSystemStorage,
    checkpoint: CheckpointManager,
    logger: PipelineLogger,
    stages: Set[str] = None,
    resume: bool = True,
    force: bool = False,
    crawl_client: Crawl4AIClient = None
) -> CompanyPipelineResult:
    """
    단일 회사에 대한 전체 파이프라인 실행
    
    Args:
        company: 회사 정보
        config: 설정
        storage: 저장소
        checkpoint: 체크포인트 매니저
        logger: 로거
        stages: 실행할 스테이지 집합 (None이면 전체)
        resume: 완료된 스테이지 스킵 여부
        force: 강제 재실행 여부
        crawl_client: 재사용할 크롤 클라이언트
        
    Returns:
        파이프라인 실행 결과
    """
    start_time = time.time()
    
    # 기본값: 모든 스테이지
    if stages is None:
        stages = {"search", "select", "crawl"}
    
    result = CompanyPipelineResult(
        company_id=company.company_id,
        company_name=company.name,
        success=True,
        stages_completed=set(),
        stages_failed=set(),
        stages_skipped=set(),
        total_time=0.0
    )
    
    logger.log_event(
        level="INFO",
        company_id=company.company_id,
        company_name=company.name,
        stage="pipeline",
        status="started",
        details={"stages": list(stages)}
    )

    # 회사 저장 폴더를 초기에 확정(회사명 기반 폴더명 사용 시에도 다른 stage 저장 경로가 일관되도록)
    try:
        storage.save_company_meta(company)
    except Exception:
        # 저장 폴더 초기화 실패가 치명적일 수 있지만, 기존 동작과의 호환을 위해 stage에서 재시도할 수 있게 둔다.
        pass
    
    # === Stage 1: Search ===
    if "search" in stages:
        if checkpoint.should_skip_stage(company.company_id, "search", resume, force):
            checkpoint.skip_stage(company.company_id, company.name, "search")
            result.stages_skipped.add("search")
            logger.log_event(
                level="INFO",
                company_id=company.company_id,
                company_name=company.name,
                stage="search",
                status="skipped"
            )
        else:
            try:
                checkpoint.start_stage(company.company_id, company.name, "search")
                search_results, _ = await run_search_stage(company, config, storage, logger)
                checkpoint.complete_stage(company.company_id, "search", len(search_results))
                result.stages_completed.add("search")
            except Exception as e:
                checkpoint.fail_stage(company.company_id, "search", str(e))
                result.stages_failed.add("search")
                result.success = False
                result.error = f"Search stage failed: {str(e)}"
                
                # 검색 실패 시 후속 스테이지 진행 불가
                result.total_time = time.time() - start_time
                checkpoint.complete_company(company.company_id, success=False)
                return result
    
    # === Stage 2: Select ===
    if "select" in stages:
        if checkpoint.should_skip_stage(company.company_id, "select", resume, force):
            checkpoint.skip_stage(company.company_id, company.name, "select")
            result.stages_skipped.add("select")
            logger.log_event(
                level="INFO",
                company_id=company.company_id,
                company_name=company.name,
                stage="select",
                status="skipped"
            )
        else:
            try:
                checkpoint.start_stage(company.company_id, company.name, "select")
                selection_result, _ = await run_select_stage(company, config, storage, logger)
                checkpoint.complete_stage(company.company_id, "select", len(selection_result.selected))
                result.stages_completed.add("select")
            except Exception as e:
                checkpoint.fail_stage(company.company_id, "select", str(e))
                result.stages_failed.add("select")
                result.success = False
                result.error = f"Select stage failed: {str(e)}"
                
                # 선별 실패 시 크롤링 진행 불가
                result.total_time = time.time() - start_time
                checkpoint.complete_company(company.company_id, success=False)
                return result
    
    # === Stage 3: Crawl ===
    if "crawl" in stages:
        if checkpoint.should_skip_stage(company.company_id, "crawl", resume, force):
            checkpoint.skip_stage(company.company_id, company.name, "crawl")
            result.stages_skipped.add("crawl")
            logger.log_event(
                level="INFO",
                company_id=company.company_id,
                company_name=company.name,
                stage="crawl",
                status="skipped"
            )
        else:
            try:
                checkpoint.start_stage(company.company_id, company.name, "crawl")
                documents, _ = await run_crawl_stage(
                    company, config, storage, logger, crawl_client
                )
                success_count = sum(1 for d in documents if d.success)
                checkpoint.complete_stage(company.company_id, "crawl", success_count)
                result.stages_completed.add("crawl")
            except Exception as e:
                checkpoint.fail_stage(company.company_id, "crawl", str(e))
                result.stages_failed.add("crawl")
                result.success = False
                result.error = f"Crawl stage failed: {str(e)}"
    
    result.total_time = time.time() - start_time
    
    # 회사 처리 완료
    checkpoint.complete_company(company.company_id, success=result.success)
    
    logger.log_event(
        level="INFO" if result.success else "ERROR",
        company_id=company.company_id,
        company_name=company.name,
        stage="pipeline",
        status="completed" if result.success else "failed",
        latency_ms=int(result.total_time * 1000),
        details={
            "completed": list(result.stages_completed),
            "failed": list(result.stages_failed),
            "skipped": list(result.stages_skipped)
        }
    )
    
    return result
