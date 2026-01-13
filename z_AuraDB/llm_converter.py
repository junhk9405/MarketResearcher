"""
Module 2: LLM 텍스트 -> JSON 변환기
AI Solution Advisor

사용법:
1. OPENAI_API_KEY 환경변수 설정 (또는 다른 LLM API)
2. python llm_converter.py --input collected_data/solution_vllm_xxx.json
   또는
   python llm_converter.py --input-dir collected_data/
"""

import os
import json
import argparse
import glob
import urllib3
import httpx
from datetime import datetime
from typing import Optional, Dict, List
from dotenv import load_dotenv

# SSL 경고 비활성화
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# .env 파일 로드
load_dotenv()

# ============================================
# 설정
# ============================================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
SSL_VERIFY = os.getenv("SSL_VERIFY", "false").lower() == "true"  # 기본값: 검증 안함
OUTPUT_DIR = "./converted_data"

# ============================================
# 출력 JSON 스키마
# ============================================

OUTPUT_SCHEMA = {
    "solution": {
        "id": "sol_xxx (소문자)",
        "name": "공식 명칭",
        "description": "한글 설명 1-2문장",
        "features": ["기능1", "기능2", "기능3"],
        "deployment_type": ["On-premise", "Cloud", "SaaS", "Hybrid"],
        "license_type": "오픈소스 | 상용 | 프리미엄",
        "price_range_monthly": "무료 | 가격범위 | 별도문의",
        "target_company_size": ["SMB", "Enterprise"],
        "tech_layer": "Hardware | Infrastructure | Platform | Application",
        "functional_role": "역할명",
        "support_korean": True,
        "has_api": True
    },
    "company": {
        "id": "comp_xxx",
        "name": "기업명",
        "headquarters": "도시, 국가",
        "has_korea_office": True,
        "description": "기업 설명"
    },
    "relationships": {
        "competes_with": [{"name": "경쟁솔루션", "level": "직접경쟁|간접경쟁"}],
        "complements": [{"name": "보완솔루션", "direction": "upstream|downstream|parallel"}]
    }
}

# ============================================
# 변환 프롬프트
# ============================================

