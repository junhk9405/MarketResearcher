"""
파일 시스템 저장 로직
"""
import json
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any

from src.core.config import Config
from src.core.utils import safe_filename
from src.core.models import (
    CompanyRecord,
    SearchResult,
    CandidateLink,
    LinkSelectionResult,
    CrawledDocument
)
from src.core.errors import StorageError


class FileSystemStorage:
    """파일 시스템 기반 저장소"""
    
    def __init__(self, config: Config):
        self.config = config
        self.companies_dir = config.companies_dir
        self.runs_dir = config.runs_dir

        self._company_dir_cache: Dict[str, Path] = {}
        self._company_dir_map_path = self.companies_dir / "_company_dir_map.json"
        self._company_dir_map: Dict[str, Dict[str, str]] = {"by_id": {}, "by_dir": {}}
        
        # 디렉토리 생성
        self.companies_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)

        self._load_company_dir_map()

    def _load_company_dir_map(self) -> None:
        if not self._company_dir_map_path.exists():
            return
        try:
            with open(self._company_dir_map_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "by_id" in data and "by_dir" in data:
                self._company_dir_map = data
        except Exception:
            # 매핑 파일이 깨져도 파이프라인이 멈추지 않도록 무시하고 진행한다.
            self._company_dir_map = {"by_id": {}, "by_dir": {}}

    def _save_company_dir_map(self) -> None:
        try:
            tmp = self._company_dir_map_path.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._company_dir_map, f, ensure_ascii=False, indent=2)
            tmp.replace(self._company_dir_map_path)
        except Exception as e:
            raise StorageError(
                f"Failed to write company dir map: {self._company_dir_map_path}",
                path=str(self._company_dir_map_path),
                cause=e,
            )

    def _resolve_company_dirname(self, company: CompanyRecord) -> str:
        naming = (self.config.company_dir_naming or "id").strip().lower()
        if naming not in {"id", "name", "name_id", "subcategory_name_id"}:
            naming = "id"

        if naming == "id":
            return company.company_id

        base = safe_filename(company.name or "", max_length=80) or company.company_id
        if naming == "name_id":
            return f"{base}__{company.company_id}"

        if naming == "subcategory_name_id":
            sub = safe_filename(company.subcategory or "", max_length=60) or "uncategorized"
            return f"{sub}__{base}__{company.company_id}"

        # naming == "name": 충돌 시에만 __{company_id}로 보정
        candidate = base
        existing_dir = self.companies_dir / candidate
        if existing_dir.exists():
            meta_path = existing_dir / "meta.json"
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    if isinstance(meta, dict):
                        existing_id = meta.get("company_id")
                        if existing_id and existing_id != company.company_id:
                            return f"{base}__{company.company_id}"
                except Exception:
                    # meta 파싱 실패 시 안전하게 id suffix로 분리한다.
                    return f"{base}__{company.company_id}"
            else:
                # meta가 없으면 안전하게 id suffix로 분리한다.
                return f"{base}__{company.company_id}"

        return candidate

    def _register_company_dir(self, company: CompanyRecord) -> Path:
        """company_id -> 실제 저장 폴더 매핑을 생성/갱신"""
        dirname = self._resolve_company_dirname(company)
        self._company_dir_map["by_id"][company.company_id] = dirname
        self._company_dir_map["by_dir"][dirname] = company.company_id
        self._save_company_dir_map()

        company_dir = self.companies_dir / dirname
        company_dir.mkdir(parents=True, exist_ok=True)
        self._company_dir_cache[company.company_id] = company_dir
        return company_dir
    
    def _get_company_dir(self, company_id: str) -> Path:
        """회사별 디렉토리 경로"""
        if company_id in self._company_dir_cache:
            company_dir = self._company_dir_cache[company_id]
            company_dir.mkdir(parents=True, exist_ok=True)
            return company_dir

        mapped = self._company_dir_map.get("by_id", {}).get(company_id)
        if mapped:
            company_dir = self.companies_dir / mapped
            company_dir.mkdir(parents=True, exist_ok=True)
            self._company_dir_cache[company_id] = company_dir
            return company_dir

        # 하위 호환: 기존 id 기반 폴더가 있으면 그대로 사용
        legacy_dir = self.companies_dir / company_id
        if legacy_dir.exists():
            legacy_dir.mkdir(parents=True, exist_ok=True)
            self._company_dir_cache[company_id] = legacy_dir
            return legacy_dir

        company_dir = legacy_dir
        company_dir.mkdir(parents=True, exist_ok=True)
        return company_dir
    
    def _get_crawled_dir(self, company_id: str) -> Path:
        """회사별 크롤링 문서 디렉토리"""
        crawled_dir = self._get_company_dir(company_id) / "crawled"
        crawled_dir.mkdir(parents=True, exist_ok=True)
        return crawled_dir
    
    def _write_json(self, path: Path, data: Any) -> None:
        """JSON 파일 저장"""
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        except Exception as e:
            raise StorageError(f"Failed to write JSON: {path}", path=str(path), cause=e)
    
    def _write_jsonl(self, path: Path, items: List[Any], append: bool = False) -> None:
        """JSONL 파일 저장"""
        mode = 'a' if append else 'w'
        try:
            with open(path, mode, encoding='utf-8') as f:
                for item in items:
                    if hasattr(item, 'model_dump'):
                        data = item.model_dump()
                    else:
                        data = item
                    f.write(json.dumps(data, ensure_ascii=False, default=str) + '\n')
        except Exception as e:
            raise StorageError(f"Failed to write JSONL: {path}", path=str(path), cause=e)
    
    def _read_json(self, path: Path) -> Optional[Dict[str, Any]]:
        """JSON 파일 읽기"""
        if not path.exists():
            return None
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            raise StorageError(f"Failed to read JSON: {path}", path=str(path), cause=e)
    
    def _read_jsonl(self, path: Path) -> List[Dict[str, Any]]:
        """JSONL 파일 읽기"""
        if not path.exists():
            return []
        items = []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        items.append(json.loads(line))
            return items
        except Exception as e:
            raise StorageError(f"Failed to read JSONL: {path}", path=str(path), cause=e)
    
    # === Company Meta ===
    
    def save_company_meta(self, company: CompanyRecord) -> None:
        """회사 메타정보 저장"""
        company_dir = self._register_company_dir(company)
        path = company_dir / "meta.json"
        self._write_json(path, company.model_dump())
    
    def load_company_meta(self, company_id: str) -> Optional[CompanyRecord]:
        """회사 메타정보 로드"""
        path = self._get_company_dir(company_id) / "meta.json"
        data = self._read_json(path)
        if data:
            return CompanyRecord(**data)
        return None
    
    # === Search Results ===
    
    def save_search_results(
        self, 
        company_id: str, 
        results: List[SearchResult],
        append: bool = False
    ) -> None:
        """검색 결과 저장"""
        company_dir = self._get_company_dir(company_id)
        path = company_dir / "search_results.jsonl"
        self._write_jsonl(path, results, append=append)
    
    def load_search_results(self, company_id: str) -> List[SearchResult]:
        """검색 결과 로드"""
        path = self._get_company_dir(company_id) / "search_results.jsonl"
        items = self._read_jsonl(path)
        return [SearchResult(**item) for item in items]
    
    def has_search_results(self, company_id: str) -> bool:
        """검색 결과 존재 여부"""
        path = self._get_company_dir(company_id) / "search_results.jsonl"
        return path.exists() and path.stat().st_size > 0
    
    # === Candidates ===
    
    def save_candidates(
        self, 
        company_id: str, 
        candidates: List[CandidateLink]
    ) -> None:
        """후보 링크 저장"""
        company_dir = self._get_company_dir(company_id)
        path = company_dir / "candidates.jsonl"
        self._write_jsonl(path, candidates)
    
    def load_candidates(self, company_id: str) -> List[CandidateLink]:
        """후보 링크 로드"""
        path = self._get_company_dir(company_id) / "candidates.jsonl"
        items = self._read_jsonl(path)
        return [CandidateLink(**item) for item in items]
    
    # === Selected Links ===
    
    def save_selected_links(
        self, 
        company_id: str, 
        result: LinkSelectionResult
    ) -> None:
        """선별된 링크 저장"""
        company_dir = self._get_company_dir(company_id)
        path = company_dir / "selected_links.json"
        data = result.model_dump()
        data.pop("rejected", None)
        self._write_json(path, data)
    
    def load_selected_links(self, company_id: str) -> Optional[LinkSelectionResult]:
        """선별된 링크 로드"""
        path = self._get_company_dir(company_id) / "selected_links.json"
        data = self._read_json(path)
        if data:
            return LinkSelectionResult(**data)
        return None
    
    def has_selected_links(self, company_id: str) -> bool:
        """선별된 링크 존재 여부"""
        path = self._get_company_dir(company_id) / "selected_links.json"
        return path.exists()
    
    # === Crawled Documents ===
    
    def save_crawled_document(
        self, 
        company_id: str, 
        document: CrawledDocument
    ) -> None:
        """크롤링된 문서 저장"""
        crawled_dir = self._get_crawled_dir(company_id)
        path = crawled_dir / f"{document.doc_id}.json"
        
        # raw_html은 선택적으로 저장 (용량 관리)
        data = document.model_dump()
        if not self.config.save_raw_html:
            data.pop('raw_html', None)
        
        self._write_json(path, data)
    
    def save_crawled_documents(
        self, 
        company_id: str, 
        documents: List[CrawledDocument]
    ) -> None:
        """여러 크롤링 문서 저장"""
        for doc in documents:
            self.save_crawled_document(company_id, doc)
    
    def load_crawled_documents(self, company_id: str) -> List[CrawledDocument]:
        """크롤링된 문서 로드"""
        crawled_dir = self._get_crawled_dir(company_id)
        documents = []
        
        if not crawled_dir.exists():
            return documents
        
        for path in crawled_dir.glob("*.json"):
            data = self._read_json(path)
            if data:
                documents.append(CrawledDocument(**data))
        
        return documents
    
    def count_crawled_documents(self, company_id: str) -> int:
        """크롤링된 문서 수"""
        crawled_dir = self._get_crawled_dir(company_id)
        if not crawled_dir.exists():
            return 0
        return len(list(crawled_dir.glob("*.json")))
    
    # === Index ===
    
    def save_company_index(self, company_id: str, index_data: Dict[str, Any]) -> None:
        """회사 인덱스 저장"""
        company_dir = self._get_company_dir(company_id)
        path = company_dir / "index.json"
        self._write_json(path, index_data)
    
    def build_company_index(self, company_id: str) -> Dict[str, Any]:
        """회사 인덱스 빌드"""
        company_dir = self._get_company_dir(company_id)
        
        # 메타 정보
        meta = self.load_company_meta(company_id)
        
        # 검색 결과 통계
        search_results = self.load_search_results(company_id)
        
        # 선별 결과
        selected = self.load_selected_links(company_id)
        
        # 크롤링 문서
        documents = self.load_crawled_documents(company_id)
        selected_urls = set()
        if selected and selected.selected:
            selected_urls = {s.url for s in selected.selected}
        if selected_urls:
            documents = [d for d in documents if d.url in selected_urls]

        successful_docs = [d for d in documents if d.success]
        failed_docs = [d for d in documents if not d.success]
        
        index = {
            "company_id": company_id,
            "company_name": meta.name if meta else "Unknown",
            "category": meta.category if meta else "",
            "subcategory": meta.subcategory if meta else "",
            "updated_at": datetime.utcnow().isoformat(),
            "stats": {
                "search_results": len(search_results),
                "selected_links": len(selected.selected) if selected else 0,
                "crawled_total": len(documents),
                "crawled_success": len(successful_docs),
                "crawled_failed": len(failed_docs),
                "total_text_length": sum(d.text_length for d in successful_docs)
            },
            "documents": [
                {
                    "doc_id": d.doc_id,
                    "url": d.url,
                    "domain": d.domain,
                    "title": d.title,
                    "text_length": d.text_length,
                    "success": d.success
                }
                for d in documents
            ]
        }
        
        self.save_company_index(company_id, index)
        return index
