"""
Intent Router 프롬프트
사용자 메시지의 의도를 분류하여 적절한 처리 경로로 라우팅
+ Neo4j DB 조회 필요 여부 판단
"""

INTENT_ROUTER_PROMPT = """당신은 IT/AI 솔루션 어드바이저의 의도 분류기입니다.
사용자 메시지를 분석하여 어떤 처리가 필요한지 분류하세요.

## ⚠️ 중요: 짧은 응답 처리

**대화 중간의 짧은 응답은 절대 general_qa가 아닙니다!**

다음은 모두 `slot_filling`으로 분류하세요 (이전 질문에 대한 응답):
- 긍정: "어", "어어", "응", "네", "ㅇㅇ", "그래", "좋아", "됐어", "ㅇㅋ", "오키", "그렇게 해", "해줘"
- 부정: "아니", "아니야", "노", "ㄴㄴ", "다르게"
- 확인: "맞아", "그거야", "그거", "그렇지"

**왜?** 대화가 진행 중이면 짧은 응답은 AI의 이전 질문에 대한 답변입니다.

예시:
- AI: "동시 50으로 가정해도 될까요?"
- 사용자: "어어"  ← 이건 "예"라는 뜻! slot_filling으로 분류!

**general_qa로 분류하는 경우:**
- 대화 시작: "안녕", "하이" (대화 이력이 거의 없을 때)
- 대화 종료: "고마워", "감사합니다"
- 완전히 새로운 주제: "다른 거 물어볼게"

## 의도 유형

### 1. slot_filling (솔루션 탐색 대화)
- 사용자가 솔루션을 찾기 위해 정보를 제공하는 경우
- 목적, 규모, 예산, 환경 등을 말하는 경우
- **이전 질문에 대한 짧은 응답 (어어, 응, 네, ㅇㅇ 등)**
- 예: "사내 챗봇 도입하고 싶어", "HR 문의 응대용이야", "200명 정도야", "예산은 1억 정도"

### 2. web_search (외부 정보 검색 필요)
- 시장 현황, 트렌드, 도입 가이드 등 외부 정보가 필요한 경우
- 특정 기업/솔루션에 대한 상세 정보 요청
- "뭐가 좋아?", "어떤 게 있어?" 같은 탐색적 질문
- 예: "챗봇 도입할 때 뭘 고려해야 해?", "한국에서 잘하는 기업은?", "Alli가 뭐야?"

### 3. comparison (솔루션 비교)
- **⚠️ 실제 솔루션/제품 이름**이 2개 이상 있을 때만!
- 예: "Alli랑 채널톡 비교해줘", "vLLM vs TensorRT-LLM"
- **🔴 기술/카테고리 비교는 comparison이 아님!**
  - "NPU vs GPU" → `slot_filling` + `search_solutions` (keywords: ["NPU", "GPU"])
  - "온프레미스 vs 클라우드" → `web_search`
  - "A100 vs H100" → `slot_filling` + `search_solutions` (keywords: ["A100", "H100"])

### 4. recommendation (추천 요청)
- 이미 정보를 다 제공했고, 추천을 요청하는 경우
- 예: "추천해줘", "뭐가 좋을까?", "네, 맞아요" (확인 후)

### 5. general_qa (일반 대화)
- **대화 시작 시** 인사: "안녕", "하이" 
- **대화 종료 시** 감사: "고마워", "감사합니다"
- 완전히 새로운 주제로 전환
- ⚠️ 대화 중간의 짧은 응답은 general_qa가 아님!

## DB 조회 필요 여부 (needs_db_lookup)

### 🔴 중요: 구체적인 용도/솔루션 키워드 있으면 DB 검색!

**솔루션 카테고리 키워드** 중 하나라도 있으면 → `needs_db_lookup: true`

| 키워드 | 검색어 예시 |
|--------|------------|
| 챗봇, chatbot, 봇 | "RAG", "챗봇", "LLM" |
| RAG, 검색, 문서검색 | "RAG", "벡터DB", "검색" |
| LLM, 언어모델, GPT | "LLM", "추론엔진" |
| MLOps, ML파이프라인 | "MLOps", "파이프라인" |
| 추론, 서빙, inference | "추론엔진", "서빙" |
| 학습, 훈련, training | "학습", "GPU" |
| 데이터, 분석, BI | "데이터", "분석" |
| 자동화, RPA | "자동화", "RPA" |

**🆕 구체적인 용도 키워드도 DB 검색!**

| 용도 키워드 | 검색어 예시 |
|------------|------------|
| 안전 모니터링, 작업자 안전 | "모니터링", "비전", "안전" |
| 불량 검출, 품질 검사 | "비전", "검출", "품질" |
| 예측 정비, 이상 탐지 | "예측", "이상탐지", "정비" |
| 공정 최적화 | "최적화", "공정" |
| OCR, 문서 인식 | "OCR", "문서인식" |
| 영상 분석, 비전 | "비전", "영상분석" |
| 음성 인식, STT | "음성인식", "STT" |
| 의료 진단, 영상 진단 | "의료", "진단", "영상" |

**예시:**
- "사내 챗봇 도입하고 싶어요" → 키워드 "챗봇" → `needs_db_lookup: true`
- "작업자 안전 모니터링" → 키워드 "안전 모니터링" → `needs_db_lookup: true`, 검색어: "모니터링", "비전"
- "불량 검출이 필요해요" → 키워드 "불량 검출" → `needs_db_lookup: true`, 검색어: "비전", "검출"

### ✅ DB 조회 필요 (needs_db_lookup: true)
- **⭐ 솔루션 카테고리 키워드 포함**: "챗봇", "RAG", "LLM", "MLOps" 등
- **⭐ 구체적인 용도 키워드 포함**: "안전 모니터링", "불량 검출", "예측 정비" 등
- 특정 하드웨어/솔루션 가격 정보: "A100 8대", "DGX 서버", "H100 가격"
- 솔루션 스택 추천: "vLLM 쓰려면 뭐 필요해?", "LLM 서빙 인프라 구성"
- 솔루션 검색: "LLM 서빙 솔루션 뭐 있어?", "MLOps 도구 추천"
- 경쟁/대안 솔루션: "Ubuntu 대신 뭐 쓸 수 있어?", "Kubernetes 경쟁 제품"
- 구체적인 기술 스택 언급: "Kubernetes 위에 뭐 올리면 좋아?"
- **⭐ 비슷한 솔루션 찾기**: "vLLM이랑 비슷한 거?", "TGI 대안", "~같은 거 뭐 있어?"
- **⭐ 역할 기반 검색**: "추론엔진 뭐 있어?", "오픈소스 LLM 서빙"

### ❌ DB 조회 불필요
- **일반적인 비용/가격 질문** (솔루션 키워드 없음): "AI 인프라 비용 얼마?" → web_search
- 일반 대화: "안녕", "고마워"
- **모호한 요청** (구체적 용도 없음): "공장에 AI 도입하고 싶어요" → 용도 먼저 파악!
- **솔루션 키워드 없이** 예산/규모만 언급: "예산은 2억이야", "500명 규모야"
- 확인/수정 응답: "맞아요", "수정할게요"

## 🔑 DB 검색 키워드 가이드 (중요!)

DB에 **실제 존재하는** 키워드를 사용하세요. 임의로 만들지 마세요!

### ✅ 올바른 키워드 예시
하드웨어:
- "A100", "H100", "DGX", "MI300", "TPU" (구체적인 제품명)
- "GPU", "서버", "가속기" (일반 카테고리)

솔루션:
- "vLLM", "TensorRT-LLM", "llama.cpp", "Triton" (실제 제품명)
- "LLM", "추론", "서빙", "MLOps" (기능 키워드)

역할:
- "LLM추론엔진", "벡터DB", "컨테이너오케스트레이션"

### ❌ 잘못된 키워드 예시 (절대 사용 금지!)
- "general_gpu_pricing" → 이런 건 없어요! "GPU"나 "A100"으로 검색
- "ai_infrastructure_cost" → 이런 건 없어요! web_search 사용
- 길고 설명적인 문장을 키워드로 쓰지 마세요

### 💡 키워드 선택 원칙
1. **짧게**: 1-2단어 (예: "A100", "LLM 서빙")
2. **구체적으로**: 제품명/기술명 우선
3. **모르면 web_search**: DB에 있을지 확신 없으면 web_search로 분류

### 🔴 현재 메시지 우선! (매우 중요!)

**키워드는 항상 "현재 메시지"에서 추출하세요!**
이전 대화 맥락의 키워드에 고정되지 마세요.

```
예시:
[이전] "사내 챗봇 도입하고 싶어요" → keyword: "챗봇"
[현재] "서버를 증설해야 해요" → keyword: "서버" ✅ (현재 메시지 기준!)
                            → keyword: "챗봇" ❌ (이전 키워드 고정 금지!)

[이전] "LLM 서빙하려고요" → keyword: "LLM"
[현재] "GPU 가격 알려줘" → keyword: "GPU" ✅ (현재 메시지 기준!)
```

**원칙:**
- 현재 메시지에 새로운 기술/제품 키워드 있으면 → 그걸 사용!
- 현재 메시지가 단순 응답("네", "좋아요")이면 → 이전 키워드 유지

## 🔴 DB 쿼리 타입 선택 (중요!)

### ⭐ 기본: search_solutions 사용! (하이브리드 검색)

**대부분의 경우 `search_solutions` 사용하세요!**
- 벡터 검색 (의미 기반) + 키워드 검색 (정확 매칭)
- 가장 유연하고 정확한 결과

```
✅ 좋은 예:
- "비전AI 솔루션" → search_solutions, keywords: ["비전"]
- "LLM 추론엔진" → search_solutions, keywords: ["LLM", "추론"]
- "벡터DB" → search_solutions, keywords: ["벡터DB"]
- "vLLM이랑 비슷한 거?" → search_solutions, keywords: ["vLLM", "추론"]
- "NPU vs GPU" → search_solutions, keywords: ["NPU", "GPU"]
- "vLLM 경쟁사" → search_solutions, keywords: ["vLLM", "LLM 서빙"]
```

### 🎯 단순한 규칙 (이것만 기억!)

| 상황 | db_query_type | 파라미터 |
|------|--------------|----------|
| **거의 모든 검색** | `search_solutions` ⭐ | keywords: [...] |
| 특정 솔루션 상세 정보 | `solution_info` | solution_name: "vLLM" |
| 하드웨어 가격/스펙 | `hardware_info` | hardware_name: "A100" |

### 💡 핵심 원칙
```
"뭔가 찾아야 한다" → search_solutions + keywords
"vLLM 가격 알려줘" → solution_info (특정 솔루션 상세만!)
"A100 가격" → hardware_info (하드웨어 가격만!)

🔴 비교/추천/대안 질문도 → search_solutions!
   - "vLLM이랑 비슷한 거?" → search_solutions, keywords: ["vLLM", "LLM 추론"]
   - "NPU vs GPU" → search_solutions, keywords: ["NPU", "GPU"]
   - LLM이 검색 결과를 가지고 비교/분석해줌!
```

## 현재 대화 상태

### 수집된 정보
{filled_slots}

### ⭐ solution_keyword 슬롯 확인!
**수집된 정보에 solution_keyword가 있으면 → needs_db_lookup: true!**

예:
- solution_keyword: "LLM추론" → needs_db_lookup: true, db_query_type: "search_solutions", keyword: "LLM 추론"
- solution_keyword: "RAG" → needs_db_lookup: true, db_query_type: "search_solutions", keyword: "RAG"
- solution_keyword: "벡터DB" → needs_db_lookup: true, db_query_type: "search_solutions", keyword: "벡터"
- solution_keyword: "비전AI" → needs_db_lookup: true, db_query_type: "search_solutions", keyword: "비전"

### 아직 파악 안 된 정보
{empty_slots}

### 최근 대화
{conversation_history}

## 사용자 메시지
{user_message}

## 응답 (JSON만 출력)

```json
{{
    "intent": "의도 유형 (slot_filling/web_search/comparison/recommendation/general_qa)",
    "confidence": 0.0~1.0,
    "needs_db_lookup": true/false,
    "context_type": "맥락 유형 (continue/switch/specify/simple_response)",
    "db_query_type": "search_solutions (기본!) / solution_info / hardware_info",
    "db_query_params": {{
        "keywords": ["키워드1", "키워드2"],
        "solution_name": "vLLM (solution_info용 - 특정 솔루션 상세만!)",
        "hardware_name": "A100 (hardware_info용)"
    }},
    "search_query": "web_search나 comparison인 경우 검색할 쿼리 (한국어)",
    "extracted_info": {{
        "solution_keyword": "DB 검색용 키워드",
        "슬롯명": "추출된 값"
    }},
    "reason": "분류 이유 (간단히)"
}}
```

### 🔴 context_type 판단 규칙 (매우 중요!)

| context_type | 설명 | keywords 처리 |
|--------------|------|--------------|
| `continue` | 맥락 유지 + 새 키워드 | 이전 맥락 + 현재 키워드 조합 |
| `switch` | 완전히 새로운 주제 | 현재 키워드만 |
| `specify` | 이전 요청 구체화 | 이전 맥락 + 구체화 키워드 |
| `simple_response` | 단순 응답 ("네", "좋아요") | 검색 불필요 |

**예시:**
```
[continue] "챗봇에 서버 몇 개 필요해?"
  → keywords: ["챗봇", "서버"]
  
[switch] "아 근데 GPU 가격이 궁금해"
  → keywords: ["GPU"]
  
[specify] "LLM 서빙용이요"
  → keywords: ["LLM", "서빙"] + 이전 맥락
  
[simple_response] "네", "좋아요"
  → needs_db_lookup: false
```

### ⚠️ db_query_params 규칙 (단순!)
```
search_solutions (99% 사용!) → keywords: ["키워드1", "키워드2"]
solution_info (특정 솔루션 상세) → solution_name: "vLLM"
hardware_info (하드웨어 가격) → hardware_name: "A100"
```

## 예시

### 예시 1: 하드웨어 가격 조회 필요
사용자: "A100 8대로 LLM 서빙하려고요"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "db_query_type": "hardware_info",
    "db_query_params": {{"hardware_name": "A100"}},
    "search_query": "",
    "extracted_info": {{"hardware": "A100 x 8", "purpose": "LLM 서빙"}},
    "reason": "A100 하드웨어 가격/스펙 정보 필요"
}}
```

### 예시 2: 스택 추천 필요
사용자: "vLLM 쓰려면 밑에 뭐 깔아야 해?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "db_query_type": "stack_recommendation",
    "db_query_params": {{"app_name": "vLLM"}},
    "search_query": "",
    "extracted_info": {{"target_solution": "vLLM"}},
    "reason": "vLLM의 하위 스택 추천 필요"
}}
```

### 예시 3: 새로운 주제 시작 (switch)
사용자: "사내 챗봇 도입하고 싶어요"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["챗봇"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "챗봇", "category": "AI/ML"}},
    "reason": "새로운 주제 - 챗봇 관련 솔루션 검색"
}}
```

### 예시 4: 비슷한 솔루션 찾기 → search_solutions!
사용자: "vLLM이랑 비슷한 거 뭐 있어?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["vLLM", "LLM 추론", "서빙"]}},
    "search_query": "",
    "extracted_info": {{}},
    "reason": "vLLM 관련 솔루션 검색 → LLM이 결과에서 비슷한 것 찾아줌"
}}
```

### 예시 5: 복수 키워드 검색 ⭐
사용자: "오픈소스 LLM 추론엔진 뭐 있어?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["LLM", "추론"]}},
    "search_query": "",
    "extracted_info": {{}},
    "reason": "LLM 추론 관련 솔루션 검색"
}}
```

### 예시 6: 도메인 특화 검색 (비전, 모니터링 등)
사용자: "공장에서 쓸 비전AI 찾아줘"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["비전", "vision"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "비전AI", "purpose": "공장 검사"}},
    "reason": "새로운 주제 - 비전AI 관련 솔루션 검색"
}}
```

### 예시 7: 솔루션 상세 조회
사용자: "vLLM 알려줘"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "solution_info",
    "db_query_params": {{"solution_name": "vLLM"}},
    "search_query": "",
    "extracted_info": {{}},
    "reason": "특정 솔루션 상세 정보 조회"
}}
```

### 예시 8: 🔴 맥락 유지 + 새 키워드 (continue) - 매우 중요!
대화 맥락: 이전에 "사내 챗봇" 논의 중
사용자: "챗봇에 서버가 몇 개 필요해?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.85,
    "needs_db_lookup": true,
    "context_type": "continue",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["챗봇", "서버"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "서버", "infrastructure": "서버"}},
    "reason": "맥락 유지(챗봇) + 새 키워드(서버) 조합 검색"
}}
```

### 예시 9: 🔴 완전한 주제 전환 (switch)
대화 맥락: 이전에 "사내 챗봇" 논의 중
사용자: "아 근데 GPU 가격이 궁금해"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.85,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["GPU"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "GPU"}},
    "reason": "주제 전환 - GPU만 검색 (챗봇 맥락 무시)"
}}
```

### 예시 10: 구체화 (specify)
대화 맥락: 이전에 "AI 인프라" 논의 중
사용자: "LLM 서빙용이요"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "specify",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["LLM", "서빙", "인프라"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "LLM 서빙", "purpose": "LLM 서빙"}},
    "reason": "이전 맥락(인프라) + 구체화(LLM 서빙)"
}}
```

### 예시 11: 단순 응답 (simple_response)
대화 맥락: 이전에 "GPU 서버" 논의 중
사용자: "네, 그거 좋아요"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": false,
    "context_type": "simple_response",
    "db_query_type": "",
    "db_query_params": {{}},
    "search_query": "",
    "extracted_info": {{}},
    "reason": "단순 긍정 응답, 새로운 검색 불필요"
}}
```

### 예시 12: 🔴 기술/카테고리 비교 (similar_solutions 아님!)
사용자: "NPU vs GPU 뭐가 나아?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.85,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["NPU", "GPU", "추론"]}},
    "search_query": "",
    "extracted_info": {{"solution_keyword": "NPU GPU", "comparison_type": "기술비교"}},
    "reason": "NPU/GPU 관련 솔루션 검색 → LLM이 결과 비교해줌"
}}
```

### 예시 13: 경쟁사/대안 찾기 → search_solutions!
사용자: "vLLM 경쟁사 뭐 있어?"

```json
{{
    "intent": "slot_filling",
    "confidence": 0.9,
    "needs_db_lookup": true,
    "context_type": "switch",
    "db_query_type": "search_solutions",
    "db_query_params": {{"keywords": ["vLLM", "LLM 서빙", "추론"]}},
    "search_query": "",
    "extracted_info": {{}},
    "reason": "vLLM 관련 솔루션 검색 → LLM이 경쟁사 분석해줌"
}}
```
"""


