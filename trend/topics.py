"""IT 도서 주제 분류 사전.

제목·부제·태그·소개 글에 들어 있는 키워드로 주제를 붙인다(복수 가능).
새 주제가 뜨면 여기 TOPICS에 한 줄 추가하면 된다. 앞에 있을수록 우선순위가 높다.
"""
from __future__ import annotations

import re

# (주제명, [키워드...])  — 키워드는 소문자/공백 제거 기준으로 비교
TOPICS: list[tuple[str, list[str]]] = [
    ("AI 코딩·에이전트", ["클로드코드", "claudecode", "바이브코딩", "vibecoding", "커서", "cursor", "코덱스", "codex",
                     "에이전트", "agent", "agentic", "mcp", "하네스", "sdd", "스펙주도", "코파일럿", "copilot", "안티그래비티"]),
    ("생성형 AI 활용", ["챗gpt", "chatgpt", "gpt", "제미나이", "gemini", "클로드", "claude", "프롬프트", "생성형", "노트북lm",
                   "notebooklm", "퍼플렉시티", "젠스파크", "ai활용", "ai비서", "업무자동화", "ai업무", "ai로"]),
    ("AI 이미지·영상·콘텐츠", ["미드저니", "midjourney", "이미지생성", "영상생성", "숏폼", "소라", "sora", "suno", "수노",
                        "캡컷", "나노바나나", "콘텐츠제작", "ai영상", "ai이미지", "유튜브채널", "유튜브운영"]),
    ("LLM·딥러닝 개발", ["llm", "rag", "랭체인", "langchain", "파인튜닝", "트랜스포머", "transformer", "딥러닝", "머신러닝",
                    "신경망", "pytorch", "파이토치", "텐서플로", "허깅페이스", "강화학습", "컨텍스트엔지니어링"]),
    ("AI 교양·트렌드", ["ai2027", "ai2026", "트렌드", "인공지능의", "ai시대", "특이점", "agi", "미래", "사회사", "윤리"]),
    ("파이썬·프로그래밍 입문", ["파이썬", "python", "점프투", "코딩입문", "프로그래밍입문", "혼자공부하는", "doit", "자바스크립트",
                       "javascript", "c언어", "자바", "java", "코틀린", "kotlin", "러스트", "rust", "go언어", "타입스크립트"]),
    ("데이터 분석·SQL", ["데이터분석", "데이터사이언스", "sql", "판다스", "pandas", "통계", "시각화", "태블로", "powerbi", "파워bi",
                     "빅데이터", "데이터엔지니어링"]),
    ("엑셀·오피스·노션", ["엑셀", "excel", "파워포인트", "ppt", "한글", "워드", "오피스", "노션", "notion", "구글시트", "스프레드시트",
                    "vba", "파워쿼리"]),
    ("자격증·수험", ["자격증", "기사", "산업기사", "기능사", "컴활", "컴퓨터활용능력", "정보처리", "sqld", "adsp", "adp",
                 "itq", "gtq", "diat", "리눅스마스터", "네트워크관리사", "필기", "실기", "기출", "시나공", "이기적", "aws자격",
                 "aice", "빅데이터분석기사"]),
    ("웹·앱 개발", ["리액트", "react", "next.js", "nextjs", "프론트엔드", "백엔드", "스프링", "spring", "웹개발", "html", "css",
                "플러터", "flutter", "안드로이드", "ios", "스위프트", "swift", "node", "풀스택", "앱개발", "웹앱"]),
    ("클라우드·인프라·DevOps", ["aws", "클라우드", "도커", "docker", "쿠버네티스", "kubernetes", "devops", "리눅스", "linux", "테라폼",
                         "인프라", "네트워크", "서버", "msa"]),
    ("소프트웨어 설계·실무", ["리팩터링", "클린코드", "아키텍처", "설계", "테스트", "tdd", "디자인패턴", "알고리즘", "자료구조",
                       "코딩테스트", "코테", "시스템디자인", "개발자", "면접", "git", "깃"]),
    ("보안·해킹", ["보안", "해킹", "시큐어", "모의해킹", "침해", "포렌식", "암호"]),
    ("디자인·UX·노코드", ["피그마", "figma", "ux", "ui", "디자인", "포토샵", "일러스트레이터", "노코드", "nocode", "로우코드",
                     "캔바", "canva", "프레이머"]),
    ("게임·메이커·로봇", ["유니티", "unity", "언리얼", "게임", "아두이노", "라즈베리", "로봇", "3d프린팅", "마인크래프트", "엔트리", "스크래치"]),
    ("IT 비즈니스·기획", ["기획", "pm", "프로덕트", "스타트업", "마케팅", "비즈니스", "디지털전환", "그로스", "1인사업", "수익화"]),
]

