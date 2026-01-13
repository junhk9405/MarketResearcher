"""
환경변수 및 설정 관리 모듈
"""
import os
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass, field
from dotenv import load_dotenv


@dataclass
class Config:
    """애플리케이션 설정"""
    
    # 필수
    input_csv_path: str = ""
    brave_api_key: str = ""
    openai_api_key: str = ""
    
    # 검색/쿼리
    keywords: List[str] = field(default_factory=lambda: [
        "overview", "product", "solution", "funding", "partnership"
    ])
    search_include_subcategory: bool = False
    brave_rate_limit_sec: float = 1.0
    brave_max_results: int = 10
    
    # 네트워크/SSL
    network_ssl_verify: bool = False
    http_proxy: Optional[str] = None
    https_proxy: Optional[str] = None
    
    # LLM
    llm_model: str = "gpt-5-mini"
    llm_temperature: float = 0.0
    link_select_min: int = 3
    link_select_max: int = 5
    
    # 크롤링
    crawl_concurrency: int = 2
    crawl_timeout_sec: int = 30
    crawl_min_text_chars: int = 800
    save_raw_html: bool = False
    
    # 실행/저장
    output_dir: str = "./data"
    company_dir_naming: str = "id"  # id | name | name_id | subcategory_name_id
    
    def validate(self) -> None:
        """필수 설정 검증"""
        errors = []
        
        if not self.input_csv_path:
            errors.append("INPUT_CSV_PATH is required")
        elif not Path(self.input_csv_path).exists():
            errors.append(f"CSV file not found: {self.input_csv_path}")
            
        if not self.brave_api_key:
            errors.append("BRAVE_API_KEY is required")
            
        if not self.openai_api_key:
            errors.append("OPENAI_API_KEY is required")
        
        if errors:
            from .errors import ConfigError
            raise ConfigError("Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors))
    
    @property
    def companies_dir(self) -> Path:
        """회사별 데이터 저장 디렉토리"""
        return Path(self.output_dir) / "companies"
    
    @property
    def runs_dir(self) -> Path:
        """실행 기록 저장 디렉토리"""
        return Path(self.output_dir) / "runs"


_config: Optional[Config] = None


def load_config(env_path: Optional[str] = None) -> Config:
    """환경변수에서 설정 로드"""
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()
    
    def parse_bool(val: str) -> bool:
        return val.lower() in ("true", "1", "yes", "on")
    
    def parse_list(val: str) -> List[str]:
        if not val:
            return []
        return [v.strip() for v in val.split(",") if v.strip()]
    
    config = Config(
        # 필수
        input_csv_path=os.getenv("INPUT_CSV_PATH", ""),
        brave_api_key=os.getenv("BRAVE_API_KEY", ""),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        
        # 검색/쿼리
        keywords=parse_list(os.getenv("KEYWORDS", "overview,product,solution,funding,partnership")),
        search_include_subcategory=parse_bool(os.getenv("SEARCH_INCLUDE_SUBCATEGORY", "false")),
        brave_rate_limit_sec=float(os.getenv("BRAVE_RATE_LIMIT_SEC", "1.0")),
        brave_max_results=int(os.getenv("BRAVE_MAX_RESULTS", "10")),
        
        # 네트워크/SSL
        network_ssl_verify=parse_bool(os.getenv("NETWORK_SSL_VERIFY", "false")),
        http_proxy=os.getenv("HTTP_PROXY") or None,
        https_proxy=os.getenv("HTTPS_PROXY") or None,
        
        # LLM
        llm_model=os.getenv("LLM_MODEL", "gpt-5-mini"),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
        link_select_min=int(os.getenv("LINK_SELECT_MIN", "3")),
        link_select_max=int(os.getenv("LINK_SELECT_MAX", "5")),
        
        # 크롤링
        crawl_concurrency=int(os.getenv("CRAWL_CONCURRENCY", "2")),
        crawl_timeout_sec=int(os.getenv("CRAWL_TIMEOUT_SEC", "30")),
        crawl_min_text_chars=int(os.getenv("CRAWL_MIN_TEXT_CHARS", "800")),
        save_raw_html=parse_bool(os.getenv("SAVE_RAW_HTML", "false")),
        
        # 실행/저장
        output_dir=os.getenv("OUTPUT_DIR", "./data"),
        company_dir_naming=os.getenv("COMPANY_DIR_NAMING", "id"),
    )
    
    return config


def get_config() -> Config:
    """싱글톤 설정 반환"""
    global _config
    if _config is None:
        _config = load_config()
    return _config


def set_config(config: Config) -> None:
    """설정 직접 주입 (테스트용)"""
    global _config
    _config = config
