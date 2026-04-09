"""
FastAPI 백엔드: REST API + WebSocket
- /api/posts: 분석된 포스트 목록
- /api/translate/{post_id}: 개별 포스트 번역
- /ws: WebSocket으로 새 포스트 실시간 푸시
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from fetcher import fetch_archive
from analyzer import analyze_post, analyze_sentiment_claude, _load_sentiment_cache
from translator import translate_post

KST = timezone(timedelta(hours=9))

# ─── State ───
posts_cache: list[dict] = []
last_seen_id: str | None = None
connected_clients: list[WebSocket] = []


async def enrich_sentiments():
    """백그라운드: 캐시 미스인 포스트를 Claude로 점진 분석"""
    global posts_cache
    cache = _load_sentiment_cache()
    for i, p in enumerate(posts_cache):
        if p["id"] not in cache:
            # 블로킹 호출을 이벤트 루프 밖에서 실행
            sentiment = await asyncio.to_thread(
                analyze_sentiment_claude, p["text"], p["id"]
            )
            posts_cache[i]["sentiment"] = sentiment
            # 10개마다 클라이언트에 갱신 알림
            if (i + 1) % 10 == 0 and connected_clients:
                msg = json.dumps({"type": "refresh"}, ensure_ascii=False)
                for ws in connected_clients[:]:
                    try:
                        await ws.send_text(msg)
                    except Exception:
                        connected_clients.remove(ws)


async def poll_loop():
    """백그라운드: 2분마다 새 포스트 감지 → WebSocket 브로드캐스트"""
    global posts_cache, last_seen_id
    first_run = True
    while True:
        try:
            raw = fetch_archive(limit=200)
            posts_cache = [analyze_post(p) for p in raw]

            new_posts = []
            if last_seen_id is None:
                last_seen_id = posts_cache[0]["id"] if posts_cache else None
            else:
                for p in posts_cache:
                    if p["id"] == last_seen_id:
                        break
                    new_posts.append(p)
                if posts_cache:
                    last_seen_id = posts_cache[0]["id"]

            if new_posts and connected_clients:
                for p in new_posts:
                    p["translation"] = translate_post(p["text"], p["id"])
                    p["sentiment"] = await asyncio.to_thread(
                        analyze_sentiment_claude, p["text"], p["id"]
                    )

                msg = json.dumps(
                    {"type": "new_posts", "posts": new_posts},
                    ensure_ascii=False,
                    default=str,
                )
                for ws in connected_clients[:]:
                    try:
                        await ws.send_text(msg)
                    except Exception:
                        connected_clients.remove(ws)

            # 첫 실행 시 백그라운드로 전체 sentiment 보강
            if first_run:
                first_run = False
                asyncio.create_task(enrich_sentiments())

        except Exception as e:
            print(f"[Poll] Error: {e}")

        await asyncio.sleep(120)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(poll_loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)


# ─── API ───
@app.get("/api/posts")
async def get_posts(
    limit: int = Query(50, ge=1, le=500),
    topic: str | None = None,
    sentiment: str | None = None,
):
    results = posts_cache[:limit]
    if topic:
        results = [p for p in results if topic in p.get("topics", [])]
    if sentiment:
        results = [p for p in results if p.get("sentiment", {}).get("label") == sentiment]
    return {"posts": results, "total": len(posts_cache)}


@app.get("/api/translate/{post_id}")
async def get_translation(post_id: str):
    post = next((p for p in posts_cache if p["id"] == post_id), None)
    if not post:
        return {"error": "Post not found"}
    translation = translate_post(post["text"], post_id)
    return {"post_id": post_id, "translation": translation}


@app.get("/api/translate-batch")
async def get_translations_batch(limit: int = Query(10, ge=1, le=30)):
    results = {}
    for p in posts_cache[:limit]:
        results[p["id"]] = translate_post(p["text"], p["id"])
    return {"translations": results}


@app.get("/api/stats")
async def get_stats():
    if not posts_cache:
        return {}

    kst_now = datetime.now(KST)
    today_str = kst_now.strftime("%Y-%m-%d")
    today_posts = [
        p for p in posts_cache
        if datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))
        .astimezone(KST)
        .strftime("%Y-%m-%d") == today_str
    ]

    recent_50 = posts_cache[:50]
    sentiments = [p["sentiment"]["label"] for p in recent_50]
    topics_all = []
    for p in posts_cache[:100]:
        topics_all.extend(p["topics"])

    topic_counts = {}
    for t in topics_all:
        topic_counts[t] = topic_counts.get(t, 0) + 1

    sentiment_counts = {}
    for s in sentiments:
        sentiment_counts[s] = sentiment_counts.get(s, 0) + 1

    hours = {}
    for p in posts_cache[:200]:
        h = (
            datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))
            .astimezone(KST)
            .hour
        )
        hours[h] = hours.get(h, 0) + 1

    avg_eng = (
        sum(p["engagement"]["total_engagement"] for p in posts_cache[:20])
        / min(len(posts_cache), 20)
    )

    eng_trend = [
        p["engagement"]["total_engagement"] for p in posts_cache[:30]
    ][::-1]

    high_intensity = sum(1 for p in recent_50 if p["sentiment"]["intensity"] == "HIGH")
    neg_pct = sentiments.count("Negative") / max(len(sentiments), 1) * 100

    return {
        "today_posts": len(today_posts),
        "total_tracked": len(posts_cache),
        "avg_engagement": int(avg_eng),
        "neg_pct": round(neg_pct),
        "high_intensity": high_intensity,
        "topic_counts": dict(sorted(topic_counts.items(), key=lambda x: -x[1])),
        "sentiment_counts": sentiment_counts,
        "hour_counts": hours,
        "engagement_trend": eng_trend,
        "latest_time": (
            datetime.fromisoformat(posts_cache[0]["created_at"].replace("Z", "+00:00"))
            .astimezone(KST)
            .strftime("%Y-%m-%d %H:%M:%S KST")
            if posts_cache else "N/A"
        ),
    }


# ─── WebSocket ───
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    connected_clients.append(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        connected_clients.remove(ws)


# ─── Static Files ───
app.mount("/", StaticFiles(directory="static", html=True), name="static")
