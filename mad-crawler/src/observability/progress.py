"""
터미널 진행률 표시
"""
import time
from typing import List, Set, Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeElapsedColumn
from rich.panel import Panel
from rich.table import Table
from rich.live import Live


class ProgressTracker:
    """진행률 트래커"""
    
    def __init__(self, total: int, stages: List[str]):
        self.total = total
        self.stages = stages
        self.console = Console()
        
        self.current = 0
        self.current_company = ""
        self.completed = 0
        self.failed = 0
        
        self._progress = None
        self._task_id = None
        self._start_time = None
    
    def start(self) -> None:
        """시작"""
        self._start_time = time.time()
        
        self.console.print()
        self.console.print(Panel.fit(
            f"[bold cyan]MAD Crawler Pipeline[/bold cyan]\n"
            f"처리 대상: {self.total}개 회사 | 스테이지: {', '.join(self.stages)}",
            border_style="cyan"
        ))
        self.console.print()
        
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(bar_width=40),
            TaskProgressColumn(),
            TimeElapsedColumn(),
            console=self.console,
            transient=False
        )
        self._progress.start()
        self._task_id = self._progress.add_task(
            "[cyan]Processing companies...",
            total=self.total
        )
    
    def update_company(self, current: int, company_name: str) -> None:
        """현재 처리 중인 회사 업데이트"""
        self.current = current
        self.current_company = company_name
        
        if self._progress and self._task_id is not None:
            self._progress.update(
                self._task_id,
                description=f"[cyan][{current}/{self.total}] {company_name[:30]}..."
            )
    
    def complete_company(
        self,
        company_name: str,
        success: bool = True,
        stages_completed: Optional[Set[str]] = None,
        error: Optional[str] = None
    ) -> None:
        """회사 처리 완료"""
        if self._progress and self._task_id is not None:
            self._progress.advance(self._task_id)
        
        if success:
            self.completed += 1
            status = "[green]✓[/green]"
            stages_str = ""
            if stages_completed:
                stages_str = f" | 완료: {', '.join(stages_completed)}"
        else:
            self.failed += 1
            status = "[red]✗[/red]"
            stages_str = f" | 오류: {error[:50]}..." if error else ""
        
        self.console.print(
            f"  {status} [{self.current}/{self.total}] {company_name}{stages_str}"
        )
    
    def finish(self) -> None:
        """종료"""
        if self._progress:
            self._progress.stop()
        
        elapsed = time.time() - self._start_time if self._start_time else 0
        
        # 요약 테이블
        table = Table(title="실행 요약", show_header=True, header_style="bold magenta")
        table.add_column("항목", style="cyan")
        table.add_column("값", style="green")
        
        table.add_row("전체 회사", str(self.total))
        table.add_row("성공", f"[green]{self.completed}[/green]")
        table.add_row("실패", f"[red]{self.failed}[/red]" if self.failed > 0 else "0")
        table.add_row("성공률", f"{self.completed/self.total*100:.1f}%" if self.total > 0 else "N/A")
        table.add_row("소요 시간", f"{elapsed:.1f}초")
        table.add_row("평균 시간/회사", f"{elapsed/self.total:.2f}초" if self.total > 0 else "N/A")
        
        self.console.print()
        self.console.print(table)
        self.console.print()


class SimpleProgressTracker:
    """간단한 진행률 트래커 (Rich 없이)"""
    
    def __init__(self, total: int, stages: List[str]):
        self.total = total
        self.stages = stages
        self.current = 0
        self.completed = 0
        self.failed = 0
        self._start_time = None
    
    def start(self) -> None:
        self._start_time = time.time()
        print()
        print("=" * 60)
        print(f"MAD Crawler Pipeline")
        print(f"처리 대상: {self.total}개 회사 | 스테이지: {', '.join(self.stages)}")
        print("=" * 60)
        print()
    
    def update_company(self, current: int, company_name: str) -> None:
        self.current = current
        print(f"\n[{current}/{self.total}] Processing: {company_name}")
    
    def complete_company(
        self,
        company_name: str,
        success: bool = True,
        stages_completed: Optional[Set[str]] = None,
        error: Optional[str] = None
    ) -> None:
        if success:
            self.completed += 1
            stages_str = f" | 완료: {', '.join(stages_completed)}" if stages_completed else ""
            print(f"  ✓ {company_name}{stages_str}")
        else:
            self.failed += 1
            error_str = f" | 오류: {error[:50]}" if error else ""
            print(f"  ✗ {company_name}{error_str}")
    
    def finish(self) -> None:
        elapsed = time.time() - self._start_time if self._start_time else 0
        
        print()
        print("=" * 60)
        print("실행 요약")
        print("-" * 60)
        print(f"전체 회사: {self.total}")
        print(f"성공: {self.completed}")
        print(f"실패: {self.failed}")
        print(f"성공률: {self.completed/self.total*100:.1f}%" if self.total > 0 else "N/A")
        print(f"소요 시간: {elapsed:.1f}초")
        print(f"평균 시간/회사: {elapsed/self.total:.2f}초" if self.total > 0 else "N/A")
        print("=" * 60)
        print()
