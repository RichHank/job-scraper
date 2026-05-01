"""
Tulsa Job Finder — Enhanced edition
Aggregates listings from LinkedIn, Indeed, Glassdoor, and ZipRecruiter
with salary analytics, instant filters, and exportable insights.

Requires: streamlit, pandas, numpy, plotly, python-jobspy
    pip install streamlit pandas numpy plotly python-jobspy
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
from jobspy import scrape_jobs
from datetime import datetime

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Tulsa Job Finder", page_icon="💼", layout="wide")
st.title("💼 Professional Job Scraper")
st.markdown(
    "Aggregates listings from LinkedIn, Indeed, Glassdoor, and ZipRecruiter — "
    "with salary analytics and smart filters."
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
INTERVAL_TO_ANNUAL = {
    "yearly": 1,
    "monthly": 12,
    "weekly": 52,
    "daily": 260,    # ~working days
    "hourly": 2080,  # 40 hrs * 52 wks
}

INTERVAL_SUFFIX = {
    "yearly": "/yr", "monthly": "/mo", "weekly": "/wk",
    "daily": "/day", "hourly": "/hr",
}


def annualize(amount, interval):
    """Convert any pay interval to an annual figure for apples-to-apples comparison."""
    if pd.isna(amount) or pd.isna(interval):
        return np.nan
    multiplier = INTERVAL_TO_ANNUAL.get(str(interval).lower(), np.nan)
    if pd.isna(multiplier):
        return np.nan
    return amount * multiplier


def format_salary(row):
    """Build a human-readable salary string from min/max/interval."""
    mn, mx, iv = row.get("min_amount"), row.get("max_amount"), row.get("interval")
    if pd.isna(mn) and pd.isna(mx):
        return "—"
    suffix = INTERVAL_SUFFIX.get(str(iv).lower(), "")

    def fmt(v):
        if pd.isna(v):
            return "?"
        if v >= 1000:
            return f"${v/1000:.0f}k"
        return f"${v:.0f}"

    if pd.isna(mn):
        return f"up to {fmt(mx)}{suffix}"
    if pd.isna(mx) or mn == mx:
        return f"{fmt(mn)}{suffix}"
    return f"{fmt(mn)}–{fmt(mx)}{suffix}"


@st.cache_data(ttl=1800, show_spinner=False)
def run_scrape(terms_tuple, sites_tuple, location, results_wanted, distance, hours_old, country):
    """Cached scrape — changing filters won't re-hit the boards."""
    frames, errors = [], []
    for term in terms_tuple:
        try:
            df = scrape_jobs(
                site_name=list(sites_tuple),
                search_term=term,
                location=location,
                results_wanted=results_wanted,
                distance=distance,
                hours_old=hours_old if hours_old else None,
                country_indeed=country,
            )
            if df is not None and not df.empty:
                df["search_term"] = term
                frames.append(df)
        except Exception as e:
            errors.append(f"{term}: {e}")

    if not frames:
        return pd.DataFrame(), errors

    out = pd.concat(frames, ignore_index=True)
    if "job_url" in out.columns:
        out = out.drop_duplicates(subset=["job_url"])

    # Annualized salary columns + display string
    if "min_amount" in out.columns and "interval" in out.columns:
        out["min_annual"] = out.apply(lambda r: annualize(r.get("min_amount"), r.get("interval")), axis=1)
        out["max_annual"] = out.apply(lambda r: annualize(r.get("max_amount"), r.get("interval")), axis=1)
        out["salary_display"] = out.apply(format_salary, axis=1)

    # Days-old derived from date_posted
    if "date_posted" in out.columns:
        out["date_posted"] = pd.to_datetime(out["date_posted"], errors="coerce").dt.normalize()
        today = pd.Timestamp(datetime.now().date())
        out["days_old"] = (today - out["date_posted"]).dt.days

    return out, errors


