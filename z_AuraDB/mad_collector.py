"""
Module 1-1: MAD Landscape 기반 솔루션 수집기
AI Solution Advisor

기능:
- MAD 데이터에서 소분류별 N개 솔루션 샘플 추출
- 대분류/소분류 컨텍스트 포함하여 Perplexity 검색
- 일괄 수집 지원

사용법:
1. 샘플 추출 확인
   python mad_collector.py --preview

2. 단일 솔루션 수집 (컨텍스트 포함)
   python mad_collector.py --company "Pinecone" --category "Vector Databases" --parent "ML & AI - Run & Deploy"

3. 전체 샘플 수집 (소분류별 2개씩)
   python mad_collector.py --collect-all --per-category 2

4. 프롬프트만 확인
   python mad_collector.py --test --company "Pinecone" --category "Vector Databases"
"""

import os
import json
import argparse
import requests
import urllib3
import glob
import pandas as pd
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from dotenv import load_dotenv

# SSL 경고 비활성화
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# .env 파일 로드
load_dotenv()

# ============================================
# 설정
# ============================================
PERPLEXITY_API_KEY = os.getenv("PERPLEXITY_API_KEY", "")
PERPLEXITY_MODEL = os.getenv("PERPLEXITY_MODEL", "sonar-pro")  # .env에서 모델명 가져옴
SSL_VERIFY = os.getenv("SSL_VERIFY", "false").lower() == "true"  # 기본값: 검증 안함
PERPLEXITY_API_URL = "https://api.perplexity.ai/chat/completions"
MAD_DATA_PATH = "./mad_landscape_data.csv"
OUTPUT_DIR = "./collected_data"

# ============================================
# 프롬프트 템플릿 (컨텍스트 포함)
# ============================================

SOLUTION_PROMPT_WITH_CONTEXT = """
"{company_name}" 솔루션에 대해 상세히 검색해서 정리해줘.

## 컨텍스트
- 대분류: {parent_category}
- 소분류: {sub_category}

---

## 1. 솔루션 개요
- 솔루션명 (회사명과 다를 경우)
- 상세 설명 (3~5문장, 이 솔루션이 무엇이고, 어떤 문제를 해결하는지, 핵심 가치가 무엇인지)

## 2. 기술 계층 (1개 선택)
| 계층 | 설명 |
|------|------|
| Hardware | GPU 서버, 물리 장비, 스토리지 하드웨어 |
| Infrastructure | OS, 컨테이너 런타임, 가상화, 네트워크 |
| Platform | Kubernetes, DB, 메시징, 모니터링, 미들웨어 |
| Application | ML/AI 도구, 분석 도구, 최종 사용 앱 |

## 3. 라이선스
- 오픈소스 / 상용 중 선택

## 4. 가격 정책
- 무료 티어 유무
- 유료 시 가격대 (월간 기준)
- 과금 방식 (사용량/시트/고정 등)

## 5. 핵심 기능 및 특징 (5~7개)
- 각 기능별로 구체적으로 설명 (단순 키워드 X)
- 예: "실시간 벡터 검색 - 밀리초 단위 응답으로 대규모 임베딩 검색 지원"

## 6. 강점 (3~4개)
- 경쟁사 대비 이 솔루션만의 차별화 포인트
- 기술적 우위, 성능, 사용성 등

## 7. 약점 및 한계 (2~3개)
- 알려진 단점이나 제약사항
- 어떤 상황에서 적합하지 않은지

## 8. 적합한 사용 사례
- 어떤 규모의 기업에 적합한지 (스타트업/중소기업/대기업)
- 어떤 유즈케이스에 최적인지

## 9. 배포 방식
- On-premise / Cloud / SaaS / Hybrid 중 해당하는 것

## 10. 경쟁 솔루션 (2~3개)
- 솔루션명 각각 따로 작성
- 간단한 비교 포인트 포함

## 11. 함께 사용하면 좋은 솔루션 (2~3개)
- 다른 계층에서 연동되는 것
- 형식: "솔루션명 - 연동 용도"

## 12. 기타
- 한국어 지원 여부
- API 제공 여부

---
불확실한 정보는 "확인필요" 표시.
"""


