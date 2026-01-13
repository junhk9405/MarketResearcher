"""
Neo4j AuraDB 연동 - AI Solution Advisor
v1.2: FunctionalRole 지원 추가

실행 방법:
1. pip install neo4j
2. python neo4j_solution_advisor.py
"""

from neo4j import GraphDatabase
from typing import List, Dict, Optional

# ============================================
# 🔐 연결 정보
# ============================================
import os

URI = os.getenv("NEO4J_URI", "")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "")


class SolutionAdvisorDB:
    """AI Solution Advisor용 Neo4j 데이터베이스 클래스"""
    
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
    
    def close(self):
        self.driver.close()
    
    def verify_connection(self) -> bool:
        """연결 확인"""
        try:
            self.driver.verify_connectivity()
            return True
        except Exception as e:
            print(f"연결 실패: {e}")
            return False
    
    # ============================================
    # 기본 조회
    # ============================================
    
    def get_node_counts(self) -> List[Dict]:
        """노드 타입별 개수 조회"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (n)
                RETURN labels(n)[0] AS type, count(*) AS count
                ORDER BY count DESC
            """)
            return [dict(record) for record in result]
    
    def get_solution_by_name(self, name: str) -> Optional[Dict]:
        """솔루션 이름으로 조회"""
        query = """
        MATCH (s:Solution {name: $name})
        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        RETURN s.name AS name,
               s.description AS description,
               s.license_type AS license,
               s.price_range_monthly AS price,
               s.features AS features,
               l.name_ko AS layer,
               r.name AS role,
               c.name AS vendor
        """
        with self.driver.session() as session:
            result = session.run(query, name=name)
            record = result.single()
            return dict(record) if record else None
    
    # ============================================
    # ⭐ 비슷한 솔루션 찾기 (FunctionalRole 기반)
    # ============================================
    
    def get_similar_solutions(self, solution_name: str) -> List[Dict]:
        """
        특정 솔루션과 같은 FunctionalRole을 가진 솔루션 찾기
        예: "vLLM이랑 비슷한 거 뭐 있어?"
        """
        query = """
        MATCH (s:Solution {name: $name})-[:HAS_ROLE]->(r:FunctionalRole)
        MATCH (similar:Solution)-[:HAS_ROLE]->(r)
        WHERE similar.name <> $name
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(similar)
        OPTIONAL MATCH (similar)-[:IN_LAYER]->(l:TechLayer)
        RETURN similar.name AS solution,
               similar.description AS description,
               similar.license_type AS license,
               similar.price_range_monthly AS price,
               c.name AS vendor,
               l.name_ko AS layer,
               r.name AS role
        """
        with self.driver.session() as session:
            result = session.run(query, name=solution_name)
            return [dict(record) for record in result]
    
    def get_solutions_by_role(self, role_name: str, layer_name: str = None, license_type: str = None) -> List[Dict]:
        """
        FunctionalRole + 옵션 필터로 솔루션 검색
        예: "오픈소스 LLM 추론엔진 보여줘"
        """
        # 기본 쿼리
        query = """
        MATCH (s:Solution)-[:HAS_ROLE]->(r:FunctionalRole {name: $role})
        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        """
        
        # 필터 조건 추가
        where_clauses = []
        params = {"role": role_name}
        
        if layer_name:
            where_clauses.append("l.name = $layer")
            params["layer"] = layer_name
        
        if license_type:
            where_clauses.append("s.license_type = $license")
            params["license"] = license_type
        
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        
        query += """
        RETURN s.name AS solution,
               s.description AS description,
               s.license_type AS license,
               s.price_range_monthly AS price,
               c.name AS vendor,
               l.name_ko AS layer
        """
        
        with self.driver.session() as session:
            result = session.run(query, **params)
            return [dict(record) for record in result]
    
    # ============================================
    # 스택 추천
    # ============================================
    
    def get_stack_recommendation(self, app_name: str) -> List[Dict]:
        """
        특정 앱의 스택 추천 (COMPLEMENTS 관계 탐색)
        예: "vLLM 쓰려면 뭐가 필요해?"
        """
        query = """
        MATCH path = (app:Solution {name: $app_name})-[:COMPLEMENTS*1..3]->(lower:Solution)
        MATCH (lower)-[:IN_LAYER]->(layer:TechLayer)
        OPTIONAL MATCH (comp:Company)-[:PROVIDES]->(lower)
        OPTIONAL MATCH (lower)-[:HAS_ROLE]->(role:FunctionalRole)
        RETURN app.name AS application,
               lower.name AS solution,
               lower.description AS description,
               layer.name_ko AS layer,
               layer.order AS layer_order,
               comp.name AS vendor,
               lower.price_range_monthly AS price,
               lower.license_type AS license,
               role.name AS role
        ORDER BY layer.order DESC
        """
        with self.driver.session() as session:
            result = session.run(query, app_name=app_name)
            return [dict(record) for record in result]
    
    # ============================================
    # 계층별 솔루션
    # ============================================
    
    def get_solutions_by_layer(self, layer_name: str) -> List[Dict]:
        """특정 계층의 솔루션 조회"""
        query = """
        MATCH (s:Solution)-[:IN_LAYER]->(l:TechLayer {name: $layer})
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        RETURN s.name AS solution,
               s.description AS description,
               s.price_range_monthly AS price,
               s.license_type AS license,
               s.features AS features,
               c.name AS vendor,
               r.name AS role
        """
        with self.driver.session() as session:
            result = session.run(query, layer=layer_name)
            return [dict(record) for record in result]
    
    # ============================================
    # 경쟁 솔루션
    # ============================================
    
    def get_competing_solutions(self, solution_name: str = None) -> List[Dict]:
        """경쟁 솔루션 조회"""
        if solution_name:
            query = """
            MATCH (s1:Solution {name: $name})-[r:COMPETES_WITH]-(s2:Solution)
            RETURN s1.name AS solution1, 
                   s2.name AS solution2, 
                   r.competition_level AS level,
                   r.comparison_note AS note,
                   s1.license_type AS license1,
                   s2.license_type AS license2
            """
            params = {"name": solution_name}
        else:
            query = """
            MATCH (s1:Solution)-[r:COMPETES_WITH]-(s2:Solution)
            RETURN s1.name AS solution1, 
                   s2.name AS solution2, 
                   r.competition_level AS level,
                   r.comparison_note AS note
            """
            params = {}
        
        with self.driver.session() as session:
            result = session.run(query, **params)
            return [dict(record) for record in result]
    
    # ============================================
    # 키워드 검색
    # ============================================
    
    def search_solutions(self, keyword: str) -> List[Dict]:
        """키워드로 솔루션 검색"""
        query = """
        MATCH (s:Solution)
        WHERE s.name CONTAINS $keyword 
           OR s.description CONTAINS $keyword
           OR any(f IN s.features WHERE f CONTAINS $keyword)
        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        RETURN s.name AS solution,
               s.description AS description,
               s.license_type AS license,
               l.name_ko AS layer,
               c.name AS vendor,
               r.name AS role
        """
        with self.driver.session() as session:
            result = session.run(query, keyword=keyword)
            return [dict(record) for record in result]
    
    # ============================================
    # FunctionalRole 조회
    # ============================================
    
    def get_all_roles(self) -> List[Dict]:
        """모든 FunctionalRole 조회"""
        query = """
        MATCH (r:FunctionalRole)
        OPTIONAL MATCH (s:Solution)-[:HAS_ROLE]->(r)
        RETURN r.name AS role,
               r.description AS description,
               count(s) AS solution_count
        ORDER BY solution_count DESC
        """
        with self.driver.session() as session:
            result = session.run(query)
            return [dict(record) for record in result]


