"""
Trump Truth Social Real-time Dashboard
CNN 아카이브(5분 갱신)에서 트럼프 포스트를 추적하고 실시간 분석합니다.
"""

import time
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fetcher import fetch_archive
from analyzer import analyze_post
from translator import translate_post

# ─── Page Config ───
st.set_page_config(
    page_title="Trump Truth Social Tracker",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ───
st.markdown("""
<style>
    .stApp { background-color: #0e1117; }
    /* 제목, 본문, 캡션 등 Streamlit 기본 텍스트 밝게 */
    .stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: #ffffff !important; }
    .stApp p, .stApp span, .stApp label, .stApp div { color: #e5e7eb; }
    .stApp [data-testid="stCaption"] { color: #c8ccd4 !important; }
    .stApp [data-testid="stMetricValue"] { color: #ffffff !important; font-weight: 700; }
    .stApp [data-testid="stMetricLabel"] { color: #d1d5db !important; }
    .stApp [data-testid="stMetricDelta"] { color: #d1d5db !important; }
    .post-card {
        background: #1a1d23;
        border-left: 4px solid #ef4444;
        padding: 16px;
        margin: 8px 0;
        border-radius: 0 8px 8px 0;
    }
    .post-card.positive { border-left-color: #22c55e; }
    .post-card.negative { border-left-color: #ef4444; }
    .post-card.neutral { border-left-color: #6b7280; }
    .post-card.mixed { border-left-color: #eab308; }
    .post-time { color: #d1d5db; font-size: 0.85em; }
    .post-text { color: #ffffff; font-size: 1.0em; line-height: 1.6; margin: 8px 0; }
    .topic-badge {
        display: inline-block;
        background: #4b5563;
        color: #f3f4f6;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8em;
        margin: 2px 4px 2px 0;
    }
    .metric-label { color: #d1d5db; font-size: 0.8em; }
    .intensity-high { color: #ff6b6b; font-weight: bold; }
    .intensity-medium { color: #ffd43b; }
    .intensity-low { color: #a1a1aa; }
    .post-translation {
        color: #7dd3fc;
        font-size: 0.95em;
        line-height: 1.6;
        margin: 6px 0;
        padding: 8px 12px;
        background: #1e2530;
        border-radius: 6px;
        border-left: 2px solid #38bdf8;
    }
    .translation-label { color: #38bdf8; font-size: 0.75em; font-weight: bold; }
    .new-badge {
        display: inline-block;
        background: #ef4444;
        color: white;
        padding: 1px 8px;
        border-radius: 8px;
        font-size: 0.75em;
        margin-left: 8px;
        animation: pulse 1.5s infinite;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.5; }
    }
</style>
""", unsafe_allow_html=True)


# ─── Data Loading ───
@st.cache_data(ttl=120)
def load_data(limit: int = 200) -> list[dict]:
    posts = fetch_archive(limit=limit)
    return [analyze_post(p) for p in posts]


def to_kst(iso_str: str) -> datetime:
    return datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(KST)


def format_time_ago(iso_str: str) -> str:
    dt = to_kst(iso_str)
    diff = datetime.now(KST) - dt
    mins = int(diff.total_seconds() / 60)
    if mins < 1:
        return "just now"
    if mins < 60:
        return f"{mins}m ago"
    hours = mins // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    return f"{days}d ago"


def format_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


# ─── Sidebar ───
with st.sidebar:
    st.title("Settings")
    post_limit = st.slider("Posts to load", 50, 500, 200, 50)
    auto_refresh = st.toggle("Auto-refresh (2 min)", value=True)
    show_korean = st.toggle("Korean Translation", value=True)
    translate_count = st.slider("Translate latest N posts", 5, 30, 10, 5) if show_korean else 0
    topic_filter = st.multiselect(
        "Filter by topic",
        ["All"] + [t for t, _ in __import__("analyzer").TOPIC_RULES],
        default=["All"],
    )
    sentiment_filter = st.multiselect(
        "Filter by sentiment",
        ["All", "Positive", "Negative", "Neutral", "Mixed"],
        default=["All"],
    )
    st.divider()
    st.caption("Data source: CNN Truth Social Archive")
    st.caption("Updates every ~5 minutes")

# ─── Load Data ───
data = load_data(post_limit)

# Apply filters
filtered = data
if "All" not in topic_filter:
    filtered = [p for p in filtered if any(t in topic_filter for t in p["topics"])]
if "All" not in sentiment_filter:
    filtered = [p for p in filtered if p["sentiment"]["label"] in sentiment_filter]

# ─── Header ───
st.markdown("# 📡 Trump Truth Social Tracker")
latest_time = to_kst(data[0]["created_at"]).strftime("%Y-%m-%d %H:%M:%S KST") if data else "N/A"
st.caption(f"Last post: {latest_time}  |  Tracking {len(data)} posts  |  Showing {len(filtered)}")

# ─── Top Metrics ───
col1, col2, col3, col4, col5 = st.columns(5)

# 오늘 포스트 수
today_kst = datetime.now(KST).strftime("%Y-%m-%d")
today_posts = [p for p in data if to_kst(p["created_at"]).strftime("%Y-%m-%d") == today_kst]

# 평균 참여도
avg_engagement = (
    sum(p["engagement"]["total_engagement"] for p in data[:20]) / min(len(data), 20)
    if data else 0
)

# 감성 분포
sentiments = [p["sentiment"]["label"] for p in data[:50]]
neg_pct = sentiments.count("Negative") / max(len(sentiments), 1) * 100

# 최고 인기 포스트
top_post = max(data[:50], key=lambda p: p["engagement"]["total_engagement"]) if data else None

with col1:
    st.metric("Today's Posts", len(today_posts))
with col2:
    st.metric("Avg Engagement (last 20)", format_number(int(avg_engagement)))
with col3:
    st.metric("Negative Tone %", f"{neg_pct:.0f}%")
with col4:
    high_intensity = sum(1 for p in data[:50] if p["sentiment"]["intensity"] == "HIGH")
    st.metric("HIGH Intensity (50)", high_intensity)
with col5:
    st.metric("Total Tracked", format_number(len(data)))

st.divider()

# ─── Layout: Feed + Analytics ───
feed_col, chart_col = st.columns([3, 2])

# ─── Post Feed ───
with feed_col:
    st.subheader("Live Feed")

    # 번역 미리 로드 (캐시 히트는 즉시, 미스만 Claude CLI 호출)
    translations = {}
    if show_korean:
        with st.spinner("Translating posts with Claude..."):
            for p in filtered[:translate_count]:
                translations[p["id"]] = translate_post(p["text"], p["id"])

    for i, post in enumerate(filtered[:30]):
        sentiment = post["sentiment"]["label"].lower()
        time_ago = format_time_ago(post["created_at"])
        time_str = to_kst(post["created_at"]).strftime("%Y-%m-%d %H:%M")
        intensity_class = f"intensity-{post['sentiment']['intensity'].lower()}"

        is_new = i == 0 and auto_refresh
        new_badge = '<span class="new-badge">NEW</span>' if is_new else ""

        topics_html = "".join(
            f'<span class="topic-badge">{t}</span>' for t in post["topics"]
        )

        # 한국어 번역 블록
        kr_text = translations.get(post["id"], "")
        translation_html = ""
        if kr_text and show_korean:
            import html as html_mod
            safe_kr = html_mod.escape(kr_text)
            translation_html = (
                '<div class="post-translation">'
                '<span class="translation-label">KR</span> '
                f'{safe_kr}</div>'
            )

        safe_text = __import__("html").escape(post["text"])

        card_html = (
            f'<div class="post-card {sentiment}">'
            f'<div class="post-time">'
            f'{time_str} ({time_ago}) {new_badge}'
            f'<span class="{intensity_class}" style="float:right">'
            f'{post["sentiment"]["label"]} / {post["sentiment"]["intensity"]}'
            f'</span></div>'
            f'<div class="post-text">{safe_text}</div>'
            f'{translation_html}'
            f'<div>{topics_html}</div>'
            f'<div class="metric-label" style="margin-top: 8px">'
            f'Replies: {format_number(post["replies"])} &nbsp; '
            f'Reblogs: {format_number(post["reblogs"])} &nbsp; '
            f'Favorites: {format_number(post["favorites"])} &nbsp; '
            f'| Engagement: {format_number(post["engagement"]["total_engagement"])}'
            f'</div></div>'
        )
        st.markdown(card_html, unsafe_allow_html=True)

# ─── Charts ───
with chart_col:
    st.subheader("Analytics")

    # 주제 분포
    all_topics = []
    for p in data[:100]:
        all_topics.extend(p["topics"])
    topic_counts = pd.Series(all_topics).value_counts()

    fig_topics = px.bar(
        x=topic_counts.values,
        y=topic_counts.index,
        orientation="h",
        title="Topic Distribution (last 100)",
        labels={"x": "Count", "y": "Topic"},
        color=topic_counts.values,
        color_continuous_scale="Reds",
    )
    fig_topics.update_layout(
        paper_bgcolor="#0e1117",
        plot_bgcolor="#1a1d23",
        font_color="#e5e7eb",
        showlegend=False,
        coloraxis_showscale=False,
        height=300,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    st.plotly_chart(fig_topics, use_container_width=True)

    # 감성 분포 파이차트
    sent_counts = pd.Series([p["sentiment"]["label"] for p in data[:100]]).value_counts()
    colors_map = {"Positive": "#22c55e", "Negative": "#ef4444", "Neutral": "#6b7280", "Mixed": "#eab308"}
    fig_sent = px.pie(
        names=sent_counts.index,
        values=sent_counts.values,
        title="Sentiment (last 100)",
        color=sent_counts.index,
        color_discrete_map=colors_map,
    )
    fig_sent.update_layout(
        paper_bgcolor="#0e1117",
        font_color="#e5e7eb",
        height=280,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    st.plotly_chart(fig_sent, use_container_width=True)

    # 시간대별 포스팅 빈도 (최근 7일)
    recent = data[:200]
    if recent:
        hours = [
            to_kst(p["created_at"]).hour for p in recent
        ]
        hour_counts = pd.Series(hours).value_counts().sort_index()
        fig_hours = px.bar(
            x=hour_counts.index,
            y=hour_counts.values,
            title="Posting Hours (KST, last 200)",
            labels={"x": "Hour", "y": "Posts"},
            color=hour_counts.values,
            color_continuous_scale="Blues",
        )
        fig_hours.update_layout(
            paper_bgcolor="#0e1117",
            plot_bgcolor="#1a1d23",
            font_color="#e5e7eb",
            showlegend=False,
            coloraxis_showscale=False,
            height=280,
            margin=dict(l=0, r=0, t=40, b=0),
        )
        st.plotly_chart(fig_hours, use_container_width=True)

    # 참여도 트렌드 (최근 30 포스트)
    if len(data) >= 10:
        eng_data = data[:30]
        eng_data.reverse()
        fig_eng = go.Figure()
        fig_eng.add_trace(go.Scatter(
            x=list(range(len(eng_data))),
            y=[p["engagement"]["total_engagement"] for p in eng_data],
            mode="lines+markers",
            name="Engagement",
            line=dict(color="#ef4444", width=2),
            marker=dict(size=5),
        ))
        fig_eng.update_layout(
            title="Engagement Trend (last 30 posts)",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#1a1d23",
            font_color="#e5e7eb",
            height=280,
            margin=dict(l=0, r=0, t=40, b=0),
            xaxis_title="Post #",
            yaxis_title="Total Engagement",
        )
        st.plotly_chart(fig_eng, use_container_width=True)

# ─── Auto Refresh ───
if auto_refresh:
    time.sleep(120)
    st.rerun()
