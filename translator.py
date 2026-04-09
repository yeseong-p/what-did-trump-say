"""
Claude CLI를 이용한 트럼프 포스트 한국어 번역기
- 번역 결과를 로컬 캐시에 저장하여 중복 호출 방지
- subprocess로 claude CLI 호출
"""

import json
import os
import subprocess
from pathlib import Path

CACHE_DIR = Path(__file__).parent / ".cache"
CACHE_FILE = CACHE_DIR / "translations.json"


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_cache(cache: dict):
    CACHE_DIR.mkdir(exist_ok=True)
    CACHE_FILE.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _is_url_only(text: str) -> bool:
    """텍스트가 URL만으로 구성되어 있는지 확인"""
    stripped = text.strip()
    if not stripped:
        return True
    # URL 제거 후 남는 텍스트가 있는지 확인
    import re
    remaining = re.sub(r'https?://\S+', '', stripped).strip()
    return len(remaining) < 5


def translate_post(text: str, post_id: str) -> str:
    """Claude CLI로 트럼프 포스트를 한국어로 번역"""
    cache = _load_cache()
    if post_id in cache:
        return cache[post_id]

    if _is_url_only(text):
        result = "(링크만 포함된 게시물)"
        cache[post_id] = result
        _save_cache(cache)
        return result

    prompt = (
        "트럼프의 Truth Social 게시물을 한국어로 번역해줘. "
        "자연스러운 한국어로 번역하되, 트럼프 특유의 어조와 말투를 살려줘. "
        "대문자로 강조된 부분은 한국어에서도 강한 어조로 표현해줘. "
        "고유명사(인물, 기관, 지명)는 널리 알려진 한국어 표기가 있으면 한국어로, 없으면 영어 그대로 써줘. "
        "URL이 포함되어 있으면 URL은 그대로 두고 나머지 텍스트만 번역해. "
        "URL을 열거나 접속하려고 하지 마. 텍스트 그 자체만 번역해. "
        "번역문만 출력하고, 설명이나 부연은 절대 붙이지 마."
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
            translation = result.stdout.strip()
            cache[post_id] = translation
            _save_cache(cache)
            return translation
        return "[Translation failed]"
    except subprocess.TimeoutExpired:
        return "[Translation timeout]"
    except Exception as e:
        return f"[Translation error: {e}]"


def translate_posts_batch(posts: list[dict], max_count: int = 10) -> dict:
    """여러 포스트를 번역하고 {post_id: translation} 반환"""
    results = {}
    cache = _load_cache()

    to_translate = []
    for p in posts[:max_count]:
        pid = p["id"]
        if pid in cache:
            results[pid] = cache[pid]
        else:
            to_translate.append(p)

    for p in to_translate:
        translation = translate_post(p["text"], p["id"])
        results[p["id"]] = translation

    return results


if __name__ == "__main__":
    from fetcher import fetch_archive

    posts = fetch_archive(limit=3)
    for p in posts:
        print(f"[EN] {p['text'][:80]}...")
        translation = translate_post(p["text"], p["id"])
        print(f"[KR] {translation[:80]}...")
        print()
