"""
app.py — Customer Analytics
"""
import sqlite3, warnings, io, os, hashlib
import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta

warnings.filterwarnings("ignore")

DB_PATH = "reviews.db"
ENRICHED_DB_PATH = "enriched_reviews.db"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
N_CLUSTERS_PARENT = 6                # used as min_cluster_size hint for parent grouping
OUTLIER_PERCENTILE = 15              # bottom slice of cosine confidence = uncategorizable
LABEL_CONFIDENCE_THRESHOLD = 0.30    # below this max cosine sim → uncategorizable
SECONDARY_THRESHOLD = 0.32           # min similarity to surface a mixed-aspect secondary issue
ADMIN_USER = "admin"
ADMIN_PASS_HASH = hashlib.sha256("admin123".encode()).hexdigest()

# Keyword vocabularies for query-sentiment detection in semantic search,
# and per-review mixed-aspect detection. Used to refine rating-based signals.
NEG_KEYWORDS = {
    "loud","dirty","rude","slow","broken","bad","terrible","worst","filthy",
    "smelly","cold","noisy","stained","overpriced","disgusting","horrible",
    "uncomfortable","wrong","poor","awful","ignored","refused","delayed",
    "stuck","late","never","hidden","cancel","cancelled","missing","mold",
    "mould","stain","stale","unhelpful","crowded","cramped","expensive",
    "leak","leaking","cockroach","bug","bugs","pest","unsafe","lost",
    "unresponsive","fee","overcharged","fake","scam","fighting","disappointing",
    "nightmare","unacceptable","infuriating","tiny","peeling","sticky",
    "refund","charge","problem","issue","complaint",
}
POS_KEYWORDS = {
    "quiet","clean","friendly","fast","fixed","good","excellent","amazing",
    "spotless","comfortable","wonderful","great","perfect","beautiful",
    "incredible","outstanding","helpful","prompt","attentive","fresh",
    "spacious","modern","luxurious","heavenly","stunning","value","worth",
    "recommend","loved","best","fantastic","magical","priceless","welcoming",
    "immaculate","divine","exceptional","cozy","charming",
}

NEGATIVE_LABELS = [
    "Dirty Room","Room Smell & Mold","Uncomfortable Bed","Broken AC/Heating",
    "Pest Infestation","Rude Staff","Slow Check-in","Unresponsive Front Desk",
    "Long Phone Wait","Billing Errors","Stale Breakfast","Slow Room Service",
    "Limited Menu","Food Hygiene Issue","Unsafe Neighborhood",
    "Parking Problems","Far From Center","Slow WiFi","Dirty Pool",
    "Broken Elevator","Outdated Gym","Thin Walls","Construction Noise",
    "Overpriced","Hidden Fees","Excessive Resort Fee","Refund Delays",
    "Wrong Room","Lost Reservation","Overbooking","Misleading Photos",
]
POSITIVE_LABELS = [
    "Excellent Room","Spotless Cleaning","Friendly Staff",
    "Outstanding Service","Great Breakfast","Excellent Restaurant",
    "Perfect Location","Beautiful Pool","Great Spa","Fast WiFi",
    "Good Value","Smooth Check-in","Quiet Room","Thoughtful Touches",
    "Great Anniversary Experience","Family Friendly",
]
NEUTRAL_LABELS = ["Mixed Experience","Average Stay"]


# ═══════════════════════════════════════════════════════════════════════════════
#  CSS — Glass UI + Dark Navbar
# ═══════════════════════════════════════════════════════════════════════════════

