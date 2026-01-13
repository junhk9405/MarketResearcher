"""
OpenAI API 클라이언트 - 링크 선별용
"""
import json
from datetime import datetime
from typing import List, Optional, Dict, Any

import httpx
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from src.core.config import Config
from src.core.utils import normalize_url
from src.core.models import (
    CompanyRecord, 
    CandidateLink, 
    SelectedLink, 
    RejectedLink,
    LinkSelectionResult
)
from src.core.errors import OpenAIAPIError


# 링크 선별 시스템 프롬프트
LINK_SELECTION_SYSTEM_PROMPT = """You are a link selection specialist for building company web corpora for summarization.
Select only high-value links from the candidate list.

Goals:
- Capture strong information about the company product/solution.
- Include partnership-related information when possible (partner program, partner list, partner announcements, marketplaces).

Prefer:
1) Official product/solution pages
2) Official partnership pages
3) High-quality press releases / credible news (funding/partnership)
4) Major marketplaces (AWS/Azure) product/partner pages

Avoid:
- Login/paywall/subscription-required pages
- Bot/verification walls
- Job/career pages, community posts, personal SNS, or pure ads
- File downloads (PDF/DOC/PPT)

Constraints:
- Return between min_links and max_links URLs.
- If possible, include at least one [product] and one [partnership].
- At most 2 URLs per domain.
- Use only URLs provided in the candidates (copy the exact `URL:` value; do not invent or rewrite URLs).

Output JSON only (no extra text):
{
  "selected": [
    {"url": "...", "reason": "[category] ...", "confidence": 0.0}
  ]
}

Category tags: product, partnership, overview, pricing, funding, news, blog, docs, marketplace, other
"""

LINK_SELECTION_REPAIR_SYSTEM_PROMPT = """You are a JSON repair tool.
Return JSON only and follow this schema:
{
  "selected": [{"url": "...", "reason": "...", "confidence": 0.0}]
}
Rules:
- selected count must be between min_links and max_links
- use only candidate URLs (exact `URL:` strings)
- url/reason must be non-empty
"""


def build_selection_prompt(
    company: CompanyRecord,
    candidates: List[CandidateLink],
    min_links: int,
    max_links: int
) -> str:
    """?? ?? ???? ??"""

    candidate_list = []
    for i, c in enumerate(candidates, 1):
        candidate_list.append(
            f"{i}. [{c.domain}] {c.title}\n"
            f"   URL: {c.url}\n"
            f"   Snippet: {c.snippet[:200]}...\n"
            f"   Keywords: {', '.join(c.source_keywords)}, BestRank: {c.best_rank}"
        )

    website = company.website or "?? ??"

    return f"""## ?? ??
- ???: {company.name}
- ??: {company.category} > {company.subcategory}
- ????: {website}
- ??: {company.description or '?? ??'}

## ?? ?? ?? ({len(candidates)}?)

{chr(10).join(candidate_list)}

## ??
- ?? ??? ???/?? ??? ?? ?? {min_links}~{max_links}?? selected? ??
- ??? ?? [product] 1? ??, [partnership] 1? ??? ??? ??
- ?? ?????? ?? 2???? ??
- ??? ?? URL? ?? (? URL ?? ??)
- URL? ??? ??? ?? `URL:` ?? ??? ?????.

JSON ????? ?????.

?? ??(??? ??, ??? ?? ?? URL? ???):
{{
  "selected": [
    {{"url": "https://example.com/product", "reason": "[product] ??/??? ?? ??", "confidence": 0.9}}
  ]
}}
"""



