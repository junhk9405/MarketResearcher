"""
Neo4j 솔루션 임베딩 생성 및 벡터 인덱스 추가
- 솔루션 description에 임베딩 생성
- 벡터 인덱스 생성
- 하이브리드 검색 지원

사용법:
python add_embeddings.py --create-index    # 벡터 인덱스 생성
python add_embeddings.py --add-embeddings  # 임베딩 추가
python add_embeddings.py --test "GPU"      # 테스트 검색
"""

import os
import argparse
from typing import List, Dict, Optional
from dotenv import load_dotenv
from neo4j import GraphDatabase
import urllib3

# SSL 경고 비활성화
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# .env 로드
load_dotenv()

# 설정
NEO4J_URI = os.getenv("NEO4J_URI", "")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
SSL_VERIFY = os.getenv("SSL_VERIFY", "false").lower() == "true"

# 임베딩 모델 설정
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536


class EmbeddingManager:
    """Neo4j 벡터 임베딩 관리"""
    
    def __init__(self):
        self.driver = None
        self.openai_client = None
    
    def connect_neo4j(self) -> bool:
        """Neo4j 연결"""
        try:
            self.driver = GraphDatabase.driver(
                NEO4J_URI, 
                auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
            )
            self.driver.verify_connectivity()
            print("✅ Neo4j 연결 성공!")
            return True
        except Exception as e:
            print(f"❌ Neo4j 연결 실패: {e}")
            return False
    
    def init_openai(self) -> bool:
        """OpenAI 클라이언트 초기화"""
        try:
            import httpx
            from openai import OpenAI
            
            # SSL 검증 설정
            if not SSL_VERIFY:
                http_client = httpx.Client(verify=False)
                self.openai_client = OpenAI(
                    api_key=OPENAI_API_KEY,
                    http_client=http_client
                )
            else:
                self.openai_client = OpenAI(api_key=OPENAI_API_KEY)
            
            print("✅ OpenAI 클라이언트 초기화 성공!")
            return True
        except Exception as e:
            print(f"❌ OpenAI 초기화 실패: {e}")
            return False
    
    def close(self):
        """연결 종료"""
        if self.driver:
            self.driver.close()
    
    # ========================================
    # 벡터 인덱스 관리
    # ========================================
    
    def create_vector_index(self):
        """벡터 인덱스 생성"""
        print("\n🔧 벡터 인덱스 생성 중...")
        
        with self.driver.session() as session:
            # 기존 인덱스 확인
            result = session.run("SHOW INDEXES WHERE name = 'solution_embedding_index'")
            if result.single():
                print("  ⚠️ 인덱스가 이미 존재합니다.")
                return
            
            # 벡터 인덱스 생성
            query = """
            CREATE VECTOR INDEX solution_embedding_index IF NOT EXISTS
            FOR (s:Solution) ON s.description_embedding
            OPTIONS {
                indexConfig: {
                    `vector.dimensions`: $dimensions,
                    `vector.similarity_function`: 'cosine'
                }
            }
            """
            session.run(query, dimensions=EMBEDDING_DIMENSIONS)
            print(f"  ✅ 벡터 인덱스 생성 완료! (차원: {EMBEDDING_DIMENSIONS})")
    
    def drop_vector_index(self):
        """벡터 인덱스 삭제"""
        with self.driver.session() as session:
            session.run("DROP INDEX solution_embedding_index IF EXISTS")
            print("✅ 벡터 인덱스 삭제 완료!")
    
    # ========================================
    # 임베딩 생성
    # ========================================
    
    def get_embedding(self, text: str) -> List[float]:
        """텍스트의 임베딩 벡터 생성"""
        if not text or text.strip() == "":
            return []
        
        response = self.openai_client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text
        )
        return response.data[0].embedding
    
    def add_embeddings_to_solutions(self, batch_size: int = 10):
        """모든 솔루션에 임베딩 추가"""
        print("\n📦 솔루션 임베딩 추가 중...")
        
        with self.driver.session() as session:
            # 임베딩 없는 솔루션 조회
            result = session.run("""
                MATCH (s:Solution)
                WHERE s.description IS NOT NULL 
                  AND s.description <> ''
                  AND s.description_embedding IS NULL
                  AND (s.is_placeholder IS NULL OR s.is_placeholder = false)
                RETURN s.name AS name, s.description AS description
            """)
            
            solutions = list(result)
            total = len(solutions)
            
            if total == 0:
                print("  ⚠️ 임베딩 추가할 솔루션이 없습니다.")
                return
            
            print(f"  📊 처리할 솔루션: {total}개")
            
            success = 0
            failed = 0
            
            for i, record in enumerate(solutions, 1):
                name = record["name"]
                description = record["description"]
                
                try:
                    # 임베딩 생성
                    embedding = self.get_embedding(description)
                    
                    if embedding:
                        # Neo4j에 저장
                        session.run("""
                            MATCH (s:Solution {name: $name})
                            SET s.description_embedding = $embedding
                        """, name=name, embedding=embedding)
                        
                        success += 1
                        print(f"  [{i}/{total}] ✅ {name}")
                    else:
                        failed += 1
                        print(f"  [{i}/{total}] ⚠️ {name} - 빈 설명")
                        
                except Exception as e:
                    failed += 1
                    print(f"  [{i}/{total}] ❌ {name} - {e}")
            
            print(f"\n📊 완료: 성공 {success}개, 실패 {failed}개")
    
    # ========================================
    # 하이브리드 검색
    # ========================================
    
    def hybrid_search(self, query: str, limit: int = 10) -> List[Dict]:
        """
        하이브리드 검색 (벡터 + 키워드)
        """
        print(f"\n🔍 하이브리드 검색: '{query}'")
        
        # 쿼리 임베딩 생성
        query_embedding = self.get_embedding(query)
        
        with self.driver.session() as session:
            # 1. 벡터 검색
            vector_results = []
            if query_embedding:
                result = session.run("""
                    MATCH (s:Solution)
                    WHERE s.description_embedding IS NOT NULL
                    WITH s, vector.similarity.cosine(s.description_embedding, $embedding) AS score
                    WHERE score > 0.3
                    RETURN s.name AS name, s.description AS description, 
                           s.tech_layer AS layer, s.functional_role AS role,
                           score, 'vector' AS source
                    ORDER BY score DESC
                    LIMIT $limit
                """, embedding=query_embedding, limit=limit)
                vector_results = [dict(r) for r in result]
            
            # 2. 키워드 검색 (이름 + 설명 + 기능)
            keyword_result = session.run("""
                MATCH (s:Solution)
                WHERE toLower(s.name) CONTAINS toLower($keyword)
                   OR toLower(s.description) CONTAINS toLower($keyword)
                   OR ANY(f IN s.features WHERE toLower(f) CONTAINS toLower($keyword))
                RETURN s.name AS name, s.description AS description,
                       s.tech_layer AS layer, s.functional_role AS role,
                       1.0 AS score, 'keyword' AS source
                LIMIT $limit
            """, keyword=query, limit=limit)
            keyword_results = [dict(r) for r in keyword_result]
            
            # 3. 결과 병합 (RRF - Reciprocal Rank Fusion)
            combined = self._merge_results(vector_results, keyword_results)
            
            return combined[:limit]
    
    def _merge_results(self, vector_results: List[Dict], keyword_results: List[Dict]) -> List[Dict]:
        """
        RRF (Reciprocal Rank Fusion)로 결과 병합
        """
        scores = {}
        results = {}
        k = 60  # RRF 상수
        
        # 벡터 검색 결과 점수
        for rank, r in enumerate(vector_results, 1):
            name = r["name"]
            scores[name] = scores.get(name, 0) + 1 / (k + rank)
            results[name] = r
            results[name]["vector_score"] = r["score"]
        
        # 키워드 검색 결과 점수
        for rank, r in enumerate(keyword_results, 1):
            name = r["name"]
            scores[name] = scores.get(name, 0) + 1 / (k + rank)
            if name not in results:
                results[name] = r
            results[name]["keyword_match"] = True
        
        # 최종 점수로 정렬
        sorted_names = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        
        final_results = []
        for name in sorted_names:
            r = results[name]
            r["final_score"] = scores[name]
            final_results.append(r)
        
        return final_results
    
    def test_search(self, query: str):
        """검색 테스트"""
        results = self.hybrid_search(query, limit=10)
        
        print(f"\n📊 검색 결과: {len(results)}건")
        print("=" * 60)
        
        for i, r in enumerate(results, 1):
            name = r.get("name", "")
            layer = r.get("layer", "")
            role = r.get("role", "")
            final_score = r.get("final_score", 0)
            vector_score = r.get("vector_score", "-")
            keyword_match = "✓" if r.get("keyword_match") else "-"
            
            print(f"{i}. {name}")
            print(f"   Layer: {layer} | Role: {role}")
            print(f"   Score: {final_score:.4f} (Vector: {vector_score}, Keyword: {keyword_match})")
            print()


def main():
    parser = argparse.ArgumentParser(description='Neo4j 벡터 임베딩 관리')
    parser.add_argument('--create-index', action='store_true', help='벡터 인덱스 생성')
    parser.add_argument('--drop-index', action='store_true', help='벡터 인덱스 삭제')
    parser.add_argument('--add-embeddings', action='store_true', help='솔루션에 임베딩 추가')
    parser.add_argument('--test', type=str, help='검색 테스트')
    parser.add_argument('--all', action='store_true', help='인덱스 생성 + 임베딩 추가')
    
    args = parser.parse_args()
    
    manager = EmbeddingManager()
    
    # 연결
    if not manager.connect_neo4j():
        return
    
    if args.create_index or args.all:
        manager.create_vector_index()
    
    if args.add_embeddings or args.all:
        if not manager.init_openai():
            manager.close()
            return
        manager.add_embeddings_to_solutions()
    
    if args.drop_index:
        manager.drop_vector_index()
    
    if args.test:
        if not manager.init_openai():
            manager.close()
            return
        manager.test_search(args.test)
    
    if not any([args.create_index, args.drop_index, args.add_embeddings, args.test, args.all]):
        parser.print_help()
    
    manager.close()


if __name__ == "__main__":
    main()