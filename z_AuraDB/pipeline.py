"""
AI Solution Advisor - 데이터 수집 파이프라인
전체 워크플로우 실행

사용법:
1. 환경변수 설정
   export PERPLEXITY_API_KEY="your-key"
   export OPENAI_API_KEY="your-key"

2. 단일 솔루션 수집
   python pipeline.py --solution "vLLM"

3. 카테고리 수집
   python pipeline.py --category "LLM 추론 엔진"

4. 일괄 수집
   python pipeline.py --batch "vLLM" "TGI" "Triton"

5. 수동 모드 (프롬프트만 생성)
   python pipeline.py --solution "vLLM" --manual
"""

import os
import argparse
from datetime import datetime
from dotenv import load_dotenv

# .env 파일 로드
load_dotenv()

# 모듈 임포트
from perplexity_collector import PerplexityCollector, PromptTester
from llm_converter import LLMConverter, ManualConverter
from json_to_neo4j import JsonToNeo4j


class DataPipeline:
    """데이터 수집 전체 파이프라인"""
    
    def __init__(self, 
                 perplexity_key: str = None,
                 openai_key: str = None,
                 neo4j_uri: str = None,
                 neo4j_user: str = None,
                 neo4j_password: str = None):
        
        self.perplexity_key = perplexity_key or os.getenv("PERPLEXITY_API_KEY")
        self.openai_key = openai_key or os.getenv("OPENAI_API_KEY")
        self.neo4j_uri = neo4j_uri
        self.neo4j_user = neo4j_user
        self.neo4j_password = neo4j_password
        
        # 상태 체크
        self._check_config()
    
    def _check_config(self):
        """설정 상태 확인"""
        print("\n📋 설정 상태:")
        print(f"  Perplexity API: {'✅' if self.perplexity_key else '❌ 미설정'}")
        print(f"  OpenAI API: {'✅' if self.openai_key else '❌ 미설정'}")
        print(f"  Neo4j: {'✅' if self.neo4j_uri else '⚠️ 기본값 사용'}")
    
    def run_full_pipeline(self, solution_name: str, skip_neo4j: bool = False) -> bool:
        """
        전체 파이프라인 실행:
        1. Perplexity로 정보 수집
        2. LLM으로 JSON 변환
        3. Neo4j에 입력
        """
        print(f"\n🚀 파이프라인 시작: {solution_name}")
        print("=" * 60)
        
        # Step 1: 수집
        print("\n[Step 1/3] Perplexity 수집")
        collector = PerplexityCollector(api_key=self.perplexity_key)
        collected = collector.collect_single_solution(solution_name)
        
        if collected["status"] != "success":
            print("❌ 수집 실패")
            return False
        
        # Step 2: 변환
        print("\n[Step 2/3] JSON 변환")
        converter = LLMConverter(api_key=self.openai_key)
        converted = converter.convert_text(collected["raw_response"], solution_name)
        
        if not converted:
            print("❌ 변환 실패")
            return False
        
        # 변환 결과 저장
        output_path = f"./converted_data/converted_{solution_name.lower().replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        os.makedirs("./converted_data", exist_ok=True)
        
        import json
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(converted, f, ensure_ascii=False, indent=2)
        print(f"  저장: {output_path}")
        
        # Step 3: Neo4j 입력
        if not skip_neo4j:
            print("\n[Step 3/3] Neo4j 입력")
            importer = JsonToNeo4j(self.neo4j_uri, self.neo4j_user, self.neo4j_password)
            
            if importer.connect():
                importer.import_json(converted)
                importer.print_stats()
                importer.close()
            else:
                print("❌ Neo4j 연결 실패")
                return False
        else:
            print("\n[Step 3/3] Neo4j 입력 건너뜀 (--skip-neo4j)")
        
        print("\n✅ 파이프라인 완료!")
        return True
    
    def run_batch_pipeline(self, solution_names: list, skip_neo4j: bool = False):
        """여러 솔루션 일괄 처리"""
        print(f"\n🚀 일괄 처리 시작: {len(solution_names)}개")
        
        results = {"success": [], "failed": []}
        
        for name in solution_names:
            try:
                if self.run_full_pipeline(name, skip_neo4j):
                    results["success"].append(name)
                else:
                    results["failed"].append(name)
            except Exception as e:
                print(f"❌ {name} 처리 중 오류: {e}")
                results["failed"].append(name)
        
        # 결과 요약
        print("\n" + "=" * 60)
        print("📊 일괄 처리 결과")
        print("=" * 60)
        print(f"  성공: {len(results['success'])}개 - {results['success']}")
        print(f"  실패: {len(results['failed'])}개 - {results['failed']}")
        
        return results
    
    def run_manual_mode(self, solution_name: str = None, category: str = None):
        """
        수동 모드: API 없이 프롬프트만 생성
        생성된 프롬프트를 복사해서 Perplexity/ChatGPT에 붙여넣기
        """
        print("\n📝 수동 모드")
        print("=" * 60)
        
        if solution_name:
            print("\n[1] Perplexity 검색용 프롬프트:")
            PromptTester.show_single_solution_prompt(solution_name)
            
            print("\n\n[2] 검색 결과를 받은 후, 아래 변환 프롬프트에 붙여넣으세요:")
            print("-" * 60)
            print("LLM 변환 프롬프트는 llm_converter.py --manual 명령으로 생성")
        
        elif category:
            print("\n[1] Perplexity 카테고리 검색용 프롬프트:")
            PromptTester.show_category_prompt(category)
        
        print("\n💡 사용 순서:")
        print("1. 위 프롬프트를 Perplexity에 입력")
        print("2. 결과를 collected_data/ 폴더에 JSON으로 저장")
        print("3. python llm_converter.py --manual --input <파일경로>")
        print("4. 변환된 결과를 converted_data/ 폴더에 저장")
        print("5. python json_to_neo4j.py --input <변환된파일>")