LEVEL_WORDS = {
    "입문·초보": ["입문", "처음", "초보", "첫", "기초", "쉽게", "쉬운", "누구나", "왕초보", "시작하기", "혼자", "생초보", "비전공"],
    "실무·활용": ["실무", "활용", "실전", "업무", "바로", "써먹는", "현업", "프로젝트"],
    "심화·전문": ["심화", "고급", "마스터", "완벽", "전문가", "deep", "깊이", "내부", "원리", "아키텍처"],
}

STOPWORDS = set("""
있는 하는 위한 함께 모든 이제 바로 한 권 권으로 the and with for of to in a 책 가이드 까지 부터 에서 으로 하기 하는법
제대로 진짜 정말 이렇게 만드는 배우는 끝내는 시작하는 사람 사람은 ai를 것 수 더 잘 및 등 이 그 저 것들
반영 시작하기 시작 일과 일상 온라인 몰라도 제작 하루 만에 콘텐츠 최신 완벽 실습 예제 방법 활용법 활용 정리 핵심 기본 기본서
필기 실기 총정리 문제집 끝내는 만드는 몰라도 우리 쓰는 요즘 제공 위해 통해 알려주는 담은 완성 업무 나만의 쉽게 쉬운 처음 따라 하며 하나 만들기 누구나 모두 모두를 위한 만드는법
""".split())

JOSA = ("까지", "부터", "으로", "에서", "에게", "처럼", "보다", "를", "을")


def _strip_josa(w: str) -> str:
    for j in JOSA:
        if len(w) > len(j) + 1 and w.endswith(j):
            return w[: -len(j)]
    return w


def norm(s: str) -> str:
    return re.sub(r"[\s·\-_/:,.!?'\"()\[\]<>《》〈〉]", "", (s or "").lower())


def classify(text: str, max_topics: int = 2) -> list[str]:
    t = norm(text)
    hits: list[tuple[int, int, str]] = []
    for idx, (name, kws) in enumerate(TOPICS):
        score = sum(t.count(norm(k)) for k in kws)
        if score:
            hits.append((-score, idx, name))
    hits.sort()
    return [h[2] for h in hits[:max_topics]] or ["기타 IT"]


def level_of(text: str) -> list[str]:
    t = norm(text)
    return [lv for lv, ws in LEVEL_WORDS.items() if any(norm(w) in t for w in ws)]


def title_tokens(title: str) -> list[str]:
    toks = re.findall(r"[A-Za-z][A-Za-z0-9.+#]*|[가-힣]{2,}|\d{4}", title or "")
    out = []
    for w in toks:
        if re.match(r"[가-힣]", w):
            w = _strip_josa(w)
        lw = w.lower()
        if lw in STOPWORDS or len(lw) < 2:
            continue
        out.append(w if re.match(r"[A-Za-z]", w) is None else w.upper() if len(w) <= 4 else w)
    return out


