"""
app.py — Streamlit-based AI News Dashboard.
Run locally:  streamlit run app.py
Deploy:       push to GitHub → share.streamlit.io
"""

import streamlit as st
import json
import os
from pathlib import Path
from datetime import datetime, timezone

# ── Load env vars (local only) ─────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

# ── Page config (must be first Streamlit call) ─────────────────────────────────
st.set_page_config(
    page_title="AI News Dashboard",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── API key: works both locally (.env) and on Streamlit Cloud (st.secrets) ─────
def get_api_key() -> str:
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        pass
    return os.getenv("ANTHROPIC_API_KEY", "")

os.environ["ANTHROPIC_API_KEY"] = get_api_key()

import fetcher
import summarizer

# ── Cache paths ────────────────────────────────────────────────────────────────
CACHE_DIR = Path(__file__).parent / "cache"
DIGEST_CACHE = CACHE_DIR / "digest_latest.json"

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── Global ── */
[data-testid="stAppViewContainer"] {
    background: #0f1117;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #1a1d27; }

/* ── Hide default Streamlit elements ── */
#MainMenu, footer, [data-testid="stDeployButton"] { display: none !important; }

/* ── Dashboard header ── */
.dash-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 0 24px 0;
    border-bottom: 1px solid #2e3250;
    margin-bottom: 24px;
}
.dash-title {
    font-size: 1.8rem;
    font-weight: 800;
    background: linear-gradient(90deg, #6c8eff, #a78bfa);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}
.dash-subtitle { color: #8892a4; font-size: 0.82rem; margin-top: 3px; }
.updated-pill {
    background: #1a1d27;
    border: 1px solid #2e3250;
    border-radius: 20px;
    padding: 6px 14px;
    font-size: 0.78rem;
    color: #8892a4;
}

/* ── Stat chips ── */
.stats-row { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 22px; }
.stat-chip {
    background: #1a1d27;
    border: 1px solid #2e3250;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 0.8rem;
    color: #8892a4;
}
.stat-chip strong { color: #e2e8f0; }

/* ── Cards ── */
.card {
    background: #1a1d27;
    border: 1px solid #2e3250;
    border-radius: 14px;
    padding: 20px;
    height: 100%;
    display: flex;
    flex-direction: column;
    gap: 12px;
    transition: border-color 0.2s;
    margin-bottom: 20px;
}
.card:hover { border-color: #6c8eff; }
.card-top { display: flex; align-items: center; justify-content: space-between; }
.source { font-size: 0.68rem; font-weight: 700; color: #8892a4;
          text-transform: uppercase; letter-spacing: 0.05em; }
.badge {
    font-size: 0.66rem; font-weight: 700; padding: 3px 9px;
    border-radius: 20px; white-space: nowrap;
}
.badge-Research    { background: rgba(52,211,153,.15); color: #34d399; }
.badge-Industry    { background: rgba(96,165,250,.15);  color: #60a5fa; }
.badge-Open-Source { background: rgba(245,158,11,.15);  color: #f59e0b; }
.badge-Community   { background: rgba(244,114,182,.15); color: #f472b6; }
.card-title {
    font-size: 0.96rem; font-weight: 600; line-height: 1.4;
    color: #e2e8f0; text-decoration: none; display: block;
}
.card-title:hover { color: #6c8eff; }
.card-summary { font-size: 0.83rem; line-height: 1.6; color: #8892a4; flex: 1; }
.card-footer {
    display: flex; align-items: center; justify-content: space-between;
    padding-top: 10px; border-top: 1px solid #2e3250;
}
.card-date { font-size: 0.7rem; color: #8892a4; }
.score { font-size: 0.7rem; font-weight: 700; color: #a78bfa;
         background: rgba(167,139,250,.12); padding: 2px 8px; border-radius: 10px; }

/* ── Filter buttons ── */
div[data-testid="column"] > div > div > div > button {
    border-radius: 20px !important;
    border: 1px solid #2e3250 !important;
    background: #1a1d27 !important;
    color: #8892a4 !important;
    font-size: 0.82rem !important;
    transition: all 0.15s !important;
}
</style>
""", unsafe_allow_html=True)


# ── Helpers ────────────────────────────────────────────────────────────────────

def load_digest() -> dict | None:
    if not DIGEST_CACHE.exists():
        return None
    try:
        with open(DIGEST_CACHE) as f:
            return json.load(f)
    except Exception:
        return None


def fmt_date(iso: str) -> str:
    if not iso:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y  %I:%M %p")
    except Exception:
        return iso


def cat_badge(cat: str) -> str:
    cls = "badge-" + cat.replace(" ", "-")
    return f'<span class="badge {cls}">{cat}</span>'


def render_card(a: dict) -> str:
    return f"""
<div class="card">
  <div class="card-top">
    <span class="source">{a.get("source","")}</span>
    {cat_badge(a.get("category",""))}
  </div>
  <a class="card-title" href="{a.get("url","#")}" target="_blank" rel="noopener">
    {a.get("title","")}
  </a>
  <p class="card-summary">{a.get("summary","")}</p>
  <div class="card-footer">
    <span class="card-date">{fmt_date(a.get("published",""))}</span>
    <span class="score">Score {a.get("score","?")}/10</span>
  </div>
</div>"""


# ── Session state ──────────────────────────────────────────────────────────────
if "active_filter" not in st.session_state:
    st.session_state.active_filter = "All"


# ── Header ─────────────────────────────────────────────────────────────────────
digest = load_digest()
updated_at = fmt_date(digest["updated_at"]) if digest else "Never"

st.markdown(f"""
<div class="dash-header">
  <div>
    <div class="dash-title">🤖 AI News Dashboard</div>
    <div class="dash-subtitle">Top 15 articles ranked by relevance — Research · Industry · Open Source · Community</div>
  </div>
  <div class="updated-pill">Last updated: {updated_at}</div>
</div>
""", unsafe_allow_html=True)


# ── Refresh button ─────────────────────────────────────────────────────────────
col_btn, col_note = st.columns([1, 5])
with col_btn:
    do_refresh = st.button("🔄 Refresh", use_container_width=True, type="primary")

with col_note:
    if not get_api_key():
        st.error("ANTHROPIC_API_KEY not set. Add it to `.env` or Streamlit secrets.")

if do_refresh:
    if not get_api_key():
        st.error("Cannot refresh: ANTHROPIC_API_KEY is missing.")
    else:
        with st.status("Fetching articles from all sources…", expanded=True) as status:
            st.write("Contacting RSS feeds and web sources...")
            try:
                articles = fetcher.fetch_all()
                st.write(f"✅ Fetched {len(articles)} articles.")
                st.write("Sending to Claude for ranking and summarization...")
                result = summarizer.run()
                st.write(f"✅ Top {len(result['digest'])} articles selected and summarized.")
                status.update(label="Refresh complete!", state="complete")
                st.rerun()
            except Exception as e:
                status.update(label=f"Error: {e}", state="error")
                st.exception(e)

st.divider()

# ── Load and display digest ────────────────────────────────────────────────────
digest = load_digest()

if not digest:
    st.info("No articles yet. Click **Refresh** to fetch and summarize the latest AI news.", icon="ℹ️")
    st.stop()

articles = digest.get("digest", [])

# ── Stats ──────────────────────────────────────────────────────────────────────
counts = {"Research": 0, "Industry": 0, "Open Source": 0, "Community": 0}
for a in articles:
    if a.get("category") in counts:
        counts[a["category"]] += 1

st.markdown(f"""
<div class="stats-row">
  <div class="stat-chip">Total <strong>{len(articles)}</strong></div>
  <div class="stat-chip">Research <strong>{counts["Research"]}</strong></div>
  <div class="stat-chip">Industry <strong>{counts["Industry"]}</strong></div>
  <div class="stat-chip">Open Source <strong>{counts["Open Source"]}</strong></div>
  <div class="stat-chip">Community <strong>{counts["Community"]}</strong></div>
</div>
""", unsafe_allow_html=True)


# ── Category filter ────────────────────────────────────────────────────────────
categories = ["All", "Research", "Industry", "Open Source", "Community"]
cols = st.columns(len(categories))
for i, cat in enumerate(categories):
    with cols[i]:
        if st.button(cat, key=f"filter_{cat}", use_container_width=True):
            st.session_state.active_filter = cat

active = st.session_state.active_filter
st.caption(f"Showing: **{active}**")

filtered = articles if active == "All" else [a for a in articles if a.get("category") == active]

if not filtered:
    st.warning("No articles in this category.")
    st.stop()


# ── Card grid (3 columns) ──────────────────────────────────────────────────────
cols = st.columns(3, gap="medium")
for i, article in enumerate(filtered):
    with cols[i % 3]:
        st.markdown(render_card(article), unsafe_allow_html=True)