# ============================================
# 테스트 실행
# ============================================

def run_tests():
    """테스트 실행"""
    print("=" * 60)
    print("🚀 Neo4j 연결 테스트 (v1.2 - FunctionalRole 지원)")
    print("=" * 60)
    
    db = SolutionAdvisorDB(URI, USERNAME, PASSWORD)
    
    # 1. 연결 테스트
    print("\n[1] 연결 테스트...")
    if db.verify_connection():
        print("✅ 연결 성공!")
    else:
        print("❌ 연결 실패!")
        return
    
    # 2. 노드 개수 조회
    print("\n[2] 노드 타입별 개수:")
    counts = db.get_node_counts()
    for item in counts:
        print(f"    - {item['type']}: {item['count']}개")
    
    # 3. FunctionalRole 목록
    print("\n[3] FunctionalRole 목록:")
    roles = db.get_all_roles()
    for role in roles:
        print(f"    - {role['role']}: {role['solution_count']}개 솔루션")
    
    # 4. ⭐ 비슷한 솔루션 찾기 테스트
    print("\n[4] 'vLLM'과 비슷한 솔루션:")
    similar = db.get_similar_solutions("vLLM")
    if similar:
        for item in similar:
            print(f"    • {item['solution']} ({item['vendor'] or 'N/A'})")
            print(f"      라이선스: {item['license']}, 가격: {item['price']}")
    else:
        print("    (결과 없음 - Cypher 쿼리 실행 필요)")
    
    # 5. 역할 기반 검색
    print("\n[5] 'LLM추론엔진' 역할 솔루션:")
    by_role = db.get_solutions_by_role("LLM추론엔진")
    for sol in by_role:
        print(f"    • {sol['solution']} - {sol['license']} ({sol['vendor'] or 'N/A'})")
    
    # 6. 오픈소스만 필터링
    print("\n[6] '오픈소스' LLM추론엔진:")
    opensource = db.get_solutions_by_role("LLM추론엔진", license_type="오픈소스")
    for sol in opensource:
        print(f"    • {sol['solution']} ({sol['vendor'] or 'N/A'})")
    
    # 7. 스택 추천
    print("\n[7] 'vLLM' 스택 추천:")
    stack = db.get_stack_recommendation("vLLM")
    if stack:
        for item in stack:
            print(f"    [{item['layer']}] {item['solution']} - {item['vendor'] or 'N/A'}")
            print(f"        └ {item['description']}")
    else:
        print("    (결과 없음)")
    
    # 8. 경쟁 솔루션
    print("\n[8] 'vLLM' 경쟁 솔루션:")
    competitions = db.get_competing_solutions("vLLM")
    for comp in competitions:
        print(f"    ⚔️  {comp['solution1']} vs {comp['solution2']}")
        print(f"       {comp['level']}: {comp.get('note', '')}")
    
    db.close()
    
    print("\n" + "=" * 60)
    print("✅ 모든 테스트 완료!")
    print("=" * 60)


if __name__ == "__main__":
    run_tests()