# ───────────── 세부 주제(편집자 추천용) ─────────────
# (세부 주제, 상위 분야, [키워드], 옵션)  옵션: title_only=제목에서만 찾기, exclude=제목에 있으면 제외
SUBTOPICS: list[tuple[str, str, list[str], dict]] = [
    ("클로드 코드", "AI 코딩·에이전트", ["클로드코드", "claudecode"], {}),
    ("바이브 코딩", "AI 코딩·에이전트", ["바이브코딩", "vibecoding"], {}),
    ("하네스·스펙 주도 개발", "AI 코딩·에이전트", ["하네스", "sdd", "스펙주도", "컨텍스트엔지니어링"], {}),
    ("AI 에이전트·MCP", "AI 코딩·에이전트", ["에이전틱", "에이전트", "agent", "mcp"], {}),
    ("AI 코딩 도구(커서·코덱스 등)", "AI 코딩·에이전트", ["커서", "cursor", "코덱스", "codex", "코파일럿", "copilot", "안티그래비티"], {}),
    ("클로드 활용", "생성형 AI 활용", ["클로드", "claude"], {"title_only": True, "exclude": ["클로드코드", "claudecode"]}),
    ("챗GPT·여러 AI 함께 쓰기", "생성형 AI 활용", ["챗gpt", "chatgpt", "gpt"], {"title_only": True}),
    ("제미나이·노트북LM", "생성형 AI 활용", ["제미나이", "gemini", "노트북lm", "notebooklm"], {"title_only": True}),
    ("프롬프트 작성", "생성형 AI 활용", ["프롬프트"], {"title_only": True, "exclude": ["프롬프트활용능력"]}),
    ("AI 업무 자동화", "생성형 AI 활용", ["자동화", "코워크", "n8n", "커넥터", "워크플로"], {}),
    ("직장인 AI 업무 활용", "생성형 AI 활용", ["직장인", "일잘", "일잘하는", "일잘러", "업무", "현장에서"], {"title_only": True, "exclude": ["교사"]}),
    ("AI 재테크·투자", "생성형 AI 활용", ["주식", "투자", "재테크"], {"title_only": True}),
    ("교사용 AI·에듀테크", "교육·학습", ["교사", "에듀테크", "학급", "교육과정", "학교"], {"title_only": True}),
    ("유아·어린이 AI", "교육·학습", ["유아", "어린이", "초등", "유치원"], {"title_only": True}),
    ("공무원·공공 AI", "생성형 AI 활용", ["공무원", "공공기관"], {"title_only": True}),
    ("AI 영상·음악 제작", "AI 이미지·영상·콘텐츠", ["영상", "음악", "suno", "수노", "캡컷", "숏폼"], {"title_only": True, "exclude": ["동영상강의"]}),
    ("AI 디자인", "AI 이미지·영상·콘텐츠", ["디자인", "캔바", "canva", "피그마", "figma", "힉스필드"], {"title_only": True}),
    ("AI 사회·미래 전망", "AI 교양·트렌드", ["ai사회", "미래", "특이점", "ai2027", "신의탄생", "ai강의", "종말"], {"title_only": True}),
    ("AI 윤리·리터러시", "AI 교양·트렌드", ["윤리", "질문력", "배워야", "이상한ai", "속이는", "생각하는가", "생각한다"], {"title_only": True}),
    ("LLM 원리·구현", "LLM·딥러닝 개발", ["llm", "트랜스포머", "transformer", "딥러닝", "머신러닝"], {"title_only": True}),
    ("RAG·온톨로지·AI 엔지니어링", "LLM·딥러닝 개발", ["rag", "온톨로지", "랭체인", "langchain", "ai엔지니어"], {"title_only": True}),
    ("컴퓨터활용능력", "자격증·수험", ["컴활", "컴퓨터활용능력"], {"title_only": True}),
    ("정보처리기사", "자격증·수험", ["정보처리"], {"title_only": True}),
    ("정보보안기사", "자격증·수험", ["정보보안"], {"title_only": True}),
    ("데이터 자격증(ADsP·빅분기·SQLD)", "자격증·수험", ["adsp", "빅데이터분석기사", "sqld", "adp"], {"title_only": True}),
    ("전산회계·세무", "자격증·수험", ["전산회계", "전산세무", "회계운용사"], {"title_only": True}),
    ("AI 자격증(AI-POT·AICE)", "자격증·수험", ["aipot", "프롬프트활용능력", "aice"], {"title_only": True}),
    ("실무 엑셀", "엑셀·오피스·노션", ["엑셀", "excel"], {"title_only": True}),
    ("구글 시트·노션", "엑셀·오피스·노션", ["구글시트", "노션", "notion", "스프레드시트"], {"title_only": True}),
    ("파이썬 입문", "파이썬·프로그래밍 입문", ["파이썬", "python"], {"title_only": True}),
    ("C·자바 등 언어 입문", "파이썬·프로그래밍 입문", ["c언어", "자바", "java", "코틀린", "러스트", "rust"], {"title_only": True}),
    ("컴퓨터 구조·CS 기초", "파이썬·프로그래밍 입문", ["컴퓨터구조", "운영체제", "자료구조", "알고리즘"], {"title_only": True}),
    ("데이터 시스템 설계", "소프트웨어 설계·실무", ["데이터중심", "시스템디자인", "아키텍처", "설계"], {"title_only": True}),
    ("블로그·마케팅 수익화", "IT 비즈니스·기획", ["블로그", "마케팅", "수익화", "스마트스토어"], {"title_only": True}),
    ("노코드 앱 만들기", "웹·앱 개발", ["웹앱", "앱만들기", "앱스토어", "앱개발"], {"title_only": True}),
]

# 독자층 단서(제목·부제)
AUDIENCES: dict[str, list[str]] = {
    "교사": ["교사", "선생님", "에듀테크", "학급"],
    "직장인": ["직장인", "일잘러", "일잘하는", "퇴근", "현장에서", "업무"],
    "개발자": ["개발자", "엔지니어", "엔지니어링"],
    "비전공자·입문자": ["비전공", "누구나", "몰라도", "처음", "초보", "혼자공부", "입문", "doit", "된다"],
    "수험생": ["필기", "실기", "기출", "합격", "기본서"],
    "어린이·학부모": ["유아", "어린이", "초등", "유치원", "아이와", "우리아이"],
    "공무원": ["공무원"],
    "마케터·크리에이터": ["마케팅", "블로그", "크리에이터", "창작자", "유튜브"],
    "투자자": ["주식", "투자"],
}


def subtopics_of(title: str, subtitle: str = "", tags: list[str] | None = None) -> list[str]:
    t, full = norm(title), norm(" ".join([title, subtitle, " ".join(tags or [])]))
    out = []
    for name, _parent, kws, opt in SUBTOPICS:
        hay = t if opt.get("title_only") else full
        if any(norm(e) in t for e in opt.get("exclude", [])):
            continue
        if any(norm(k) in hay for k in kws):
            out.append(name)
    return out


def audiences_of(text: str) -> list[str]:
    t = norm(text)
    return [a for a, ws in AUDIENCES.items() if any(norm(w) in t for w in ws)]
