"""
AI Solution Advisor - LLM Client
OpenAI SDK 기반 LLM 클라이언트 (SSL 우회 지원)
"""

import json
import ssl
import httpx
from typing import Optional, List, Dict, Any, Union
from dataclasses import dataclass

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

from config import settings


# ============================================================
# 응답 데이터 클래스
# ============================================================

@dataclass
class LLMResponse:
    """LLM 응답 래퍼"""
    content: str
    raw_response: Any = None
    usage: Optional[Dict] = None
    model: str = ""
    
    def to_json(self) -> Optional[Dict]:
        """JSON 파싱 시도"""
        try:
            # 코드 블록 제거
            text = self.content.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            return json.loads(text.strip())
        except json.JSONDecodeError:
            return None


# ============================================================
# LLM 클라이언트
# ============================================================

class LLMClient:
    """OpenAI SDK 기반 LLM 클라이언트 (SSL 우회 지원)"""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        reasoning_effort: Optional[str] = None,  # 신규: low/medium/high
        verify_ssl: bool = False  # 기본값: SSL 검증 비활성화 (사내망 대응)
    ):
        """
        LLM 클라이언트 초기화
        
        Args:
            api_key: OpenAI API 키 (없으면 settings에서 로드)
            model: 모델명 (없으면 settings에서 로드)
            temperature: 온도 (없으면 settings에서 로드)
            max_tokens: 최대 토큰 (없으면 settings에서 로드)
            reasoning_effort: 추론 노력 수준 (low/medium/high, GPT-5 계열용)
            verify_ssl: SSL 인증서 검증 여부 (사내망은 False)
        """
        self.api_key = api_key or settings.llm.openai_api_key
        self.model = model or settings.llm.openai_model
        self.temperature = temperature if temperature is not None else settings.llm.openai_temperature
        self.max_tokens = max_tokens or settings.llm.openai_max_tokens
        self.reasoning_effort = reasoning_effort or settings.llm.openai_reasoning_effort
        self.verify_ssl = verify_ssl
        
        self.client = None
        if self.api_key and OpenAI:
            try:
                if not verify_ssl:
                    # SSL 검증 비활성화 (사내망 프록시 대응)
                    http_client = httpx.Client(
                        verify=False,
                        timeout=httpx.Timeout(60.0, connect=10.0)
                    )
                    self.client = OpenAI(
                        api_key=self.api_key,
                        http_client=http_client
                    )
                else:
                    self.client = OpenAI(api_key=self.api_key)
            except Exception as e:
                print(f"[WARNING] OpenAI 클라이언트 초기화 실패: {e}")
                self.client = None
    
    def is_available(self) -> bool:
        """클라이언트 사용 가능 여부"""
        return self.client is not None
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        reasoning_effort: Optional[str] = None,  # 신규
        response_format: Optional[Dict] = None,
        tools: Optional[List[Dict]] = None
    ) -> LLMResponse:
        """
        Chat Completion 호출 (GPT-5 모델 호환)
        """
        if not self.is_available():
            raise RuntimeError("LLM 클라이언트가 초기화되지 않았습니다.")
        
        # GPT-5/O1/O3 모델 확인 (temperature, max_tokens 미지원)
        is_reasoning_model = any(x in self.model.lower() for x in ["gpt-5", "o1-", "o3-", "o4-"])
        
        print(f"[DEBUG] 모델: {self.model}, reasoning_model: {is_reasoning_model}")
        
        # 기본 파라미터
        params = {
            "model": self.model,
            "messages": messages,
        }
        
        # reasoning 모델이 아닐 때만 temperature/max_tokens 추가
        if not is_reasoning_model:
            if temperature is not None:
                params["temperature"] = temperature
            elif self.temperature is not None:
                params["temperature"] = self.temperature
            
            if max_tokens:
                params["max_tokens"] = max_tokens
            elif self.max_tokens:
                params["max_tokens"] = self.max_tokens
        else:
            # GPT-5는 max_completion_tokens 사용
            if max_tokens:
                params["max_completion_tokens"] = max_tokens
            
            # reasoning_effort 추가 (GPT-5 계열)
            effort = reasoning_effort or self.reasoning_effort
            if effort:
                params["reasoning_effort"] = effort
                print(f"[DEBUG] reasoning_effort: {effort}")
        
        # response_format (JSON 응답)
        if response_format:
            params["response_format"] = response_format
        
        # 도구 호출
        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"
        
        print(f"[DEBUG] API 파라미터: {list(params.keys())}")
        
        # API 호출
        response = self.client.chat.completions.create(**params)
        
        # 응답 파싱
        message = response.choices[0].message
        content = message.content or ""
        
        return LLMResponse(
            content=content,
            raw_response=response,
            usage={
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            } if response.usage else None,
            model=response.model
        )
    
    def complete(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """
        단순 완성 (편의 메서드)
        
        Args:
            prompt: 사용자 프롬프트
            system_prompt: 시스템 프롬프트
            **kwargs: chat() 메서드에 전달할 추가 인자
            
        Returns:
            LLMResponse 객체
        """
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        messages.append({"role": "user", "content": prompt})
        
        return self.chat(messages, **kwargs)
    
    def complete_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> Optional[Dict]:
        """
        JSON 응답 반환 (편의 메서드)
        
        Args:
            prompt: 사용자 프롬프트
            system_prompt: 시스템 프롬프트
            **kwargs: chat() 메서드에 전달할 추가 인자
            
        Returns:
            파싱된 JSON 딕셔너리 또는 None
        """
        try:
            response = self.complete(
                prompt=prompt,
                system_prompt=system_prompt,
                response_format={"type": "json_object"},
                **kwargs
            )
            result = response.to_json()
            if result is None:
                print(f"[DEBUG] JSON 파싱 실패. 원본: {response.content[:500]}")
            return result
        except Exception as e:
            print(f"[ERROR] complete_json 에러: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            return None


# ============================================================
# 전역 클라이언트 인스턴스
# ============================================================

def get_llm_client(
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs
) -> LLMClient:
    """
    LLM 클라이언트 인스턴스 반환
    
    Args:
        api_key: API 키 (오버라이드)
        model: 모델명 (오버라이드)
        **kwargs: LLMClient 생성자에 전달할 추가 인자
        
    Returns:
        LLMClient 인스턴스
    """
    return LLMClient(api_key=api_key, model=model, **kwargs)


# 기본 클라이언트 (lazy initialization)
_default_client: Optional[LLMClient] = None

def get_default_client() -> LLMClient:
    """기본 LLM 클라이언트 반환 (싱글톤)"""
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client