CONVERSION_PROMPT = """
다음 솔루션 정보를 JSON 형식으로 변환해줘.

## 기본 컨텍스트 (MAD Landscape 분류)
- 회사/솔루션명: {company_name}
- 기술 대분류: {parent_category}
- 기술 소분류: {sub_category}

## 원본 텍스트:
{raw_text}

## FunctionalRole 선택지 (아래 목록에서 가장 적합한 1개 선택)

| 역할명 | 설명 | 예시 솔루션 |
|--------|------|-------------|
| LLM추론엔진 | LLM 모델 추론/서빙 | vLLM, TGI, Triton |
| LLM학습 | 모델 학습/파인튜닝 | DeepSpeed, Axolotl |
| 벡터DB | 벡터 임베딩 저장/검색 | Pinecone, Milvus, Weaviate |
| 오케스트레이션 | 컨테이너/서비스 관리 | Kubernetes, Docker Swarm |
| 모니터링 | 시스템/앱 관측 | Prometheus, Datadog, Grafana |
| ML플랫폼 | ML 개발/운영 플랫폼 | MLflow, SageMaker, Vertex AI |
| 모델서빙 | ML 모델 배포/서빙 | KServe, Seldon, BentoML |
| 데이터파이프라인 | ETL/데이터 처리 | Airflow, dbt, Fivetran |
| 스트리밍 | 실시간 데이터 처리/메시징 | Kafka, Flink, Pulsar |
| 데이터웨어하우스 | 분석용 데이터 저장소 | Snowflake, BigQuery, Databricks |
| BI분석 | 시각화/비즈니스 분석 | Tableau, Looker, Metabase |
| 에이전트프레임워크 | AI 에이전트 개발 프레임워크 | LangChain, CrewAI, AutoGen |
| 에이전트인프라 | 에이전트 실행/브라우저 자동화 | Browserbase, Playwright |
| 코드AI | 코드 생성/보조 도구 | GitHub Copilot, Cursor, Codeium |
| AI연구 | AI/ML 연구/모델 개발 | OpenAI, Anthropic, DeepMind |
| 데이터레이크 | 대용량 원시 데이터 저장 | Delta Lake, Iceberg, Hudi |
| 그래프DB | 그래프 데이터베이스 | Neo4j, TigerGraph |
| 문서AI | 문서 처리/RAG | Unstructured, LlamaIndex |
| 음성AI | 음성 인식/합성 | ElevenLabs, Whisper |
| 이미지AI | 이미지 생성/처리 | Midjourney, DALL-E, Stable Diffusion |
| 보안 | 보안 솔루션 | Vault, Snyk |
| GPU서버 | AI용 GPU 하드웨어 | NVIDIA DGX, AMD MI300 |
| 컨테이너런타임 | 컨테이너 실행 환경 | Docker, containerd, Podman |
| 운영체제 | 서버 OS | Ubuntu, RHEL, Rocky Linux |

-> 위 목록에서 1개 선택. 없으면 가장 유사한 것 선택 또는 새로 정의.

## 출력 JSON 스키마:
```json
{{
  "solution": {{
    "id": "sol_소문자영문 (예: sol_vllm)",
    "name": "공식 제품명",
    "description": "상세 설명 3~5문장 (무엇이고, 어떤 문제를 해결하며, 핵심 가치)",
    "features": [
      {{"name": "기능명", "detail": "구체적 설명"}},
      {{"name": "기능명", "detail": "구체적 설명"}}
    ],
    "strengths": ["강점1 - 구체적 설명", "강점2 - 구체적 설명"],
    "weaknesses": ["약점1 - 구체적 설명", "약점2 - 구체적 설명"],
    "use_cases": ["적합한 사용 사례1", "적합한 사용 사례2"],
    "deployment_type": ["On-premise", "Cloud", "SaaS", "Hybrid 중 해당하는 것"],
    "license_type": "오픈소스 | 상용 중 하나",
    "pricing": {{
      "has_free_tier": true 또는 false,
      "price_range": "$50~$500/월 또는 별도문의",
      "pricing_model": "사용량 | 시트 | 고정 | 별도문의"
    }},
    "target_company_size": ["Startup", "SMB", "Enterprise"],
    "tech_layer": "Hardware | Infrastructure | Platform | Application 중 하나",
    "functional_role": "위 FunctionalRole 목록에서 1개 선택",
    "mad_category": "MAD 대분류 (위 컨텍스트 그대로)",
    "mad_subcategory": "MAD 소분류 (위 컨텍스트 그대로)",
    "support_korean": true 또는 false,
    "has_api": true 또는 false
  }},
  "company": {{
    "id": "comp_소문자영문",
    "name": "기업명",
    "description": "기업 설명 1문장"
  }},
  "relationships": {{
    "competes_with": [
      {{"name": "경쟁솔루션명", "comparison": "비교 포인트 설명"}}
    ],
    "complements": [
      {{"name": "보완솔루션명", "direction": "upstream|downstream|parallel", "use_case": "연동 용도"}}
    ]
  }}
}}
```

## 변환 규칙:
1. 정보가 없으면 빈 문자열("") 또는 빈 배열([])
2. 불확실한 정보는 "확인필요"로 표시
3. id는 반드시 소문자 영문으로 (공백, 특수문자는 _로)
4. JSON만 출력, 다른 설명 없이
5. **중요: relationships의 name에는 반드시 솔루션 1개만 작성**
   - ❌ 잘못된 예: "Amazon MSK / Google Cloud Kafka"
   - ✅ 올바른 예: 각각 별도 객체로 분리
6. **중요: functional_role은 위 목록에서 가장 적합한 1개만 선택**

## 출력:
"""


