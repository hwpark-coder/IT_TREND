"""기획 레이더가 추적하는 주제 사전 (대상: 바이브코더·직장인 등 일반 독자).  ← 새 주제는 여기에 한 줄 추가

field   vibe | work | hum | sci | biz
name    화면에 보일 이름
ko      알라딘 국내도서 검색어
match   관련 책인지 가리는 정규식(제목·부제에서 찾음, 대소문자 무시). 국내 수요·베스트셀러 집계에 쓴다.
hn      Hacker News 제목 검색어(영문, 해외 화제성)
foreign 알라딘 외국도서 검색어(영문)
en      OpenAlex 논문 검색어(인문·과학·경영만). AI 검색어와 AND로 묶는다.
"""
from __future__ import annotations

FIELDS = {
    "vibe": "바이브코딩·만들기",
    "work": "AI 업무 활용",
    "hum": "AI+인문",
    "sci": "AI+과학",
    "biz": "AI+경제경영",
}

AI_TERMS = '"artificial intelligence" OR "large language model" OR "generative AI" OR "machine learning"'


def T(field, id, name, ko, match, hn, foreign, en=None):
    return {"id": id, "field": field, "name": name, "ko": ko, "match": match, "hn": hn, "foreign": foreign, "en": en}


TOPICS = [
    # ── 바이브코딩·만들기: 코딩을 몰라도 AI로 뭔가 만드는 사람 ──
    T("vibe", "vibe", "바이브 코딩 입문", "바이브 코딩", r"바이브\s?코딩|vibe\s?coding", "vibe coding", "vibe coding"),
    T("vibe", "claudecode", "클로드 코드", "클로드 코드", r"클로드\s?코드|claude\s?code", "Claude Code", "Claude Code"),
    T("vibe", "cursor", "커서·AI 코딩 도구", "커서 AI", r"커서|cursor|코파일럿|copilot|코덱스|codex|AI\s?코딩", "Cursor", "AI coding assistant"),
    T("vibe", "app", "AI로 앱·웹 만들기", "AI 앱 만들기", r"앱\s?만들|웹\s?만들|서비스\s?만들|사이트\s?만들|웹앱|러버블|lovable|bolt", "Lovable", "build apps with AI"),
    T("vibe", "nocode", "노코드 업무 자동화", "노코드 자동화", r"노코드|n8n|make\.com|재피어|zapier|메이크|자동화", "n8n", "no-code automation"),
    T("vibe", "agentbuild", "나만의 AI 에이전트 만들기", "AI 에이전트 만들기", r"에이전트", "AI agents", "build AI agents"),
    T("vibe", "mcp", "MCP·AI 도구 연결", "MCP", r"\bMCP\b|모델\s?컨텍스트", "MCP", "Model Context Protocol"),
    T("vibe", "pyauto", "파이썬 업무 자동화", "파이썬 업무 자동화", r"파이썬|python", "Python automation", "Python automation"),
    T("vibe", "appsscript", "구글 앱스 스크립트", "구글 앱스 스크립트", r"앱스\s?스크립트|apps\s?script", "Apps Script", "Google Apps Script"),
    T("vibe", "gamemake", "AI로 게임 만들기", "AI 게임 만들기", r"게임", "AI game development", "AI game development"),
    T("vibe", "gpts", "GPTs·챗봇 만들기", "GPTs 챗봇 만들기", r"GPTs|챗봇|chatbot", "custom GPT", "build chatbot"),

    # ── AI 업무 활용: 직장인·전문직의 AI 실무 ──
    T("work", "chatgpt", "챗GPT 업무 활용", "챗GPT 업무", r"챗\s?GPT|chat\s?GPT|생성형\s?AI", "ChatGPT", "ChatGPT"),
    T("work", "gemini", "제미나이·구글 AI", "제미나이", r"제미나이|gemini|구글\s?AI", "Gemini", "Google Gemini"),
    T("work", "claude", "클로드 활용", "클로드 AI", r"클로드|claude", "Claude AI", "Claude AI"),
    T("work", "prompt", "프롬프트 작성법", "프롬프트", r"프롬프트|prompt", "prompt engineering", "prompt engineering"),
    T("work", "excel", "엑셀·스프레드시트 + AI", "엑셀 AI", r"엑셀|excel|스프레드시트|구글\s?시트", "Excel AI", "Excel AI"),
    T("work", "docs", "PPT·보고서·문서 + AI", "AI 보고서 PPT", r"PPT|파워포인트|보고서|문서\s?작성|기획서|감마|gamma", "AI presentation", "AI presentations"),
    T("work", "notion", "노션·생산성 도구", "노션 AI", r"노션|notion|옵시디언|obsidian|생산성", "Notion AI", "Notion"),
    T("work", "research", "AI 리서치·노트북LM", "노트북LM", r"노트북\s?LM|notebook\s?LM|퍼플렉시티|perplexity|딥\s?리서치|리서치", "NotebookLM", "AI research assistant"),
    T("work", "data", "AI 데이터 분석 입문", "AI 데이터 분석", r"데이터\s?분석|data\s?analy", "AI data analysis", "AI data analysis"),
    T("work", "video", "AI 영상 제작·유튜브", "AI 영상 제작", r"영상|유튜브|숏폼|쇼츠|vrew|브루|소라|sora|veo", "AI video", "AI video creation"),
    T("work", "image", "AI 이미지·디자인", "AI 이미지 디자인", r"이미지\s?생성|그림|디자인|미드저니|midjourney|캔바|canva|나노\s?바나나", "AI image generation", "AI image generation"),
    T("work", "writingtool", "AI 글쓰기 실무", "AI 글쓰기", r"글쓰기|작문|블로그|카피", "AI writing", "AI writing"),
    T("work", "assistant", "AI 비서·일정·메일 관리", "AI 비서", r"비서|어시스턴트|assistant|메일|일정", "AI assistant", "AI personal assistant"),
    T("work", "teacher", "교사·강사를 위한 AI", "교사 AI 수업", r"교사|선생님|수업|에듀테크|강사", "AI teachers", "AI for teachers"),
    T("work", "public", "공무원·사무직 AI 실무", "공무원 AI", r"공무원|행정|사무직|직장인", "AI office work", "AI for office workers"),

    # ── AI + 인문·사회 ──
    T("hum", "ethics", "AI 윤리", "AI 윤리", r"윤리|ethic", "AI ethics", "AI ethics", 'ethics OR ethical'),
    T("hum", "edu", "AI 시대 자녀 교육", "AI 시대 교육", r"교육|자녀|부모|공부|학습|아이들", "AI education", "AI in education", 'education OR teaching OR students'),
    T("hum", "philo", "AI와 철학·인간", "인공지능 철학", r"철학|인간|의식|마음", "AI consciousness", "philosophy of artificial intelligence", 'consciousness OR philosophy OR "theory of mind"'),
    T("hum", "law", "AI와 저작권·법", "AI 저작권", r"저작권|법률|법적|규제|판례", "AI copyright", "AI law", 'copyright OR "intellectual property" OR law'),
    T("hum", "work", "AI와 일의 미래", "AI 일자리", r"일자리|직업|노동|미래|커리어", "AI jobs", "AI future of work", '"future of work" OR labor OR employment'),
    T("hum", "art", "AI와 예술·창작", "AI 예술", r"예술|창작|음악|미술|작가", "AI art", "AI art", 'art OR artists OR music'),
    T("hum", "mind", "AI와 심리·관계", "AI 심리", r"심리|관계|외로|감정|상담", "AI companion", "AI and psychology", '"mental health" OR loneliness OR companion'),
    T("hum", "literacy", "AI 리터러시", "AI 리터러시", r"리터러시|문해력", "AI literacy", "AI literacy", '"AI literacy" OR "digital literacy"'),
    T("hum", "society", "AI와 사회·미래 전망", "AI 사회", r"사회|미래|전망|트렌드", "AI misinformation", "AI and society", 'democracy OR misinformation OR society'),
    T("hum", "history", "AI의 역사·교양", "인공지능 교양", r"교양|역사|이야기|이해", "history of AI", "history of artificial intelligence", 'history OR "public understanding"'),

    # ── AI + 과학 ──
    T("sci", "drug", "AI 신약 개발", "AI 신약", r"신약|제약|바이오", "AI drug discovery", "AI drug discovery", '"drug discovery"'),
    T("sci", "medical", "의료·건강 AI", "의료 인공지능", r"의료|의학|건강|병원|헬스", "medical AI", "AI in medicine", 'clinical OR medical OR healthcare'),
    T("sci", "brain", "뇌과학과 AI", "뇌과학 인공지능", r"뇌|신경", "neuroscience AI", "neuroscience artificial intelligence", 'neuroscience OR brain'),
    T("sci", "quantum", "양자컴퓨터", "양자컴퓨터", r"양자", "quantum computing", "quantum computing", '"quantum computing" OR "quantum computer"'),
    T("sci", "math", "AI와 수학", "수학 인공지능", r"수학|매스매틱스", "AI math", "AI mathematics", '"theorem proving" OR mathematics'),
    T("sci", "climate", "AI와 기후·에너지", "기후 인공지능", r"기후|에너지|환경|탄소", "AI climate", "AI climate change", 'climate OR "weather forecasting" OR energy'),
    T("sci", "robot", "피지컬 AI·휴머노이드", "피지컬 AI", r"피지컬|로봇|휴머노이드|robot", "humanoid robot", "robotics AI", '"embodied AI" OR "humanoid robot"'),
    T("sci", "space", "AI와 과학의 최전선", "과학 인공지능", r"과학|발견|노벨", "AI scientist", "AI scientific discovery", '"scientific discovery" OR "AI scientist"'),

    # ── AI + 경제경영 ──
    T("biz", "ax", "AI 전환(AX)·기업 도입", "AI 전환", r"AX|AI\s?전환|트랜스포메이션|도입", "enterprise AI", "AI transformation", '"digital transformation" OR "AI adoption" OR enterprise'),
    T("biz", "marketing", "AI 마케팅·콘텐츠", "AI 마케팅", r"마케팅|광고|브랜딩|콘텐츠", "AI marketing", "AI marketing", 'marketing OR advertising OR consumer'),
    T("biz", "invest", "AI 투자·재테크", "AI 투자", r"투자|주식|재테크|부자|돈", "AI stocks", "AI investing", 'finance OR investment OR stock'),
    T("biz", "leader", "AI 리더십·조직", "AI 리더십", r"리더|조직|경영|CEO|팀장", "AI management", "AI leadership", 'leadership OR "organizational change" OR management'),
    T("biz", "sidejob", "AI 부업·수익화", "AI 부업", r"부업|수익|돈\s?버는|월\s?\d+|N잡|전자책", "AI side hustle", "AI side hustle", '"side hustle" OR freelancer OR "gig economy"'),
    T("biz", "solo", "1인 기업·AI 창업", "1인 기업", r"1인|창업|스타트업|솔로", "solo founder", "solopreneur", 'solopreneur OR startup OR entrepreneurship'),
    T("biz", "chips", "AI 반도체·산업 지형", "AI 반도체", r"반도체|엔비디아|nvidia|GPU|빅테크", "Nvidia", "AI semiconductor", 'semiconductor OR GPU OR "AI chip"'),
    T("biz", "strategy", "AI 비즈니스 전략", "AI 비즈니스", r"비즈니스|전략|산업|기업", "AI startup", "AI business strategy", '"business model" OR strategy'),
]


def openalex_query(t: dict) -> str | None:
    if not t.get("en"):
        return None
    return f"({AI_TERMS}) AND ({t['en']})"
