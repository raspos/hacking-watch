"""Hacking워치 공통 모듈: 경로, 입출력, 기업 사전, 규칙 기반 분류.

LLM 없이 코드로 처리한다(운영비 0원). 분류 규칙은 제목 키워드 기반이며,
애매한 경우는 자동 반영하지 않고 검토 대기(candidates)로 보낸다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import re
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE = ROOT / "site"
KST = dt.timezone(dt.timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; databrew-hacking-watch/1.0; +https://hacking.databrew.co.kr)"


def now_kst() -> dt.datetime:
    return dt.datetime.now(KST)


def read_json(path: pathlib.Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: pathlib.Path, obj, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(obj, ensure_ascii=False, indent=1)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(path)


def fetch(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def sha(text: str, n: int = 12) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:n]


# ── 언론사 ─────────────────────────────────────────────────────────────
OUTLETS = {
    "yna.co.kr": ("연합뉴스", 1),
    "newsis.com": ("뉴시스", 1),
    "news1.kr": ("뉴스1", 1),
    "joongang.co.kr": ("중앙일보", 2),
}
OUTLET_NAMES = {v[0]: k for k, v in OUTLETS.items()}


def outlet_of(url_or_name: str) -> tuple[str, int] | None:
    s = url_or_name or ""
    for dom, val in OUTLETS.items():
        if dom in s or val[0] == s.strip():
            return val
    return None


# ── 기업 사전(업권 분류) ──────────────────────────────────────────────
# (정식명, 업권, 기업집단, [별칭...]) — 별칭은 제목 매칭에 쓴다. 긴 이름을 먼저 매칭한다.
COMPANIES = [
    # 은행
    ("KB국민은행", "은행", "KB금융", ["국민은행"]),
    ("신한은행", "은행", "신한금융", []),
    ("하나은행", "은행", "하나금융", []),
    ("우리은행", "은행", "우리금융", []),
    ("NH농협은행", "은행", "농협금융", ["농협은행"]),
    ("IBK기업은행", "은행", "기업은행", ["기업은행"]),
    ("카카오뱅크", "은행", "카카오", ["카뱅"]),
    ("케이뱅크", "은행", "KT", []),
    ("토스뱅크", "은행", "비바리퍼블리카", []),
    ("SC제일은행", "은행", "스탠다드차타드", ["제일은행"]),
    ("한국씨티은행", "은행", "씨티", ["씨티은행"]),
    ("iM뱅크", "은행", "iM금융", ["대구은행"]),
    ("BNK부산은행", "은행", "BNK금융", ["부산은행"]),
    ("BNK경남은행", "은행", "BNK금융", ["경남은행"]),
    ("광주은행", "은행", "JB금융", []),
    ("전북은행", "은행", "JB금융", []),
    ("제주은행", "은행", "신한금융", []),
    ("Sh수협은행", "은행", "수협", ["수협은행"]),
    ("KDB산업은행", "은행", "산업은행", ["산업은행"]),
    # 카드
    ("롯데카드", "카드", "MBK파트너스", []),
    ("신한카드", "카드", "신한금융", []),
    ("삼성카드", "카드", "삼성", []),
    ("현대카드", "카드", "현대차", []),
    ("KB국민카드", "카드", "KB금융", ["국민카드"]),
    ("우리카드", "카드", "우리금융", []),
    ("하나카드", "카드", "하나금융", []),
    ("BC카드", "카드", "KT", ["비씨카드"]),
    ("NH농협카드", "카드", "농협금융", ["농협카드"]),
    # 증권
    ("미래에셋증권", "증권", "미래에셋", []),
    ("한국투자증권", "증권", "한국투자금융", ["한투증권"]),
    ("NH투자증권", "증권", "농협금융", []),
    ("삼성증권", "증권", "삼성", []),
    ("KB증권", "증권", "KB금융", []),
    ("키움증권", "증권", "다우키움", []),
    ("신한투자증권", "증권", "신한금융", []),
    ("하나증권", "증권", "하나금융", []),
    ("메리츠증권", "증권", "메리츠금융", []),
    ("대신증권", "증권", "대신", []),
    ("유안타증권", "증권", "유안타", []),
    ("한화투자증권", "증권", "한화", []),
    ("교보증권", "증권", "교보생명", []),
    ("토스증권", "증권", "비바리퍼블리카", []),
    ("카카오페이증권", "증권", "카카오", []),
    ("LS증권", "증권", "LS", []),
    ("DB증권", "증권", "DB", ["DB금융투자"]),
    ("현대차증권", "증권", "현대차", []),
    ("IBK투자증권", "증권", "기업은행", []),
    ("SK증권", "증권", "SK", []),
    ("유진투자증권", "증권", "유진", []),
    ("iM증권", "증권", "iM금융", []),
    ("신영증권", "증권", "신영", []),
    ("다올투자증권", "증권", "다올", []),
    ("상상인증권", "증권", "상상인", []),
    ("BNK투자증권", "증권", "BNK금융", []),
    ("우리투자증권", "증권", "우리금융", []),
    # 보험
    ("삼성생명", "보험", "삼성", []),
    ("한화생명", "보험", "한화", []),
    ("교보생명", "보험", "교보생명", []),
    ("삼성화재", "보험", "삼성", []),
    ("현대해상", "보험", "현대해상", []),
    ("DB손해보험", "보험", "DB", ["DB손보"]),
    ("KB손해보험", "보험", "KB금융", ["KB손보"]),
    ("메리츠화재", "보험", "메리츠금융", []),
    ("롯데손해보험", "보험", "JKL파트너스", ["롯데손보"]),
    ("흥국생명", "보험", "태광", []),
    ("흥국화재", "보험", "태광", []),
    ("미래에셋생명", "보험", "미래에셋", []),
    ("동양생명", "보험", "우리금융", []),
    ("ABL생명", "보험", "우리금융", []),
    ("신한라이프", "보험", "신한금융", []),
    ("NH농협생명", "보험", "농협금융", ["농협생명"]),
    ("NH농협손해보험", "보험", "농협금융", ["농협손보"]),
    ("SGI서울보증", "보험", "SGI서울보증", ["서울보증보험", "서울보증"]),
    ("AIA생명", "보험", "AIA", []),
    ("라이나생명", "보험", "처브", []),
    ("하나생명", "보험", "하나금융", []),
    ("KB라이프", "보험", "KB금융", ["KB라이프생명"]),
    ("한화손해보험", "보험", "한화", ["한화손보"]),
    ("하나손해보험", "보험", "하나금융", ["하나손보"]),
    ("캐롯손해보험", "보험", "한화", ["캐롯손보"]),
    ("코리안리", "보험", "코리안리", []),
    # 저축은행·상호금융
    ("SBI저축은행", "저축은행", "SBI", []),
    ("OK저축은행", "저축은행", "OK금융", []),
    ("웰컴저축은행", "저축은행", "웰컴금융", []),
    ("페퍼저축은행", "저축은행", "페퍼", []),
    ("한국투자저축은행", "저축은행", "한국투자금융", []),
    ("애큐온저축은행", "저축은행", "애큐온", []),
    ("다올저축은행", "저축은행", "다올", []),
    ("상상인저축은행", "저축은행", "상상인", []),
    ("새마을금고", "상호금융", "새마을금고", ["MG새마을금고"]),
    ("신협", "상호금융", "신협", ["신용협동조합"]),
    # 캐피탈·대부
    ("현대캐피탈", "캐피탈·대부", "현대차", []),
    ("웰컴금융그룹", "캐피탈·대부", "웰컴금융", ["웰컴금융"]),
    # 전자금융·핀테크
    ("비바리퍼블리카(토스)", "전자금융", "비바리퍼블리카", ["토스", "비바리퍼블리카"]),
    ("카카오페이", "전자금융", "카카오", []),
    ("네이버페이", "전자금융", "네이버", ["네이버파이낸셜"]),
    ("NHN페이코", "전자금융", "NHN", ["페이코"]),
    ("업비트(두나무)", "가상자산", "두나무", ["업비트", "두나무"]),
    ("빗썸", "가상자산", "빗썸", []),
    # 금융 인프라·유관기관
    ("한국거래소", "금융인프라", "한국거래소", ["한국거래소"]),
    ("코스콤", "금융인프라", "코스콤", []),
    ("한국예탁결제원", "금융인프라", "예탁결제원", ["예탁결제원"]),
    ("금융결제원", "금융인프라", "금융결제원", []),
    ("금융보안원", "금융인프라", "금융보안원", []),
    ("금융투자협회", "금융인프라", "금융투자협회", ["금투협"]),
    ("에프앤가이드", "금융인프라", "에프앤가이드", []),
    # 연쇄 침해로 새로 등장한 회사들
    ("노무라금융투자", "증권", "노무라", []),
    ("미래에셋자산운용", "증권", "미래에셋", ["미래에셋운용", "미래운용"]),
    ("악사손해보험", "보험", "악사", ["악사손보", "AXA손해보험"]),
    ("산은캐피탈", "캐피탈·대부", "산업은행", []),
    ("DB저축은행", "저축은행", "DB", []),
    ("하나저축은행", "저축은행", "하나금융", []),
    ("예가람저축은행", "저축은행", "태광", ["예가람"]),
    ("바로저축은행", "저축은행", "바로", []),
    ("한양증권", "증권", "한양", []),
    ("고팍스", "가상자산", "스트리미", ["스트리미"]),
    ("프라뱅", "가상자산", "프라뱅", []),
    ("플라이빗", "가상자산", "한국디지털거래소", []),
    ("줌펀드", "전자금융", "줌펀드", []),
    ("이나인페이", "전자금융", "이나인페이", []),
    ("코인원", "가상자산", "코인원", []),
    ("페이허브", "전자금융", "페이허브", []),
    ("NHN KCP", "전자금융", "NHN", ["NHN케이씨피", "KCP"]),
]

SECTORS = ["은행", "카드", "증권", "보험", "저축은행", "상호금융", "캐피탈·대부", "전자금융", "가상자산", "금융인프라", "기타"]

_ALIAS = sorted(((alias, c[0]) for c in COMPANIES for alias in [c[0], *c[3]]), key=lambda x: -len(x[0]))
COMPANY_INFO = {c[0]: {"name": c[0], "sector": c[1], "group": c[2]} for c in COMPANIES}

# 별칭 중 너무 일반적인 말은 앞뒤 문맥이 있어야 매칭한다.
_LOOSE = {"토스", "신협", "서울보증", "제일은행", "카뱅", "예가람", "스트리미"}


def find_companies(text: str) -> list[str]:
    found, used = [], []
    for alias, name in _ALIAS:
        for m in re.finditer(re.escape(alias), text):
            span = (m.start(), m.end())
            if any(a <= span[0] < b or a < span[1] <= b for a, b in used):
                continue
            before = text[span[0] - 1:span[0]] if span[0] else ""
            after = text[span[1]:span[1] + 1]
            if alias in _LOOSE or len(alias) <= 3:
                # 짧은 별칭은 다른 낱말의 일부가 아닐 때만(미토스·협의체 등 오탐 방지)
                if before and re.match(r"[가-힣A-Za-z]", before):
                    continue
                if alias in _LOOSE and after and re.match(r"[가-힣]", after) and after not in "는도가의에서와과을를이":
                    continue
            used.append(span)
            if name not in found:
                found.append(name)
            break
    return found


# ── 키워드 ────────────────────────────────────────────────────────────
SECURITY_WORDS = ["해킹", "유출", "랜섬웨어", "침해", "사이버공격", "사이버 공격", "디도스", "DDoS", "악성코드",
                  "전산망 침입", "보안 사고", "보안사고", "개인정보", "정보보호", "탈취", "도용", "부정 접속", "무단 접근", "취약점", "다크웹"]
FIN_WORDS = ["금융", "은행", "증권", "카드", "보험", "저축은행", "캐피탈", "금감원", "금융감독원", "금융위", "금융당국",
             "금융보안원", "페이", "전자금융", "핀테크", "거래소", "MTS", "HTS", "상호금융", "새마을금고", "신협", "대부"]
FOREIGN_WORDS = ["미국", "일본", "중국", "영국", "유럽", "해외", "글로벌", "FBI", "북한", "러시아", "홍콩", "대만", "호주", "인도"]

NEWS_TYPES = ["신규 해킹 사고", "피해 규모 확인", "추가 피해 발생", "금융당국 조사", "과징금 및 제재", "고객 보상",
              "보안 정책", "보안 투자", "해외 주요 해킹"]

_TYPE_RULES = [
    ("과징금 및 제재", ["과징금", "과태료", "제재", "징계", "영업정지", "기관경고", "중징계", "처분", "고발", "기소", "송치"]),
    ("고객 보상", ["보상", "배상", "환불", "피해 구제", "피해구제", "무상", "연회비 면제", "위로금"]),
    ("추가 피해 발생", ["추가 유출", "추가 피해", "추가로", "늘어", "확대", "불어나", "또 유출", "또 해킹", "재차", "두 번째", "2차 피해"]),
    ("금융당국 조사", ["검사", "조사", "현장점검", "점검 착수", "수시검사", "합동조사", "민관합동"]),
    ("피해 규모 확인", ["확인", "집계", "명 유출", "만명", "만 명", "건 유출", "규모"]),
    ("보안 투자", ["보안 투자", "정보보호 투자", "보안 예산", "정보보호 공시", "CISO", "보안 인력"]),
    ("보안 정책", ["대책", "제도", "법안", "개정", "가이드라인", "의무화", "강화 방안", "로드맵", "망분리", "징벌적"]),
]

# 뚫린 곳(침해 지점): 회사·당국이 공개한 '어느 시스템이 침해됐는지' 기준. 공격 수법보다 공개 범위가 넓다.
BREACH_POINTS = ["고객용 홈페이지·앱", "부가·연계 서비스", "직원 업무 시스템", "위탁·협력 업체",
                 "가상자산·자금 이체", "전산망(랜섬웨어 등)", "디도스(접속 장애)", "내부 직원", "공개 안 됨"]
ATTACK_TYPES = ["웹 시스템 취약점", "인증·계정 관리 취약점", "랜섬웨어", "위탁업체·공급망 침해", "악성코드", "내부자", "기타", "미확인"]


def classify_news(title: str, companies: list[str]) -> str:
    t = title
    is_foreign = any(w in t for w in FOREIGN_WORDS) and not companies
    if is_foreign and any(w in t for w in ["해킹", "랜섬웨어", "유출"]):
        return "해외 주요 해킹"
    for typ, words in _TYPE_RULES:
        if any(w in t for w in words):
            return typ
    if companies and any(w in t for w in ["해킹", "유출", "랜섬웨어", "침해", "탈취"]):
        return "신규 해킹 사고"
    return "보안 정책"


def is_relevant(title: str) -> bool:
    """금융권 보안 관련 기사인지(제목 기준). 해외 해킹은 금융 맥락이 있을 때만."""
    if not any(w in title for w in SECURITY_WORDS):
        return False
    if find_companies(title):
        return True
    return any(w in title for w in FIN_WORDS)


_NUM_RE = re.compile(r"(\d[\d,\.]*)\s*(만|천|억)?\s*(명|건|원)")


def extract_figures(title: str) -> list[dict]:
    """제목 속 수치(명·건·원)를 뽑는다. 후보 판단용일 뿐 확정값으로 쓰지 않는다."""
    out = []
    for m in _NUM_RE.finditer(title.replace(" 만", "만")):
        raw, mul, unit = m.groups()
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        v *= {"만": 1e4, "천": 1e3, "억": 1e8, None: 1}[mul]
        out.append({"value": int(v), "unit": unit, "text": m.group(0)})
    return out


def norm_title(t: str) -> str:
    t = re.sub(r"\s*[-|]\s*(연합뉴스|뉴시스|뉴스1|중앙일보|NEWSIS|news1)\s*$", "", t)
    t = re.sub(r"\[[^\]]{1,12}\]|\([^)]{1,8}\)|<[^>]{1,10}>", " ", t)  # [속보] (종합) <뉴스> 등
    t = re.sub(r"[\"'“”‘’…·,.!?]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def title_tokens(t: str) -> set[str]:
    return {w for w in norm_title(t).split() if len(w) >= 2}


def similar(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))
