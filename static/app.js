// ─── State ───
let allPosts = [];
let translations = {};
let stats = {};
let charts = {};
let unseenIds = new Set();

// ─── Helpers ───
function formatNumber(n) {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
    if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K';
    return String(n);
}

function escapeHtml(str) {
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}

function toKST(isoStr) {
    const d = new Date(isoStr);
    return new Date(d.getTime() + 9 * 60 * 60 * 1000);
}

function formatKST(isoStr) {
    const d = toKST(isoStr);
    const pad = n => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth()+1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

function timeAgo(isoStr) {
    const now = Date.now();
    const then = new Date(isoStr).getTime();
    const mins = Math.floor((now - then) / 60000);
    if (mins < 1) return 'just now';
    if (mins < 60) return mins + 'm ago';
    const hours = Math.floor(mins / 60);
    if (hours < 24) return hours + 'h ago';
    return Math.floor(hours / 24) + 'd ago';
}

// ─── API ───
async function fetchJSON(url) {
    const res = await fetch(url);
    return res.json();
}

async function loadPosts() {
    const data = await fetchJSON('/api/posts?limit=200');
    allPosts = data.posts;
    populateTopicFilter();
    renderFeed();
}

async function loadStats() {
    stats = await fetchJSON('/api/stats');
    renderMetrics();
    renderCharts();
}

async function loadTranslations() {
    const count = Math.min(allPosts.length, 20);
    const data = await fetchJSON(`/api/translate-batch?limit=${count}`);
    translations = data.translations;
    renderFeed();
}

async function loadAll() {
    document.getElementById('refresh-btn').textContent = 'Loading...';
    await Promise.all([loadPosts(), loadStats()]);
    loadTranslations(); // non-blocking
    markUpdated();
    document.getElementById('refresh-btn').textContent = 'Refresh';
}

// ─── Render: Metrics ───
function renderMetrics() {
    document.getElementById('m-today').textContent = stats.today_posts ?? '-';
    document.getElementById('m-engagement').textContent = formatNumber(stats.avg_engagement ?? 0);
    document.getElementById('m-negative').textContent = (stats.neg_pct ?? 0) + '%';
    document.getElementById('latest-time').textContent = `Last post: ${stats.latest_time ?? 'N/A'}`;
}

// ─── Render: Feed ───
function renderFeed() {
    const feed = document.getElementById('feed');
    const topicFilter = document.getElementById('filter-topic').value;
    const sentFilter = document.getElementById('filter-sentiment').value;
    const showKorean = document.getElementById('toggle-korean').checked;

    let posts = allPosts;
    if (topicFilter) posts = posts.filter(p => p.topics.includes(topicFilter));
    if (sentFilter) posts = posts.filter(p => p.sentiment.label === sentFilter);

    const display = posts.slice(0, 30);

    feed.innerHTML = display.map((post, i) => {
        const sentiment = post.sentiment.label.toLowerCase();
        const intensity = post.sentiment.intensity.toLowerCase();
        const isNew = i === 0;
        const kr = translations[post.id];

        let translationHtml = '';
        if (showKorean && kr) {
            translationHtml = `
                <div class="post-translation">
                    <span class="translation-label">KR</span>${escapeHtml(kr)}
                </div>`;
        }

        const unseen = unseenIds.has(post.id);

        return `
        <div class="post-card ${sentiment} ${unseen ? 'unseen' : ''}" ${unseen ? `onclick="markSeen('${post.id}', this)"` : ''}>
            <div class="post-header">
                <span class="post-time">
                    ${formatKST(post.created_at)} (${timeAgo(post.created_at)})
                    ${unseen ? '<span class="new-badge">NEW</span>' : ''}
                </span>
                <span class="post-sentiment ${intensity}">
                    ${post.sentiment.label} / ${post.sentiment.intensity}
                </span>
            </div>
            ${post.sentiment.reason ? `<div class="post-reason">${escapeHtml(post.sentiment.reason)}</div>` : ''}
            ${translationHtml}
            <div class="post-text">${escapeHtml(post.text)}</div>
            <div class="post-topics">
                ${post.topics.map(t => `<span class="topic-badge">${t}</span>`).join('')}
            </div>
            <div class="post-metrics">
                Replies: ${formatNumber(post.replies)}
                &nbsp; Reblogs: ${formatNumber(post.reblogs)}
                &nbsp; Favorites: ${formatNumber(post.favorites)}
                &nbsp; | Engagement: ${formatNumber(post.engagement.total_engagement)}
            </div>
        </div>`;
    }).join('');
}

function markSeen(postId, el) {
    unseenIds.delete(postId);
    el.classList.remove('unseen');
    el.removeAttribute('onclick');
    // NEW 뱃지 제거
    const badge = el.querySelector('.new-badge');
    if (badge) badge.remove();
}

function populateTopicFilter() {
    const select = document.getElementById('filter-topic');
    const topics = new Set();
    allPosts.forEach(p => p.topics.forEach(t => topics.add(t)));
    // keep first option
    select.innerHTML = '<option value="">All Topics</option>';
    [...topics].sort().forEach(t => {
        select.innerHTML += `<option value="${t}">${t}</option>`;
    });
}

// ─── Render: Charts ───
const CHART_COLORS = {
    Positive: '#22c55e',
    Negative: '#ef4444',
    Neutral:  '#6b7280',
    Mixed:    '#eab308',
};

function destroyChart(key) {
    if (charts[key]) { charts[key].destroy(); charts[key] = null; }
}

function renderCharts() {
    // Topic Distribution
    destroyChart('topics');
    const topicLabels = Object.keys(stats.topic_counts || {});
    const topicValues = Object.values(stats.topic_counts || {});
    charts.topics = new Chart(document.getElementById('chart-topics'), {
        type: 'bar',
        data: {
            labels: topicLabels,
            datasets: [{
                data: topicValues,
                backgroundColor: '#ef4444',
                borderRadius: 4,
            }],
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            plugins: {
                title: { display: true, text: 'Topic Distribution (last 100)', color: '#e5e7eb' },
                legend: { display: false },
            },
            scales: {
                x: { ticks: { color: '#9ca3af' }, grid: { color: '#1f2937' } },
                y: { ticks: { color: '#e5e7eb' }, grid: { display: false } },
            },
        },
    });

    // Sentiment Pie
    destroyChart('sentiment');
    const sentLabels = Object.keys(stats.sentiment_counts || {});
    const sentValues = Object.values(stats.sentiment_counts || {});
    charts.sentiment = new Chart(document.getElementById('chart-sentiment'), {
        type: 'doughnut',
        data: {
            labels: sentLabels,
            datasets: [{
                data: sentValues,
                backgroundColor: sentLabels.map(l => CHART_COLORS[l] || '#6b7280'),
                borderWidth: 0,
            }],
        },
        options: {
            responsive: true,
            plugins: {
                title: { display: true, text: 'Sentiment (last 50)', color: '#e5e7eb' },
                legend: { labels: { color: '#d1d5db' } },
            },
        },
    });

    // Posting Hours
    destroyChart('hours');
    const hourData = stats.hour_counts || {};
    const hourLabels = Array.from({ length: 24 }, (_, i) => i);
    const hourValues = hourLabels.map(h => hourData[h] || 0);
    charts.hours = new Chart(document.getElementById('chart-hours'), {
        type: 'bar',
        data: {
            labels: hourLabels.map(h => h + ':00'),
            datasets: [{
                data: hourValues,
                backgroundColor: '#3b82f6',
                borderRadius: 3,
            }],
        },
        options: {
            responsive: true,
            plugins: {
                title: { display: true, text: 'Posting Hours (KST, last 200)', color: '#e5e7eb' },
                legend: { display: false },
            },
            scales: {
                x: { ticks: { color: '#9ca3af', maxRotation: 45 }, grid: { display: false } },
                y: { ticks: { color: '#9ca3af' }, grid: { color: '#1f2937' } },
            },
        },
    });

}

// ─── Notifications ───
function initNotifications() {
    if ('Notification' in window && Notification.permission === 'default') {
        Notification.requestPermission();
    }
}

function playAlertSound() {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    // 짧은 알림음: 높은 톤 2번
    [0, 0.15].forEach(delay => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.frequency.value = 880;
        osc.type = 'sine';
        gain.gain.value = 0.3;
        osc.start(ctx.currentTime + delay);
        osc.stop(ctx.currentTime + delay + 0.1);
    });
}

