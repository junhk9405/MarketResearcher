"""
MAD Crawler Pipeline 테스트
"""
import pytest
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.config import Config, load_config
from src.core.models import (
    CompanyRecord,
    SearchResult,
    CandidateLink,
    SelectedLink,
    LinkSelectionResult,
    CrawledDocument
)
from src.core.utils import normalize_url, extract_domain, hash_string
from src.pipelines.stages.load_csv import load_companies
from src.pipelines.stages.select import consolidate_candidates


# === Utils Tests ===

class TestUtils:
    """유틸리티 함수 테스트"""
    
    def test_normalize_url_removes_utm(self):
        url = "https://example.com/page?utm_source=google&utm_medium=cpc&id=123"
        normalized = normalize_url(url)
        assert "utm_source" not in normalized
        assert "utm_medium" not in normalized
        assert "id=123" in normalized
    
    def test_normalize_url_removes_fragment(self):
        url = "https://example.com/page#section"
        normalized = normalize_url(url)
        assert "#section" not in normalized
    
    def test_extract_domain(self):
        assert extract_domain("https://www.example.com/page") == "example.com"
        assert extract_domain("https://sub.example.com") == "sub.example.com"
        assert extract_domain("https://example.com:8080/path") == "example.com:8080"
    
    def test_hash_string(self):
        h1 = hash_string("test")
        h2 = hash_string("test")
        h3 = hash_string("different")
        
        assert h1 == h2
        assert h1 != h3
        assert len(h1) == 12


# === Models Tests ===

class TestModels:
    """데이터 모델 테스트"""
    
    def test_company_record_generate_id(self):
        id1 = CompanyRecord.generate_id("회사A", "분류1", 0)
        id2 = CompanyRecord.generate_id("회사A", "분류1", 0)
        id3 = CompanyRecord.generate_id("회사B", "분류1", 0)
        
        assert id1 == id2
        assert id1 != id3
        assert len(id1) == 12
    
    def test_company_record_creation(self):
        company = CompanyRecord(
            company_id="test123",
            name="테스트회사",
            category="AI",
            subcategory="자연어처리"
        )
        
        assert company.company_id == "test123"
        assert company.name == "테스트회사"
        assert company.founded_year is None
    
    def test_crawled_document_generate_doc_id(self):
        id1 = CrawledDocument.generate_doc_id("https://example.com/page1")
        id2 = CrawledDocument.generate_doc_id("https://example.com/page1")
        id3 = CrawledDocument.generate_doc_id("https://example.com/page2")
        
        assert id1 == id2
        assert id1 != id3
        assert len(id1) == 16


# === CSV Loading Tests ===

class TestLoadCSV:
    """CSV 로딩 테스트"""
    
    @pytest.fixture
    def sample_csv(self, tmp_path):
        """샘플 CSV 파일 생성"""
        csv_content = """대분류,소분류,회사명,설립연도,본사위치,투자금,사업내용,웹사이트
AI/ML,자연어처리,테스트회사A,2020,서울,100억,AI 솔루션,https://a.com
AI/ML,컴퓨터비전,테스트회사B,2019,부산,50억,영상분석,https://b.com
클라우드,IaaS,테스트회사C,2021,대전,,클라우드 인프라,
AI/ML,자연어처리,테스트회사D,2022,서울,200억,챗봇,https://d.com
"""
        csv_path = tmp_path / "test_companies.csv"
        csv_path.write_text(csv_content, encoding='utf-8')
        return str(csv_path)
    
    def test_load_all_companies(self, sample_csv):
        companies = load_companies(sample_csv)
        assert len(companies) == 4
    
    def test_load_with_limit(self, sample_csv):
        companies = load_companies(sample_csv, limit=2)
        assert len(companies) == 2
    
    def test_load_with_offset(self, sample_csv):
        companies = load_companies(sample_csv, offset=2)
        assert len(companies) == 2
    
    def test_load_with_shuffle(self, sample_csv):
        companies1 = load_companies(sample_csv, shuffle=True, seed=42)
        companies2 = load_companies(sample_csv, shuffle=True, seed=42)
        companies3 = load_companies(sample_csv, shuffle=True, seed=99)
        
        # 같은 시드면 같은 순서
        assert [c.name for c in companies1] == [c.name for c in companies2]
        # 다른 시드면 다른 순서 (확률적)
        # assert [c.name for c in companies1] != [c.name for c in companies3]


# === Candidate Consolidation Tests ===

class TestCandidateConsolidation:
    """후보 통합 테스트"""
    
    def test_consolidate_removes_duplicates(self):
        results = [
            SearchResult(
                company_id="c1",
                query="회사 개요",
                keyword="개요",
                rank=1,
                title="페이지1",
                url="https://example.com/page1",
                snippet="설명1",
                domain="example.com"
            ),
            SearchResult(
                company_id="c1",
                query="회사 솔루션",
                keyword="솔루션",
                rank=2,
                title="페이지1",
                url="https://example.com/page1",
                snippet="설명1",
                domain="example.com"
            ),
        ]
        
        candidates = consolidate_candidates(results)
        
        assert len(candidates) == 1
        assert candidates[0].occurrence_count == 2
        assert set(candidates[0].source_keywords) == {"개요", "솔루션"}
    
    def test_consolidate_filters_blacklist(self):
        results = [
            SearchResult(
                company_id="c1",
                query="회사",
                keyword="개요",
                rank=1,
                title="페이지1",
                url="https://example.com/page",
                snippet="설명",
                domain="example.com"
            ),
            SearchResult(
                company_id="c1",
                query="회사",
                keyword="개요",
                rank=2,
                title="스팸",
                url="https://spam.com/page",
                snippet="스팸",
                domain="spam.com"
            ),
        ]
        
        candidates = consolidate_candidates(results, blacklist_domains=["spam.com"])
        
        assert len(candidates) == 1
        assert candidates[0].domain == "example.com"
    
    def test_consolidate_best_rank(self):
        results = [
            SearchResult(
                company_id="c1",
                query="쿼리1",
                keyword="k1",
                rank=5,
                title="페이지",
                url="https://example.com/page",
                snippet="설명",
                domain="example.com"
            ),
            SearchResult(
                company_id="c1",
                query="쿼리2",
                keyword="k2",
                rank=2,
                title="페이지",
                url="https://example.com/page",
                snippet="설명",
                domain="example.com"
            ),
        ]
        
        candidates = consolidate_candidates(results)
        
        assert candidates[0].best_rank == 2


# === Config Tests ===

class TestConfig:
    """설정 테스트"""
    
    def test_config_defaults(self):
        config = Config()
        
        assert config.brave_rate_limit_sec == 1.0
        assert config.link_select_min == 3
        assert config.link_select_max == 5
        assert config.crawl_concurrency == 2
        assert config.save_raw_html is False
    
    def test_config_companies_dir(self, tmp_path):
        config = Config(output_dir=str(tmp_path))
        
        assert config.companies_dir == tmp_path / "companies"
        assert config.runs_dir == tmp_path / "runs"


# === Integration Test Helpers ===

def create_mock_config(tmp_path):
    """테스트용 설정 생성"""
    return Config(
        input_csv_path=str(tmp_path / "test.csv"),
        brave_api_key="test_brave_key",
        openai_api_key="test_openai_key",
        output_dir=str(tmp_path / "output"),
        keywords=["개요", "솔루션"],
        link_select_min=2,
        link_select_max=3,
    )


# === Run Tests ===

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