# ---------------------------------------------------------------------------
# Sidebar — search parameters
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("🔍 Search Parameters")

    location = st.text_input("Location", value="Tulsa, OK")

    search_terms = st.text_area(
        "Keywords (newline or comma separated)",
        value="Logistics Manager\nOperations Manager\nFinance Analyst\nData Analyst",
        height=120,
    )

    sites = st.multiselect(
        "Job Boards",
        options=["indeed", "linkedin", "zip_recruiter", "glassdoor"],
        default=["indeed", "linkedin", "zip_recruiter", "glassdoor"],
    )

    col1, col2 = st.columns(2)
    with col1:
        results_wanted = st.number_input("Max per site/term", 10, 200, 25, step=5)
    with col2:
        distance = st.number_input("Radius (mi)", 5, 200, 25, step=5)

    hours_old = st.select_slider(
        "Postings from the last…",
        options=[24, 72, 168, 336, 720, 0],
        value=168,
        format_func=lambda h: {24: "24 hours", 72: "3 days", 168: "1 week",
                               336: "2 weeks", 720: "30 days", 0: "Any time"}[h],
    )

    country = st.text_input("Country (Indeed/Glassdoor)", value="USA")

    run = st.button("🚀 Run Scraper", type="primary", use_container_width=True)

    st.divider()
    st.caption("💡 Filters below the search update instantly without re-scraping.")


