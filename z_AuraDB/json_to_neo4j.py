"""
Module 3: JSON → Neo4j 입력기
AI Solution Advisor

사용법:
# 전체 입력 (노드 + 관계)
python json_to_neo4j.py --input-dir converted_data/

# Phase 1: 노드만 생성
python json_to_neo4j.py --input-dir converted_data/ --nodes-only

# Phase 1.5: Placeholder 노드 생성 (관계에 언급됐지만 없는 솔루션)
python json_to_neo4j.py --input-dir converted_data/ --create-placeholders

# Phase 2: 관계만 생성 (노드가 이미 있어야 함)
python json_to_neo4j.py --input-dir converted_data/ --relations-only

=== 권장 실행 순서 ===
1. python json_to_neo4j.py -d converted_data/ --nodes-only
2. python json_to_neo4j.py -d converted_data/ --create-placeholders
3. python json_to_neo4j.py -d converted_data/ --relations-only
"""

import os
import json
import argparse
import glob
from neo4j import GraphDatabase
from typing import Dict, List, Optional
from dotenv import load_dotenv

# .env 파일 로드
load_dotenv()

# ============================================
# Neo4j 연결 정보
# ============================================
DEFAULT_URI = os.getenv("NEO4J_URI", "")
DEFAULT_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
DEFAULT_PASSWORD = os.getenv("NEO4J_PASSWORD", "")


