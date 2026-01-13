"""
AI Solution Advisor - Agent Tools
에이전트가 사용하는 도구 정의
"""

import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
import os

from graph.state import FormConfig, FormType


# ============================================================
# 솔루션 데이터베이스
# ============================================================

class SolutionDatabase:
    """솔루션 데이터베이스"""
    
    def __init__(self, data_path: Optional[str] = None):
        self.solutions: List[Dict] = []
        self.categories: List[Dict] = []
        self._load_data(data_path)
    
    def _load_data(self, path: Optional[str] = None):
        """데이터 로드"""
        if path is None:
            # 기본 경로
            base_dir = os.path.dirname(os.path.dirname(__file__))
            path = os.path.join(base_dir, "data", "solutions.json")
        
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.solutions = data.get("solutions", [])
                    self.categories = data.get("categories", [])
            else:
                self._load_sample_data()
        except Exception as e:
            print(f"데이터 로드 오류: {e}")
            self._load_sample_data()
    
    def _load_sample_data(self):
        """샘플 데이터"""
        self.solutions = [
            {
                "id": "sol_001",
                "name": "CogniVision Pro",
                "vendor": "VisionTech",
                "category": "스마트팩토리",
                "subcategory": "머신비전",
                "use_cases": ["불량 검출", "PCB 검사", "외관 검사"],
                "specs": {"accuracy": 99.7, "processing_speed": "0.3초/장"},
                "pricing": {"range": "1-2억", "min": 10000, "max": 20000},
                "implementation_weeks": 8,
                "difficulty": "중",
                "references": ["삼성전자", "LG전자"],
                "tags": ["딥러닝", "PCB특화", "실시간"],
                "description": "딥러닝 기반 PCB 검사 특화 솔루션. 미세 결함까지 99.7% 검출률."
            },
            {
                "id": "sol_002",
                "name": "AICheck Edge",
                "vendor": "SmartFactory Co.",
                "category": "스마트팩토리",
                "subcategory": "머신비전",
                "use_cases": ["불량 검출", "제품 분류", "실시간 모니터링"],
                "specs": {"accuracy": 98.2, "processing_speed": "0.1초/장"},
                "pricing": {"range": "1억 미만", "min": 5000, "max": 10000},
                "implementation_weeks": 4,
                "difficulty": "하",
                "references": ["현대자동차"],
                "tags": ["엣지AI", "확장성", "빠른도입"],
                "description": "엣지 컴퓨팅 기반 비전 검사. 빠른 도입과 확장성이 강점."
            },
            {
                "id": "sol_003",
                "name": "QualityVision",
                "vendor": "Kolon BenIT",
                "category": "스마트팩토리",
                "subcategory": "머신비전",
                "use_cases": ["불량 검출", "품질 분석", "리포팅"],
                "specs": {"accuracy": 99.1, "processing_speed": "0.5초/장"},
                "pricing": {"range": "1-2억", "min": 15000, "max": 25000},
                "implementation_weeks": 12,
                "difficulty": "상",
                "references": ["코오롱 그룹사"],
                "tags": ["자체솔루션", "커스텀", "유지보수"],
                "description": "자체 보유 솔루션. 맞춤 커스터마이징과 유지보수 용이."
            },
            {
                "id": "sol_004",
                "name": "PredictMaster",
                "vendor": "DataWorks",
                "category": "스마트팩토리",
                "subcategory": "예지보전",
                "use_cases": ["설비 고장 예측", "이상 감지", "잔여 수명 예측"],
                "specs": {"accuracy": 95.0, "prediction_horizon": "7일 전 예측"},
                "pricing": {"range": "1-2억", "min": 12000, "max": 18000},
                "implementation_weeks": 10,
                "difficulty": "중",
                "references": ["포스코", "LG화학"],
                "tags": ["예지보전", "센서연동", "AI분석"],
                "description": "AI 기반 설비 고장 예측. 7일 전 사전 경고로 다운타임 최소화."
            },
            {
                "id": "sol_005",
                "name": "SmartRPA Pro",
                "vendor": "AutomateX",
                "category": "업무자동화",
                "subcategory": "RPA",
                "use_cases": ["문서 처리", "데이터 입력", "보고서 생성"],
                "specs": {"bots_included": 10, "ai_ocr": True},
                "pricing": {"range": "1억 미만", "min": 3000, "max": 8000},
                "implementation_weeks": 4,
                "difficulty": "하",
                "references": ["KB금융", "신한은행"],
                "tags": ["RPA", "문서자동화", "빠른ROI"],
                "description": "AI OCR 탑재 RPA. 문서 처리 업무 80% 자동화."
            }
        ]
        
        self.categories = [
            {"name": "스마트팩토리", "subcategories": ["머신비전", "예지보전", "공정최적화", "로봇자동화"]},
            {"name": "업무자동화", "subcategories": ["RPA", "문서자동화", "워크플로우"]},
            {"name": "데이터분석", "subcategories": ["BI", "빅데이터", "AI/ML"]},
            {"name": "클라우드", "subcategories": ["IaaS", "PaaS", "SaaS"]},
            {"name": "보안", "subcategories": ["네트워크보안", "엔드포인트", "데이터보안"]}
        ]
    
    def search(self, filters: Dict) -> List[Dict]:
        """솔루션 검색"""
        results = self.solutions.copy()
        
        if filters.get("category"):
            results = [s for s in results if s.get("category") == filters["category"]]
        
        if filters.get("subcategory"):
            results = [s for s in results if s.get("subcategory") == filters["subcategory"]]
        
        if filters.get("budget_range"):
            results = [s for s in results if self._match_budget(s, filters["budget_range"])]
        
        if filters.get("purpose"):
            purpose = filters["purpose"].lower()
            results = [
                s for s in results 
                if any(purpose in uc.lower() for uc in s.get("use_cases", []))
            ]
        
        return results
    
    def _match_budget(self, solution: Dict, budget: str) -> bool:
        """예산 매칭"""
        sol_range = solution.get("pricing", {}).get("range", "")
        
        if "미만" in budget:
            return "미만" in sol_range or "1-2억" in sol_range
        elif "1-2억" in budget:
            return "1-2억" in sol_range or "미만" in sol_range
        elif "2-3억" in budget:
            return "2-3억" in sol_range or "1-2억" in sol_range
        elif "이상" in budget:
            return True
        
        return True
    
    def get_by_id(self, solution_id: str) -> Optional[Dict]:
        """ID로 솔루션 조회"""
        for s in self.solutions:
            if s["id"] == solution_id:
                return s
        return None
    
    def get_categories(self) -> List[str]:
        """카테고리 목록"""
        return [c["name"] for c in self.categories]
    
    def get_subcategories(self, category: str) -> List[str]:
        """서브카테고리 목록"""
        for c in self.categories:
            if c["name"] == category:
                return c.get("subcategories", [])
        return []


