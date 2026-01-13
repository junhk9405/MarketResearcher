"""
체크포인트 및 재개 관리
"""
import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from src.core.config import Config
from src.core.models import (
    RunCheckpoint,
    CompanyCheckpoint,
    StageCheckpoint,
    StageStatus
)
from src.core.utils import generate_run_id
from src.core.errors import StorageError


class CheckpointManager:
    """체크포인트 관리자"""
    
    def __init__(self, config: Config, run_id: Optional[str] = None):
        self.config = config
        self.runs_dir = config.runs_dir
        self.run_id = run_id or generate_run_id()
        
        # 실행 디렉토리 생성
        self.run_dir = self.runs_dir / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        
        self.checkpoint_path = self.run_dir / "checkpoints.json"
        self.logs_path = self.run_dir / "logs.jsonl"
        self.meta_path = self.run_dir / "run_meta.json"
        
        self._checkpoint: Optional[RunCheckpoint] = None
    
    def _load_checkpoint(self) -> RunCheckpoint:
        """체크포인트 로드"""
        if self.checkpoint_path.exists():
            try:
                with open(self.checkpoint_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return RunCheckpoint(**data)
            except Exception:
                pass
        
        return RunCheckpoint(run_id=self.run_id)
    
    def _save_checkpoint(self) -> None:
        """체크포인트 저장"""
        if self._checkpoint is None:
            return
        
        self._checkpoint.updated_at = datetime.utcnow()
        
        try:
            with open(self.checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(self._checkpoint.model_dump(), f, ensure_ascii=False, indent=2, default=str)
        except Exception as e:
            raise StorageError(
                f"Failed to save checkpoint",
                path=str(self.checkpoint_path),
                cause=e
            )
    
    @property
    def checkpoint(self) -> RunCheckpoint:
        """현재 체크포인트"""
        if self._checkpoint is None:
            self._checkpoint = self._load_checkpoint()
        return self._checkpoint
    
    def init_run(self, total_companies: int) -> None:
        """실행 초기화"""
        self._checkpoint = RunCheckpoint(
            run_id=self.run_id,
            started_at=datetime.utcnow(),
            total_companies=total_companies
        )
        
        # 메타 저장
        meta = {
            "run_id": self.run_id,
            "started_at": self._checkpoint.started_at.isoformat(),
            "total_companies": total_companies,
            "config": {
                "keywords": self.config.keywords,
                "brave_max_results": self.config.brave_max_results,
                "link_select_min": self.config.link_select_min,
                "link_select_max": self.config.link_select_max,
                "crawl_concurrency": self.config.crawl_concurrency,
            }
        }
        
        with open(self.meta_path, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2, default=str)
        
        self._save_checkpoint()
    
    def get_company_checkpoint(
        self, 
        company_id: str, 
        company_name: str
    ) -> CompanyCheckpoint:
        """회사 체크포인트 가져오기"""
        return self.checkpoint.get_company_checkpoint(company_id, company_name)
    
    def is_stage_completed(
        self, 
        company_id: str, 
        stage: str
    ) -> bool:
        """스테이지 완료 여부 확인"""
        if company_id not in self.checkpoint.companies:
            return False
        
        company_cp = self.checkpoint.companies[company_id]
        stage_cp = getattr(company_cp, stage, None)
        
        if stage_cp is None:
            return False
        
        return stage_cp.status == StageStatus.COMPLETED
    
    def should_skip_stage(
        self, 
        company_id: str, 
        stage: str,
        resume: bool = True,
        force: bool = False
    ) -> bool:
        """스테이지 스킵 여부 결정"""
        if force:
            return False
        if not resume:
            return False
        return self.is_stage_completed(company_id, stage)
    
    def start_stage(
        self, 
        company_id: str, 
        company_name: str,
        stage: str
    ) -> None:
        """스테이지 시작 기록"""
        company_cp = self.get_company_checkpoint(company_id, company_name)
        stage_cp = getattr(company_cp, stage)
        
        stage_cp.status = StageStatus.RUNNING
        stage_cp.started_at = datetime.utcnow()
        stage_cp.error = None
        
        self._save_checkpoint()
    
    def complete_stage(
        self, 
        company_id: str,
        stage: str,
        result_count: int = 0
    ) -> None:
        """스테이지 완료 기록"""
        company_cp = self.checkpoint.companies.get(company_id)
        if company_cp is None:
            return
        
        stage_cp = getattr(company_cp, stage)
        stage_cp.status = StageStatus.COMPLETED
        stage_cp.completed_at = datetime.utcnow()
        stage_cp.result_count = result_count
        
        self._save_checkpoint()
    
    def fail_stage(
        self, 
        company_id: str,
        stage: str,
        error: str
    ) -> None:
        """스테이지 실패 기록"""
        company_cp = self.checkpoint.companies.get(company_id)
        if company_cp is None:
            return
        
        stage_cp = getattr(company_cp, stage)
        stage_cp.status = StageStatus.FAILED
        stage_cp.completed_at = datetime.utcnow()
        stage_cp.error = error
        
        self._save_checkpoint()
    
    def skip_stage(
        self, 
        company_id: str,
        company_name: str,
        stage: str
    ) -> None:
        """스테이지 스킵 기록"""
        company_cp = self.get_company_checkpoint(company_id, company_name)
        stage_cp = getattr(company_cp, stage)
        stage_cp.status = StageStatus.SKIPPED
        
        self._save_checkpoint()
    
    def complete_company(self, company_id: str, success: bool = True) -> None:
        """회사 처리 완료 기록"""
        if success:
            self.checkpoint.completed_companies += 1
        else:
            self.checkpoint.failed_companies += 1
        
        self._save_checkpoint()
    
    def get_summary(self) -> dict:
        """실행 요약 반환"""
        stages_summary = {
            "search": {"completed": 0, "failed": 0, "skipped": 0},
            "select": {"completed": 0, "failed": 0, "skipped": 0},
            "crawl": {"completed": 0, "failed": 0, "skipped": 0},
        }
        
        errors = []
        
        for company_id, company_cp in self.checkpoint.companies.items():
            for stage in ["search", "select", "crawl"]:
                stage_cp = getattr(company_cp, stage)
                
                if stage_cp.status == StageStatus.COMPLETED:
                    stages_summary[stage]["completed"] += 1
                elif stage_cp.status == StageStatus.FAILED:
                    stages_summary[stage]["failed"] += 1
                    if stage_cp.error:
                        errors.append({
                            "company_id": company_id,
                            "company_name": company_cp.company_name,
                            "stage": stage,
                            "error": stage_cp.error
                        })
                elif stage_cp.status == StageStatus.SKIPPED:
                    stages_summary[stage]["skipped"] += 1
        
        return {
            "run_id": self.run_id,
            "started_at": self.checkpoint.started_at.isoformat() if self.checkpoint.started_at else None,
            "total_companies": self.checkpoint.total_companies,
            "completed_companies": self.checkpoint.completed_companies,
            "failed_companies": self.checkpoint.failed_companies,
            "stages": stages_summary,
            "errors": errors[:20]  # 최대 20개 에러만
        }
    
    @classmethod
    def find_latest_run(cls, config: Config) -> Optional[str]:
        """가장 최근 실행 ID 찾기"""
        runs_dir = config.runs_dir
        if not runs_dir.exists():
            return None
        
        run_dirs = sorted(
            [d for d in runs_dir.iterdir() if d.is_dir()],
            key=lambda d: d.stat().st_mtime,
            reverse=True
        )
        
        for run_dir in run_dirs:
            checkpoint_path = run_dir / "checkpoints.json"
            if checkpoint_path.exists():
                return run_dir.name
        
        return None
