"""
AI Solution Advisor - Neo4j Client v1.2
AuraDB 연동을 위한 그래프 DB 클라이언트
- FunctionalRole 지원 추가
- 비슷한 솔루션 찾기 기능
"""

from typing import Optional, List, Dict, Any
from dataclasses import dataclass

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None


@dataclass
class DBQueryResult:
    """DB 조회 결과 래퍼"""
    query_type: str
    results: List[Dict[str, Any]]
    summary: str = ""  # LLM에게 전달할 요약
    

class Neo4jClient:
    """Neo4j AuraDB 클라이언트 v1.2"""
    
    def __init__(
        self,
        uri: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None
    ):
        self.uri = uri
        self.username = username
        self.password = password
        self.driver = None
        
        if GraphDatabase and uri and username and password:
            try:
                self.driver = GraphDatabase.driver(
                    uri, 
                    auth=(username, password)
                )
                self.driver.verify_connectivity()
                print(f"[INFO] Neo4j 연결 성공: {uri}")
            except Exception as e:
                print(f"[WARNING] Neo4j 연결 실패: {e}")
                self.driver = None
        else:
            if not GraphDatabase:
                print("[WARNING] neo4j 패키지가 설치되지 않았습니다.")
            else:
                print("[WARNING] Neo4j 연결 정보가 없습니다.")
    
    def is_available(self) -> bool:
        """클라이언트 사용 가능 여부"""
        return self.driver is not None
    
    def close(self):
        """연결 종료"""
        if self.driver:
            self.driver.close()
    
    # ============================================================
    # ⭐ 비슷한 솔루션 찾기 (FunctionalRole 기반) - 신규
    # ============================================================
    
    def get_similar_solutions(self, solution_name: str) -> DBQueryResult:
        """
        특정 솔루션과 같은 FunctionalRole을 가진 솔루션 찾기
        예: "vLLM이랑 비슷한 거 뭐 있어?"
        """
        if not self.is_available():
            return DBQueryResult("similar_solutions", [], "DB 연결 안됨")
        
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
        
        try:
            with self.driver.session() as session:
                result = session.run(query, name=solution_name)
                records = [dict(record) for record in result]
                
                if records:
                    solutions = [r['solution'] for r in records]
                    role = records[0].get('role', '')
                    summary = f"{solution_name}과 비슷한 {role} 솔루션: {', '.join(solutions)}"
                else:
                    summary = f"{solution_name}과 비슷한 솔루션을 찾지 못했습니다."
                
                return DBQueryResult("similar_solutions", records, summary)
        except Exception as e:
            print(f"[ERROR] 비슷한 솔루션 쿼리 실패: {e}")
            return DBQueryResult("similar_solutions", [], str(e))
    
    # ============================================================
    # ⭐ 역할 기반 검색 (FunctionalRole + 필터) - 신규
    # ============================================================
    
    def get_solutions_by_role(
        self, 
        role_name: str, 
        layer_name: Optional[str] = None,
        license_type: Optional[str] = None
    ) -> DBQueryResult:
        """
        FunctionalRole + 옵션 필터로 솔루션 검색
        예: "오픈소스 LLM 추론엔진 보여줘"
        """
        if not self.is_available():
            return DBQueryResult("solutions_by_role", [], "DB 연결 안됨")
        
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
        
        try:
            with self.driver.session() as session:
                result = session.run(query, **params)
                records = [dict(record) for record in result]
                
                filter_desc = role_name
                if license_type:
                    filter_desc = f"{license_type} {filter_desc}"
                if layer_name:
                    filter_desc = f"{layer_name} {filter_desc}"
                
                summary = f"{filter_desc} 솔루션: {len(records)}개"
                return DBQueryResult("solutions_by_role", records, summary)
        except Exception as e:
            print(f"[ERROR] 역할 기반 검색 실패: {e}")
            return DBQueryResult("solutions_by_role", [], str(e))
    
    # ============================================================
    # 스택 추천 쿼리
    # ============================================================
    
    def get_stack_recommendation(self, app_name: str) -> DBQueryResult:
        """
        특정 앱/솔루션의 스택 추천
        COMPLEMENTS 관계를 따라가며 하위 스택 탐색
        """
        if not self.is_available():
            return DBQueryResult("stack_recommendation", [], "DB 연결 안됨")
        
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
        
        try:
            with self.driver.session() as session:
                result = session.run(query, app_name=app_name)
                records = [dict(record) for record in result]
                
                if records:
                    summary = f"{app_name}의 추천 스택: "
                    summary += " → ".join([r['solution'] for r in records])
                else:
                    summary = f"{app_name}에 대한 스택 정보가 없습니다."
                
                return DBQueryResult("stack_recommendation", records, summary)
        except Exception as e:
            print(f"[ERROR] 스택 추천 쿼리 실패: {e}")
            return DBQueryResult("stack_recommendation", [], str(e))
    
    # ============================================================
    # 경쟁 솔루션 조회
    # ============================================================
    
    def get_competitors(self, solution_name: str) -> DBQueryResult:
        """
        경쟁/유사 솔루션 조회 - 여러 방법 시도
        1. COMPETES_WITH 관계
        2. 같은 FunctionalRole (비슷한 기능)
        3. 같은 TechLayer (같은 계층)
        4. 회사명으로 검색 후 같은 레이어
        """
        if not self.is_available():
            return DBQueryResult("competitors", [], "DB 연결 안됨")
        
        all_results = []
        
        # ============================================
        # 1️⃣ COMPETES_WITH 관계로 검색
        # ============================================
        query1 = """
        MATCH (s1:Solution {name: $name})-[r:COMPETES_WITH]-(s2:Solution)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s2)
        RETURN s2.name AS solution,
               s2.description AS description,
               c.name AS vendor,
               s2.license_type AS license,
               'competition' AS match_type
        LIMIT 10
        """
        
        # ============================================
        # 2️⃣ 같은 FunctionalRole로 검색
        # ============================================
        query2 = """
        MATCH (s:Solution)-[:HAS_ROLE]->(r:FunctionalRole)
        WHERE toLower(s.name) CONTAINS toLower($name)
        WITH r
        MATCH (similar:Solution)-[:HAS_ROLE]->(r)
        WHERE NOT toLower(similar.name) CONTAINS toLower($name)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(similar)
        RETURN DISTINCT similar.name AS solution,
               similar.description AS description,
               c.name AS vendor,
               similar.license_type AS license,
               'same_role' AS match_type
        LIMIT 10
        """
        
        # ============================================
        # 3️⃣ 같은 TechLayer로 검색
        # ============================================
        query3 = """
        MATCH (s:Solution)-[:IN_LAYER]->(l:TechLayer)
        WHERE toLower(s.name) CONTAINS toLower($name)
        WITH l
        MATCH (similar:Solution)-[:IN_LAYER]->(l)
        WHERE NOT toLower(similar.name) CONTAINS toLower($name)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(similar)
        RETURN DISTINCT similar.name AS solution,
               similar.description AS description,
               c.name AS vendor,
               similar.license_type AS license,
               'same_layer' AS match_type
        LIMIT 10
        """
        
        # ============================================
        # 4️⃣ 회사명으로 검색 → 같은 레이어 솔루션
        # ============================================
        query4 = """
        MATCH (c:Company)-[:PROVIDES]->(s:Solution)-[:IN_LAYER]->(l:TechLayer)
        WHERE toLower(c.name) CONTAINS toLower($name)
        WITH l, c
        MATCH (similar:Solution)-[:IN_LAYER]->(l)
        WHERE NOT (c)-[:PROVIDES]->(similar)
        OPTIONAL MATCH (c2:Company)-[:PROVIDES]->(similar)
        RETURN DISTINCT similar.name AS solution,
               similar.description AS description,
               c2.name AS vendor,
               similar.license_type AS license,
               'competitor_company' AS match_type
        LIMIT 10
        """
        
        try:
            with self.driver.session() as session:
                # 순차적으로 시도
                for i, query in enumerate([query1, query2, query3, query4], 1):
                    result = session.run(query, name=solution_name)
                    records = [dict(record) for record in result]
                    
                    if records:
                        print(f"[DEBUG] 경쟁사 검색 방법 {i} 성공: {len(records)}개")
                        all_results.extend(records)
                        
                        # 충분하면 중단
                        if len(all_results) >= 5:
                            break
                
                # 중복 제거
                seen = set()
                unique_results = []
                for r in all_results:
                    sol = r.get('solution', '')
                    if sol and sol not in seen:
                        seen.add(sol)
                        unique_results.append(r)
                
                if unique_results:
                    solutions = [r['solution'] for r in unique_results[:5]]
                    summary = f"{solution_name} 관련 솔루션: {', '.join(solutions)}"
                else:
                    summary = f"{solution_name}과 유사한 솔루션 정보 없음"
                
                return DBQueryResult("competitors", unique_results, summary)
                
        except Exception as e:
            print(f"[ERROR] 경쟁 솔루션 쿼리 실패: {e}")
            return DBQueryResult("competitors", [], str(e))
    
    # ============================================================
    # 계층별 솔루션 조회
    # ============================================================
    
    def get_solutions_by_layer(self, layer_name: str) -> DBQueryResult:
        """특정 계층의 솔루션 조회"""
        if not self.is_available():
            return DBQueryResult("solutions_by_layer", [], "DB 연결 안됨")
        
        query = """
        MATCH (s:Solution)-[:IN_LAYER]->(l:TechLayer {name: $layer})
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        RETURN s.name AS solution, 
               s.description AS description,
               s.price_range_monthly AS price,
               s.license_type AS license,
               c.name AS vendor,
               r.name AS role
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, layer=layer_name)
                records = [dict(record) for record in result]
                
                summary = f"{layer_name} 계층 솔루션: {len(records)}개"
                return DBQueryResult("solutions_by_layer", records, summary)
        except Exception as e:
            print(f"[ERROR] 계층별 솔루션 쿼리 실패: {e}")
            return DBQueryResult("solutions_by_layer", [], str(e))
    
    # ============================================================
    # 하드웨어/가격 정보 조회
    # ============================================================
    
    def get_hardware_info(self, hardware_name: str) -> DBQueryResult:
        """하드웨어 정보 조회 (가격 포함)"""
        if not self.is_available():
            return DBQueryResult("hardware_info", [], "DB 연결 안됨")
        
        query = """
        MATCH (s:Solution)-[:IN_LAYER]->(l:TechLayer {name: "Hardware"})
        WHERE toLower(s.name) CONTAINS toLower($keyword)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        RETURN s.name AS solution,
               s.description AS description,
               s.price_range_monthly AS price_monthly,
               s.price_range_annual AS price_annual,
               s.license_type AS license,
               s.features AS features,
               c.name AS vendor,
               r.name AS role
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, keyword=hardware_name)
                records = [dict(record) for record in result]
                
                if records:
                    hw = records[0]
                    price = hw.get('price_monthly') or hw.get('price_annual') or '가격 정보 없음'
                    summary = f"{hw['solution']}: {price}"
                else:
                    summary = f"'{hardware_name}' 하드웨어 정보 없음"
                
                return DBQueryResult("hardware_info", records, summary)
        except Exception as e:
            print(f"[ERROR] 하드웨어 정보 쿼리 실패: {e}")
            return DBQueryResult("hardware_info", [], str(e))
    
    # ============================================================
    # 솔루션 검색
    # ============================================================
    
    def search_solutions(self, keyword: str) -> DBQueryResult:
        """
        키워드로 솔루션 검색 - 다양한 필드에서 검색
        - 솔루션 이름/설명
        - 회사 이름
        - FunctionalRole 이름
        - TechLayer 이름
        """
        if not self.is_available():
            return DBQueryResult("search_solutions", [], "DB 연결 안됨")
        
        print(f"[DEBUG] Neo4j search_solutions: '{keyword}'")
        
        # 여러 필드에서 검색
        query = """
        MATCH (s:Solution)
        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        WHERE toLower(s.name) CONTAINS toLower($keyword) 
           OR toLower(s.description) CONTAINS toLower($keyword)
           OR toLower(c.name) CONTAINS toLower($keyword)
           OR toLower(r.name) CONTAINS toLower($keyword)
           OR toLower(l.name) CONTAINS toLower($keyword)
           OR toLower(l.name_ko) CONTAINS toLower($keyword)
        RETURN DISTINCT s.name AS solution, 
               s.description AS description,
               s.price_range_monthly AS price,
               s.license_type AS license,
               l.name_ko AS layer, 
               c.name AS vendor,
               r.name AS role
        LIMIT 10
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, keyword=keyword)
                records = [dict(record) for record in result]
                
                print(f"[DEBUG] Neo4j 검색 결과: {len(records)}개")
                for r in records[:3]:
                    print(f"[DEBUG]   - {r.get('solution', 'N/A')} ({r.get('vendor', 'N/A')})")
                
                summary = f"'{keyword}' 검색 결과: {len(records)}개"
                return DBQueryResult("search_solutions", records, summary)
        except Exception as e:
            print(f"[ERROR] 솔루션 검색 쿼리 실패: {e}")
            return DBQueryResult("search_solutions", [], str(e))
    
    # ============================================================
    # 단일 솔루션 조회
    # ============================================================
    
    def get_solution_by_name(self, name: str) -> DBQueryResult:
        """솔루션 이름으로 조회"""
        if not self.is_available():
            return DBQueryResult("solution_info", [], "DB 연결 안됨")
        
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
        
        try:
            with self.driver.session() as session:
                result = session.run(query, name=name)
                record = result.single()
                
                if record:
                    data = dict(record)
                    summary = f"{data['name']}: {data['description']}"
                    return DBQueryResult("solution_info", [data], summary)
                else:
                    return DBQueryResult("solution_info", [], f"'{name}' 솔루션을 찾을 수 없습니다.")
        except Exception as e:
            print(f"[ERROR] 솔루션 조회 실패: {e}")
            return DBQueryResult("solution_info", [], str(e))
    
    # ============================================================
    # 통합 쿼리 (Intent Router가 호출)
    # ============================================================
    
    def query(self, query_type: str, params: Dict[str, Any]) -> DBQueryResult:
        """
        통합 쿼리 인터페이스
        
        Args:
            query_type: 쿼리 타입
            params: 쿼리 파라미터
        """
        if query_type == "similar_solutions":
            return self.get_similar_solutions(params.get("solution_name", ""))
        
        elif query_type == "solutions_by_role":
            return self.get_solutions_by_role(
                role_name=params.get("role_name", ""),
                layer_name=params.get("layer_name"),
                license_type=params.get("license_type")
            )
        
        elif query_type == "stack_recommendation":
            return self.get_stack_recommendation(params.get("app_name", ""))
        
        elif query_type == "competitors":
            return self.get_competitors(params.get("solution_name", ""))
        
        elif query_type == "solutions_by_layer":
            return self.get_solutions_by_layer(params.get("layer", ""))
        
        elif query_type == "hardware_info":
            return self.get_hardware_info(params.get("hardware_name", ""))
        
        elif query_type == "search_solutions":
            return self.search_solutions(params.get("keyword", ""))
        
        elif query_type == "solution_info":
            return self.get_solution_by_name(params.get("solution_name", ""))
        
        else:
            return DBQueryResult("unknown", [], f"알 수 없는 쿼리 타입: {query_type}")


# ============================================================
# 팩토리 함수
# ============================================================

def get_neo4j_client(
    uri: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None
) -> Neo4jClient:
    """Neo4j 클라이언트 인스턴스 반환"""
    return Neo4jClient(uri=uri, username=username, password=password)