# ============================================================
# 도구 클래스들
# ============================================================

class FormTool:
    """동적 폼 생성 도구"""
    
    @staticmethod
    def create_category_form() -> FormConfig:
        """카테고리 선택 폼"""
        return FormConfig(
            form_type=FormType.SINGLE_SELECT,
            question="어떤 분야의 솔루션을 찾고 계신가요?",
            options=["🏭 스마트팩토리", "📊 데이터분석", "🤖 업무자동화", "☁️ 클라우드", "🔒 보안"],
            slot_target="category"
        )
    
    @staticmethod
    def create_subcategory_form(category: str, db: SolutionDatabase) -> FormConfig:
        """서브카테고리 선택 폼"""
        subcategories = db.get_subcategories(category) or ["기타"]
        return FormConfig(
            form_type=FormType.SINGLE_SELECT,
            question=f"{category} 분야에서 어떤 영역인가요?",
            options=subcategories,
            slot_target="subcategory"
        )
    
    @staticmethod
    def create_budget_form() -> FormConfig:
        """예산 선택 폼"""
        return FormConfig(
            form_type=FormType.SINGLE_SELECT,
            question="예상 예산 범위는 어느 정도인가요?",
            options=["💰 1억 미만", "💰 1-2억", "💰 2-3억", "💰 3억 이상"],
            slot_target="budget_range"
        )
    
    @staticmethod
    def create_timeline_form() -> FormConfig:
        """도입 시기 선택 폼"""
        return FormConfig(
            form_type=FormType.SINGLE_SELECT,
            question="도입 희망 시기는 언제인가요?",
            options=["즉시 (1개월 내)", "3개월 내", "6개월 내", "1년 내", "미정"],
            slot_target="timeline"
        )
    
    @staticmethod
    def create_purpose_form(category: str) -> FormConfig:
        """도입 목적 폼 (카테고리별 동적)"""
        purpose_options = {
            "스마트팩토리": ["불량 검출", "품질 향상", "설비 예지보전", "공정 최적화", "직접 입력"],
            "데이터분석": ["BI 리포팅", "빅데이터 분석", "AI/ML 도입", "직접 입력"],
            "업무자동화": ["문서 처리", "데이터 입력", "워크플로우 자동화", "직접 입력"],
            "클라우드": ["인프라 구축", "마이그레이션", "비용 최적화", "직접 입력"],
            "보안": ["네트워크 보안", "엔드포인트 보호", "데이터 보안", "직접 입력"]
        }
        
        options = purpose_options.get(category, ["직접 입력"])
        
        return FormConfig(
            form_type=FormType.QUICK_REPLIES,
            question="어떤 목적으로 도입하려고 하시나요?",
            options=options,
            slot_target="purpose",
            allow_custom_input=True
        )
    
    @staticmethod
    def create_confirmation_form() -> FormConfig:
        """확인 폼"""
        return FormConfig(
            form_type=FormType.QUICK_REPLIES,
            question="요구사항이 맞으신가요?",
            options=["✅ 맞습니다, 추천받기", "🔄 수정하기"],
            slot_target=""
        )