# ---------------------------------------------------------------------------
# Trigger scrape
# ---------------------------------------------------------------------------
if run:
    raw = search_terms.replace(",", "\n")
    terms = tuple(t.strip() for t in raw.split("\n") if t.strip())

    if not terms or not sites:
        st.warning("Add at least one keyword and one job board.")
    else:
        with st.spinner(f"Scraping {len(sites)} sites × {len(terms)} terms… (30–90s)"):
            df, errs = run_scrape(
                terms, tuple(sites), location,
                int(results_wanted), int(distance), int(hours_old), country,
            )
        st.session_state["jobs_df"] = df
        st.session_state["errors"] = errs


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------
if "jobs_df" in st.session_state:
    df = st.session_state["jobs_df"]
    errs = st.session_state.get("errors", [])

    if errs:
        with st.expander(f"⚠️ {len(errs)} keyword(s) had errors"):
            for e in errs:
                st.text(e)

    if df.empty:
        st.warning("No jobs matched. Try broader keywords, a wider radius, or a longer time window.")
        st.stop()

    # ---------------- Filters ----------------
    with st.expander("🎛️ Refine results", expanded=True):
        c1, c2, c3, c4 = st.columns(4)

        with c1:
            jt_options = sorted(df["job_type"].dropna().unique().tolist()) if "job_type" in df.columns else []
            jt_pick = st.multiselect("Job type", jt_options, default=jt_options)

        with c2:
            remote_pick = st.selectbox("Remote", ["Any", "Remote only", "On-site only"])

        with c3:
            sal_only = st.checkbox("Has salary listed", value=False)

        with c4:
            min_salary = st.number_input("Min annual salary ($)", 0, 500_000, 0, step=5_000)

    # Apply filters
    f = df.copy()

    if jt_options and 0 < len(jt_pick) < len(jt_options) and "job_type" in f.columns:
        f = f[f["job_type"].isin(jt_pick)]

    if "is_remote" in f.columns:
        if remote_pick == "Remote only":
            f = f[f["is_remote"] == True]  # noqa: E712
        elif remote_pick == "On-site only":
            f = f[(f["is_remote"] == False) | f["is_remote"].isna()]  # noqa: E712

    if sal_only and "min_annual" in f.columns:
        f = f[f["min_annual"].notna() | f["max_annual"].notna()]

    if min_salary > 0 and "max_annual" in f.columns:
        f = f[(f["max_annual"].fillna(0) >= min_salary) | (f["min_annual"].fillna(0) >= min_salary)]

    # ---------------- Snapshot ----------------
    st.subheader("📊 Snapshot")
    m1, m2, m3, m4, m5 = st.columns(5)

    with_sal = f.dropna(subset=["min_annual"], how="all") if "min_annual" in f.columns else pd.DataFrame()
    if "min_annual" in f.columns:
        with_sal = f[f["min_annual"].notna() | f["max_annual"].notna()]

    m1.metric("Listings", f"{len(f):,}")
    m2.metric(
        "With salary",
        f"{len(with_sal):,}",
        f"{len(with_sal)/len(f)*100:.0f}%" if len(f) else "0%",
    )

    if not with_sal.empty:
        midpoint = (
            with_sal["min_annual"].fillna(with_sal["max_annual"])
            + with_sal["max_annual"].fillna(with_sal["min_annual"])
        ) / 2
        m3.metric("Median salary", f"${midpoint.median()/1000:.0f}k")
        m4.metric("Avg salary", f"${midpoint.mean()/1000:.0f}k")
    else:
        m3.metric("Median salary", "—")
        m4.metric("Avg salary", "—")

    if "is_remote" in f.columns and len(f):
        remote_pct = f["is_remote"].fillna(False).astype(bool).mean() * 100
        m5.metric("Remote", f"{remote_pct:.0f}%")
    else:
        m5.metric("Remote", "—")

    # ---------------- Charts ----------------
    if not with_sal.empty and len(with_sal) >= 3:
        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:
            midpoints = (
                with_sal["min_annual"].fillna(with_sal["max_annual"])
                + with_sal["max_annual"].fillna(with_sal["min_annual"])
            ) / 2
            fig = px.histogram(
                x=midpoints, nbins=20,
                labels={"x": "Annualized salary ($)"},
                title="Salary distribution",
            )
            fig.update_layout(showlegend=False, height=320, margin=dict(t=40, b=20, l=10, r=10))
            st.plotly_chart(fig, use_container_width=True)

        with chart_col2:
            if "company" in f.columns:
                top_co = f["company"].value_counts().head(10).reset_index()
                top_co.columns = ["company", "count"]
                fig2 = px.bar(
                    top_co, x="count", y="company", orientation="h",
                    title="Top hiring companies",
                )
                fig2.update_layout(
                    yaxis={"categoryorder": "total ascending"},
                    height=320, margin=dict(t=40, b=20, l=10, r=10),
                )
                st.plotly_chart(fig2, use_container_width=True)

    # ---------------- Listings table ----------------
    st.subheader("📋 Listings")

    display_cols = [
        "title", "company", "location", "salary_display", "job_type",
        "is_remote", "date_posted", "days_old", "search_term", "job_url",
    ]
    show_df = f[[c for c in display_cols if c in f.columns]].copy()

    if "date_posted" in show_df.columns:
        show_df = show_df.sort_values("date_posted", ascending=False, na_position="last")

    show_df = show_df.rename(columns={
        "title": "Title", "company": "Company", "location": "Location",
        "salary_display": "Salary", "job_type": "Type", "is_remote": "Remote",
        "date_posted": "Posted", "days_old": "Days ago",
        "search_term": "Matched term", "job_url": "Apply",
    })

    st.dataframe(
        show_df,
        column_config={
            "Apply": st.column_config.LinkColumn("Apply", display_text="Open ↗"),
            "Posted": st.column_config.DateColumn("Posted", format="MMM D"),
            "Remote": st.column_config.CheckboxColumn("Remote"),
        },
        hide_index=True,
        use_container_width=True,
        height=520,
    )

    # ---------------- Description explorer ----------------
    if "description" in f.columns and len(f):
        with st.expander("🔎 Read full descriptions"):
            options = f.apply(
                lambda r: f"{r.get('title', '?')} — {r.get('company', '?')}",
                axis=1,
            ).tolist()
            pick = st.selectbox(
                "Pick a listing", range(len(options)),
                format_func=lambda i: options[i],
            )
            row = f.iloc[pick]
            st.markdown(f"### {row.get('title', '')}")
            st.markdown(f"**{row.get('company', '')}** · {row.get('location', '')}")
            sal = row.get("salary_display")
            if sal and sal != "—":
                st.markdown(f"💰 **{sal}**")
            if row.get("job_url"):
                st.markdown(f"[Apply on the original site ↗]({row['job_url']})")
            st.divider()
            desc = row.get("description")
            st.markdown(str(desc) if pd.notna(desc) else "_No description available._")

    # ---------------- CSV export ----------------
    csv = f.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="📥 Download filtered results (CSV)",
        data=csv,
        file_name=f"tulsa_jobs_{datetime.now().strftime('%Y%m%d')}.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.caption(
        f"Showing {len(f):,} of {len(df):,} total scraped listings. "
        "CSV includes every column JobSpy returned (descriptions, company info, etc.)."
    )

else:
    st.info("👈 Set your search parameters and click **Run Scraper** to begin.")
