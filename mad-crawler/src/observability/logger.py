"""
구조화 로깅 (JSONL)
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any


class PipelineLogger:
    """파이프라인 로거"""
    
    def __init__(
        self,
        logs_path: Path,
        level: str = "INFO",
        debug_company: Optional[str] = None
    ):
        self.logs_path = logs_path
        self.level = level.upper()
        self.debug_company = debug_company
        
        self._level_priority = {
            "DEBUG": 0,
            "INFO": 1,
            "WARNING": 2,
            "ERROR": 3,
            "CRITICAL": 4
        }
        
        self._file = None
    
    def _should_log(self, level: str, company_name: Optional[str] = None) -> bool:
        """로그 출력 여부 결정"""
        level_priority = self._level_priority.get(level.upper(), 1)
        min_priority = self._level_priority.get(self.level, 1)
        
        # 디버그 회사 지정 시 해당 회사는 항상 로깅
        if self.debug_company and company_name == self.debug_company:
            return True
        
        return level_priority >= min_priority
    
    def _get_file(self):
        """로그 파일 핸들 가져오기"""
        if self._file is None:
            self._file = open(self.logs_path, 'a', encoding='utf-8')
        return self._file
    
    def log_event(
        self,
        level: str = "INFO",
        company_id: Optional[str] = None,
        company_name: Optional[str] = None,
        stage: Optional[str] = None,
        status: Optional[str] = None,
        latency_ms: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
        error_type: Optional[str] = None,
        error_message: Optional[str] = None
    ) -> None:
        """이벤트 로깅"""
        if not self._should_log(level, company_name):
            return
        
        entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": level.upper(),
        }
        
        if company_id:
            entry["company_id"] = company_id
        if company_name:
            entry["company_name"] = company_name
        if stage:
            entry["stage"] = stage
        if status:
            entry["status"] = status
        if latency_ms is not None:
            entry["latency_ms"] = latency_ms
        if details:
            entry["details"] = details
        if error_type:
            entry["error_type"] = error_type
        if error_message:
            entry["error_message"] = error_message
        
        # 파일에 기록
        f = self._get_file()
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
        f.flush()
    
    def debug(self, message: str, **kwargs) -> None:
        """디버그 로그"""
        self.log_event(level="DEBUG", details={"message": message}, **kwargs)
    
    def info(self, message: str, **kwargs) -> None:
        """정보 로그"""
        self.log_event(level="INFO", details={"message": message}, **kwargs)
    
    def warning(self, message: str, **kwargs) -> None:
        """경고 로그"""
        self.log_event(level="WARNING", details={"message": message}, **kwargs)
    
    def error(self, message: str, **kwargs) -> None:
        """에러 로그"""
        self.log_event(level="ERROR", error_message=message, **kwargs)
    
    def close(self) -> None:
        """로거 종료"""
        if self._file:
            self._file.close()
            self._file = None
