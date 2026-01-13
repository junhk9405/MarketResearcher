"""
실행 요약 리포트 생성
"""
from typing import Dict, Any

from rich.console import Console
from rich.table import Table
from rich.panel import Panel


def generate_summary(summary_data: Dict[str, Any]) -> None:
    """실행 요약 출력"""
    console = Console()
    
    # 헤더
    console.print()
    console.print(Panel.fit(
        f"[bold green]실행 완료[/bold green] - Run ID: {summary_data.get('run_id', 'N/A')}",
        border_style="green"
    ))
    
    # 전체 통계
    stats_table = Table(title="전체 통계", show_header=True, header_style="bold cyan")
    stats_table.add_column("항목", style="cyan")
    stats_table.add_column("값", justify="right")
    
    total = summary_data.get('total_companies', 0)
    completed = summary_data.get('completed_companies', 0)
    failed = summary_data.get('failed_companies', 0)
    
    stats_table.add_row("전체 회사", str(total))
    stats_table.add_row("처리 완료", f"[green]{completed}[/green]")
    stats_table.add_row("실패", f"[red]{failed}[/red]" if failed > 0 else "0")
    stats_table.add_row("성공률", f"{completed/total*100:.1f}%" if total > 0 else "N/A")
    
    console.print(stats_table)
    
    # 스테이지별 통계
    stages = summary_data.get('stages', {})
    if stages:
        stage_table = Table(title="스테이지별 통계", show_header=True, header_style="bold magenta")
        stage_table.add_column("스테이지", style="cyan")
        stage_table.add_column("완료", justify="right", style="green")
        stage_table.add_column("실패", justify="right", style="red")
        stage_table.add_column("스킵", justify="right", style="yellow")
        
        for stage_name, stage_stats in stages.items():
            stage_table.add_row(
                stage_name,
                str(stage_stats.get('completed', 0)),
                str(stage_stats.get('failed', 0)),
                str(stage_stats.get('skipped', 0))
            )
        
        console.print(stage_table)
    
    # 에러 목록
    errors = summary_data.get('errors', [])
    if errors:
        error_table = Table(title="에러 목록 (최대 20개)", show_header=True, header_style="bold red")
        error_table.add_column("회사", style="cyan", max_width=30)
        error_table.add_column("스테이지", style="yellow")
        error_table.add_column("에러", style="red", max_width=50)
        
        for error in errors[:20]:
            error_table.add_row(
                error.get('company_name', 'Unknown')[:30],
                error.get('stage', 'N/A'),
                error.get('error', 'Unknown error')[:50]
            )
        
        console.print(error_table)
        
        if len(errors) > 20:
            console.print(f"[yellow]... 및 {len(errors) - 20}개 추가 에러[/yellow]")
    
    console.print()


def generate_simple_summary(summary_data: Dict[str, Any]) -> None:
    """간단한 실행 요약 출력 (Rich 없이)"""
    print()
    print("=" * 60)
    print(f"실행 완료 - Run ID: {summary_data.get('run_id', 'N/A')}")
    print("=" * 60)
    
    total = summary_data.get('total_companies', 0)
    completed = summary_data.get('completed_companies', 0)
    failed = summary_data.get('failed_companies', 0)
    
    print()
    print("전체 통계:")
    print(f"  - 전체 회사: {total}")
    print(f"  - 처리 완료: {completed}")
    print(f"  - 실패: {failed}")
    print(f"  - 성공률: {completed/total*100:.1f}%" if total > 0 else "  - 성공률: N/A")
    
    stages = summary_data.get('stages', {})
    if stages:
        print()
        print("스테이지별 통계:")
        for stage_name, stage_stats in stages.items():
            print(f"  - {stage_name}: 완료={stage_stats.get('completed', 0)}, "
                  f"실패={stage_stats.get('failed', 0)}, 스킵={stage_stats.get('skipped', 0)}")
    
    errors = summary_data.get('errors', [])
    if errors:
        print()
        print("에러 목록:")
        for error in errors[:10]:
            print(f"  - [{error.get('stage', 'N/A')}] {error.get('company_name', 'Unknown')}: "
                  f"{error.get('error', 'Unknown error')[:50]}")
        
        if len(errors) > 10:
            print(f"  ... 및 {len(errors) - 10}개 추가 에러")
    
    print("=" * 60)
    print()
