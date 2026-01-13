"""
AI Solution Advisor - Neo4j Client v2.0
AuraDB 연동을 위한 그래프 DB 클라이언트
- FunctionalRole 지원 추가
- 비슷한 솔루션 찾기 기능
- v1.3: hardware_info 쿼리 개선
- v2.0: 하이브리드 검색 (벡터 + 키워드 + RRF)
"""

import os
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None

# OpenAI 임베딩용
try:
    import httpx
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# 임베딩 설정
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536


@dataclass
class DBQueryResult:
    """DB 조회 결과 래퍼"""
    query_type: str
    results: List[Dict[str, Any]]
    summary: str = ""  # LLM에게 전달할 요약
    

class Neo4jClient:
    """Neo4j AuraDB 클라이언트 v2.0 - 하이브리드 검색 지원"""
    
    def __init__(
        self,
        uri: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        ssl_verify: bool = False
    ):
        self.uri = uri
        self.username = username
        self.password = password
        self.driver = None
        self.openai_client = None
        self.embedding_enabled = False
        
        # Neo4j 연결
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
        
        # OpenAI 임베딩 클라이언트 초기화
        if openai_api_key and OPENAI_AVAILABLE:
            try:
                if not ssl_verify:
                    http_client = httpx.Client(verify=False)
                    self.openai_client = OpenAI(
                        api_key=openai_api_key,
                        http_client=http_client
                    )
                else:
                    self.openai_client = OpenAI(api_key=openai_api_key)
                
                self.embedding_enabled = True
                print(f"[INFO] 하이브리드 검색 활성화 (벡터 + 키워드)")
            except Exception as e:
                print(f"[WARNING] OpenAI 초기화 실패: {e}")
                self.openai_client = None
        else:
            print(f"[INFO] 키워드 검색만 사용 (임베딩 비활성화)")
    
    def is_available(self) -> bool:
        """클라이언트 사용 가능 여부"""
        return self.driver is not None
    
    def close(self):
        """연결 종료"""
        if self.driver:
            self.driver.close()
    
    # ============================================================
    # 🆕 임베딩 및 하이브리드 검색 (v2.0)
    # ============================================================
    
    def get_embedding(self, text: str) -> List[float]:
        """텍스트의 임베딩 벡터 생성"""
        if not self.openai_client or not text or not text.strip():
            return []
        
        try:
            response = self.openai_client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"[WARNING] 임베딩 생성 실패: {e}")
            return []
    
    def hybrid_search(self, query: str = None, keywords: List[str] = None, limit: int = 10) -> DBQueryResult:
        """
        하이브리드 검색 (벡터 + 키워드 + RRF)
        
        Args:
            query: 단일 검색어 (하위 호환성)
            keywords: 복수 키워드 리스트 (우선)
            limit: 결과 개수 제한
        
        1. 벡터 검색: 의미 기반 유사도
        2. 키워드 검색: 정확한 매칭
        3. RRF (Reciprocal Rank Fusion)로 결과 병합
        """
        if not self.is_available():
            return DBQueryResult("hybrid_search", [], "DB 연결 안됨")
        
        # keywords 우선, 없으면 query 사용
        if keywords and isinstance(keywords, list):
            search_keywords = [k.strip() for k in keywords if k and k.strip()]
        elif query:
            search_keywords = [query.strip()]
        else:
            return DBQueryResult("hybrid_search", [], "검색어 없음")
        
        if not search_keywords:
            return DBQueryResult("hybrid_search", [], "검색어 없음")
        
        print(f"[DEBUG] 하이브리드 검색: {search_keywords}")
        
        vector_results = []
        keyword_results = []
        
        # ========================================
        # 1️⃣ 벡터 검색 (각 키워드로 검색 후 합치기)
        # ========================================
        if self.embedding_enabled:
            for kw in search_keywords[:2]:  # 벡터는 최대 2개 키워드
                query_embedding = self.get_embedding(kw)
                
                if query_embedding:
                    try:
                        with self.driver.session() as session:
                            result = session.run("""
                                MATCH (s:Solution)
                                WHERE s.description_embedding IS NOT NULL
                                WITH s, vector.similarity.cosine(s.description_embedding, $embedding) AS score
                                WHERE score > 0.3
                                OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
                                OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
                                OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
                                RETURN s.name AS solution, 
                                       s.description AS description,
                                       s.license_type AS license,
                                       s.price_range_monthly AS price,
                                       l.name_ko AS layer, 
                                       c.name AS vendor,
                                       r.name AS role,
                                       score AS vector_score
                                ORDER BY score DESC
                                LIMIT $limit
                            """, embedding=query_embedding, limit=limit)
                            
                            for r in result:
                                vector_results.append(dict(r))
                            
                    except Exception as e:
                        print(f"[WARNING] 벡터 검색 실패 ({kw}): {e}")
            
            # 중복 제거
            seen = set()
            unique_vector = []
            for r in vector_results:
                sol = r.get('solution')
                if sol and sol not in seen:
                    seen.add(sol)
                    unique_vector.append(r)
            vector_results = unique_vector
            print(f"[DEBUG] 벡터 검색 결과: {len(vector_results)}개")
        
        # ========================================
        # 2️⃣ 키워드 검색 (항상 수행)
        # ========================================
        # 검색어 정제 및 확장
        noise_words = ['사례', '추천', '솔루션', '도입', '구축', '뭐', '있어', '알려줘', '찾아줘']
        
        expanded_keywords = []
        for kw in search_keywords:
            clean_kw = kw
            for noise in noise_words:
                clean_kw = clean_kw.replace(noise, '')
            clean_kw = clean_kw.strip()
            
            if clean_kw and len(clean_kw) >= 2:
                expanded_keywords.append(clean_kw)
        
        # 한/영 변환
        kr_to_en = {
            '엣지': 'edge', '클라우드': 'cloud', '쿠버네티스': 'kubernetes',
            '도커': 'docker', '벡터': 'vector', '추론': 'inference',
            '학습': 'training', '모니터링': 'monitoring', '비전': 'vision',
            '챗봇': 'chatbot', '검색': 'search', '서버': 'server',
            '인프라': 'infrastructure'
        }
        
        final_keywords = []
        for kw in expanded_keywords:
            final_keywords.append(kw)
            if kw in kr_to_en:
                final_keywords.append(kr_to_en[kw])
        
        if not final_keywords:
            final_keywords = search_keywords
        
        print(f"[DEBUG] 키워드 검색: {final_keywords[:5]}")
        
        try:
            with self.driver.session() as session:
                seen = set()
                for kw in final_keywords[:5]:  # 최대 5개 키워드로 검색
                    result = session.run("""
                        MATCH (s:Solution)
                        WHERE toLower(s.name) CONTAINS toLower($keyword)
                           OR toLower(s.description) CONTAINS toLower($keyword)
                        WITH s
                        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
                        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
                        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
                        RETURN DISTINCT s.name AS solution, 
                               s.description AS description,
                               s.license_type AS license,
                               s.price_range_monthly AS price,
                               l.name_ko AS layer, 
                               c.name AS vendor,
                               r.name AS role
                        LIMIT 5
                    """, keyword=kw)
                    
                    for r in result:
                        sol = r.get('solution')
                        if sol and sol not in seen:
                            seen.add(sol)
                            keyword_results.append(dict(r))
                
                print(f"[DEBUG] 키워드 검색 결과: {len(keyword_results)}개")
                
        except Exception as e:
            print(f"[WARNING] 키워드 검색 실패: {e}")
        
        # ========================================
        # 3️⃣ 관계 기반 검색 (Hardware, 비슷한 솔루션 등)
        # ========================================
        relation_results = []
        try:
            with self.driver.session() as session:
                for kw in search_keywords[:3]:
                    # Hardware와 연결된 Solution 검색
                    hw_result = session.run("""
                        MATCH (h:Hardware)
                        WHERE toLower(h.name) CONTAINS toLower($keyword)
                           OR toLower(h.model) CONTAINS toLower($keyword)
                        MATCH (s:Solution)-[:COMPATIBLE_WITH]->(h)
                        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
                        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
                        RETURN DISTINCT s.name AS solution,
                               s.description AS description,
                               s.license_type AS license,
                               s.price_range_monthly AS price,
                               l.name_ko AS layer,
                               c.name AS vendor,
                               h.name AS matched_hardware
                        LIMIT 5
                    """, keyword=kw)
                    
                    for r in hw_result:
                        d = dict(r)
                        d["relation_type"] = "COMPATIBLE_WITH"
                        relation_results.append(d)
                    
                    # 비슷한 솔루션 / 경쟁 솔루션 검색
                    similar_result = session.run("""
                        MATCH (s1:Solution)
                        WHERE toLower(s1.name) CONTAINS toLower($keyword)
                        MATCH (s1)-[:SIMILAR_TO|COMPETES_WITH]-(s2:Solution)
                        OPTIONAL MATCH (s2)-[:IN_LAYER]->(l:TechLayer)
                        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s2)
                        RETURN DISTINCT s2.name AS solution,
                               s2.description AS description,
                               s2.license_type AS license,
                               s2.price_range_monthly AS price,
                               l.name_ko AS layer,
                               c.name AS vendor,
                               s1.name AS related_to
                        LIMIT 5
                    """, keyword=kw)
                    
                    for r in similar_result:
                        d = dict(r)
                        d["relation_type"] = "SIMILAR/COMPETE"
                        relation_results.append(d)
            
            if relation_results:
                # 중복 제거
                seen = set()
                unique_relation = []
                for r in relation_results:
                    sol = r.get('solution')
                    if sol and sol not in seen:
                        seen.add(sol)
                        unique_relation.append(r)
                relation_results = unique_relation
                print(f"[DEBUG] 관계 검색 결과: {len(relation_results)}개")
                
        except Exception as e:
            print(f"[WARNING] 관계 검색 실패: {e}")
        
        # ========================================
        # 4️⃣ RRF (Reciprocal Rank Fusion)로 병합
        # ========================================
        combined = self._merge_with_rrf(vector_results, keyword_results, relation_results)
        
        query_str = ", ".join(search_keywords)
        
        if not combined:
            return DBQueryResult("hybrid_search", [], f"'{query_str}' 검색 결과 없음")
        
        # 결과 로깅
        for r in combined[:3]:
            print(f"[DEBUG]   - {r.get('solution', 'N/A')} (score: {r.get('final_score', 0):.3f})")
        
        return DBQueryResult(
            "hybrid_search", 
            combined[:limit],
            f"'{query_str}' 검색 결과: {len(combined)}개"
        )
    
    def _merge_with_rrf(
        self, 
        vector_results: List[Dict], 
        keyword_results: List[Dict],
        relation_results: List[Dict] = None,
        k: int = 60
    ) -> List[Dict]:
        """
        RRF (Reciprocal Rank Fusion)로 결과 병합
        
        score = Σ 1/(k + rank)
        k=60은 RRF 표준 상수
        """
        if relation_results is None:
            relation_results = []
            
        scores = {}
        results = {}
        
        # 벡터 검색 결과 점수
        for rank, r in enumerate(vector_results, 1):
            name = r.get("solution", "")
            if not name:
                continue
            scores[name] = scores.get(name, 0) + 1 / (k + rank)
            results[name] = r
            results[name]["search_type"] = "vector"
        
        # 키워드 검색 결과 점수
        for rank, r in enumerate(keyword_results, 1):
            name = r.get("solution", "")
            if not name:
                continue
            scores[name] = scores.get(name, 0) + 1 / (k + rank)
            if name not in results:
                results[name] = r
                results[name]["search_type"] = "keyword"
            else:
                results[name]["search_type"] = "hybrid"  # 둘 다 매칭됨
        
        # 🆕 관계 검색 결과 점수 (관계 기반은 보너스!)
        for rank, r in enumerate(relation_results, 1):
            name = r.get("solution", "")
            if not name:
                continue
            # 관계 기반은 1.5배 가중치 (더 신뢰할 수 있음)
            scores[name] = scores.get(name, 0) + 1.5 / (k + rank)
            if name not in results:
                results[name] = r
                results[name]["search_type"] = "relation"
            else:
                results[name]["search_type"] = results[name].get("search_type", "") + "+relation"
        
        # 최종 점수로 정렬
        sorted_names = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        
        final_results = []
        for name in sorted_names:
            r = results[name]
            r["final_score"] = scores[name]
            final_results.append(r)
        
        return final_results
    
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
        """하드웨어/인프라 정보 조회 (가격 포함)
        
        v1.3: 레이어 제한 제거 + description 검색 추가
        - Hardware 레이어만이 아닌 모든 레이어에서 검색
        - 이름과 설명 모두에서 키워드 검색
        """
        if not self.is_available():
            return DBQueryResult("hardware_info", [], "DB 연결 안됨")
        
        # v1.3: 레이어 제한 제거, description도 검색
        query = """
        MATCH (s:Solution)
        WHERE toLower(s.name) CONTAINS toLower($keyword)
           OR toLower(s.description) CONTAINS toLower($keyword)
        OPTIONAL MATCH (s)-[:IN_LAYER]->(l:TechLayer)
        OPTIONAL MATCH (c:Company)-[:PROVIDES]->(s)
        OPTIONAL MATCH (s)-[:HAS_ROLE]->(r:FunctionalRole)
        RETURN s.name AS solution,
               s.description AS description,
               s.price_range_monthly AS price_monthly,
               s.price_range_annual AS price_annual,
               s.license_type AS license,
               s.features AS features,
               l.name AS tech_layer,
               c.name AS vendor,
               r.name AS role
        LIMIT 10
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, keyword=hardware_name)
                records = [dict(record) for record in result]
                
                if records:
                    hw = records[0]
                    price = hw.get('price_monthly') or hw.get('price_annual') or '가격 정보 없음'
                    layer = hw.get('tech_layer') or '레이어 정보 없음'
                    summary = f"{hw['solution']} ({layer}): {price}"
                else:
                    summary = f"'{hardware_name}' 관련 솔루션 없음"
                
                return DBQueryResult("hardware_info", records, summary)
        except Exception as e:
            print(f"[ERROR] 하드웨어 정보 쿼리 실패: {e}")
            return DBQueryResult("hardware_info", [], str(e))
    
    # ============================================================
    # 솔루션 검색
    # ============================================================
    
    def search_solutions(self, keyword: str = None, keywords: List[str] = None) -> DBQueryResult:
        """
        키워드로 솔루션 검색 (v2.1: 복수 키워드 지원)
        
        Args:
            keyword: 단일 키워드 (하위 호환성)
            keywords: 복수 키워드 리스트 (우선)
        """
        # hybrid_search로 위임
        if keywords:
            result = self.hybrid_search(keywords=keywords)
        else:
            result = self.hybrid_search(query=keyword)
        
        # query_type만 변경해서 반환
        return DBQueryResult(
            "search_solutions",
            result.results,
            result.summary
        )
    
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
        keywords = params.get("keywords", [])
        
        # ============================================
        # 🎯 단순화: 대부분 search_solutions로 처리!
        # ============================================
        
        # 1️⃣ search_solutions (기본!)
        if query_type == "search_solutions":
            keyword = params.get("keyword", "")
            if keywords:
                return self.search_solutions(keywords=keywords)
            else:
                return self.search_solutions(keyword=keyword)
        
        # 2️⃣ solution_info (특정 솔루션 상세)
        elif query_type == "solution_info":
            return self.get_solution_by_name(params.get("solution_name", ""))
        
        # 3️⃣ hardware_info (하드웨어 가격/스펙)
        elif query_type == "hardware_info":
            return self.get_hardware_info(params.get("hardware_name", ""))
        
        # ============================================
        # 🔄 나머지는 모두 search_solutions로 폴백!
        # ============================================
        elif query_type in ["similar_solutions", "competitors", "solutions_by_role", 
                           "solutions_by_layer", "stack_recommendation"]:
            # keywords 있으면 그걸로 검색
            if keywords:
                print(f"[DEBUG] {query_type} → search_solutions 폴백 (keywords: {keywords})")
                return self.search_solutions(keywords=keywords)
            
            # solution_name이나 다른 파라미터를 키워드로 변환
            solution_name = params.get("solution_name", "")
            role_name = params.get("role_name", "")
            app_name = params.get("app_name", "")
            layer = params.get("layer", "")
            
            fallback_keyword = solution_name or role_name or app_name or layer
            if fallback_keyword:
                # "vs", "비교" 등 제거하고 키워드로 분리
                clean_keywords = [w.strip() for w in fallback_keyword.replace("vs", " ").replace("VS", " ").split() 
                                 if w.strip() and len(w.strip()) >= 2]
                if clean_keywords:
                    print(f"[DEBUG] {query_type} → search_solutions 폴백 (keywords: {clean_keywords})")
                    return self.search_solutions(keywords=clean_keywords)
            
            return DBQueryResult(query_type, [], "검색 파라미터 없음")
        
        else:
            # 알 수 없는 타입도 search_solutions 시도
            if keywords:
                print(f"[DEBUG] unknown({query_type}) → search_solutions 폴백")
                return self.search_solutions(keywords=keywords)
            return DBQueryResult("unknown", [], f"알 수 없는 쿼리 타입: {query_type}")


# ============================================================
# 팩토리 함수
# ============================================================

def get_neo4j_client(
    uri: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    openai_api_key: Optional[str] = None,
    ssl_verify: bool = False
) -> Neo4jClient:
    """Neo4j 클라이언트 인스턴스 반환 (하이브리드 검색 지원)"""
    return Neo4jClient(
        uri=uri, 
        username=username, 
        password=password,
        openai_api_key=openai_api_key,
        ssl_verify=ssl_verify
    )