class JsonToNeo4j:
    """변환된 JSON을 Neo4j에 입력하는 클래스"""
    
    def __init__(self, uri: str = None, user: str = None, password: str = None):
        self.uri = uri or DEFAULT_URI
        self.user = user or DEFAULT_USERNAME
        self.password = password or DEFAULT_PASSWORD
        self.driver = None
        self.stats = {"solutions": 0, "companies": 0, "relationships": 0, "placeholders": 0}
    
    def connect(self) -> bool:
        """Neo4j 연결"""
        if not self.uri or not self.user or not self.password:
            print("Neo4j connection info missing. Set NEO4J_URI/NEO4J_USERNAME/NEO4J_PASSWORD in .env or environment.")
            return False
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            self.driver.verify_connectivity()
            print("✅ Neo4j 연결 성공!")
            return True
        except Exception as e:
            print(f"❌ 연결 실패: {e}")
            return False
    
    def close(self):
        """연결 종료"""
        if self.driver:
            self.driver.close()
    
    def init_tech_layers(self):
        """TechLayer 노드 초기화"""
        layers = [
            ("layer_hardware", "Hardware"),
            ("layer_infrastructure", "Infrastructure"),
            ("layer_platform", "Platform"),
            ("layer_application", "Application")
        ]
        
        with self.driver.session() as session:
            for layer_id, layer_name in layers:
                session.run("""
                    MERGE (l:TechLayer {id: $id})
                    SET l.name = $name
                """, id=layer_id, name=layer_name)
        
        print("✅ TechLayer 초기화 완료 (4개)")
    
    # ========================================
    # Placeholder 노드 관련 메서드
    # ========================================
    
    def extract_mentioned_solutions(self, dir_path: str) -> set:
        """JSON 파일들에서 관계에 언급된 모든 솔루션명 추출"""
        pattern = os.path.join(dir_path, "converted_*.json")
        files = glob.glob(pattern)
        
        mentioned = set()
        
        for filepath in files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                relationships = data.get("relationships", {})
                
                # 경쟁 솔루션
                for comp in relationships.get("competes_with", []):
                    name = comp.get("name")
                    if name:
                        mentioned.add(name)
                
                # 보완 솔루션
                for compl in relationships.get("complements", []):
                    name = compl.get("name")
                    if name:
                        mentioned.add(name)
                        
            except Exception as e:
                print(f"⚠️ 파일 읽기 실패: {filepath} - {e}")
        
        return mentioned
    
    def get_existing_solutions(self) -> set:
        """Neo4j에 이미 존재하는 솔루션명 조회"""
        query = "MATCH (s:Solution) RETURN s.name AS name"
        
        existing = set()
        with self.driver.session() as session:
            result = session.run(query)
            for record in result:
                if record["name"]:
                    existing.add(record["name"])
        
        return existing
    
    def create_placeholder_nodes(self, solution_names: set) -> int:
        """Placeholder 솔루션 노드 생성 (name만 있는 빈 노드)"""
        query = """
        MERGE (s:Solution {name: $name})
        ON CREATE SET s.id = $id,
                      s.is_placeholder = true,
                      s.description = '자동 생성된 Placeholder 노드'
        """
        
        count = 0
        with self.driver.session() as session:
            for name in solution_names:
                safe_id = f"sol_{name.lower().replace(' ', '_').replace('-', '_').replace('.', '_')}"
                session.run(query, name=name, id=safe_id)
                count += 1
                print(f"  ✓ Placeholder: {name}")
        
        return count
    
    def create_placeholders_from_directory(self, dir_path: str) -> int:
        """디렉토리 내 JSON에서 언급된 솔루션 중 없는 것만 Placeholder 생성"""
        print("\n🔍 JSON 파일들에서 언급된 솔루션 추출 중...")
        mentioned = self.extract_mentioned_solutions(dir_path)
        print(f"   언급된 솔루션: {len(mentioned)}개")
        
        print("\n🔍 Neo4j에서 기존 솔루션 조회 중...")
        existing = self.get_existing_solutions()
        print(f"   기존 솔루션: {len(existing)}개")
        
        # 없는 것만 추출
        missing = mentioned - existing
        print(f"\n📦 Placeholder 생성 필요: {len(missing)}개")
        
        if not missing:
            print("   → 모든 솔루션이 이미 존재합니다!")
            return 0
        
        print("\n🔨 Placeholder 노드 생성 중...")
        count = self.create_placeholder_nodes(missing)
        
        self.stats["placeholders"] = count
        return count
    
    # ========================================
    # 기존 메서드들
    # ========================================
    
    def _ensure_role_exists(self, session, role_name: str):
        """FunctionalRole이 없으면 생성"""
        query = """
        MERGE (r:FunctionalRole {name: $name})
        ON CREATE SET r.id = $id, r.name_ko = $name
        """
        role_id = f"role_{role_name.lower().replace(' ', '_')}"
        session.run(query, name=role_name, id=role_id)
    
    def import_company(self, session, company_data: Dict) -> bool:
        """Company 노드 생성/업데이트"""
        if not company_data or not company_data.get("name"):
            return False
        
        query = """
        MERGE (c:Company {id: $id})
        SET c.name = $name,
            c.headquarters = $headquarters,
            c.has_korea_office = $has_korea_office,
            c.description = $description
        """
        
        session.run(query,
            id=company_data.get("id", f"comp_{company_data['name'].lower().replace(' ', '_')}"),
            name=company_data["name"],
            headquarters=company_data.get("headquarters", ""),
            has_korea_office=company_data.get("has_korea_office", False),
            description=company_data.get("description", "")
        )
        
        self.stats["companies"] += 1
        print(f"  ✓ Company: {company_data['name']}")
        return True
    
    def import_solution(self, session, solution_data: Dict, company_name: str = None) -> bool:
        """Solution 노드 생성/업데이트 및 관계 연결"""
        if not solution_data or not solution_data.get("name"):
            return False
        
        # === 데이터 전처리 (객체 -> 문자열 변환) ===
        
        # features: [{"name": "x", "detail": "y"}] -> ["x - y"]
        features_raw = solution_data.get("features", [])
        if features_raw and isinstance(features_raw[0], dict):
            features = [f"{f.get('name', '')} - {f.get('detail', '')}" for f in features_raw]
        else:
            features = features_raw if isinstance(features_raw, list) else []
        
        # strengths, weaknesses, use_cases: 이미 문자열 배열이면 그대로
        strengths = solution_data.get("strengths", [])
        if not isinstance(strengths, list):
            strengths = []
        
        weaknesses = solution_data.get("weaknesses", [])
        if not isinstance(weaknesses, list):
            weaknesses = []
        
        use_cases = solution_data.get("use_cases", [])
        if not isinstance(use_cases, list):
            use_cases = []
        
        # pricing: 객체 -> JSON 문자열
        pricing_raw = solution_data.get("pricing", {})
        if isinstance(pricing_raw, dict):
            pricing_str = json.dumps(pricing_raw, ensure_ascii=False)
        else:
            pricing_str = str(pricing_raw) if pricing_raw else ""
        
        # deployment_type, target_company_size 안전하게 처리
        deployment_type = solution_data.get("deployment_type", [])
        if not isinstance(deployment_type, list):
            deployment_type = [deployment_type] if deployment_type else []
        
        target_company_size = solution_data.get("target_company_size", [])
        if not isinstance(target_company_size, list):
            target_company_size = [target_company_size] if target_company_size else []
        
        # === 솔루션 생성 ===
        create_query = """
        MERGE (s:Solution {id: $id})
        SET s.name = $name,
            s.description = $description,
            s.features = $features,
            s.strengths = $strengths,
            s.weaknesses = $weaknesses,
            s.use_cases = $use_cases,
            s.deployment_type = $deployment_type,
            s.license_type = $license_type,
            s.pricing = $pricing,
            s.target_company_size = $target_company_size,
            s.tech_layer = $tech_layer,
            s.functional_role = $functional_role,
            s.mad_category = $mad_category,
            s.mad_subcategory = $mad_subcategory,
            s.support_korean = $support_korean,
            s.has_api = $has_api
        """
        
        session.run(create_query,
            id=solution_data.get("id", f"sol_{solution_data['name'].lower().replace(' ', '_').replace('-', '_')}"),
            name=solution_data["name"],
            description=solution_data.get("description", ""),
            features=features,
            strengths=strengths,
            weaknesses=weaknesses,
            use_cases=use_cases,
            deployment_type=deployment_type,
            license_type=solution_data.get("license_type", ""),
            pricing=pricing_str,
            target_company_size=target_company_size,
            tech_layer=solution_data.get("tech_layer", ""),
            functional_role=solution_data.get("functional_role", ""),
            mad_category=solution_data.get("mad_category", ""),
            mad_subcategory=solution_data.get("mad_subcategory", ""),
            support_korean=solution_data.get("support_korean", False),
            has_api=solution_data.get("has_api", False)
        )
        
        # TechLayer 연결
        tech_layer = solution_data.get("tech_layer")
        if tech_layer:
            layer_query = """
            MATCH (s:Solution {name: $sol_name})
            MATCH (l:TechLayer {name: $layer_name})
            MERGE (s)-[:IN_LAYER]->(l)
            """
            session.run(layer_query, sol_name=solution_data["name"], layer_name=tech_layer)
        
        # FunctionalRole 연결
        func_role = solution_data.get("functional_role")
        if func_role:
            # Role이 없으면 생성
            self._ensure_role_exists(session, func_role)
            
            role_query = """
            MATCH (s:Solution {name: $sol_name})
            MATCH (r:FunctionalRole {name: $role_name})
            MERGE (s)-[:HAS_ROLE {is_primary: true}]->(r)
            """
            session.run(role_query, sol_name=solution_data["name"], role_name=func_role)
        
        # Company 연결
        if company_name:
            company_query = """
            MATCH (s:Solution {name: $sol_name})
            MATCH (c:Company {name: $comp_name})
            MERGE (c)-[:PROVIDES]->(s)
            """
            session.run(company_query, sol_name=solution_data["name"], comp_name=company_name)
        
        self.stats["solutions"] += 1
        print(f"  ✓ Solution: {solution_data['name']}")
        return True
    
    def import_relationships(self, session, solution_name: str, relationships: Dict) -> int:
        """관계 생성"""
        count = 0
        
        # 경쟁 관계
        competes = relationships.get("competes_with", [])
        for comp in competes:
            target_name = comp.get("name")
            if not target_name:
                continue
            
            # 대상 솔루션이 존재하는지 확인
            check_query = "MATCH (s:Solution {name: $name}) RETURN s"
            result = session.run(check_query, name=target_name)
            if not result.single():
                print(f"    ⚠️ 경쟁 대상 '{target_name}' 미존재, 스킵")
                continue
            
            # 호환성: comparison 또는 note/level 사용
            comparison = comp.get("comparison", comp.get("note", ""))
            level = comp.get("level", "")
            
            query = """
            MATCH (s1:Solution {name: $from_name})
            MATCH (s2:Solution {name: $to_name})
            MERGE (s1)-[r:COMPETES_WITH]->(s2)
            SET r.competition_level = $level,
                r.comparison_note = $comparison
            """
            session.run(query,
                from_name=solution_name,
                to_name=target_name,
                level=level,
                comparison=comparison
            )
            count += 1
            print(f"    ✓ COMPETES_WITH: {target_name}")
        
        # 보완 관계
        complements = relationships.get("complements", [])
        for compl in complements:
            target_name = compl.get("name")
            if not target_name:
                continue
            
            # 대상 솔루션이 존재하는지 확인
            check_query = "MATCH (s:Solution {name: $name}) RETURN s"
            result = session.run(check_query, name=target_name)
            if not result.single():
                print(f"    ⚠️ 보완 대상 '{target_name}' 미존재, 스킵")
                continue
            
            query = """
            MATCH (s1:Solution {name: $from_name})
            MATCH (s2:Solution {name: $to_name})
            MERGE (s1)-[r:COMPLEMENTS]->(s2)
            SET r.stack_direction = $direction,
                r.use_case = $use_case
            """
            session.run(query,
                from_name=solution_name,
                to_name=target_name,
                direction=compl.get("direction", ""),
                use_case=compl.get("use_case", "")
            )
            count += 1
            print(f"    ✓ COMPLEMENTS: {target_name}")
        
        self.stats["relationships"] += count
        return count
    
    def import_json(self, data: Dict, mode: str = "all") -> bool:
        """
        변환된 JSON 데이터 입력
        
        mode:
        - "all": 노드 + 관계 전부 (기본)
        - "nodes": 노드만 (Company, Solution)
        - "relations": 관계만 (COMPETES_WITH, COMPLEMENTS)
        """
        with self.driver.session() as session:
            # 1. Company 입력
            company_data = data.get("company", {})
            company_name = None
            if mode in ["all", "nodes"]:
                if company_data and company_data.get("name"):
                    self.import_company(session, company_data)
                    company_name = company_data["name"]
            else:
                company_name = company_data.get("name") if company_data else None
            
            # 2. Solution 입력
            solution_data = data.get("solution", {})
            if mode in ["all", "nodes"]:
                if solution_data:
                    self.import_solution(session, solution_data, company_name)
            
            # 3. Relationships 입력
            if mode in ["all", "relations"]:
                if solution_data:
                    relationships = data.get("relationships", {})
                    if relationships:
                        self.import_relationships(session, solution_data["name"], relationships)
        
        return True
    
    def import_file(self, filepath: str, mode: str = "all") -> bool:
        """JSON 파일 입력"""
        print(f"\n📂 파일 읽는 중: {filepath}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            print(f"❌ 파일 읽기 실패: {e}")
            return False
        
        return self.import_json(data, mode=mode)
    
    def import_directory(self, dir_path: str, mode: str = "all") -> int:
        """디렉토리 내 모든 JSON 파일 입력"""
        pattern = os.path.join(dir_path, "converted_*.json")
        files = glob.glob(pattern)
        
        mode_desc = {"all": "노드+관계", "nodes": "노드만", "relations": "관계만"}
        print(f"\n📁 {len(files)}개 파일 발견 (모드: {mode_desc.get(mode, mode)})")
        
        # 노드 모드일 때 TechLayer 먼저 초기화
        if mode in ["all", "nodes"]:
            self.init_tech_layers()
        
        success_count = 0
        for filepath in files:
            if self.import_file(filepath, mode=mode):
                success_count += 1
        
        return success_count
    
    def print_stats(self):
        """통계 출력"""
        print("\n" + "=" * 50)
        print("📊 입력 완료!")
        print("=" * 50)
        print(f"  Companies: {self.stats['companies']}개")
        print(f"  Solutions: {self.stats['solutions']}개")
        print(f"  Placeholders: {self.stats['placeholders']}개")
        print(f"  Relationships: {self.stats['relationships']}개")
        print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description='JSON → Neo4j 입력기')
    parser.add_argument('--input', '-i', help='입력할 JSON 파일 경로')
    parser.add_argument('--input-dir', '-d', help='입력할 파일들이 있는 디렉토리')
    parser.add_argument('--uri', default=DEFAULT_URI, help='Neo4j URI')
    parser.add_argument('--user', default=DEFAULT_USERNAME, help='Neo4j 사용자')
    parser.add_argument('--password', default=DEFAULT_PASSWORD, help='Neo4j 비밀번호')
    
    # 모드 옵션 (상호 배타적)
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument('--nodes-only', action='store_true', 
                           help='노드만 생성 (Phase 1)')
    mode_group.add_argument('--create-placeholders', action='store_true',
                           help='Placeholder 노드 생성 (Phase 1.5)')
    mode_group.add_argument('--relations-only', action='store_true', 
                           help='관계만 생성 (Phase 2)')
    
    args = parser.parse_args()
    
    importer = JsonToNeo4j(args.uri, args.user, args.password)
    
    if not importer.connect():
        return
    
    try:
        # Placeholder 생성 모드
        if args.create_placeholders:
            if not args.input_dir:
                print("❌ --create-placeholders는 --input-dir과 함께 사용해야 합니다.")
                return
            importer.create_placeholders_from_directory(args.input_dir)
            importer.print_stats()
            return
        
        # 모드 결정
        if args.nodes_only:
            mode = "nodes"
        elif args.relations_only:
            mode = "relations"
        else:
            mode = "all"
        
        if args.input:
            importer.import_file(args.input, mode=mode)
        elif args.input_dir:
            importer.import_directory(args.input_dir, mode=mode)
        else:
            parser.print_help()
            return
        
        importer.print_stats()
    finally:
        importer.close()


if __name__ == "__main__":
    main()
