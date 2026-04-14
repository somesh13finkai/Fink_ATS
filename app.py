"""
app.py — Streamlit UI for ATS RAG Pipeline.

Connects directly to FastAPI backend (STREAMLIT_BACKEND_URL).
3 tabs: Upload & Ingest | Rank Candidates | Results
"""

import time
import requests
import streamlit as st

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Finkraft ATS Pipeline",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Load backend URL from settings ─────────────────────────────────────────────
try:
    from settings import get_settings
    _s = get_settings()
    BACKEND_URL = _s.STREAMLIT_BACKEND_URL
except Exception:
    BACKEND_URL = "http://localhost:8000"

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        color: #1F3864;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #2E75B6;
        margin-bottom: 2rem;
    }
    .tier-badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .tier-SENIOR { background: #d4edda; color: #155724; }
    .tier-LEADERSHIP { background: #cce5ff; color: #004085; }
    .tier-MID-LEVEL { background: #cce5ff; color: #004085; }
    .tier-MID-JUNIOR { background: #fff3cd; color: #856404; }
    .tier-JUNIOR { background: #e2e3e5; color: #383d41; }
    .rec-strong { background: #d4edda; color: #155724; padding: 2px 8px; border-radius: 8px; font-size:0.8rem; }
    .rec-conditional { background: #fff3cd; color: #856404; padding: 2px 8px; border-radius: 8px; font-size:0.8rem; }
    .rec-interview { background: #cce5ff; color: #004085; padding: 2px 8px; border-radius: 8px; font-size:0.8rem; }
    .rec-donotproceed { background: #f8d7da; color: #721c24; padding: 2px 8px; border-radius: 8px; font-size:0.8rem; }
    .scorecard-header { font-weight: 600; color: #1F3864; }
    .section-divider { border-top: 2px solid #2E75B6; margin: 1rem 0; }
</style>
""", unsafe_allow_html=True)

# ── HEADER ─────────────────────────────────────────────────────────────────────
st.markdown('<div class="main-header">🎯 Finkraft Internal ATS Pipeline</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">AI-powered resume ranking & candidate assessment</div>', unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR — LLM Configuration & Ingestion Source
# ══════════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown("## ⚙️ LLM Configuration")
    provider = st.selectbox(
        "Provider",
        options=["Gemini", "OpenAI", "Anthropic", "Grok", "Ollama"],
        help="Select the LLM provider for candidate assessment",
    )
    model = st.text_input(
        "Model Name",
        value={
            "Gemini": "gemini-1.5-flash",
            "OpenAI": "gpt-4o-mini",
            "Anthropic": "claude-3-haiku-20240307",
            "Grok": "grok-beta",
            "Ollama": "llama3",
        }.get(provider, ""),
        placeholder="e.g. gemini-1.5-flash",
    )
    api_key = st.text_input(
        "API Key",
        type="password",
        placeholder="sk-... (not required for Ollama)",
    )
    if provider == "Ollama":
        st.caption("ℹ️ For Ollama, API key is not required. Make sure Ollama is running locally.")

    st.markdown("---")
    st.markdown("## 📥 Ingestion Source")
    st.selectbox(
        "Source",
        options=["Manual Upload (Active)", "Zoho Recruit (Coming Soon)"],
        disabled=True,
        help="Zoho Recruit integration is coming soon",
    )
    st.caption("🔜 Zoho Recruit integration will be enabled in Phase 2")

    st.markdown("---")
    st.markdown(f"**Backend:** `{BACKEND_URL}`")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN TABS
# ══════════════════════════════════════════════════════════════════════════════

tab1, tab2, tab3 = st.tabs(["📤 Upload & Ingest", "🔍 Rank Candidates", "📊 Results"])

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1: Upload & Ingest
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    st.markdown("### 📤 Upload Resumes")
    col1, col2 = st.columns([1, 2])

    with col1:
        job_id_input = st.text_input(
            "Job ID",
            placeholder="e.g. senior-pm-apr2026",
            help="Unique identifier for this hiring round",
            max_chars=64,
        )

    uploaded_files = st.file_uploader(
        "Upload Resumes (PDF or DOCX)",
        accept_multiple_files=True,
        type=["pdf", "docx"],
    )

    if uploaded_files:
        st.caption(f"📎 {len(uploaded_files)} file(s) selected")

    ingest_btn = st.button(
        "🚀 Upload & Ingest Resumes",
        disabled=not (job_id_input and uploaded_files),
        type="primary",
    )

    if ingest_btn:
        with st.spinner("Uploading files..."):
            files_data = [
                ("files", (f.name, f.read(), f.type)) for f in uploaded_files
            ]
            try:
                resp = requests.post(
                    f"{BACKEND_URL}/api/ingest",
                    data={"job_id": job_id_input},
                    files=files_data,
                    timeout=60,
                )
                resp.raise_for_status()
                data = resp.json()
                st.success(f"✅ Queued {data['total_files']} files for ingestion (Job: `{data['job_id']}`)")
                st.session_state["active_job_id"] = job_id_input
            except Exception as e:
                st.error(f"❌ Upload failed: {e}")

    # Progress polling
    if "active_job_id" in st.session_state:
        jid = st.session_state["active_job_id"]
        st.markdown(f"**Monitoring Job:** `{jid}`")

        status_placeholder = st.empty()
        progress_bar = st.progress(0)

        def refresh_status():
            try:
                r = requests.get(f"{BACKEND_URL}/api/status/{jid}", timeout=10)
                r.raise_for_status()
                return r.json()
            except Exception:
                return None

        status_data = refresh_status()
        if status_data:
            total = max(status_data["total_files"], 1)
            processed = status_data["processed"]
            failed = status_data["failed"]
            pct = int((processed + failed) / total * 100)
            progress_bar.progress(min(pct, 100))
            status_placeholder.info(
                f"**Status:** {status_data['status'].upper()}  |  "
                f"✅ Processed: {processed}/{total}  |  ❌ Failed: {failed}"
            )

            if status_data["status"] not in ("done", "failed"):
                if st.button("🔄 Refresh Status"):
                    st.rerun()
            else:
                progress_bar.progress(100)
                if status_data["status"] == "done":
                    st.success("✅ Ingestion complete! Go to **Rank Candidates** tab to continue.")
                else:
                    st.error("⚠️ Ingestion finished with errors. Check logs for details.")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2: Rank Candidates
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    st.markdown("### 🔍 Rank Candidates Against a Job Description")

    rank_job_id = st.text_input(
        "Job ID",
        value=st.session_state.get("active_job_id", ""),
        placeholder="e.g. senior-pm-apr2026",
        key="rank_job_id",
        max_chars=64,
    )

    col_jd1, col_jd2 = st.columns([4, 1])
    with col_jd1:
        jd_text = st.text_area(
            "Job Description",
            height=350,
            placeholder="Paste the full job description here...",
            help="The system will embed this JD and find the top 30 resumes via cosine similarity, then run LLM assessment on each.",
        )
    with col_jd2:
        st.button(
            "📥 Load JD from Zoho",
            disabled=True,
            help="Zoho Recruit integration coming soon (FR-18)",
        )
        st.caption("🔜 Coming soon")

    rank_btn = st.button(
        "⚡ Run Ranking",
        disabled=not (rank_job_id and jd_text and model),
        type="primary",
    )

    if rank_btn:
        with st.spinner("Starting ranking pipeline..."):
            try:
                payload = {
                    "job_id": rank_job_id,
                    "jd_text": jd_text,
                    "provider": provider.lower(),
                    "model": model,
                    "api_key": api_key,
                }
                resp = requests.post(f"{BACKEND_URL}/api/rank", json=payload, timeout=30)
                resp.raise_for_status()
                st.success("🚀 Ranking started! Switch to the **Results** tab and refresh to see candidates as they're assessed.")
            except Exception as e:
                st.error(f"❌ Ranking failed: {e}")

    # Poll ranking status
    if "rank_job_id" in st.session_state:
        rjid = st.session_state["rank_job_id"]
        try:
            r = requests.get(f"{BACKEND_URL}/api/status/{rjid}", timeout=10)
            st_data = r.json()
            if st_data["status"] == "running":
                st.info(f"⏳ Ranking in progress for `{rjid}`...")
            elif st_data["status"] == "done":
                st.success("✅ Ranking complete. Check the Results tab.")
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3: Results
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    st.markdown("### 📊 Ranked Candidate Results")

    results_job_id = st.text_input(
        "Job ID",
        value=st.session_state.get("rank_job_id", st.session_state.get("active_job_id", "")),
        placeholder="e.g. senior-pm-apr2026",
        key="results_job_id",
        max_chars=64,
    )

    col_r1, col_r2 = st.columns([1, 5])
    with col_r1:
        load_results_btn = st.button("🔄 Load Results", type="primary")

    if load_results_btn and results_job_id:
        try:
            resp = requests.get(f"{BACKEND_URL}/api/results/{results_job_id}", timeout=15)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            st.session_state["results_data"] = candidates
            st.session_state["results_for_job"] = results_job_id
        except Exception as e:
            st.error(f"❌ Could not load results: {e}")

    # Render results
    if "results_data" in st.session_state and st.session_state["results_data"]:
        candidates = st.session_state["results_data"]
        rjid = st.session_state.get("results_for_job", results_job_id)

        st.markdown(f"**{len(candidates)} candidates ranked** for Job `{rjid}`")
        st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)

        def _tier_badge(tier: str) -> str:
            cls = f"tier-{tier.replace(' ', '-')}"
            return f'<span class="tier-badge {cls}">{tier}</span>'

        def _rec_badge(rec: str) -> str:
            if "Strong" in rec:
                return f'<span class="rec-strong">✅ {rec}</span>'
            elif "Conditional" in rec:
                return f'<span class="rec-conditional">⚠️ {rec}</span>'
            elif "Interview" in rec:
                return f'<span class="rec-interview">🔵 {rec}</span>'
            else:
                return f'<span class="rec-donotproceed">🚫 {rec}</span>'

        for cand in candidates:
            with st.expander(
                f"#{cand['rank']}  {cand['filename']}  |  "
                f"Fit Score: {cand['overall_fit_score']:.1f}/10  |  "
                f"{cand['profile_tier']}  |  {cand['recommendation']}",
                expanded=False,
            ):
                col_a, col_b, col_c, col_d = st.columns(4)
                with col_a:
                    st.metric("Fit Score", f"{cand['overall_fit_score']:.2f}/10")
                with col_b:
                    st.metric("Similarity", f"{cand['similarity_score']:.3f}")
                with col_c:
                    st.markdown(f"**Tier:**  {_tier_badge(cand['profile_tier'])}", unsafe_allow_html=True)
                with col_d:
                    st.markdown(f"**Rec:**  {_rec_badge(cand['recommendation'])}", unsafe_allow_html=True)

                st.markdown("---")

                # Load full module on demand
                module_key = f"module_{cand['candidate_id']}"
                if st.button(f"📋 Load Full Assessment", key=f"load_{cand['candidate_id']}"):
                    try:
                        mod_resp = requests.get(
                            f"{BACKEND_URL}/api/results/{rjid}/{cand['candidate_id']}/module",
                            timeout=15,
                        )
                        mod_resp.raise_for_status()
                        st.session_state[module_key] = mod_resp.json()["module"]
                    except Exception as e:
                        st.error(f"Could not load assessment: {e}")

                if module_key in st.session_state:
                    mod = st.session_state[module_key]

                    # Snapshot
                    st.markdown("#### 📝 Executive Snapshot")
                    st.write(mod.get("snapshot", ""))

                    # Scorecard
                    st.markdown("#### 📊 Weighted Fit Scorecard")
                    scorecard = mod.get("scorecard", [])
                    if scorecard:
                        import pandas as pd
                        sc_df = pd.DataFrame(scorecard)[
                            ["dimension", "weight", "raw_score", "weighted_score", "signal"]
                        ]
                        sc_df.columns = ["Dimension", "Weight (%)", "Raw Score", "Weighted Score", "Signal"]
                        st.dataframe(sc_df, use_container_width=True, hide_index=True)
                        st.info(f"**Overall Fit Score: {mod.get('overall_fit_score', 0):.2f} / 10.0**")

                    # Competency analysis
                    st.markdown("#### 🎯 Competency Match Analysis")
                    for comp in mod.get("competency_analysis", []):
                        st.markdown(f"**{comp.get('dimension')}** — `{comp.get('match_label')}`")
                        st.caption(comp.get("narrative", ""))
                        st.markdown("<br>", unsafe_allow_html=True)

                    # Interview guide
                    st.markdown("#### 🎤 Interview Guide")
                    guide = mod.get("interview_guide", {})
                    itab1, itab2, itab3 = st.tabs(["Screening", "HM Round", "Founder Round"])
                    round_map = {
                        "screening": itab1,
                        "hm_round": itab2,
                        "founder_round": itab3,
                    }
                    for round_key, tab_obj in round_map.items():
                        with tab_obj:
                            for i, q in enumerate(guide.get(round_key, []), 1):
                                with st.container():
                                    st.markdown(f"**Q{i}.** {q.get('question', '')}")
                                    tags = q.get("tags", [])
                                    if tags:
                                        st.caption(f"🏷️ {' | '.join(tags)}")
                                    st.caption(f"✅ *Look for:* {q.get('what_to_look_for', '')}")
                                    st.markdown("---")

                    # Decision framework
                    st.markdown("#### 🧭 Decision Framework")
                    df_data = mod.get("decision_framework", {})
                    rec = mod.get("recommendation", "")
                    if "Strong Hire" in rec:
                        st.success(f"**{rec}** — Score: {mod.get('overall_fit_score'):.2f}/10")
                    elif "Conditional" in rec:
                        st.warning(f"**{rec}** — Score: {mod.get('overall_fit_score'):.2f}/10")
                    elif "Interview" in rec:
                        st.info(f"**{rec}** — Score: {mod.get('overall_fit_score'):.2f}/10")
                    else:
                        st.error(f"**{rec}** — Score: {mod.get('overall_fit_score'):.2f}/10")

                    if isinstance(df_data, dict):
                        if df_data.get("key_strengths"):
                            st.markdown("**Key Strengths:** " + " | ".join(df_data["key_strengths"]))
                        if df_data.get("key_gaps"):
                            st.markdown("**Key Gaps:** " + " | ".join(df_data["key_gaps"]))
                        if df_data.get("conditions"):
                            st.markdown(f"**Conditions:** {df_data['conditions']}")

                # DOCX download button
                docx_url = f"{BACKEND_URL}/api/results/{rjid}/{cand['candidate_id']}/docx"
                st.markdown(
                    f'<a href="{docx_url}" target="_blank">'
                    f'<button style="background:#1F3864;color:white;border:none;padding:6px 14px;'
                    f'border-radius:6px;cursor:pointer;">📄 Download DOCX Report</button>'
                    f'</a>',
                    unsafe_allow_html=True,
                )

    elif "results_data" in st.session_state and not st.session_state["results_data"]:
        st.info("No candidates found yet. Run ranking first, then reload results.")
