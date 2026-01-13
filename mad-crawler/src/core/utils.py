"""
유틸리티 함수
"""
import hashlib
import random
import string
from datetime import datetime
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from typing import Optional


def generate_run_id() -> str:
    """실행 ID 생성 (타임스탬프 + 랜덤)"""
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    random_suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"{timestamp}_{random_suffix}"


def hash_string(s: str, length: int = 12) -> str:
    """문자열 해시 생성"""
    return hashlib.md5(s.encode()).hexdigest()[:length]


def normalize_url(url: str, remove_utm: bool = True) -> str:
    """URL 정규화"""
    try:
        parsed = urlparse(url)
        
        # 쿼리 파라미터 파싱
        params = parse_qs(parsed.query)
        
        if remove_utm:
            # UTM 파라미터 제거
            params = {
                k: v for k, v in params.items()
                if not k.startswith("utm_") and not k.startswith("ref")
            }
        
        # 쿼리 재구성
        new_query = urlencode(params, doseq=True) if params else ""
        
        # fragment 제거 옵션
        return urlunparse(parsed._replace(query=new_query, fragment=""))
    except Exception:
        return url


def extract_domain(url: str) -> str:
    """URL에서 도메인 추출"""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        
        # www 제거
        if domain.startswith("www."):
            domain = domain[4:]
        
        return domain
    except Exception:
        return ""


def truncate_text(text: str, max_length: int = 500, suffix: str = "...") -> str:
    """텍스트 자르기"""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def format_duration(seconds: float) -> str:
    """초를 사람이 읽기 쉬운 형식으로 변환"""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes}m {secs}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"


def safe_filename(s: str, max_length: int = 100) -> str:
    """안전한 파일명으로 변환"""
    # 특수문자 제거/치환
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        s = s.replace(char, '_')
    
    # 공백을 언더스코어로
    s = s.replace(' ', '_')
    
    # 연속된 언더스코어 제거
    while '__' in s:
        s = s.replace('__', '_')
    
    # 길이 제한
    if len(s) > max_length:
        s = s[:max_length]
    
    return s.strip('_')


def current_timestamp() -> str:
    """현재 시각 ISO 포맷"""
    return datetime.utcnow().isoformat() + "Z"


def parse_iso_timestamp(s: str) -> Optional[datetime]:
    """ISO 타임스탬프 파싱"""
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except Exception:
        return None