class MADDataLoader:
    """MAD Landscape 데이터 로더"""
    
    def __init__(self, csv_path: str = MAD_DATA_PATH):
        self.csv_path = csv_path
        self.df = None
        self._load_data()
    
    def _load_data(self):
        """CSV 데이터 로드"""
        try:
            self.df = pd.read_csv(self.csv_path, encoding='utf-8-sig')
            # 중복 제거
            self.df = self.df.drop_duplicates(subset=['회사명', '소분류'])
            print(f"✅ MAD 데이터 로드: {len(self.df)}개 레코드")
        except FileNotFoundError:
            print(f"❌ 파일을 찾을 수 없습니다: {self.csv_path}")
            self.df = pd.DataFrame()
    
    def get_categories(self) -> Dict[str, List[str]]:
        """대분류 -> 소분류 매핑 반환"""
        if self.df.empty:
            return {}
        
        result = {}
        for parent in self.df['대분류'].unique():
            subs = self.df[self.df['대분류'] == parent]['소분류'].unique().tolist()
            result[parent] = subs
        return result
    
    def get_subcategory_list(self) -> List[str]:
        """소분류 목록 반환"""
        if self.df.empty:
            return []
        return sorted(self.df['소분류'].unique().tolist())
    
    def get_companies_by_subcategory(self, subcategory: str, limit: int = 2) -> List[Dict]:
        """특정 소분류의 회사 목록 반환"""
        if self.df.empty:
            return []
        
        filtered = self.df[self.df['소분류'] == subcategory]
        
        # 투자금 기준 정렬 (큰 회사 우선) - 없으면 그냥 순서대로
        if '투자금' in filtered.columns:
            # 투자금 파싱 ($310.32M 형식)
            def parse_investment(val):
                if pd.isna(val) or val == '':
                    return 0
                val = str(val).replace('$', '').replace(',', '')
                if 'B' in val:
                    return float(val.replace('B', '')) * 1000
                elif 'M' in val:
                    return float(val.replace('M', ''))
                return 0
            
            filtered = filtered.copy()
            filtered['_investment'] = filtered['투자금'].apply(parse_investment)
            filtered = filtered.sort_values('_investment', ascending=False)
        
        companies = []
        for _, row in filtered.head(limit).iterrows():
            companies.append({
                'company_name': row['회사명'],
                'parent_category': row['대분류'],
                'sub_category': row['소분류'],
                'founded_year': row.get('설립연도', ''),
                'headquarters': row.get('본사위치', ''),
                'investment': row.get('투자금', ''),
                'description': row.get('사업내용', ''),
                'website': row.get('웹사이트', '')
            })
        
        return companies
    
    def get_sample_for_all_subcategories(self, per_category: int = 2) -> List[Dict]:
        """모든 소분류에서 N개씩 샘플 추출"""
        all_samples = []
        subcategories = self.get_subcategory_list()
        
        for subcat in subcategories:
            companies = self.get_companies_by_subcategory(subcat, limit=per_category)
            all_samples.extend(companies)
        
        return all_samples
    
    def get_company_context(self, company_name: str) -> Optional[Dict]:
        """회사명으로 컨텍스트 정보 조회"""
        if self.df.empty:
            return None
        
        row = self.df[self.df['회사명'] == company_name]
        if row.empty:
            return None
        
        row = row.iloc[0]
        return {
            'company_name': row['회사명'],
            'parent_category': row['대분류'],
            'sub_category': row['소분류'],
            'founded_year': row.get('설립연도', ''),
            'headquarters': row.get('본사위치', ''),
            'investment': row.get('투자금', ''),
            'description': row.get('사업내용', ''),
            'website': row.get('웹사이트', '')
        }
    
    def preview_samples(self, per_category: int = 2):
        """샘플 미리보기"""
        samples = self.get_sample_for_all_subcategories(per_category)
        
        print(f"\n📊 샘플 미리보기 (소분류별 {per_category}개)")
        print("=" * 80)
        
        current_subcat = ""
        for s in samples:
            if s['sub_category'] != current_subcat:
                current_subcat = s['sub_category']
                print(f"\n[{s['parent_category']}]")
                print(f"  └─ {current_subcat}")
            print(f"       • {s['company_name']}")
        
        print("\n" + "=" * 80)
        print(f"총 {len(samples)}개 솔루션")
        print(f"소분류 {len(self.get_subcategory_list())}개 × {per_category}개 = 약 {len(self.get_subcategory_list()) * per_category}개")