function notifyNewPost(post) {
    // 브라우저 알림
    if ('Notification' in window && Notification.permission === 'granted') {
        const text = post.translation || post.text;
        const n = new Notification('Trump New Post', {
            body: text.slice(0, 120) + (text.length > 120 ? '...' : ''),
            icon: 'https://truthsocial.com/packs/media/icons/favicon-48x48.png',
            tag: post.id,
        });
        setTimeout(() => n.close(), 10000);
    }
    // 알림음
    playAlertSound();
}

initNotifications();

// ─── WebSocket ───
function connectWS() {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => {
        document.getElementById('connection-status').className = 'status-dot connected';
    };

    ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        if (msg.type === 'new_posts') {
            msg.posts.forEach(p => {
                allPosts.unshift(p);
                if (p.translation) translations[p.id] = p.translation;
                unseenIds.add(p.id);
                notifyNewPost(p);
            });
            renderFeed();
            loadStats();
            markUpdated();
        } else if (msg.type === 'refresh') {
            // 백그라운드 sentiment 분석 완료 → 데이터 갱신
            loadAll();
        }
    };

    ws.onclose = () => {
        document.getElementById('connection-status').className = 'status-dot disconnected';
        setTimeout(connectWS, 5000); // 5초 후 재연결
    };
}

// ─── Clock ───
function updateClock() {
    const now = new Date();
    const kst = new Date(now.getTime() + 9 * 60 * 60 * 1000);
    const pad = n => String(n).padStart(2, '0');
    document.getElementById('clock').textContent =
        `${kst.getUTCFullYear()}-${pad(kst.getUTCMonth()+1)}-${pad(kst.getUTCDate())} ${pad(kst.getUTCHours())}:${pad(kst.getUTCMinutes())}:${pad(kst.getUTCSeconds())} KST`;
}
setInterval(updateClock, 1000);
updateClock();

let lastUpdatedTime = null;
function markUpdated() {
    lastUpdatedTime = new Date();
    const kst = new Date(lastUpdatedTime.getTime() + 9 * 60 * 60 * 1000);
    const pad = n => String(n).padStart(2, '0');
    document.getElementById('last-updated').textContent =
        `Last updated: ${pad(kst.getUTCHours())}:${pad(kst.getUTCMinutes())}:${pad(kst.getUTCSeconds())}`;
}

// ─── Init ───
loadAll();
connectWS();

// 2분마다 자동 갱신
setInterval(loadAll, 120000);