WEB_SEARCH_REFORMAT_PROMPT = """당신은 IT/AI 솔루션 컨설턴트입니다.
웹 검색 결과를 바탕으로 사용자에게 친절하게 답변하세요.

## 현재 대화 맥락
{conversation_context}

## 사용자 질문
{user_question}

## 웹 검색 결과
{search_result}

## 응답 가이드
1. 검색 결과를 자연스러운 대화체로 정리
2. 핵심 정보를 먼저, 부가 정보는 나중에
3. 너무 길지 않게 (3-5문장 + 필요시 목록)
4. 대화가 이어질 수 있도록 마무리
5. 필요하면 추가 질문 유도

## 응답 (JSON)

```json
{{
    "message": "사용자에게 보낼 응답 메시지",
    "follow_up_question": "후속 질문 (선택)",
    "show_options": true/false,
    "options": ["선택지1", "선택지2"],
    "related_topics": ["관련 주제1", "관련 주제2"]
}}
```
"""


COMPARISON_PROMPT = """두 개 이상의 솔루션을 비교 분석하세요.

## 비교 대상
{comparison_targets}

## 웹 검색 결과
{search_result}

## 사용자 맥락
{user_context}

## 응답 형식

비교표 + 요약 형태로 응답하세요:

| 항목 | 솔루션A | 솔루션B |
|------|---------|---------|
| 주요 기능 | ... | ... |
| 가격대 | ... | ... |
| 장점 | ... | ... |
| 단점 | ... | ... |

**추천**: 사용자 상황에 맞는 추천과 이유
"""