class MADCollector:
    """MAD 기반 Perplexity 수집기"""
    
    def __init__(self, api_key: str = None, mad_data_path: str = MAD_DATA_PATH):
        self.api_key = api_key or PERPLEXITY_API_KEY
        self.mad_loader = MADDataLoader(mad_data_path)
        
        if not self.api_key:
            print("⚠️  PERPLEXITY_API_KEY가 설정되지 않았습니다.")
        else:
            print(f"✅ Perplexity API 설정됨 (모델: {PERPLEXITY_MODEL})")
        
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    def _call_api(self, prompt: str, model: str = None) -> Optional[str]:
        """Perplexity API 호출"""
        if not self.api_key:
            print("❌ API 키가 없습니다.")
            return None
        
        # 모델명: 파라미터 > 환경변수 > 기본값
        model = model or PERPLEXITY_MODEL
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful assistant that provides accurate information about IT/AI solutions and technologies. Answer in Korean."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.2,
            "max_tokens": 4000
        }
        
        try:
            response = requests.post(
                PERPLEXITY_API_URL,
                headers=headers,
                json=payload,
                timeout=60,
                verify=SSL_VERIFY  # SSL 검증 설정
            )
            response.raise_for_status()
            
            result = response.json()
            return result["choices"][0]["message"]["content"]
        
        except requests.exceptions.HTTPError as e:
            print(f"❌ API 호출 실패: {e}")
            print(f"   상세 응답: {response.text}")  # 에러 상세 출력
            return None
        except requests.exceptions.RequestException as e:
            print(f"❌ API 호출 실패: {e}")
            return None
    
    def collect_solution(self, 
                         company_name: str, 
                         parent_category: str, 
                         sub_category: str,
                         extra_context: Dict = None) -> Dict:
        """단일 솔루션 수집 (컨텍스트 포함)"""
        print(f"\n🔍 수집 중: {company_name}")
        print(f"   카테고리: {parent_category} > {sub_category}")
        
        prompt = SOLUTION_PROMPT_WITH_CONTEXT.format(
            company_name=company_name,
            parent_category=parent_category,
            sub_category=sub_category
        )
        
        result = self._call_api(prompt)
        
        data = {
            "company_name": company_name,
            "parent_category": parent_category,
            "sub_category": sub_category,
            "extra_context": extra_context or {},
            "collected_at": datetime.now().isoformat(),
            "raw_response": result,
            "status": "success" if result else "failed"
        }
        
        # 파일 저장
        safe_name = company_name.lower().replace(' ', '_').replace('/', '_').replace('.', '_')
        filename = f"{OUTPUT_DIR}/mad_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print(f"   ✅ 저장: {filename}")
        return data
    
    def collect_from_context(self, context: Dict) -> Dict:
        """컨텍스트 딕셔너리로 수집"""
        return self.collect_solution(
            company_name=context['company_name'],
            parent_category=context['parent_category'],
            sub_category=context['sub_category'],
            extra_context={
                'founded_year': context.get('founded_year', ''),
                'headquarters': context.get('headquarters', ''),
                'investment': context.get('investment', ''),
                'website': context.get('website', '')
            }
        )
    
    def _get_collected_names(self) -> set:
        """이미 수집된 솔루션명 목록 반환"""
        pattern = os.path.join(OUTPUT_DIR, "mad_*.json")
        files = glob.glob(pattern)
        
        names = set()
        for f in files:
            # mad_pinecone_20251229_xxx.json -> pinecone
            basename = os.path.basename(f)
            parts = basename.replace("mad_", "").split("_")
            name_parts = []
            for p in parts:
                if p.isdigit() and len(p) == 8:
                    break
                name_parts.append(p)
            if name_parts:
                names.add("_".join(name_parts))
        
        return names
    
    def collect_all_samples(self, per_category: int = 2, delay: float = 1.0, skip_existing: bool = True) -> List[Dict]:
        """전체 샘플 수집"""
        import time
        
        samples = self.mad_loader.get_sample_for_all_subcategories(per_category)
        total = len(samples)
        
        print(f"\n🚀 전체 수집 시작: {total}개 솔루션")
        print("=" * 60)
        
        # 이미 수집된 것 확인
        collected_names = set()
        if skip_existing:
            collected_names = self._get_collected_names()
            print(f"   이미 수집된 파일: {len(collected_names)}개")
        
        results = {"success": [], "failed": [], "skipped": []}
        
        for idx, sample in enumerate(samples, 1):
            # 솔루션명을 키로 변환
            solution_key = sample['company_name'].lower().replace(' ', '_').replace('/', '_').replace('.', '_')
            
            # 이미 수집된 것이면 스킵
            if skip_existing and solution_key in collected_names:
                print(f"\n[{idx}/{total}] ⏭️ 스킵: {sample['company_name']}")
                results["skipped"].append(sample['company_name'])
                continue
            
            print(f"\n[{idx}/{total}]", end="")
            
            try:
                result = self.collect_from_context(sample)
                if result["status"] == "success":
                    results["success"].append(sample['company_name'])
                else:
                    results["failed"].append(sample['company_name'])
            except Exception as e:
                print(f"   ❌ 오류: {e}")
                results["failed"].append(sample['company_name'])
            
            # API 속도 제한 방지
            if idx < total:
                time.sleep(delay)
        
        # 결과 요약
        print("\n" + "=" * 60)
        print("📊 수집 결과")
        print("=" * 60)
        print(f"  성공: {len(results['success'])}개")
        print(f"  실패: {len(results['failed'])}개")
        print(f"  스킵: {len(results['skipped'])}개")
        if results['failed']:
            print(f"  실패 목록: {results['failed']}")
        
        return results
    
    def show_prompt(self, company_name: str, parent_category: str, sub_category: str):
        """프롬프트 미리보기 (API 호출 안함)"""
        prompt = SOLUTION_PROMPT_WITH_CONTEXT.format(
            company_name=company_name,
            parent_category=parent_category,
            sub_category=sub_category
        )
        
        print("\n" + "=" * 60)
        print("📝 Perplexity 검색 프롬프트")
        print("=" * 60)
        print(prompt)
        print("=" * 60)
        return prompt