def inject_css():
    is_admin = st.session_state.get("admin_logged_in", False)
    dark = st.session_state.get("dark_mode", False)
    badge = '<span class="admin-badge">Admin</span>' if is_admin else ""
    muted = "rgba(255,255,255,0.4)" if dark else "rgba(0,0,0,0.45)"

    # Dark mode override CSS (only injected when toggled on)
    dark_override = """
    .stApp { background-color: #0e1117 !important; }
    .stApp, .stApp p, .stApp span, .stApp li, .stApp label,
    .stApp div, .stApp td, .stApp th { color: #e0e0e0 !important; }
    .stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: #ffffff !important; }
    section[data-testid="stSidebar"] { background-color: #161b22 !important; }
    section[data-testid="stSidebar"] *, .stTabs [data-baseweb="tab"] { color: #e0e0e0 !important; }
    details { background: rgba(255,255,255,0.02) !important; border-color: rgba(255,255,255,0.06) !important; }
    """ if dark else ""

    st.markdown(f"""
    <style>
    .custom-nav {{
        position: fixed; top: 0; left: 0; right: 0; z-index: 999999;
        height: 52px; background: #0e1117;
        border-bottom: 1px solid rgba(255,255,255,0.06);
        display: flex; align-items: center; justify-content: space-between; padding: 0 28px;
    }}
    .custom-nav .nav-title {{ color: #fff; font-size: 1.0rem; font-weight: 600; }}
    .custom-nav .admin-badge {{
        background: rgba(46,204,113,0.12); border: 1px solid rgba(46,204,113,0.4);
        color: #2ecc71; padding: 3px 12px; border-radius: 14px; font-size: 0.72rem;
    }}
    .block-container {{ padding-top: 64px !important; }}
    header[data-testid="stHeader"] {{ background: transparent !important; z-index: 0 !important; }}

    [data-testid="stMetric"] {{
        background: rgba(74,144,217,0.06); border: 1px solid rgba(74,144,217,0.15);
        border-radius: 12px; padding: 14px 18px;
    }}
    [data-testid="stMetric"] label {{
        font-size: 0.8rem !important; font-weight: 600 !important;
        text-transform: uppercase !important; letter-spacing: 0.5px !important;
    }}

    .stDownloadButton > button > div > svg {{ display: none !important; }}
    .stDownloadButton > button {{
        border: 1px solid rgba(74,144,217,0.4) !important; color: #4A90D9 !important;
        background: rgba(74,144,217,0.06) !important; border-radius: 8px !important;
    }}
    .stDownloadButton > button:hover {{ background: rgba(74,144,217,0.15) !important; }}

    .ticket-card {{
        background: {"rgba(255,255,255,0.025)" if dark else "rgba(0,0,0,0.02)"};
        border: 1px solid {"rgba(255,255,255,0.07)" if dark else "rgba(0,0,0,0.08)"};
        border-radius: 10px; padding: 14px 18px; margin-bottom: 8px;
    }}
    .ticket-header {{ display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }}
    .ticket-id {{ background: rgba(74,144,217,0.12); color: #4A90D9; padding: 2px 10px; border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
    .ticket-time {{ color: #e74c3c; font-size: 0.78rem; font-weight: 500; }}
    .ticket-likes {{ color: {muted}; font-size: 0.78rem; }}
    .ticket-branch {{ color: {muted}; font-size: 0.75rem; }}

    {dark_override}
    </style>
    <div class="custom-nav">
        <span class="nav-title">Customer Analytics</span>
        {badge}
    </div>
    """, unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  DATA
# ═══════════════════════════════════════════════════════════════════════════════

def load_reviews_from_db(db_path):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("SELECT * FROM google_reviews", conn)
    conn.close()
    df["review_date"] = pd.to_datetime(df["review_date"])
    df["sentiment"] = df["rating"].apply(lambda r: "Positive" if r >= 4 else ("Negative" if r <= 2 else "Neutral"))
    df["week_start"] = df["review_date"].dt.to_period("W").apply(lambda p: p.start_time)
    return df


def save_enriched_db(df, path):
    conn = sqlite3.connect(path)
    s = df.copy()
    for c in s.select_dtypes(include=["datetime64"]).columns:
        s[c] = s[c].astype(str)
    if "week_start" in s.columns:
        s["week_start"] = s["week_start"].astype(str)
    s.to_sql("enriched_reviews", conn, if_exists="replace", index=False)
    conn.close()


def load_admin_config(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("SELECT * FROM admin_config", conn)
    conn.close()
    return df


def save_admin_config_row(branch, source, api_key, place_id, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT config_id FROM admin_config WHERE branch_name=? AND review_source=?", (branch, source))
    ex = cur.fetchone()
    if ex:
        cur.execute("UPDATE admin_config SET api_key=?, place_id=? WHERE config_id=?", (api_key, place_id, ex[0]))
    else:
        cur.execute("INSERT INTO admin_config (branch_name,review_source,api_key,place_id,is_active) VALUES(?,?,?,?,1)", (branch, source, api_key, place_id))
    conn.commit(); conn.close()


def update_admin_field(cid, field, val, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute(f"UPDATE admin_config SET {field}=? WHERE config_id=?", (val, cid))
    conn.commit(); conn.close()


def delete_admin_config(cid, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM admin_config WHERE config_id=?", (cid,))
    conn.commit(); conn.close()


def update_last_refresh(branch, source, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE admin_config SET last_refresh=? WHERE branch_name=? AND review_source=?",
                 (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), branch, source))
    conn.commit(); conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
#  NLP
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_resource
def load_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBEDDING_MODEL)

@st.cache_data
def generate_embeddings(texts: tuple):
    return np.array(load_model().encode(list(texts), show_progress_bar=False, batch_size=64))

@st.cache_resource
def encode_label_vocabularies():
    """Cache label embeddings — they never change between runs."""
    model = load_model()
    return {
        "pos": model.encode(POSITIVE_LABELS, show_progress_bar=False),
        "neg": model.encode(NEGATIVE_LABELS, show_progress_bar=False),
        "neu": model.encode(NEUTRAL_LABELS, show_progress_bar=False),
    }


def detect_mixed(texts):
    """Per-review aspect signal from keyword overlap. Returns Pos / Neg / Mixed / Neutral."""
    out = []
    for t in texts:
        w = set(t.lower().split())
        hp, hn = bool(w & POS_KEYWORDS), bool(w & NEG_KEYWORDS)
        out.append("Mixed" if hp and hn else ("Positive" if hp else ("Negative" if hn else "Neutral")))
    return out


def query_sentiment(text):
    """Detect sentiment of a SEARCH query — used to filter semantic search results."""
    w = set(text.lower().split())
    has_neg, has_pos = bool(w & NEG_KEYWORDS), bool(w & POS_KEYWORDS)
    if has_neg and not has_pos: return "Negative"
    if has_pos and not has_neg: return "Positive"
    return "Neutral"


def run_pipeline(df):
    """
    Direct-classification pipeline (replaces cluster-then-label architecture).

    Each review is independently classified against the predefined label
    vocabulary via cosine similarity. The sentiment lane (positive vs negative
    label pool) is locked PER REVIEW from its rating + keyword check — clusters
    never determine labels. This makes label/content mismatches structurally
    impossible: a 1-star review cannot be labeled "Friendly Staff" because that
    label lives in the positive vocabulary which is never queried for negatives.

    HDBSCAN is used for two secondary roles:
      (a) parent-category grouping by clustering the label vocabulary itself
      (b) sub-theme discovery within each sentiment stratum, with noise
          points (-1) feeding the uncategorizable signal

    Mixed reviews get a secondary_issue pointing to their nearest
    opposite-sentiment label, so they surface in BOTH praise and complaint
    aggregations — operations never lose sight of a real complaint hiding in
    a 4-star review.
    """
    import hdbscan
    from sklearn.metrics.pairwise import cosine_similarity
    from sklearn.feature_extraction.text import TfidfVectorizer
    from collections import Counter

    df = df.reset_index(drop=True).copy()
    texts = tuple(df["review_text"].tolist())

    with st.spinner("Generating embeddings..."):
        embeddings = generate_embeddings(texts)

    vocab = encode_label_vocabularies()
    pos_emb, neg_emb, neu_emb = vocab["pos"], vocab["neg"], vocab["neu"]

    # Pre-compute all similarity matrices in one shot (fast: matrix multiply)
    with st.spinner("Classifying against label vocabulary..."):
        pos_sim = cosine_similarity(embeddings, pos_emb)  # N x len(POSITIVE_LABELS)
        neg_sim = cosine_similarity(embeddings, neg_emb)
        neu_sim = cosine_similarity(embeddings, neu_emb)

    # Effective sentiment per review = rating-based + keyword refinement
    df["base_sentiment"] = df["rating"].apply(
        lambda r: "Positive" if r >= 4 else ("Negative" if r <= 2 else "Neutral"))
    keyword_sent = detect_mixed(df["review_text"].tolist())
    df["aspect_sentiment"] = keyword_sent

    primary_labels = []
    primary_conf = []
    secondary_labels = []

    for i in range(len(df)):
        base = df.iloc[i]["base_sentiment"]
        kw = keyword_sent[i]
        sec = None

        if base == "Positive":
            pool, sims = POSITIVE_LABELS, pos_sim[i]
            if kw == "Mixed" and neg_sim[i].max() > SECONDARY_THRESHOLD:
                sec = NEGATIVE_LABELS[int(neg_sim[i].argmax())]
        elif base == "Negative":
            pool, sims = NEGATIVE_LABELS, neg_sim[i]
            if kw == "Mixed" and pos_sim[i].max() > SECONDARY_THRESHOLD:
                sec = POSITIVE_LABELS[int(pos_sim[i].argmax())]
        else:  # 3-star: keyword decides the primary lane
            if kw == "Negative":
                pool, sims = NEGATIVE_LABELS, neg_sim[i]
            elif kw == "Positive":
                pool, sims = POSITIVE_LABELS, pos_sim[i]
            elif kw == "Mixed":
                # Pick stronger side as primary, weaker as secondary
                if neg_sim[i].max() >= pos_sim[i].max():
                    pool, sims = NEGATIVE_LABELS, neg_sim[i]
                    if pos_sim[i].max() > SECONDARY_THRESHOLD:
                        sec = POSITIVE_LABELS[int(pos_sim[i].argmax())]
                else:
                    pool, sims = POSITIVE_LABELS, pos_sim[i]
                    if neg_sim[i].max() > SECONDARY_THRESHOLD:
                        sec = NEGATIVE_LABELS[int(neg_sim[i].argmax())]
            else:
                pool, sims = NEUTRAL_LABELS, neu_sim[i]

        primary_labels.append(pool[int(sims.argmax())])
        primary_conf.append(float(sims.max()))
        secondary_labels.append(sec)

    df["issue_type"] = primary_labels
    df["confidence_score"] = primary_conf
    df["confidence_distance"] = 1.0 - np.array(primary_conf)
    df["secondary_issue"] = secondary_labels

    # Subcategory: TF-IDF top n-grams within each issue_type
    with st.spinner("Subcategory keywords..."):
        sub_map = {}
        for issue, group in df.groupby("issue_type"):
            tx = group["review_text"].tolist()
            if len(tx) < 2:
                sub_map[issue] = issue; continue
            try:
                tv = TfidfVectorizer(max_features=200, stop_words="english",
                                     ngram_range=(1, 2), min_df=1)
                m = tv.fit_transform(tx)
                names = tv.get_feature_names_out()
                a = np.asarray(m.mean(axis=0)).flatten()
                sub_map[issue] = " / ".join(names[i] for i in a.argsort()[-3:][::-1]).title()
            except Exception:
                sub_map[issue] = issue
        df["issue_subcategory"] = df["issue_type"].map(sub_map)

    # Parent categories: HDBSCAN clusters the LABEL VOCABULARY itself,
    # so labels like ["Dirty Room","Wrong Room","Room Smell & Mold"] group together.
    with st.spinner("Parent categories via HDBSCAN..."):
        all_labels = POSITIVE_LABELS + NEGATIVE_LABELS + NEUTRAL_LABELS
        all_label_emb = np.vstack([pos_emb, neg_emb, neu_emb])
        try:
            clusterer = hdbscan.HDBSCAN(
                min_cluster_size=3, min_samples=1,
                cluster_selection_epsilon=0.45,
                metric='euclidean', cluster_selection_method='eom')
            parent_assign = clusterer.fit_predict(all_label_emb)
        except Exception:
            parent_assign = np.zeros(len(all_labels), dtype=int)

        label_to_parent = dict(zip(all_labels, parent_assign))
        parent_to_name = {}
        for pid in set(parent_assign):
            if pid == -1:
                parent_to_name[pid] = "Misc"; continue
            members = [l for l in all_labels if label_to_parent[l] == pid]
            wc = Counter(w for l in members for w in l.split())
            top = [w for w, _ in wc.most_common(3) if w.lower() not in ("the","a","of","and","&")]
            parent_to_name[pid] = " / ".join(top[:2]) if top else f"Group {pid}"

        df["parent_cluster_id"] = df["issue_type"].map(label_to_parent).fillna(-1).astype(int)
        df["issue_category"] = df["parent_cluster_id"].map(parent_to_name).fillna("Misc")

    # Sub-theme HDBSCAN per stratum — used by the Uncategorizable tab
    # (noise points get -1 which we OR with the cosine-confidence flag)
    with st.spinner("Sub-theme clustering via HDBSCAN..."):
        df["cluster_id"] = -1
        cid_offset = 0
        for sent in ["Positive", "Negative", "Neutral"]:
            mask = df["base_sentiment"] == sent
            idx = np.where(mask.values)[0]
            if len(idx) < 5: continue
            sub_emb = embeddings[idx]
            min_size = max(3, len(idx) // 25)
            try:
                cl = hdbscan.HDBSCAN(min_cluster_size=min_size, min_samples=2)
                sub_labels = cl.fit_predict(sub_emb)
                if (sub_labels >= 0).any():
                    max_cid = int(sub_labels.max())
                    adjusted = np.where(sub_labels >= 0, sub_labels + cid_offset, -1)
                    df.loc[idx, "cluster_id"] = adjusted
                    cid_offset += max_cid + 1
            except Exception:
                pass

    # Uncategorizable: low cosine confidence OR HDBSCAN noise OR worst percentile
    with st.spinner("Confidence scoring..."):
        low_conf = df["confidence_score"] < LABEL_CONFIDENCE_THRESHOLD
        hdb_noise = df["cluster_id"] == -1
        worst = df["confidence_distance"] > np.percentile(
            df["confidence_distance"], 100 - OUTLIER_PERCENTILE)
        df["is_uncategorizable"] = low_conf | (hdb_noise & worst)

    df["is_complaint"] = df["rating"] <= 2
    df["is_positive"] = df["rating"] >= 4
    df["hours_since"] = ((datetime.now() - df["review_date"]).dt.total_seconds() / 3600).round(1)

    save_enriched_db(df, ENRICHED_DB_PATH)
    st.session_state["pipeline_df"] = df
    st.session_state["pipeline_embeddings"] = embeddings
    st.session_state["last_pipeline_run"] = datetime.now()
    return df, embeddings


# ═══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def fmt_ago(dt):
    if dt is None: return "Never"
    s = int((datetime.now() - dt).total_seconds())
    if s < 60: return f"{s}s ago"
    m = s // 60
    if m < 60: return f"{m} min ago"
    h, rm = s // 3600, (s % 3600) // 60
    if h < 24: return f"{h} hr {rm} min ago"
    d, rh = s // 86400, (s % 86400) // 3600
    return f"{d} day{'s' if d>1 else ''} {rh} hr ago"

def fmt_hours(h):
    if h < 24: return f"{h:.1f} hrs"
    d = int(h // 24); rh = h % 24
    return f"{d}d {rh:.0f}h"

def style_chart(fig):
    """Transparent paper/plot bg + readable font color so the chart blends
    into its host container (white in light mode, dark in dark mode)."""
    dark = st.session_state.get("dark_mode", False)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#e0e0e0" if dark else "#1a202c",
    )
    return fig


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    st.set_page_config(page_title="Customer Analytics", page_icon="📊", layout="wide")
    inject_css()

    if "admin_logged_in" not in st.session_state: st.session_state.admin_logged_in = False
    if "last_pipeline_run" not in st.session_state: st.session_state.last_pipeline_run = None
    if "dark_mode" not in st.session_state: st.session_state.dark_mode = False

    import plotly.io as pio
    pio.templates.default = "plotly_dark" if st.session_state.dark_mode else "plotly_white"

    if "pipeline_df" not in st.session_state:
        try: raw = load_reviews_from_db(DB_PATH)
        except Exception as e: st.error(f"Run `python setup_database.py` first.\n\n{e}"); return
        run_pipeline(raw)

    df = st.session_state["pipeline_df"]
    embeddings = st.session_state["pipeline_embeddings"]

    # ── Sidebar ──────────────────────────────────────────────────────────────
    st.sidebar.markdown(
        "\n\n"
        "Surface recurring product issues using AI clustering. Cloud-integrated to automate manual data collection and uncover competitor flaws for targeted product improvements."
        
        ""
    )
    st.sidebar.markdown("---")
    st.sidebar.header("Filters")
    st.sidebar.caption(f"Last refresh: {fmt_ago(st.session_state.get('last_pipeline_run'))}")
    st.sidebar.markdown("---")

    time_preset = st.sidebar.radio("Time", ["All Time","Last 24 Hours","Last 2 Days","Last 7 Days","Last 30 Days"], horizontal=True)
    ts_map = {"Last 24 Hours": 1, "Last 2 Days": 2, "Last 7 Days": 7, "Last 30 Days": 30}
    time_start = datetime.now() - timedelta(days=ts_map[time_preset]) if time_preset in ts_map else None
    dr = None
    if time_preset == "All Time":
        mn, mx = df["review_date"].min().date(), df["review_date"].max().date()
        dr = st.sidebar.date_input("Range", value=(mn, mx), min_value=mn, max_value=mx)

    st.sidebar.markdown("---")
    sent_f = st.sidebar.multiselect("Sentiment", ["Positive","Neutral","Negative"], default=["Positive","Neutral","Negative"])
    rat_f = st.sidebar.slider("Rating", 1, 5, (1, 5))
    br_f = st.sidebar.multiselect("Branch", sorted(df["branch_name"].unique()), default=sorted(df["branch_name"].unique()))
    src_f = st.sidebar.multiselect("Source", sorted(df["review_source"].unique()), default=sorted(df["review_source"].unique()))
    res_f = st.sidebar.radio("Resolution", ["All","Resolved","Unresolved"], index=0)

    # Dark mode toggle at bottom of filters
    st.sidebar.markdown("---")
    dark_toggle = st.sidebar.toggle("Dark Mode", value=st.session_state.dark_mode)
    if dark_toggle != st.session_state.dark_mode:
        st.session_state.dark_mode = dark_toggle
        st.rerun()

    mask = (df["sentiment"].isin(sent_f) & df["rating"].between(rat_f[0], rat_f[1])
            & df["branch_name"].isin(br_f) & df["review_source"].isin(src_f))
    if time_start: mask &= df["review_date"] >= time_start
    elif time_preset == "All Time" and isinstance(dr, tuple) and len(dr) == 2:
        mask &= (df["review_date"].dt.date >= dr[0]) & (df["review_date"].dt.date <= dr[1])
    if res_f == "Resolved": mask &= df["is_resolved"] == "Yes"
    elif res_f == "Unresolved": mask &= df["is_resolved"] == "No"

    filtered = df[mask].copy()

    # ══════════════════════════════════════════════════════════════════════════
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📊 Executive Summary", "🔬 Semantic Search",
        "❓ Uncategorizable", "📋 Complaint Tickets", "📥 Data Export", "🔑 Admin"])

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 1 — EXECUTIVE SUMMARY
    # ══════════════════════════════════════════════════════════════════════════
    with tab1:
        comp_count = int(filtered["is_complaint"].sum())
        unres_count = int(((filtered["is_resolved"]=="No") & filtered["is_complaint"]).sum())

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total Reviews", len(filtered))
        c2.metric("Avg Rating", f"{filtered['rating'].mean():.1f}" if len(filtered) else "—")
        c3.metric("Complaints", comp_count)
        c4.metric("Unresolved", unres_count)
        c5.metric("Issue Types", filtered["issue_type"].nunique())

        st.markdown("---")

        # ── Donut (full row) ─────────────────────────────────────────────────
        st.subheader("Issue Distribution")
        donut_sent = st.multiselect("Show issues for:", ["Negative","Neutral","Positive"],
                                     default=["Negative","Neutral"], key="donut_filter")
        dd = filtered[filtered["sentiment"].isin(donut_sent)] if donut_sent else filtered
        if not dd.empty:
            cts = dd["issue_type"].value_counts().reset_index()
            cts.columns = ["issue_type", "count"]
            fig = px.pie(cts, values="count", names="issue_type", hole=0.5,
                         color_discrete_sequence=px.colors.qualitative.Set2)
            fig.update_traces(textposition="inside", textinfo="percent+label", textfont_size=10,
                              hovertemplate="<b>%{label}</b><br>Total Issues: %{value}<extra></extra>")
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=500,
                              showlegend=False)
            st.plotly_chart(style_chart(fig), use_container_width=True)
        else:
            st.info("No data for selected filters.")

        st.markdown("---")

        # ── Resolution + Branch histogram ────────────────────────────────────
        cl, cr = st.columns(2)
        with cl:
            nn = filtered[filtered["sentiment"].isin(["Negative","Neutral"])]
            if not nn.empty:
                ry = (nn["is_resolved"]=="Yes").sum(); rn = len(nn) - ry
                fig = go.Figure(data=[go.Pie(labels=["Resolved","Unresolved"], values=[ry, rn],
                    hole=0.45, marker_colors=["#2ecc71","#e74c3c"], textinfo="value+percent",
                    hovertemplate="<b>%{label}</b><br>Total: %{value}<extra></extra>")])
                fig.update_layout(title="Complaint Resolution", margin=dict(t=50,b=20), height=380,
                                  legend=dict(orientation="h",y=-0.1))
                st.plotly_chart(style_chart(fig), use_container_width=True)
        with cr:
            nn2 = filtered[filtered["sentiment"].isin(["Negative","Neutral"])]
            if not nn2.empty:
                hd = nn2.groupby(["branch_name","sentiment"]).size().reset_index()
                hd.columns = ["branch_name","sentiment","count"]
                fig = px.bar(hd, x="branch_name", y="count", color="sentiment", barmode="group",
                             title="Issues by Branch",
                             color_discrete_map={"Negative":"#e74c3c","Neutral":"#f39c12"},
                             labels={"branch_name":"Branch","count":"Total Issues","sentiment":"Type"})
                fig.update_traces(hovertemplate="<b>%{x}</b><br>Total Issues: %{y}<extra></extra>")
                fig.update_layout(margin=dict(t=50,b=20), height=380, legend=dict(orientation="h",y=-0.15))
                st.plotly_chart(style_chart(fig), use_container_width=True)

        # ── Resolution Time + CSAT ────────────────────────────────────────────
        cl2, cr2 = st.columns(2)
        with cl2:
            resolved = filtered[(filtered["is_complaint"]) & (filtered["is_resolved"]=="Yes")
                                & (filtered["resolved_date"].notna())].copy()
            if not resolved.empty:
                resolved["resolve_hours"] = (
                    (pd.to_datetime(resolved["resolved_date"]) - resolved["review_date"])
                    .dt.total_seconds() / 3600
                ).clip(lower=0)
                avg_time = (resolved.groupby("issue_type")["resolve_hours"]
                            .mean().sort_values(ascending=False).head(5).reset_index())
                avg_time.columns = ["issue_type", "avg_hours"]
                fig = px.bar(avg_time, x="issue_type", y="avg_hours",
                             title="Slowest Issues to Resolve (Avg Hours)",
                             color="avg_hours",
                             color_continuous_scale=["#a8d4f5","#4A90D9","#1a5276"],
                             labels={"issue_type":"Issue","avg_hours":"Avg Hours"})
                fig.update_traces(
                    hovertemplate="<b>%{x}</b><br>Avg Resolution: %{y:.1f} hrs<extra></extra>")
                fig.update_layout(height=320, margin=dict(t=50,b=20),
                                  xaxis_tickangle=-25, showlegend=False,
                                  coloraxis_showscale=False)
                st.plotly_chart(style_chart(fig), use_container_width=True)
            else:
                st.info("No resolved complaints to analyze resolution time.")
        with cr2:
            if not filtered.empty:
                csat_series = filtered.groupby("week_start").apply(
                    lambda g: (g["rating"] >= 4).sum() / len(g) * 100 if len(g) else 0
                )
                csat_df = csat_series.reset_index()
                csat_df.columns = ["week_start", "csat"]
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=csat_df["week_start"], y=csat_df["csat"],
                    mode="lines+markers+text",
                    text=[f"{v:.0f}%" for v in csat_df["csat"]],
                    textposition="top center", textfont=dict(size=10),
                    line=dict(color="#2ecc71", width=3),
                    hovertemplate="<b>Week: %{x}</b><br>CSAT: %{y:.1f}%<extra></extra>"))
                fig.update_layout(title="CSAT (% reviews >= 4 stars)", height=320,
                                  yaxis_title="CSAT %", margin=dict(t=50,b=20))
                st.plotly_chart(style_chart(fig), use_container_width=True)

        # ── Positive vs Negative vs Neutral over time ────────────────────────
        if not filtered.empty:
            wk = filtered.groupby(["week_start","sentiment"]).size().reset_index()
            wk.columns = ["week_start","sentiment","count"]
            fig = px.line(wk, x="week_start", y="count", color="sentiment", markers=True,
                          title="Positive vs Negative vs Neutral Reviews Over Time",
                          color_discrete_map={"Positive":"#2ecc71","Negative":"#e74c3c","Neutral":"#f39c12"})
            fig.update_layout(xaxis_title="Week", yaxis_title="Count", height=320,
                              margin=dict(t=50,b=20), legend=dict(orientation="h",y=-0.25))
            st.plotly_chart(style_chart(fig), use_container_width=True)

        st.markdown("---")

        # ── Top 5 (bidirectional: mixed reviews surface in both panels) ──────
        cb, cg = st.columns(2)
        with cb:
            st.subheader("Top 5 Complaints")
            # Primary: 1-2 star reviews under their own issue_type
            comp_primary = filtered[filtered["is_complaint"]].copy()
            comp_primary["surface_label"] = comp_primary["issue_type"]
            # Secondary: 4-5 star reviews flagged Mixed whose secondary points to a NEGATIVE label
            comp_mixed = filtered[(filtered["is_positive"]) &
                                  (filtered["secondary_issue"].notna())].copy()
            comp_mixed = comp_mixed[comp_mixed["secondary_issue"].isin(NEGATIVE_LABELS)]
            comp_mixed["surface_label"] = comp_mixed["secondary_issue"]
            comps = pd.concat([comp_primary, comp_mixed], ignore_index=True)
            if not comps.empty:
                top = (comps.groupby("surface_label")
                       .agg(count=("review_id","size"), likes=("likes","sum"), sample=("review_text","first"))
                       .sort_values("count", ascending=False).head(5).reset_index())
                for _, r in top.iterrows():
                    with st.expander(f"**{r['surface_label']}** — {r['count']} complaints | {r['likes']} likes"):
                        st.write(f"*\"{r['sample'][:250]}\"*")
                        for rv in comps[comps["surface_label"]==r["surface_label"]]["review_text"].tolist()[1:4]:
                            st.caption(f"— {rv[:150]}...")
        with cg:
            st.subheader("Top 5 Praised")
            # Primary: 4-5 star reviews under their own issue_type
            pos_primary = filtered[filtered["is_positive"]].copy()
            pos_primary["surface_label"] = pos_primary["issue_type"]
            # Secondary: 1-2 star reviews flagged Mixed whose secondary points to a POSITIVE label
            pos_mixed = filtered[(filtered["is_complaint"]) &
                                 (filtered["secondary_issue"].notna())].copy()
            pos_mixed = pos_mixed[pos_mixed["secondary_issue"].isin(POSITIVE_LABELS)]
            pos_mixed["surface_label"] = pos_mixed["secondary_issue"]
            pos = pd.concat([pos_primary, pos_mixed], ignore_index=True)
            if not pos.empty:
                top = (pos.groupby("surface_label")
                       .agg(count=("review_id","size"), likes=("likes","sum"), sample=("review_text","first"))
                       .sort_values("count", ascending=False).head(5).reset_index())
                for _, r in top.iterrows():
                    with st.expander(f"**{r['surface_label']}** — {r['count']} praises | {r['likes']} likes"):
                        st.write(f"*\"{r['sample'][:250]}\"*")
                        for rv in pos[pos["surface_label"]==r["surface_label"]]["review_text"].tolist()[1:4]:
                            st.caption(f"— {rv[:150]}...")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 2 — SEMANTIC SEARCH (sentiment-aware)
    # ══════════════════════════════════════════════════════════════════════════
    with tab2:
        st.subheader("Search by Meaning")
        q = st.text_input("Enter a phrase", placeholder='e.g. "slow refund" or "uncomfortable mattress"')
        if q:
            model = load_model()
            from sklearn.metrics.pairwise import cosine_similarity
            sims = cosine_similarity(model.encode([q]), embeddings)[0]

            # Detect query sentiment; demote contradicting reviews so polarity
            # is respected. Sentence embeddings group "loud" and "quiet" by
            # topic (room acoustics) — without this filter, a query about
            # "loud rooms" returns 5-star quiet-room reviews.
            q_sent = query_sentiment(q)
            df_local = df.reset_index(drop=True)

            if q_sent == "Negative":
                # Keep reviews rated ≤3 OR aspect-flagged as Negative/Mixed
                valid = (df_local["rating"] <= 3).values | \
                        (df_local["aspect_sentiment"].isin(["Negative","Mixed"])).values
                adjusted = np.where(valid, sims, sims - 2.0)
                st.caption("Detected as a **negative-aspect** query — filtering to reviews mentioning the problem.")
            elif q_sent == "Positive":
                valid = (df_local["rating"] >= 3).values | \
                        (df_local["aspect_sentiment"].isin(["Positive","Mixed"])).values
                adjusted = np.where(valid, sims, sims - 2.0)
                st.caption("Detected as a **positive-aspect** query — filtering to reviews praising this.")
            else:
                adjusted = sims

            order = adjusted.argsort()[-10:][::-1]
            shown = 0
            for idx in order:
                if adjusted[idx] < 0:  # filtered out
                    continue
                r = df_local.iloc[idx]
                st.write(f"**[{sims[idx]*100:.0f}% | {r['rating']} stars | {'Resolved' if r['is_resolved']=='Yes' else 'Open'} | {r['likes']} likes]** {r['review_text'][:250]}")
                cap = f"{r['issue_type']} | {r['branch_name']} ({r['review_source']}) | {r['reviewer_name']}"
                if pd.notna(r.get("secondary_issue")):
                    cap += f" | also: {r['secondary_issue']}"
                st.caption(cap)
                shown += 1
            if shown == 0:
                st.info("No reviews match this query with matching sentiment polarity. Try different wording.")

        st.markdown("---")
        st.subheader("Synonym Demo")
        ca, cb_ = st.columns(2)
        with ca: wa = st.text_input("Phrase A", value="telephone")
        with cb_: wb = st.text_input("Phrase B", value="phone")
        if wa and wb:
            model = load_model()
            from sklearn.metrics.pairwise import cosine_similarity as cs
            e = model.encode([wa, wb])
            st.metric(f"'{wa}' ↔ '{wb}'", f"{cs([e[0]],[e[1]])[0][0]*100:.1f}%")
            demos = [("telephone","phone"),("bed","cot"),("call times are too long","customer service is slow"),
                     ("smelly rooms","bad rooms"),("overpriced","too expensive"),("refund denied","won't give money back")]
            ea, eb_ = model.encode([p[0] for p in demos]), model.encode([p[1] for p in demos])
            st.dataframe(pd.DataFrame([{"Phrase A":a,"Phrase B":b,"Similarity":f"{cs([ea[i]],[eb_[i]])[0][0]*100:.0f}%"}
                                        for i,(a,b) in enumerate(demos)]),
                         use_container_width=True, hide_index=True)

        # Word Vectors illustration
        st.markdown("---")
        st.subheader("How Semantic Clustering Works")
        st.caption("Reviews with similar meaning are grouped together — even when they use completely different words.")
        if os.path.exists("word_vectors.webp"):
            st.image("word_vectors.webp", use_container_width=True)

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 3 — UNCATEGORIZABLE
    # ══════════════════════════════════════════════════════════════════════════
    with tab3:
        st.subheader("Low-Confidence Reviews")
        uncat = filtered[filtered["is_uncategorizable"]].sort_values("confidence_distance", ascending=False)
        st.metric("Flagged", len(uncat))
        if not uncat.empty:
            itypes = sorted(df["issue_type"].dropna().unique().tolist())
            for _, row in uncat.iterrows():
                rid = row["review_id"]
                conf = max(0, (1 - row["confidence_distance"]) * 100)
                with st.expander(f"[{conf:.0f}% confidence] #{rid} — {row['reviewer_name']} — {row['rating']} stars"):
                    st.write(row["review_text"])
                    st.caption(f"{row['review_date'].strftime('%Y-%m-%d %H:%M')} | {row['likes']} likes | {row['branch_name']}")
                    if row["hotel_response"]: st.info(f"**Response:** {row['hotel_response']}")
                    c1, c2, c3 = st.columns([3, 2, 2])
                    with c1:
                        ci = itypes.index(row["issue_type"]) if row["issue_type"] in itypes else 0
                        nc = st.selectbox("Issue Type", itypes, index=ci, key=f"cat_{rid}")
                    with c2:
                        so = ["Positive","Neutral","Negative","Mixed"]
                        si = so.index(row["aspect_sentiment"]) if row["aspect_sentiment"] in so else 1
                        ns = st.selectbox("Sentiment", so, index=si, key=f"sent_{rid}")
                    with c3:
                        st.write(""); st.write("")
                        if st.button("Submit", key=f"sub_{rid}"): st.session_state[f"cfm_{rid}"] = True
                    if st.session_state.get(f"cfm_{rid}"):
                        st.warning(f"Confirm: **{nc}** / **{ns}** — remove from uncategorizable?")
                        y, n = st.columns(2)
                        with y:
                            if st.button("Confirm", key=f"y_{rid}"):
                                i = df.index[df["review_id"]==rid][0]
                                df.at[i,"issue_type"]=nc; df.at[i,"aspect_sentiment"]=ns; df.at[i,"is_uncategorizable"]=False
                                st.session_state["pipeline_df"]=df; save_enriched_db(df, ENRICHED_DB_PATH)
                                st.session_state.pop(f"cfm_{rid}",None); st.toast(f"#{rid} updated."); st.rerun()
                        with n:
                            if st.button("Cancel", key=f"n_{rid}"):
                                st.session_state.pop(f"cfm_{rid}",None); st.rerun()
        else:
            st.success("All reviews confidently categorized.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 4 — COMPLAINT TICKETS
    # ══════════════════════════════════════════════════════════════════════════
    with tab4:
        st.subheader("Complaint Tickets")

        # Only unresolved negative + neutral
        tickets = filtered[(filtered["sentiment"].isin(["Negative","Neutral"])) & (filtered["is_resolved"]=="No")].copy()
        tickets["hours_since"] = ((datetime.now() - tickets["review_date"]).dt.total_seconds() / 3600).round(1)

        # Sorting controls
        sc1, sc2 = st.columns(2)
        with sc1:
            sort_by = st.selectbox("Sort by", ["Time Open (longest first)","Time Open (newest first)","Likes (highest first)","Likes (lowest first)"])
        with sc2:
            ticket_branch = st.multiselect("Filter Branch", sorted(tickets["branch_name"].unique()),
                                            default=sorted(tickets["branch_name"].unique()), key="ticket_branch")

        tickets = tickets[tickets["branch_name"].isin(ticket_branch)]

        if sort_by == "Time Open (longest first)": tickets = tickets.sort_values("hours_since", ascending=False)
        elif sort_by == "Time Open (newest first)": tickets = tickets.sort_values("hours_since", ascending=True)
        elif sort_by == "Likes (highest first)": tickets = tickets.sort_values("likes", ascending=False)
        elif sort_by == "Likes (lowest first)": tickets = tickets.sort_values("likes", ascending=True)

        st.write(f"**{len(tickets)} open tickets**")

        if not tickets.empty:
            for _, row in tickets.iterrows():
                rid = row["review_id"]
                hrs = row["hours_since"]

                # Ticket card layout
                st.markdown(f"""<div class="ticket-card">
                    <div class="ticket-header">
                        <span class="ticket-id">#{rid}</span>
                        <span class="ticket-time">{fmt_hours(hrs)} open</span>
                        <span class="ticket-likes">{row['likes']} likes</span>
                        <span class="ticket-branch">{row['branch_name']} · {row['review_source']}</span>
                    </div>
                </div>""", unsafe_allow_html=True)

                with st.expander(f"**{row['issue_type']}** — {row['reviewer_name']} — {row['rating']} stars"):
                    st.write(row["review_text"])
                    st.caption(f"Posted: {row['review_date'].strftime('%Y-%m-%d %H:%M')} | "
                               f"Aspect: {row['aspect_sentiment']} | Category: {row['issue_subcategory']}")
                    if row["hotel_response"]:
                        st.info(f"**Our Response:** {row['hotel_response']}")

                    if st.button("Issue Resolved", key=f"resolve_{rid}", type="primary"):
                        i = df.index[df["review_id"]==rid][0]
                        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        df.at[i, "is_resolved"] = "Yes"
                        df.at[i, "resolved_date"] = now_str
                        df.at[i, "time_resolved"] = now_str
                        st.session_state["pipeline_df"] = df
                        save_enriched_db(df, ENRICHED_DB_PATH)
                        st.toast(f"Ticket #{rid} resolved.")
                        st.rerun()
        else:
            st.success("No open tickets. All complaints resolved!")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 5 — DATA EXPORT
    # ══════════════════════════════════════════════════════════════════════════
    with tab5:
        st.subheader("Data Export")
        ecols = ["review_id","reviewer_name","review_text","rating","likes","review_date",
                 "review_source","branch_name","sentiment","aspect_sentiment",
                 "issue_category","issue_subcategory","issue_type","is_resolved",
                 "hotel_response","resolved_date","time_resolved","is_uncategorizable","confidence_distance"]
        edf = filtered[[c for c in ecols if c in filtered.columns]].sort_values("review_date", ascending=False)
        st.info("AI columns: issue_category, issue_subcategory, issue_type, aspect_sentiment, is_uncategorizable")
        st.write(f"**{len(edf)} reviews** match filters.")
        st.dataframe(edf.head(10), use_container_width=True, height=300)
        c1, c2, c3, _ = st.columns([1, 1, 1, 3])
        with c1: st.download_button("Download CSV", edf.to_csv(index=False), "enriched_reviews.csv", "text/csv")
        with c2:
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as w: edf.to_excel(w, index=False, sheet_name="Reviews")
            st.download_button("Export Excel", buf.getvalue(), "enriched_reviews.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with c3:
            if os.path.exists(ENRICHED_DB_PATH):
                st.download_button("SQLite DB", open(ENRICHED_DB_PATH, "rb").read(), "enriched_reviews.db")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 6 — ADMIN
    # ══════════════════════════════════════════════════════════════════════════
    with tab6:
        if not st.session_state.admin_logged_in:
            st.subheader("Admin Login")
            with st.form("login"):
                u = st.text_input("Username"); p = st.text_input("Password", type="password")
                if st.form_submit_button("Login"):
                    if u == ADMIN_USER and hashlib.sha256(p.encode()).hexdigest() == ADMIN_PASS_HASH:
                        st.session_state.admin_logged_in = True; st.rerun()
                    else: st.error("Invalid. Default: admin / admin123")
        else:
            st.subheader("Admin Panel")
            if st.button("Logout"): st.session_state.admin_logged_in = False; st.rerun()
            st.markdown("---")

            st.subheader("Refresh Data")
            st.caption("Uses API quota. Manage carefully.")
            adf = load_admin_config()
            for _, cfg in adf[adf["is_active"]==1].iterrows():
                ld = datetime.strptime(cfg["last_refresh"], "%Y-%m-%d %H:%M:%S") if pd.notna(cfg["last_refresh"]) else None
                ci, cb_ = st.columns([4, 1])
                with ci: st.write(f"**{cfg['branch_name']}** — {cfg['review_source']} | Last: {fmt_ago(ld)}")
                with cb_:
                    if st.button("Refresh", key=f"ref_{cfg['config_id']}"):
                        update_last_refresh(cfg["branch_name"], cfg["review_source"])
                        for k in ["pipeline_df","pipeline_embeddings"]: st.session_state.pop(k, None)
                        st.cache_data.clear(); st.rerun()

            st.markdown("---")
            st.subheader("API Configurations")
            adf = load_admin_config()
            for _, cfg in adf.iterrows():
                cid = cfg["config_id"]
                with st.expander(f"**{cfg['branch_name']}** — {cfg['review_source']}"):
                    nb = st.text_input("Branch", value=cfg["branch_name"], key=f"bn_{cid}")
                    ns = st.selectbox("Source", ["Google","Yelp","TripAdvisor"],
                                      index=["Google","Yelp","TripAdvisor"].index(cfg["review_source"]) if cfg["review_source"] in ["Google","Yelp","TripAdvisor"] else 0,
                                      key=f"src_{cid}")
                    nk = st.text_input("API Key", value=cfg["api_key"] or "", type="password", key=f"key_{cid}")
                    np_ = st.text_input("Place ID", value=cfg["place_id"] or "", key=f"pid_{cid}")
                    sc_, dc_ = st.columns(2)
                    with sc_:
                        if st.button("Save", key=f"save_{cid}"):
                            update_admin_field(cid,"branch_name",nb); update_admin_field(cid,"review_source",ns)
                            update_admin_field(cid,"api_key",nk); update_admin_field(cid,"place_id",np_)
                            st.toast(f"Saved {nb}"); st.rerun()
                    with dc_:
                        if st.button("Remove", key=f"del_{cid}"):
                            delete_admin_config(cid); st.toast("Removed"); st.rerun()

            st.markdown("---")
            st.subheader("Add New")
            with st.form("add_cfg"):
                ab = st.text_input("Branch Name"); asrc = st.selectbox("Source", ["Google","Yelp","TripAdvisor"])
                ak = st.text_input("API Key", type="password"); ap = st.text_input("Place ID")
                if st.form_submit_button("Add"):
                    if ab and ak: save_admin_config_row(ab, asrc, ak, ap); st.success(f"Added {ab}"); st.rerun()
                    else: st.error("Branch and key required.")


if __name__ == "__main__":
    main()