# Trump Truth Social Tracker

CNN 아카이브에서 트럼프의 Truth Social 포스트를 실시간으로 수집하여 감성 분석, 주제 분류, 한국어 번역을 제공하는 대시보드입니다.

## 주요 기능

- **실시간 포스트 수집** - CNN Truth Social 아카이브에서 2분마다 자동 갱신
- **감성 분석** - Claude CLI를 활용한 문맥 기반 감성 분석 (Positive / Negative / Neutral / Mixed)
- **주제 분류** - 키워드 기반 자동 분류 (관세, 외교, 경제, 이민, 법률 등 10개 카테고리)
- **한국어 번역** - Claude CLI로 트럼프 어조를 살린 자연스러운 번역
- **참여도 분석** - 답글, 리블로그, 좋아요 기반 참여도 지표
- **시각화** - 주제 분포, 감성 비율, 시간대별 포스팅 빈도 차트

## 실행 모드

두 가지 모드로 실행할 수 있습니다.

### 1. FastAPI + Web UI (권장)

WebSocket 기반 실시간 알림, REST API, 독립형 웹 프론트엔드를 제공합니다.

```bash
pip install fastapi uvicorn
uvicorn server:app --reload --port 8000
```

브라우저에서 `http://localhost:8000` 접속

**주요 API 엔드포인트:**

| 엔드포인트 | 설명 |
|---|---|
| `GET /api/posts?limit=50&topic=&sentiment=` | 분석된 포스트 목록 |
| `GET /api/stats` | 통계 데이터 (차트용) |
| `GET /api/translate/{post_id}` | 개별 포스트 번역 |
| `GET /api/translate-batch?limit=10` | 최신 N개 포스트 일괄 번역 |
| `WS /ws` | WebSocket - 새 포스트 실시간 푸시 |

### 2. Streamlit Dashboard

Plotly 차트 기반의 인터랙티브 대시보드입니다.

```bash
pip install streamlit plotly pandas
streamlit run app.py
```

브라우저에서 `http://localhost:8501` 접속

**사이드바 설정:**
- Posts to load: 수집할 포스트 수 (50~500)
- Auto-refresh: 2분마다 자동 갱신
- Korean Translation: 한국어 번역 표시 여부
- Translate latest N posts: 번역할 포스트 수
- Filter by topic / sentiment: 주제/감성 필터

## 사전 요구사항

- **Python 3.12+**
- **Claude CLI** - 감성 분석 및 번역에 사용. `claude` 명령이 PATH에 있어야 합니다.

```bash
# Claude CLI 설치 확인
claude --version
```

> Claude CLI가 없어도 앱은 동작합니다. 감성 분석은 룰 기반 fallback으로 대체되고, 번역은 `[Translation failed]`로 표시됩니다.

## 프로젝트 구조

```
├── fetcher.py       # CNN 아카이브에서 포스트 수집
├── analyzer.py      # 주제 분류 + 감성 분석 (Claude CLI / 룰 기반)
├── translator.py    # Claude CLI 한국어 번역
├── server.py        # FastAPI 백엔드 (REST API + WebSocket)
├── app.py           # Streamlit 대시보드
├── static/
│   ├── index.html   # 웹 프론트엔드
│   ├── style.css    # 스타일
│   └── app.js       # 클라이언트 로직 (차트, WebSocket, 알림)
└── .cache/
    ├── translations.json   # 번역 캐시
    └── sentiments.json     # 감성 분석 캐시
```

## 캐시

번역과 감성 분석 결과는 `.cache/` 디렉토리에 JSON으로 캐시됩니다. 동일한 포스트에 대한 중복 Claude CLI 호출을 방지합니다.

캐시를 초기화하려면:

```bash
rm .cache/translations.json .cache/sentiments.json
```

## 데이터 소스

- CNN Truth Social Archive (`https://ix.cnn.io/data/truth-social/truth_archive.json`)
- 약 5분 간격으로 갱신되는 공개 아카이브