def main():
    parser = argparse.ArgumentParser(description='MAD 기반 솔루션 수집기')
    
    # 데이터 경로
    parser.add_argument('--mad-data', default=MAD_DATA_PATH, help='MAD CSV 파일 경로')
    
    # 미리보기
    parser.add_argument('--preview', action='store_true', help='샘플 미리보기')
    parser.add_argument('--per-category', type=int, default=2, help='소분류별 샘플 개수')
    
    # 단일 수집
    parser.add_argument('--company', help='수집할 회사명')
    parser.add_argument('--category', help='소분류명')
    parser.add_argument('--parent', help='대분류명')
    
    # 전체 수집
    parser.add_argument('--collect-all', action='store_true', help='전체 샘플 수집')
    parser.add_argument('--delay', type=float, default=1.0, help='API 호출 간 딜레이(초)')
    parser.add_argument('--force', '-f', action='store_true', help='이미 수집된 파일도 다시 수집')
    
    # 테스트
    parser.add_argument('--test', action='store_true', help='프롬프트만 확인')
    
    # API
    parser.add_argument('--api-key', help='Perplexity API 키')
    
    args = parser.parse_args()
    
    # MAD 데이터 로더
    mad_loader = MADDataLoader(args.mad_data)
    
    # 미리보기
    if args.preview:
        mad_loader.preview_samples(args.per_category)
        return
    
    # 수집기
    collector = MADCollector(api_key=args.api_key, mad_data_path=args.mad_data)
    
    # 단일 수집
    if args.company:
        # 컨텍스트 자동 조회 시도
        context = mad_loader.get_company_context(args.company)
        
        if context:
            parent = context['parent_category']
            category = context['sub_category']
        else:
            parent = args.parent or "Unknown"
            category = args.category or "Unknown"
        
        if args.test:
            collector.show_prompt(args.company, parent, category)
        else:
            collector.collect_solution(args.company, parent, category)
        return
    
    # 전체 수집
    if args.collect_all:
        collector.collect_all_samples(
            per_category=args.per_category,
            delay=args.delay,
            skip_existing=not args.force
        )
        return
    
    parser.print_help()


if __name__ == "__main__":
    main()