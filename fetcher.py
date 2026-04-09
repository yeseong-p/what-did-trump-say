"""
Trump Truth Social 포스트 수집기
- CNN 아카이브(5분마다 갱신)에서 데이터를 가져옴
- 새 포스트 감지 시 콜백 호출
"""

import json
import re
import time
import threading
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

ARCHIVE_URL = "https://ix.cnn.io/data/truth-social/truth_archive.json"
POLL_INTERVAL = 120  # 2분


class _HTMLStripper(HTMLParser):
    """HTML 태그를 제거하고 텍스트만 추출"""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str):
        self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts).strip()


def strip_html(html: str) -> str:
    s = _HTMLStripper()
    s.feed(html)
    return s.get_text()


def fetch_archive(limit: int = 200) -> list[dict]:
    """CNN 아카이브에서 최신 포스트를 가져옴"""
    req = urllib.request.Request(
        ARCHIVE_URL,
        headers={"User-Agent": "TrumpTruthDashboard/1.0"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())

    posts = []
    for raw in data[:limit]:
        posts.append(
            {
                "id": raw["id"],
                "created_at": raw["created_at"],
                "text": strip_html(raw["content"]),
                "url": raw["url"],
                "media": raw.get("media", []),
                "replies": raw.get("replies_count", 0),
                "reblogs": raw.get("reblogs_count", 0),
                "favorites": raw.get("favourites_count", 0),
            }
        )
    return posts


def detect_new_posts(
    posts: list[dict], last_seen_id: str | None
) -> list[dict]:
    """last_seen_id 이후의 새 포스트만 반환"""
    if last_seen_id is None:
        return posts[:1] if posts else []

    new = []
    for p in posts:
        if p["id"] == last_seen_id:
            break
        new.append(p)
    return new


class TruthPoller:
    """백그라운드 스레드로 주기적으로 새 포스트를 감지"""

    def __init__(self, on_new_posts=None, interval: int = POLL_INTERVAL):
        self.interval = interval
        self.on_new_posts = on_new_posts
        self.last_seen_id: str | None = None
        self._stop = threading.Event()

    def poll_once(self) -> list[dict]:
        """한 번 폴링하여 새 포스트 반환"""
        posts = fetch_archive()
        new = detect_new_posts(posts, self.last_seen_id)
        if posts:
            self.last_seen_id = posts[0]["id"]
        if new and self.on_new_posts:
            self.on_new_posts(new)
        return new

    def run(self):
        """폴링 루프 (블로킹)"""
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception as e:
                print(f"[Poller] Error: {e}")
            self._stop.wait(self.interval)

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.run, daemon=True)
        t.start()
        return t

    def stop(self):
        self._stop.set()


if __name__ == "__main__":
    posts = fetch_archive(limit=5)
    for p in posts:
        ts = p["created_at"][:16].replace("T", " ")
        print(f"[{ts}] {p['text'][:80]}...")
        print(f"  Replies:{p['replies']}  Reblogs:{p['reblogs']}  Favs:{p['favorites']}")
        print()