class LLMConverter:
    """수집된 텍스트를 JSON으로 변환하는 클래스"""
    
    def __init__(self, api_key: str = None, provider: str = "openai"):
        self.api_key = api_key or OPENAI_API_KEY
        self.provider = provider
        
        if not self.api_key:
            print("⚠️  API 키가 설정되지 않았습니다.")
        
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    def _call_openai(self, prompt: str) -> Optional[str]:
        """OpenAI API 호출"""
        try:
            import openai
            
            # SSL 검증 비활성화 설정
            if not SSL_VERIFY:
                http_client = httpx.Client(verify=False)
                client = openai.OpenAI(api_key=self.api_key, http_client=http_client)
            else:
                client = openai.OpenAI(api_key=self.api_key)
            
            response = client.chat.completions.create(
                model="gpt-5-mini",
                messages=[
                    {"role": "system", "content": "You are a data conversion assistant. Output only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                max_completion_tokens=8000,
                reasoning_effort="low"
            )
            
            return response.choices[0].message.content
        except Exception as e:
            print(f"❌ OpenAI API 호출 실패: {e}")
            return None
    
    def _call_anthropic(self, prompt: str) -> Optional[str]:
        """Anthropic API 호출"""
        try:
            import anthropic
            
            # SSL 검증 비활성화 설정
            if not SSL_VERIFY:
                http_client = httpx.Client(verify=False)
                client = anthropic.Anthropic(api_key=self.api_key, http_client=http_client)
            else:
                client = anthropic.Anthropic(api_key=self.api_key)
            
            response = client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=2000,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            return response.content[0].text
        except Exception as e:
            print(f"❌ Anthropic API 호출 실패: {e}")
            return None
    
    def _extract_json(self, text: str) -> Optional[Dict]:
        """텍스트에서 JSON 추출"""
        if not text:
            return None
        
        # JSON 블록 찾기
        text = text.strip()
        
        # ```json ... ``` 형식 처리
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            text = text[start:end].strip()
        
        # { } 찾기
        if not text.startswith("{"):
            start = text.find("{")
            if start != -1:
                text = text[start:]
        
        if not text.endswith("}"):
            end = text.rfind("}") + 1
            if end > 0:
                text = text[:end]
        
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            print(f"❌ JSON 파싱 실패: {e}")
            print(f"   텍스트: {text[:200]}...")
            return None
    
    def convert_text(self, raw_text: str, solution_name: str = "", 
                     parent_category: str = "", sub_category: str = "") -> Optional[Dict]:
        """텍스트를 JSON으로 변환"""
        print(f"\n🔄 변환 중: {solution_name or '텍스트'}")
        
        prompt = CONVERSION_PROMPT.format(
            raw_text=raw_text,
            company_name=solution_name,
            parent_category=parent_category or "Unknown",
            sub_category=sub_category or "Unknown"
        )
        
        # API 호출
        if self.provider == "openai":
            result = self._call_openai(prompt)
        elif self.provider == "anthropic":
            result = self._call_anthropic(prompt)
        else:
            print(f"❌ 지원하지 않는 provider: {self.provider}")
            return None
        
        # JSON 추출
        parsed = self._extract_json(result)
        
        if parsed:
            print("✅ 변환 성공!")
        
        return parsed
    
    def convert_file(self, input_path: str) -> Optional[Dict]:
        """수집된 JSON 파일을 변환"""
        print(f"\n📂 파일 읽는 중: {input_path}")
        
        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            print(f"  ⏭️ 스킵 (파일 읽기 실패): {e}")
            return None
        
        # 수집 실패한 파일 스킵
        if data.get("status") == "failed":
            print(f"  ⏭️ 스킵 (수집 실패 파일)")
            return None
        
        raw_text = data.get("raw_response", "")
        solution_name = data.get("company_name", data.get("solution_name", ""))
        parent_category = data.get("parent_category", "")
        sub_category = data.get("sub_category", "")
        
        # raw_response 비어있으면 스킵
        if not raw_text or raw_text.strip() == "":
            print(f"  ⏭️ 스킵 (raw_response 비어있음)")
            return None
        
        # 변환
        converted = self.convert_text(raw_text, solution_name, parent_category, sub_category)
        
        if converted:
            # 메타데이터 추가
            converted["_meta"] = {
                "source_file": input_path,
                "converted_at": datetime.now().isoformat(),
                "original_collected_at": data.get("collected_at", "")
            }
            
            # 저장 (파일명 안전하게 변환)
            safe_name = solution_name.lower().replace(' ', '_').replace('/', '_').replace('\\', '_').replace(':', '_')
            output_filename = f"{OUTPUT_DIR}/converted_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(output_filename, 'w', encoding='utf-8') as f:
                json.dump(converted, f, ensure_ascii=False, indent=2)
            
            print(f"  ✅ 저장 완료: {output_filename}")
        
        return converted
    
    def _get_converted_names(self) -> set:
        """이미 변환된 솔루션명 목록 반환"""
        pattern = os.path.join(OUTPUT_DIR, "converted_*.json")
        files = glob.glob(pattern)
        
        names = set()
        for f in files:
            # converted_pinecone_20251229_xxx.json -> pinecone
            basename = os.path.basename(f)
            # "converted_" 제거, 날짜 이후 제거
            parts = basename.replace("converted_", "").split("_")
            # 날짜(8자리 숫자) 이전까지 합침
            name_parts = []
            for p in parts:
                if p.isdigit() and len(p) == 8:
                    break
                name_parts.append(p)
            if name_parts:
                names.add("_".join(name_parts))
        
        return names
    
    def convert_directory(self, input_dir: str, skip_existing: bool = True) -> List[Dict]:
        """디렉토리 내 모든 파일 변환"""
        pattern = os.path.join(input_dir, "mad_*.json")
        files = glob.glob(pattern)
        
        print(f"\n📁 {len(files)}개 파일 발견")
        
        # 이미 변환된 것 확인
        converted_names = set()
        if skip_existing:
            converted_names = self._get_converted_names()
            print(f"   이미 변환된 파일: {len(converted_names)}개")
        
        results = []
        skipped_existing = 0
        skipped_failed = 0
        
        for filepath in files:
            # 파일명에서 솔루션명 추출
            basename = os.path.basename(filepath)
            # mad_pinecone_20251229_xxx.json -> pinecone
            parts = basename.replace("mad_", "").split("_")
            name_parts = []
            for p in parts:
                if p.isdigit() and len(p) == 8:
                    break
                name_parts.append(p)
            solution_key = "_".join(name_parts) if name_parts else ""
            
            # 이미 변환된 것이면 스킵
            if skip_existing and solution_key in converted_names:
                print(f"⏭️ 스킵 (이미 변환됨): {solution_key}")
                skipped_existing += 1
                continue
            
            result = self.convert_file(filepath)
            if result:
                results.append(result)
            else:
                skipped_failed += 1
        
        print(f"\n📊 변환 결과")
        print(f"   성공: {len(results)}개")
        print(f"   이미 변환됨: {skipped_existing}개")
        print(f"   실패/스킵: {skipped_failed}개")
        return results


class ManualConverter:
    """수동 변환용 (API 없이 프롬프트만 생성)"""
    
    @staticmethod
    def generate_prompt(raw_text: str) -> str:
        """변환 프롬프트 생성 (복사해서 Claude/ChatGPT에 붙여넣기용)"""
        prompt = CONVERSION_PROMPT.format(raw_text=raw_text)
        
        print("\n" + "=" * 60)
        print("📝 아래 프롬프트를 Claude/ChatGPT에 복사하세요")
        print("=" * 60)
        print(prompt)
        print("=" * 60)
        
        return prompt
    
    @staticmethod
    def generate_prompt_from_file(filepath: str) -> str:
        """파일에서 프롬프트 생성"""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        raw_text = data.get("raw_response", "")
        return ManualConverter.generate_prompt(raw_text)
    
    @staticmethod
    def save_manual_result(json_text: str, solution_name: str):
        """수동으로 받은 JSON 결과 저장"""
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        try:
            # JSON 파싱 검증
            parsed = json.loads(json_text)
            
            # 메타데이터 추가
            parsed["_meta"] = {
                "converted_at": datetime.now().isoformat(),
                "method": "manual"
            }
            
            # 저장 (파일명 안전하게 변환)
            safe_name = solution_name.lower().replace(' ', '_').replace('/', '_').replace('\\', '_').replace(':', '_')
            output_filename = f"{OUTPUT_DIR}/converted_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(output_filename, 'w', encoding='utf-8') as f:
                json.dump(parsed, f, ensure_ascii=False, indent=2)
            
            print(f"✅ 저장 완료: {output_filename}")
            return parsed
        
        except json.JSONDecodeError as e:
            print(f"❌ JSON 형식이 올바르지 않습니다: {e}")
            return None


def main():
    parser = argparse.ArgumentParser(description='LLM 텍스트 -> JSON 변환기')
    parser.add_argument('--input', '-i', help='변환할 JSON 파일 경로')
    parser.add_argument('--input-dir', '-d', help='변환할 파일들이 있는 디렉토리')
    parser.add_argument('--text', '-t', help='직접 입력할 텍스트')
    parser.add_argument('--provider', choices=['openai', 'anthropic'], default='openai',
                       help='LLM 제공자 선택')
    parser.add_argument('--api-key', help='API 키')
    parser.add_argument('--manual', action='store_true', help='수동 모드 (프롬프트만 생성)')
    parser.add_argument('--save-result', nargs=2, metavar=('JSON', 'NAME'),
                       help='수동 결과 저장: JSON텍스트 솔루션명')
    parser.add_argument('--force', '-f', action='store_true', 
                       help='이미 변환된 파일도 다시 변환')
    
    args = parser.parse_args()
    
    # 수동 모드
    if args.manual:
        if args.input:
            ManualConverter.generate_prompt_from_file(args.input)
        elif args.text:
            ManualConverter.generate_prompt(args.text)
        else:
            print("❌ --input 또는 --text가 필요합니다.")
        return
    
    # 수동 결과 저장
    if args.save_result:
        json_text, solution_name = args.save_result
        ManualConverter.save_manual_result(json_text, solution_name)
        return
    
    # 자동 변환
    converter = LLMConverter(api_key=args.api_key, provider=args.provider)
    
    if args.input:
        converter.convert_file(args.input)
    elif args.input_dir:
        converter.convert_directory(args.input_dir, skip_existing=not args.force)
    elif args.text:
        converter.convert_text(args.text)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()