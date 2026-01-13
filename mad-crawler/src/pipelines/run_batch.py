"""
배치 파이프라인 실행 오케스트레이터
"""
import asyncio
from typing import List, Set, Optional
from dataclasses import dataclass, field

from src.core.config import Config
from src.core.models import CompanyRecord
from src.storage import FileSystemStorage, CheckpointManager
from src.observability.logger import PipelineLogger
from src.observability.progress import ProgressTracker
from src.observability.summary import generate_summary
from src.adapters.crawl import Crawl4AIClient

from .run_company import run_company_pipeline, CompanyPipelineResult


@dataclass
class BatchPipelineResult:
    """배치 파이프라인 실행 결과"""
    run_id: str
    total_companies: int
    successful: int = 0
    failed: int = 0
    company_results: List[CompanyPipelineResult] = field(default_factory=list)
    total_time: float = 0.0


async def run_batch_pipeline(
    companies: List[CompanyRecord],
    config: Config,
    stages: Set[str] = None,
    resume: bool = True,
    force: bool = False,
    run_id: Optional[str] = None,
    log_level: str = "INFO",
    debug_company: Optional[str] = None
) -> BatchPipelineResult:
    """
    여러 회사에 대한 배치 파이프라인 실행
    
    Args:
        companies: 회사 목록
        config: 설정
        stages: 실행할 스테이지 집합
        resume: 재개 모드
        force: 강제 재실행
        run_id: 실행 ID (None이면 자동 생성)
        log_level: 로그 레벨
        debug_company: 상세 디버깅할 회사명
        
    Returns:
        배치 실행 결과
    """
    # 저장소 초기화
    storage = FileSystemStorage(config)
    
    # 체크포인트 매니저 초기화
    checkpoint = CheckpointManager(config, run_id)
    checkpoint.init_run(len(companies))
    
    # 로거 초기화
    logger = PipelineLogger(
        logs_path=checkpoint.logs_path,
        level=log_level,
        debug_company=debug_company
    )
    
    # 진행률 트래커 초기화
    progress = ProgressTracker(
        total=len(companies),
        stages=list(stages) if stages else ["search", "select", "crawl"]
    )
    
    # 결과
    result = BatchPipelineResult(
        run_id=checkpoint.run_id,
        total_companies=len(companies)
    )
    
    # 크롤 클라이언트 (재사용)
    crawl_client = None
    if stages is None or "crawl" in stages:
        crawl_client = Crawl4AIClient(config)
    
    try:
        # 시작 메시지
        progress.start()
        
        # 회사별 순차 처리
        for i, company in enumerate(companies):
            # 진행률 업데이트
            progress.update_company(i + 1, company.name)
            
            try:
                # 파이프라인 실행
                company_result = await run_company_pipeline(
                    company=company,
                    config=config,
                    storage=storage,
                    checkpoint=checkpoint,
                    logger=logger,
                    stages=stages,
                    resume=resume,
                    force=force,
                    crawl_client=crawl_client
                )
                
                result.company_results.append(company_result)
                
                if company_result.success:
                    result.successful += 1
                    progress.complete_company(
                        company.name,
                        success=True,
                        stages_completed=company_result.stages_completed
                    )
                else:
                    result.failed += 1
                    progress.complete_company(
                        company.name,
                        success=False,
                        error=company_result.error
                    )
                    
            except Exception as e:
                result.failed += 1
                progress.complete_company(
                    company.name,
                    success=False,
                    error=str(e)
                )
                
                logger.log_event(
                    level="ERROR",
                    company_id=company.company_id,
                    company_name=company.name,
                    stage="pipeline",
                    status="exception",
                    error_type=type(e).__name__,
                    error_message=str(e)
                )
        
        # 완료
        progress.finish()
        
        # 요약 출력
        summary = checkpoint.get_summary()
        generate_summary(summary)
        
    finally:
        # 크롤 클라이언트 정리
        if crawl_client:
            await crawl_client.close()
        
        # 로거 정리
        logger.close()
    
    return result


def parse_stages(stage_arg: str) -> Set[str]:
    """스테이지 인자 파싱"""
    if stage_arg == "all":
        return {"search", "select", "crawl"}
    
    valid_stages = {"search", "select", "crawl"}
    stages = set(s.strip() for s in stage_arg.split(","))
    
    invalid = stages - valid_stages
    if invalid:
        raise ValueError(f"Invalid stages: {invalid}. Valid: {valid_stages}")
    
    return stages


def determine_stages(
    stage: Optional[str] = None,
    from_stage: Optional[str] = None,
    to_stage: Optional[str] = None
) -> Set[str]:
    """스테이지 범위 결정"""
    all_stages = ["search", "select", "crawl"]
    
    if stage:
        return parse_stages(stage)
    
    if from_stage or to_stage:
        start_idx = 0
        end_idx = len(all_stages)
        
        if from_stage:
            if from_stage not in all_stages:
                raise ValueError(f"Invalid from_stage: {from_stage}")
            start_idx = all_stages.index(from_stage)
        
        if to_stage:
            if to_stage not in all_stages:
                raise ValueError(f"Invalid to_stage: {to_stage}")
            end_idx = all_stages.index(to_stage) + 1
        
        return set(all_stages[start_idx:end_idx])
    
    return set(all_stages)
