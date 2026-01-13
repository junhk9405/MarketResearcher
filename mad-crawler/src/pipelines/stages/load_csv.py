"""
Stage 0: CSV 로드
"""
import random
from pathlib import Path
from typing import List, Optional, Set

import pandas as pd

from src.core.models import CompanyRecord
from src.core.errors import ValidationError


def load_companies(
    csv_path: str,
    limit: Optional[int] = None,
    offset: int = 0,
    shuffle: bool = False,
    seed: Optional[int] = None,
    company_ids: Optional[List[str]] = None
) -> List[CompanyRecord]:
    """
    CSV 파일에서 회사 목록 로드
    
    Args:
        csv_path: CSV 파일 경로
        limit: 최대 로드 개수 (None이면 전체)
        offset: 시작 오프셋
        shuffle: 셔플 여부
        seed: 셔플 시드 (재현 가능)
        company_ids: 특정 회사 ID만 필터링
        
    Returns:
        CompanyRecord 목록
    """
    path = Path(csv_path)
    if not path.exists():
        raise ValidationError(f"CSV file not found: {csv_path}")
    
    # CSV 로드
    try:
        df = pd.read_csv(csv_path, encoding='utf-8')
    except UnicodeDecodeError:
        # CP949 시도
        df = pd.read_csv(csv_path, encoding='cp949')
    
    # 필수 컬럼 확인
    required_columns = ['대분류', '소분류', '회사명']
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValidationError(f"Missing required columns: {missing}")
    
    # 컬럼 매핑
    column_mapping = {
        '대분류': 'category',
        '소분류': 'subcategory',
        '회사명': 'name',
        '설립연도': 'founded_year',
        '본사위치': 'location',
        '투자금': 'funding',
        '사업내용': 'description',
        '웹사이트': 'website'
    }
    
    companies: List[CompanyRecord] = []
    seen_ids: Set[str] = set()
    skipped_count = 0
    
    for idx, row in df.iterrows():
        # ???? ??? ??
        name = str(row.get('회사명', '')).strip()
        if not name or name == 'nan':
            skipped_count += 1
            continue

        category = str(row.get('대분류', '')).strip()
        subcategory = str(row.get('소분류', '')).strip()

        # ?? ?? ??
        def get_optional(key: str) -> Optional[str]:
            val = row.get(key)
            if pd.isna(val) or str(val).strip() in ('', 'nan'):
                return None
            return str(val).strip()

        website = get_optional('웹사이트')

        # ID ?? (???+???+??? ??, ?? ? row index? ??)
        base_id = CompanyRecord.generate_id(name, subcategory, website)
        company_id = base_id
        if base_id in seen_ids:
            company_id = CompanyRecord.generate_id(name, subcategory, website, salt=f"row:{idx}")

        seen_ids.add(company_id)

        company = CompanyRecord(
            company_id=company_id,
            name=name,
            category=category if category != 'nan' else '',
            subcategory=subcategory if subcategory != 'nan' else '',
            founded_year=get_optional('설립연도'),
            location=get_optional('본사위치'),
            funding=get_optional('투자금'),
            description=get_optional('사업내용'),
            website=website,
            row_index=idx,
            source_row_indices=[idx],
        )
        companies.append(company)

    # ?? ??: ???+???? ?? ?? 1?? ?? (??/API ?? ??)
    def _norm_key(v: str) -> str:
        return ' '.join(str(v).strip().lower().split()) if v else ''

    merged = {}
    for c in companies:
        key = (_norm_key(c.name), _norm_key(c.subcategory))
        if key not in merged:
            merged[key] = c
            if not c.source_row_indices:
                c.source_row_indices = [c.row_index]
            continue

        base = merged[key]
        # row index ??
        base.source_row_indices = sorted(set((base.source_row_indices or [base.row_index]) + (c.source_row_indices or [c.row_index])))

        # ?? ?? ??? (?? ???? ? ?? ??? ??? ??)
        for attr in ('website', 'description', 'funding', 'location', 'founded_year', 'category'):
            if getattr(base, attr, None) in (None, '', 'nan') and getattr(c, attr, None) not in (None, '', 'nan'):
                setattr(base, attr, getattr(c, attr))

    companies = list(merged.values())
    
    # company_ids 필터링
    if company_ids:
        id_set = set(company_ids)
        companies = [c for c in companies if c.company_id in id_set]
    
    # 셔플
    if shuffle:
        if seed is not None:
            random.seed(seed)
        random.shuffle(companies)
    
    # 슬라이싱
    if offset > 0:
        companies = companies[offset:]
    
    if limit is not None and limit > 0:
        companies = companies[:limit]
    
    return companies


def get_company_count(csv_path: str) -> int:
    """CSV 파일의 전체 회사 수 반환"""
    try:
        df = pd.read_csv(csv_path, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(csv_path, encoding='cp949')
    
    # 회사명이 있는 행만 카운트
    valid_count = df['회사명'].dropna().apply(lambda x: str(x).strip() != '').sum()
    return int(valid_count)
