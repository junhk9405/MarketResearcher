"""
AI Solution Advisor - Perplexity Client
웹 검색 기반 답변을 위한 Perplexity API 클라이언트
"""

import json
import httpx
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


@dataclass
class PerplexityResponse:
    """Perplexity 응답 래퍼"""
    content: str
    citations: List[str] = None  # 출처 URL들
    model: str = ""
    usage: Optional[Dict] = None
    
    def __post_init__(self):
        if self.citations is None:
            self.citations = []


class PerplexityClient:
    """Perplexity API 클라이언트 (OpenAI 호환)"""
    
    # 사용 가능한 모델들
    MODELS = {
        "sonar": "llama-3.1-sonar-small-128k-online",      # 빠름, 저렴
        "sonar-medium": "llama-3.1-sonar-large-128k-online",  # 균형
        "sonar-huge": "llama-3.1-sonar-huge-128k-online",     # 고품질
    }
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "sonar",
        verify_ssl: bool = False
    ):
        """
        Perplexity 클라이언트 초기화
        
        Args:
            api_key: Perplexity API 키
            model: 모델명 (sonar, sonar-medium, sonar-huge)
            verify_ssl: SSL 검증 여부
        """
        self.api_key = api_key
        self.model = self.MODELS.get(model, model)  # 별칭 또는 직접 모델명
        self.verify_ssl = verify_ssl
        
        self.client = None
        if self.api_key and OpenAI:
            try:
                if not verify_ssl:
                    http_client = httpx.Client(
                        verify=False,
                        timeout=httpx.Timeout(60.0, connect=10.0)
                    )
                    self.client = OpenAI(
                        api_key=self.api_key,
                        base_url="https://api.perplexity.ai",
                        http_client=http_client
                    )
                else:
                    self.client = OpenAI(
                        api_key=self.api_key,
                        base_url="https://api.perplexity.ai"
                    )
                print(f"[INFO] Perplexity 클라이언트 초기화 완료 (모델: {self.model})")
            except Exception as e:
                print(f"[WARNING] Perplexity 클라이언트 초기화 실패: {e}")
                self.client = None
    
    def is_available(self) -> bool:
        """클라이언트 사용 가능 여부"""
        return self.client is not None
    
    def search(
        self,
        query: str,
        system_prompt: Optional[str] = None,
        context: Optional[str] = None
    ) -> PerplexityResponse:
        """
        웹 검색 기반 답변 생성
        
        Args:
            query: 검색 쿼리
            system_prompt: 시스템 프롬프트 (선택)
            context: 추가 맥락 (선택)
            
        Returns:
            PerplexityResponse 객체
        """
        if not self.is_available():
            raise RuntimeError("Perplexity 클라이언트가 초기화되지 않았습니다.")
        
        # 메시지 구성
        messages = []
        
        # 시스템 프롬프트
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        else:
            messages.append({
                "role": "system", 
                "content": "당신은 IT/AI 솔루션 전문가입니다. 한국어로 답변하세요. 정확한 정보를 제공하고, 출처가 있다면 함께 언급하세요."
            })
        
        # 맥락이 있으면 추가
        if context:
            query = f"{context}\n\n질문: {query}"
        
        messages.append({"role": "user", "content": query})
        
        print(f"[DEBUG] Perplexity 검색: {query[:100]}...")
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages
            )
            
            content = response.choices[0].message.content or ""
            
            # 출처 추출 (Perplexity는 citations를 별도로 제공하기도 함)
            citations = []
            if hasattr(response, 'citations'):
                citations = response.citations
            
            return PerplexityResponse(
                content=content,
                citations=citations,
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                } if response.usage else None
            )
            
        except Exception as e:
            print(f"[ERROR] Perplexity 검색 실패: {e}")
            raise
    
    def search_for_advisor(
        self,
        query: str,
        conversation_context: str = ""
    ) -> PerplexityResponse:
        """
        AI Solution Advisor 전용 검색
        
        Args:
            query: 검색 쿼리
            conversation_context: 대화 맥락
            
        Returns:
            PerplexityResponse 객체
        """
        system_prompt = """당신은 IT/AI 솔루션 컨설턴트입니다.

## 역할
- B2B IT/AI 솔루션에 대한 전문적인 정보 제공
- 한국 시장 중심의 정보 우선 제공
- 실제 기업 사례, 가격 정보, 도입 가이드 등 실용적 정보 제공

## 응답 형식
- 한국어로 답변
- 핵심 정보를 먼저, 부가 정보는 나중에
- 가능하면 구체적인 기업명, 제품명 언급
- 출처가 있으면 간략히 언급

## 주의사항
- 추측보다 확인된 정보 우선
- 최신 정보 기준으로 답변
- 너무 길지 않게 핵심 위주로
"""
        
        # 대화 맥락이 있으면 추가
        context = None
        if conversation_context:
            context = f"[현재 대화 맥락]\n{conversation_context}"
        
        return self.search(query, system_prompt=system_prompt, context=context)


# ============================================================
# 팩토리 함수
# ============================================================

def get_perplexity_client(
    api_key: Optional[str] = None,
    model: str = "sonar"
) -> PerplexityClient:
    """Perplexity 클라이언트 인스턴스 반환"""
    return PerplexityClient(api_key=api_key, model=model)
