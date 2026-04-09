"""
Trump Truth Social 포스트 분석기
- 주제 분류: 룰 기반 (키워드 매칭)
- 감성 분석: Claude CLI (문맥 이해)
- 캐시로 중복 호출 방지
"""

import json
import re
import subprocess
from collections import Counter
from pathlib import Path

SENTIMENT_CACHE_DIR = Path(__file__).parent / ".cache"
SENTIMENT_CACHE_FILE = SENTIMENT_CACHE_DIR / "sentiments.json"


def _load_sentiment_cache() -> dict:
    if SENTIMENT_CACHE_FILE.exists():
        try:
            return json.loads(SENTIMENT_CACHE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_sentiment_cache(cache: dict):
    SENTIMENT_CACHE_DIR.mkdir(exist_ok=True)
    SENTIMENT_CACHE_FILE.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
    )

# 주제 분류 규칙: (주제명, 키워드 리스트)
TOPIC_RULES: list[tuple[str, list[str]]] = [
    ("Tariff/Trade", ["tariff", "trade", "import", "export", "customs", "duty", "reciprocal"]),
    ("Foreign Policy", ["nato", "china", "russia", "ukraine", "iran", "korea", "israel", "gaza",
                         "military", "war", "peace", "missile", "nuclear", "weapon", "greenland"]),
    ("Economy", ["economy", "jobs", "inflation", "stock", "market", "gdp", "growth",
                  "recession", "debt", "deficit", "tax", "interest rate", "fed "]),
    ("Immigration", ["border", "immigra", "migrant", "asylum", "deport", "alien",
                      "wall", "ice ", "caravan", "visa"]),
    ("MAGA/Rally", ["maga", "rally", "great again", "trump", "2024", "2026", "vote",
                     "election", "win", "victory", "endors"]),
    ("Legal/Justice", ["judge", "court", "trial", "indict", "convict", "jury",
                        "attorney", "doj", "fbi", "prosecut", "law ", "justice"]),
    ("Media/Critics", ["fake news", "media", "cnn", "msnbc", "nyt", "new york times",
                        "reporter", "journalist", "witch hunt", "hoax", "traitor"]),
    ("DOGE/Government", ["doge", "musk", "elon", "government efficiency", "wasteful",
                          "spending", "bureaucra"]),
    ("Social Policy", ["school", "education", "health", "drug", "fentanyl", "crime",
                        "gun", "abortion", "woke", "dei", "trans"]),
    ("Personal Attack", ["loser", "corrupt", "weak", "stupid", "dumb", "pathetic",
                          "disgrace", "failed", "crooked", "deranged", "crazy"]),
]

# 감성 신호
POSITIVE_WORDS = {
    "great", "wonderful", "amazing", "beautiful", "terrific", "fantastic", "best",
    "strong", "incredible", "tremendous", "perfect", "love", "congratulations",
    "victory", "winning", "success", "proud", "honor", "thank", "good",
}
NEGATIVE_WORDS = {
    "terrible", "horrible", "worst", "disaster", "disgrace", "pathetic", "weak",
    "corrupt", "failed", "loser", "stupid", "dumb", "fake", "hoax", "witch hunt",
    "crooked", "deranged", "crazy", "sad", "bad", "shame", "traitor", "stench",
}


def classify_topics(text: str) -> list[str]:
    """포스트의 주제를 분류 (복수 가능)"""
    lower = text.lower()
    topics = []
    for topic, keywords in TOPIC_RULES:
        if any(kw in lower for kw in keywords):
            topics.append(topic)
    return topics if topics else ["General"]


def _calc_intensity(text: str) -> tuple[float, str]:
    """대문자 비율 기반 강도 계산"""
    alpha_chars = [c for c in text if c.isalpha()]
    caps_ratio = sum(1 for c in alpha_chars if c.isupper()) / max(len(alpha_chars), 1)
    intensity = "HIGH" if caps_ratio > 0.5 else "MEDIUM" if caps_ratio > 0.3 else "LOW"
    return round(caps_ratio, 2), intensity


def _fallback_sentiment(text: str) -> dict:
    """룰 기반 빠른 fallback (Claude 호출 없이)"""
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    pos = len(words & POSITIVE_WORDS)
    neg = len(words & NEGATIVE_WORDS)
    caps_ratio, intensity = _calc_intensity(text)
    if pos + neg == 0:
        label = "Neutral"
    elif pos > neg:
        label = "Positive"
    elif neg > pos:
        label = "Negative"
    else:
        label = "Mixed"
    return {"label": label, "reason": "", "caps_ratio": caps_ratio, "intensity": intensity}