class OpenAIClient:
    """OpenAI API 클라이언트"""
    
    def __init__(self, config: Config):
        self.config = config
        self.model = config.llm_model
        self.temperature = config.llm_temperature
        self.min_links = config.link_select_min
        self.max_links = config.link_select_max
        
        # SSL 검증 우회 (사내망용)
        http_client = httpx.AsyncClient(verify=config.network_ssl_verify)
        self.client = AsyncOpenAI(
            api_key=config.openai_api_key,
            http_client=http_client
        )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def _call_api(
        self, 
        system_prompt: str, 
        user_prompt: str
    ) -> str:
        """OpenAI API 호출"""
        try:
            # GPT-5 시리즈는 temperature를 지원하지 않음
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_completion_tokens=10000,
                response_format={"type": "json_object"}
            )
            content = None
            if response.choices:
                content = response.choices[0].message.content
            if not content or not str(content).strip():
                finish_reason = None
                if response.choices:
                    finish_reason = getattr(response.choices[0], "finish_reason", None)
                raise OpenAIAPIError(
                    "OpenAI returned empty response content",
                    model=self.model,
                    details={
                        "choices_count": len(response.choices) if response.choices else 0,
                        "finish_reason": finish_reason
                    }
                )

            return content
            
        except Exception as e:
            raise OpenAIAPIError(
                f"OpenAI API call failed: {str(e)}",
                model=self.model,
                cause=e
            )
    
    def _parse_selection_response(
        self, 
        response_text: str,
        company: CompanyRecord,
        total_candidates: int
    ) -> LinkSelectionResult:
        """LLM 응답을 LinkSelectionResult로 파싱"""
        try:
            data = json.loads(response_text)
            if not isinstance(data, dict):
                raise OpenAIAPIError(
                    "LLM response is not a JSON object",
                    model=self.model,
                    details={"response": str(data)[:500]}
                )

            if "selected" not in data:
                raise OpenAIAPIError(
                    "LLM response missing required key: selected",
                    model=self.model,
                    details={"response": response_text[:500]}
                )

            if not isinstance(data.get("selected"), list):
                raise OpenAIAPIError(
                    "LLM response has invalid type for selected",
                    model=self.model,
                    details={"response": response_text[:500]}
                )
            if "rejected" in data and not isinstance(data.get("rejected"), list):
                raise OpenAIAPIError(
                    "LLM response has invalid type for rejected",
                    model=self.model,
                    details={"response": response_text[:500]}
                )
            
            selected = []
            for item in data.get("selected", []):
                selected.append(SelectedLink(
                    url=item.get("url", ""),
                    reason=item.get("reason", ""),
                    confidence=float(item.get("confidence", 0.8))
                ))
            
            rejected = []
            for item in data.get("rejected", []):
                rejected.append(RejectedLink(
                    url=item.get("url", ""),
                    reason=item.get("reason", "")
                ))

            if not selected and not rejected:
                raise OpenAIAPIError(
                    "LLM returned empty selected/rejected lists",
                    model=self.model,
                    details={"response": response_text[:500]}
                )
            
            return LinkSelectionResult(
                company_id=company.company_id,
                company_name=company.name,
                subcategory=company.subcategory,
                selected=selected,
                rejected=rejected,
                selected_at=datetime.utcnow(),
                total_candidates=total_candidates
            )
            
        except json.JSONDecodeError as e:
            raise OpenAIAPIError(
                f"Failed to parse LLM response as JSON: {str(e)}",
                model=self.model,
                details={"response": response_text[:500]}
            )

    def _validate_selection_result(
        self,
        result: LinkSelectionResult,
        candidates: List[CandidateLink]
    ) -> None:
        candidate_urls = [c.url for c in candidates]
        candidate_set = set(candidate_urls)
        candidate_norm_to_url = {}
        for c in candidates:
            candidate_norm_to_url.setdefault(normalize_url(c.url), c.url)

        def canonicalize(url: str) -> Optional[str]:
            if url in candidate_set:
                return url
            norm = normalize_url(url)
            return candidate_norm_to_url.get(norm)

        selected_urls = []
        for s in result.selected:
            mapped = canonicalize(s.url)
            if not mapped:
                raise OpenAIAPIError(
                    "Response contains URLs not in candidates",
                    model=self.model,
                    details={"unknown_url": s.url}
                )
            s.url = mapped
            selected_urls.append(mapped)

        rejected_urls = []
        for r in result.rejected:
            mapped = canonicalize(r.url)
            if not mapped:
                raise OpenAIAPIError(
                    "Response contains URLs not in candidates",
                    model=self.model,
                    details={"unknown_url": r.url}
                )
            r.url = mapped
            rejected_urls.append(mapped)

        if not (self.min_links <= len(selected_urls) <= self.max_links):
            raise OpenAIAPIError(
                f"Selected links count must be between {self.min_links} and {self.max_links} (got {len(selected_urls)})",
                model=self.model,
                details={"selected_count": len(selected_urls), "min": self.min_links, "max": self.max_links}
            )

        all_urls = selected_urls + rejected_urls
        if len(all_urls) != len(set(all_urls)):
            raise OpenAIAPIError(
                "Duplicate URLs found across selected/rejected",
                model=self.model,
                details={"total_urls": len(all_urls), "unique_urls": len(set(all_urls))}
            )

        for s in result.selected:
            if not s.url.strip() or not s.reason.strip():
                raise OpenAIAPIError(
                    "Selected item has empty url/reason",
                    model=self.model
                )

        for r in result.rejected:
            if not r.url.strip() or not r.reason.strip():
                raise OpenAIAPIError(
                    "Rejected item has empty url/reason",
                    model=self.model
                )
    
    async def select_links(
        self,
        company: CompanyRecord,
        candidates: List[CandidateLink]
    ) -> LinkSelectionResult:
        """
        LLM을 통한 링크 선별
        
        Args:
            company: 회사 정보
            candidates: 후보 링크 목록
            
        Returns:
            링크 선별 결과
        """
        if not candidates:
            return LinkSelectionResult(
                company_id=company.company_id,
                company_name=company.name,
                subcategory=company.subcategory,
                selected=[],
                rejected=[],
                selected_at=datetime.utcnow(),
                total_candidates=0
            )
        
        # 프롬프트 생성
        user_prompt = build_selection_prompt(
            company=company,
            candidates=candidates,
            min_links=self.min_links,
            max_links=self.max_links
        )
        
        def parse_and_validate(response_text: str) -> LinkSelectionResult:
            parsed = self._parse_selection_response(
                response_text=response_text,
                company=company,
                total_candidates=len(candidates)
            )
            self._validate_selection_result(parsed, candidates)
            return parsed

        # 1) 1차 호출
        response_text = await self._call_api(
            system_prompt=LINK_SELECTION_SYSTEM_PROMPT,
            user_prompt=user_prompt
        )

        try:
            return parse_and_validate(response_text)
        except OpenAIAPIError as e:
            # 2) Repair 호출 (LLM-only)
            repair_prompt = (
                "이전 JSON 응답이 요구사항을 만족하지 못했습니다.\n"
                f"- 오류: {str(e)}\n\n"
                "동일한 후보 링크로, 규칙을 만족하는 JSON을 다시 출력하세요.\n\n"
                f"{user_prompt}\n\n"
                f"이전 응답(JSON):\n{response_text}\n"
            )
            repaired_text = await self._call_api(
                system_prompt=LINK_SELECTION_REPAIR_SYSTEM_PROMPT,
                user_prompt=repair_prompt
            )
            return parse_and_validate(repaired_text)
