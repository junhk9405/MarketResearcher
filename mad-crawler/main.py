#!/usr/bin/env python3
"""
MAD Crawler Pipeline - CLI Entry Point
회사별 코퍼스 구축을 위한 Search → Select → Crawl 파이프라인
"""
import asyncio
import sys
from typing import Optional

import click
from rich.console import Console

from src.core.config import load_config, set_config
from src.core.errors import ConfigError, MADCrawlerError
from src.pipelines.stages.load_csv import load_companies, get_company_count
from src.pipelines.run_batch import run_batch_pipeline, determine_stages
from src.storage.checkpoint import CheckpointManager


console = Console()


@click.command()
@click.option(
    '--csv', 'csv_path',
    help='CSV 파일 경로 (기본값: .env의 INPUT_CSV_PATH)',
    default=None
)
@click.option(
    '--limit', '-l',
    type=int,
    help='처리할 최대 회사 수',
    default=None
)
@click.option(
    '--offset', '-o',
    type=int,
    help='시작 오프셋',
    default=0
)
@click.option(
    '--shuffle/--no-shuffle',
    help='회사 목록 셔플',
    default=False
)
@click.option(
    '--seed',
    type=int,
    help='셔플 시드 (재현 가능)',
    default=None
)
@click.option(
    '--company-ids',
    help='특정 회사 ID만 처리 (쉼표 구분)',
    default=None
)
@click.option(
    '--stage', '-s',
    help='실행할 스테이지 (search, select, crawl, all)',
    default='all'
)
@click.option(
    '--from-stage',
    help='시작 스테이지',
    default=None
)
@click.option(
    '--to-stage',
    help='종료 스테이지',
    default=None
)
@click.option(
    '--resume/--no-resume',
    help='완료된 스테이지 스킵하고 재개',
    default=True
)
@click.option(
    '--force', '-f',
    is_flag=True,
    help='기존 결과 무시하고 강제 재실행',
    default=False
)
@click.option(
    '--run-id',
    help='재개할 실행 ID (없으면 새로 생성)',
    default=None
)
@click.option(
    '--log-level',
    type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']),
    help='로그 레벨',
    default='INFO'
)
@click.option(
    '--debug-company',
    help='상세 디버깅할 회사명',
    default=None
)
@click.option(
    '--dry-run',
    is_flag=True,
    help='실제 실행 없이 대상 회사 목록만 출력',
    default=False
)
@click.option(
    '--env-file',
    help='.env 파일 경로',
    default=None
)
def main(
    csv_path: Optional[str],
    limit: Optional[int],
    offset: int,
    shuffle: bool,
    seed: Optional[int],
    company_ids: Optional[str],
    stage: str,
    from_stage: Optional[str],
    to_stage: Optional[str],
    resume: bool,
    force: bool,
    run_id: Optional[str],
    log_level: str,
    debug_company: Optional[str],
    dry_run: bool,
    env_file: Optional[str]
):
    """
    MAD Crawler Pipeline - 회사별 코퍼스 구축
    
    Search → Link Select → Crawl 파이프라인을 실행합니다.
    
    Examples:
    
        # 20개 회사만 테스트
        python main.py --limit 20
        
        # 특정 범위 처리
        python main.py --offset 40 --limit 20
        
        # 랜덤 샘플 (재현 가능)
        python main.py --shuffle --seed 42 --limit 20
        
        # 검색만 실행
        python main.py --stage search
        
        # 크롤링만 실행 (이전 결과 사용)
        python main.py --stage crawl
        
        # 중단 후 재개
        python main.py --resume
        
        # 강제 재실행
        python main.py --force
    """
    try:
        # 설정 로드
        config = load_config(env_file)
        
        # CSV 경로 오버라이드
        if csv_path:
            config.input_csv_path = csv_path
        
        # 설정 검증
        config.validate()
        set_config(config)
        
        # 스테이지 결정
        stages = determine_stages(stage, from_stage, to_stage)
        
        console.print()
        console.print(f"[bold cyan]MAD Crawler Pipeline[/bold cyan]")
        console.print(f"CSV: {config.input_csv_path}")
        console.print(f"스테이지: {', '.join(stages)}")
        console.print()
        
        # 회사 ID 파싱
        company_id_list = None
        if company_ids:
            company_id_list = [cid.strip() for cid in company_ids.split(',')]
        
        # 회사 목록 로드
        console.print("[cyan]회사 목록 로드 중...[/cyan]")
        
        total_count = get_company_count(config.input_csv_path)
        console.print(f"전체 회사 수: {total_count}")
        
        companies = load_companies(
            csv_path=config.input_csv_path,
            limit=limit,
            offset=offset,
            shuffle=shuffle,
            seed=seed,
            company_ids=company_id_list
        )
        
        console.print(f"처리 대상: {len(companies)}개 회사")
        
        if not companies:
            console.print("[yellow]처리할 회사가 없습니다.[/yellow]")
            return
        
        # Dry run 모드
        if dry_run:
            console.print()
            console.print("[bold yellow]Dry Run - 실제 실행하지 않음[/bold yellow]")
            console.print()
            console.print("처리 대상 회사:")
            for i, c in enumerate(companies[:20], 1):
                console.print(f"  {i}. [{c.company_id}] {c.name} ({c.subcategory})")
            if len(companies) > 20:
                console.print(f"  ... 및 {len(companies) - 20}개 회사")
            return
        
        # 파이프라인 실행
        result = asyncio.run(run_batch_pipeline(
            companies=companies,
            config=config,
            stages=stages,
            resume=resume,
            force=force,
            run_id=run_id,
            log_level=log_level,
            debug_company=debug_company
        ))
        
        # 종료 코드
        if result.failed > 0:
            sys.exit(1)
        
    except ConfigError as e:
        console.print(f"[red]설정 오류:[/red] {e}")
        sys.exit(1)
    
    except MADCrawlerError as e:
        console.print(f"[red]실행 오류:[/red] {e}")
        sys.exit(1)
    
    except KeyboardInterrupt:
        console.print()
        console.print("[yellow]사용자에 의해 중단됨[/yellow]")
        console.print("[cyan]--resume 옵션으로 재개할 수 있습니다.[/cyan]")
        sys.exit(130)
    
    except Exception as e:
        console.print(f"[red]예상치 못한 오류:[/red] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