def analyze_sentiment_claude(text: str, post_id: str) -> dict:
    """Claude CLI로 감성 분석 (단건, 캐시 적용)"""
    cache = _load_sentiment_cache()
    if post_id in cache:
        return cache[post_id]

    caps_ratio, intensity = _calc_intensity(text)

    prompt = (
        "트럼프의 Truth Social 포스트를 감성 분석해줘. "
        "전체 포스트의 핵심 의도와 문맥을 파악해서 판단해. "
        "예를 들어 누군가를 축하하면서 다른 사람을 공격하는 글이면, 핵심 의도(축하)를 기준으로 판단해. "
        "URL이 포함되어 있으면 URL을 열거나 접속하지 말고, 텍스트 자체만 분석해. "
        "URL만 있는 포스트는 label을 Neutral, reason을 '링크 공유 게시물'로 해줘. "
        "반드시 아래 JSON 형식으로만 응답하고, 다른 텍스트는 절대 붙이지 마.\n"
        '{"label": "Positive" 또는 "Negative" 또는 "Neutral" 또는 "Mixed", '
        '"reason": "한국어로 한 줄 요약"}'
    )

    try:
        result = subprocess.run(
            ["claude", "-p", prompt],
            input=text,
            capture_output=True,
            text=True,
            timeout=300,
            encoding="utf-8",
        )
        if result.returncode == 0 and result.stdout.strip():
            raw = result.stdout.strip()
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                parsed = json.loads(raw[start:end])
                label = parsed.get("label", "Neutral")
                if label not in ("Positive", "Negative", "Neutral", "Mixed"):
                    label = "Neutral"
                sentiment = {
                    "label": label,
                    "reason": parsed.get("reason", ""),
                    "caps_ratio": caps_ratio,
                    "intensity": intensity,
                }
                cache[post_id] = sentiment
                _save_sentiment_cache(cache)
                return sentiment
    except Exception:
        pass

    return {"label": "Neutral", "reason": "", "caps_ratio": caps_ratio, "intensity": intensity}


def analyze_sentiment(text: str, post_id: str = "") -> dict:
    """캐시 히트 → 즉시 반환, 미스 → fallback (서버가 빠르게 뜸)"""
    if post_id:
        cache = _load_sentiment_cache()
        if post_id in cache:
            return cache[post_id]
    return _fallback_sentiment(text)


def extract_mentions(text: str) -> list[str]:
    """텍스트에서 언급된 인물/기관 추출"""
    # 대문자로 시작하는 연속 단어 (이름 패턴)
    names = re.findall(r"(?:(?:President|Senator|Governor|Secretary|Chairman|Rep\.?)\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+", text)
    return list(set(names))


def compute_engagement_score(post: dict) -> dict:
    """참여도 점수 계산"""
    replies = post.get("replies", 0)
    reblogs = post.get("reblogs", 0)
    favorites = post.get("favorites", 0)

    total = replies + reblogs + favorites
    # 가중치: 답글(3x) > 리블로그(2x) > 좋아요(1x)
    weighted = replies * 3 + reblogs * 2 + favorites

    return {
        "total_engagement": total,
        "weighted_score": weighted,
        "reply_ratio": round(replies / max(total, 1), 2),
        "viral_score": round(reblogs / max(favorites, 1), 2),
    }


def analyze_post(post: dict) -> dict:
    """포스트 종합 분석"""
    text = post["text"]
    return {
        **post,
        "topics": classify_topics(text),
        "sentiment": analyze_sentiment(text, post.get("id", "")),
        "mentions": extract_mentions(text),
        "engagement": compute_engagement_score(post),
        "char_count": len(text),
        "word_count": len(text.split()),
        "has_media": len(post.get("media", [])) > 0,
    }


if __name__ == "__main__":
    from fetcher import fetch_archive

    posts = fetch_archive(limit=5)
    for p in posts:
        result = analyze_post(p)
        ts = result["created_at"][:16].replace("T", " ")
        print(f"[{ts}] {result['text'][:60]}...")
        print(f"  Topics: {result['topics']}")
        print(f"  Sentiment: {result['sentiment']['label']} ({result['sentiment']['intensity']})")
        print(f"  Mentions: {result['mentions']}")
        print(f"  Engagement: {result['engagement']['total_engagement']:,}")
        print()
