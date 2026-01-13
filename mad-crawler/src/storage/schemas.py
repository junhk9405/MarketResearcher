"""
저장 스키마 버전 관리
"""
from typing import Dict, Any


# 현재 스키마 버전
SCHEMA_VERSION = "1.0.0"


def add_schema_version(data: Dict[str, Any]) -> Dict[str, Any]:
    """데이터에 스키마 버전 추가"""
    data["_schema_version"] = SCHEMA_VERSION
    return data


def get_schema_version(data: Dict[str, Any]) -> str:
    """데이터에서 스키마 버전 추출"""
    return data.get("_schema_version", "0.0.0")


def is_compatible_schema(data: Dict[str, Any]) -> bool:
    """스키마 호환성 검사"""
    version = get_schema_version(data)
    major = version.split(".")[0]
    current_major = SCHEMA_VERSION.split(".")[0]
    return major == current_major
