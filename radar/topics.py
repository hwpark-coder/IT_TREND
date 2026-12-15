"""기획 레이더가 추적하는 주제 사전.  ← 새 주제는 여기에 한 줄 추가

field   dev | ai | hum | sci | biz
name    화면에 보일 이름
en      OpenAlex 논문 검색어(영문). hum/sci/biz는 자동으로 AI 검색어와 AND로 묶는다.
hn      Hacker News 제목 검색어(영문)
gh      GitHub 토픽(개발·AI만, 없으면 None)
ko      알라딘 국내도서 검색어
foreign 알라딘 외국도서 검색어(영문)
bio     GitHub 프로필 소개 검색어(개발·AI 저자 후보용, 없으면 None)
"""
from __future__ import annotations

FIELDS = {
    "dev": "개발",
    "ai": "AI",
    "hum": "AI+인문",
    "sci": "AI+과학",
    "biz": "AI+경제경영",
}

AI_TERMS = '"artificial intelligence" OR "large language model" OR "generative AI" OR "machine learning"'


def T(field, id, name, en, hn, ko, foreign, gh=None, bio=None):
    return {"id": id, "field": field, "name": name, "en": en, "hn": hn, "ko": ko,
            "foreign": foreign, "gh": gh, "bio": bio}


TOPICS = [
    # ── 개발 ──
    T("dev", "rust", "러스트", '"Rust programming language" OR "Rust language"', "Rust", "러스트", "Rust programming", "rust", "rust"),
    T("dev", "wasm", "웹어셈블리", "WebAssembly", "WebAssembly", "웹어셈블리", "WebAssembly", "webassembly", "webassembly"),
    T("dev", "platform", "플랫폼 엔지니어링", '"platform engineering" OR "internal developer platform"', "platform engineering", "플랫폼 엔지니어링", "platform engineering", "platform-engineering", "platform engineering"),
    T("dev", "k8s", "쿠버네티스", "Kubernetes", "Kubernetes", "쿠버네티스", "Kubernetes", "kubernetes", "kubernetes"),
    T("dev", "otel", "옵저버빌리티", 'observability AND (OpenTelemetry OR microservices)', "OpenTelemetry", "옵저버빌리티", "observability engineering", "opentelemetry", "observability"),
    T("dev", "localfirst", "로컬 퍼스트", '"local-first" OR CRDT', "local-first", "로컬 퍼스트", "local-first software", "local-first", "crdt"),
    T("dev", "lakehouse", "데이터 레이크하우스", 'lakehouse OR "Apache Iceberg"', "Iceberg", "레이크하우스", "data lakehouse", "lakehouse", "data engineer"),
    T("dev", "ebpf", "eBPF", "eBPF", "eBPF", "eBPF", "eBPF", "ebpf", "ebpf"),
    T("dev", "postgres", "PostgreSQL", "PostgreSQL", "Postgres", "PostgreSQL", "PostgreSQL", "postgresql", "postgresql"),
    T("dev", "supply", "소프트웨어 공급망 보안", '"software supply chain" AND security', "supply chain attack", "공급망 보안", "software supply chain security", "supply-chain-security", "security"),
    T("dev", "kmp", "코틀린 멀티플랫폼", '"Kotlin Multiplatform" OR "Compose Multiplatform"', "Kotlin Multiplatform", "코틀린 멀티플랫폼", "Kotlin Multiplatform", "kotlin-multiplatform", "kotlin"),
    T("dev", "golang", "Go 언어", '"Go programming language" OR Golang', "Golang", "Go 언어", "Go programming", "golang", "golang"),

    # ── AI ──
    T("ai", "agent", "AI 에이전트", '"AI agent" OR "LLM agent" OR "agentic AI"', "AI agents", "AI 에이전트", "AI agents", "ai-agents", "ai agent"),
    T("ai", "mcp", "MCP·도구 연동", '"Model Context Protocol" OR "tool use" AND "language model"', "MCP", "MCP", "Model Context Protocol", "mcp", "mcp"),
    T("ai", "rag", "RAG", '"retrieval-augmented generation"', "RAG", "RAG", "retrieval augmented generation", "rag", "rag"),
    T("ai", "vibe", "바이브 코딩·AI 코딩", '"AI coding assistant" OR "vibe coding" OR "code generation" AND "language model"', "vibe coding", "바이브 코딩", "AI-assisted programming", "vibe-coding", "ai coding"),
    T("ai", "eval", "LLM 평가", '"LLM evaluation" OR "evaluating large language models"', "LLM evals", "LLM 평가", "LLM evaluation", "llm-evaluation", "llm evaluation"),
    T("ai", "ondevice", "온디바이스·sLLM", '"small language model" OR "on-device" AND "language model"', "local LLM", "온디바이스 AI", "small language models", "local-llm", "on-device"),
    T("ai", "finetune", "파인튜닝", '"fine-tuning" AND "language model"', "fine-tuning", "파인튜닝", "fine-tuning LLM", "fine-tuning", "fine-tuning"),
    T("ai", "multimodal", "멀티모달", '"multimodal large language model" OR "vision-language model"', "multimodal", "멀티모달", "multimodal AI", "multimodal", "multimodal"),
    T("ai", "physical", "피지컬 AI·로봇", '"embodied AI" OR "humanoid robot" OR "robot foundation model"', "humanoid robot", "피지컬 AI", "robotics AI", "robotics", "robotics"),
    T("ai", "context", "컨텍스트 엔지니어링", '"context engineering" OR "prompt engineering"', "context engineering", "프롬프트 엔지니어링", "prompt engineering", "prompt-engineering", "prompt engineering"),
    T("ai", "llmops", "LLMOps", 'LLMOps OR "LLM deployment" OR "LLM inference serving"', "LLM inference", "LLMOps", "LLMOps", "llmops", "llmops"),
    T("ai", "reasoning", "추론 모델·강화학습", '"reasoning model" OR "reinforcement learning from human feedback" OR "test-time compute"', "reasoning model", "강화학습", "reinforcement learning", "reinforcement-learning", "reinforcement learning"),

    # ── AI + 인문·사회 ──
    T("hum", "ethics", "AI 윤리", 'ethics OR ethical', "AI ethics", "AI 윤리", "AI ethics"),
    T("hum", "edu", "AI와 교육", 'education OR teaching OR students', "AI education", "AI 교육", "AI in education"),
    T("hum", "writing", "AI와 글쓰기·창작", '"creative writing" OR authorship OR storytelling', "AI writing", "AI 글쓰기", "AI writing"),
    T("hum", "philo", "AI와 철학·의식", 'consciousness OR philosophy OR "theory of mind"', "AI consciousness", "인공지능 철학", "philosophy of artificial intelligence"),
    T("hum", "law", "AI와 저작권·법", 'copyright OR "intellectual property" OR law', "AI copyright", "AI 저작권", "AI law"),
    T("hum", "work", "AI와 일의 미래", '"future of work" OR labor OR employment', "AI jobs", "AI 일자리", "AI future of work"),
    T("hum", "art", "AI와 예술", 'art OR artists OR music', "AI art", "AI 예술", "AI art"),
    T("hum", "mind", "AI와 심리·관계", '"mental health" OR loneliness OR companion', "AI companion", "AI 심리", "AI and psychology"),
    T("hum", "literacy", "AI 리터러시", '"AI literacy" OR "digital literacy"', "AI literacy", "AI 리터러시", "AI literacy"),
    T("hum", "society", "AI와 민주주의·사회", 'democracy OR misinformation OR society', "AI misinformation", "AI 사회", "AI and society"),

    # ── AI + 과학 ──
    T("sci", "drug", "AI 신약 개발", '"drug discovery"', "AI drug discovery", "AI 신약", "AI drug discovery"),
    T("sci", "protein", "단백질 AI·알파폴드", '"protein structure" OR "protein design" OR AlphaFold', "AlphaFold", "알파폴드", "protein structure prediction"),
    T("sci", "climate", "AI와 기후·에너지", 'climate OR "weather forecasting" OR energy', "AI climate", "기후 인공지능", "AI climate change"),
    T("sci", "medical", "의료 AI", 'clinical OR medical OR healthcare', "medical AI", "의료 인공지능", "AI in medicine"),
    T("sci", "brain", "뇌과학과 AI", 'neuroscience OR brain', "neuroscience AI", "뇌과학 인공지능", "neuroscience artificial intelligence"),
    T("sci", "quantum", "양자컴퓨팅", '"quantum computing" OR "quantum computer"', "quantum computing", "양자컴퓨터", "quantum computing"),
    T("sci", "discovery", "AI 과학자·과학적 발견", '"scientific discovery" OR "AI scientist" OR "self-driving laboratory"', "AI scientist", "과학 인공지능", "AI scientific discovery"),
    T("sci", "math", "AI와 수학", '"theorem proving" OR mathematics', "AI math", "수학 인공지능", "AI mathematics"),
    T("sci", "genome", "AI 유전체·바이오", 'genomics OR "single-cell" OR bioinformatics', "AI biology", "바이오 인공지능", "AI biology"),

    # ── AI + 경제경영 ──
    T("biz", "ax", "AI 전환(AX)", '"digital transformation" OR "AI adoption" OR enterprise', "enterprise AI", "AI 전환", "AI transformation"),
    T("biz", "marketing", "AI 마케팅", 'marketing OR advertising OR consumer', "AI marketing", "AI 마케팅", "AI marketing"),
    T("biz", "finance", "AI 금융·투자", 'finance OR banking OR investment', "AI finance", "AI 금융", "AI finance"),
    T("biz", "leader", "AI 리더십·조직", 'leadership OR "organizational change" OR management', "AI management", "AI 리더십", "AI leadership"),
    T("biz", "productivity", "AI 업무 생산성·자동화", 'productivity OR "workflow automation"', "AI productivity", "AI 업무 자동화", "AI productivity"),
    T("biz", "bm", "AI 비즈니스 모델·스타트업", '"business model" OR startup OR entrepreneurship', "AI startup", "AI 비즈니스", "AI business strategy"),
    T("biz", "gov", "AI 규제·거버넌스", 'regulation OR governance OR "AI Act"', "AI regulation", "AI 규제", "AI governance"),
    T("biz", "solo", "1인 기업·AI 창업", 'solopreneur OR freelancer OR "small business"', "solo founder", "1인 기업", "solopreneur"),
    T("biz", "chips", "AI 반도체·산업", 'semiconductor OR GPU OR "AI chip"', "Nvidia", "AI 반도체", "AI semiconductor"),
    T("biz", "decision", "AI 의사결정·데이터 경영", '"decision making" OR "data-driven"', "AI decision making", "AI 의사결정", "AI decision making"),
]


def openalex_query(t: dict) -> str:
    if t["field"] in ("hum", "sci", "biz"):
        return f"({AI_TERMS}) AND ({t['en']})"
    return t["en"]