class SearchTool:
    """검색 도구"""
    
    def __init__(self, db: SolutionDatabase):
        self.db = db
    
    def search_solutions(self, filters: Dict) -> List[Dict]:
        """솔루션 검색"""
        return self.db.search(filters)
    
    def get_solution_detail(self, solution_id: str) -> Optional[Dict]:
        """솔루션 상세 조회"""
        return self.db.get_by_id(solution_id)


class RecommendTool:
    """추천 도구"""
    
    def __init__(self, db: SolutionDatabase):
        self.db = db
    
    def recommend(self, requirements: Dict, top_n: int = 3) -> List[Dict]:
        """요구사항 기반 추천"""
        # 1. 검색
        candidates = self.db.search(requirements)
        
        if not candidates:
            # 카테고리만으로 재검색
            candidates = self.db.search({"category": requirements.get("category")})
        
        if not candidates:
            candidates = self.db.solutions[:top_n]
        
        # 2. 점수 계산
        scored = []
        for sol in candidates:
            score = self._calculate_score(sol, requirements)
            scored.append((sol, score))
        
        # 3. 정렬 및 상위 N개 반환
        scored.sort(key=lambda x: x[1], reverse=True)
        
        results = []
        for rank, (sol, score) in enumerate(scored[:top_n], 1):
            results.append({
                "solution": sol,
                "rank": rank,
                "match_score": score,
                "reasons": self._generate_reasons(sol, requirements),
                "considerations": self._generate_considerations(sol, requirements)
            })
        
        return results
    
    def _calculate_score(self, solution: Dict, requirements: Dict) -> float:
        """매칭 점수 계산"""
        score = 0
        
        # 카테고리 (30점)
        if solution.get("category") == requirements.get("category"):
            score += 30
        
        # 서브카테고리 (25점)
        if solution.get("subcategory") == requirements.get("subcategory"):
            score += 25
        
        # 목적 매칭 (20점)
        purpose = requirements.get("purpose", "").lower()
        if any(purpose in uc.lower() for uc in solution.get("use_cases", [])):
            score += 20
        
        # 예산 (15점)
        if self._match_budget_strict(solution, requirements.get("budget_range", "")):
            score += 15
        
        # 레퍼런스 보너스 (10점)
        if len(solution.get("references", [])) > 0:
            score += 10
        
        return score
    
    def _match_budget_strict(self, solution: Dict, budget: str) -> bool:
        """예산 엄격 매칭"""
        sol_range = solution.get("pricing", {}).get("range", "")
        return budget in sol_range or sol_range in budget
    
    def _generate_reasons(self, solution: Dict, requirements: Dict) -> List[str]:
        """추천 이유 생성"""
        reasons = []
        
        if solution.get("subcategory") == requirements.get("subcategory"):
            reasons.append(f"{solution['subcategory']} 특화 솔루션")
        
        purpose = requirements.get("purpose", "")
        if purpose and any(purpose.lower() in uc.lower() for uc in solution.get("use_cases", [])):
            reasons.append(f"{purpose} 기능 지원")
        
        refs = solution.get("references", [])
        if refs:
            reasons.append(f"{', '.join(refs[:2])} 등 도입 레퍼런스 보유")
        
        if not reasons:
            reasons.append(solution.get("description", ""))
        
        return reasons
    
    def _generate_considerations(self, solution: Dict, requirements: Dict) -> List[str]:
        """고려사항 생성"""
        considerations = []
        
        weeks = solution.get("implementation_weeks", 0)
        if weeks > 8:
            considerations.append(f"구축 기간 {weeks}주로 일정 조율 필요")
        
        difficulty = solution.get("difficulty", "")
        if difficulty == "상":
            considerations.append("구축 난이도 높음, 전문 인력 필요")
        
        return considerations