def main():
    parser = argparse.ArgumentParser(description='AI Solution Advisor 데이터 파이프라인')
    
    # 입력 옵션
    parser.add_argument('--solution', '-s', help='수집할 솔루션 이름')
    parser.add_argument('--category', '-c', help='검색할 카테고리')
    parser.add_argument('--batch', '-b', nargs='+', help='일괄 수집할 솔루션들')
    
    # 모드 옵션
    parser.add_argument('--manual', action='store_true', help='수동 모드 (프롬프트만 생성)')
    parser.add_argument('--skip-neo4j', action='store_true', help='Neo4j 입력 건너뛰기')
    
    # API 키 옵션
    parser.add_argument('--perplexity-key', help='Perplexity API 키')
    parser.add_argument('--openai-key', help='OpenAI API 키')
    parser.add_argument('--neo4j-uri', help='Neo4j URI')
    parser.add_argument('--neo4j-user', help='Neo4j 사용자')
    parser.add_argument('--neo4j-password', help='Neo4j 비밀번호')
    
    args = parser.parse_args()
    
    # 파이프라인 생성
    pipeline = DataPipeline(
        perplexity_key=args.perplexity_key,
        openai_key=args.openai_key,
        neo4j_uri=args.neo4j_uri,
        neo4j_user=args.neo4j_user,
        neo4j_password=args.neo4j_password
    )
    
    # 실행
    if args.manual:
        pipeline.run_manual_mode(solution_name=args.solution, category=args.category)
    elif args.batch:
        pipeline.run_batch_pipeline(args.batch, skip_neo4j=args.skip_neo4j)
    elif args.solution:
        pipeline.run_full_pipeline(args.solution, skip_neo4j=args.skip_neo4j)
    elif args.category:
        # 카테고리는 수동 모드로 안내
        print("⚠️ 카테고리 검색은 --manual 모드로 실행해주세요.")
        print("   python pipeline.py --category 'LLM 추론 엔진' --manual")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()