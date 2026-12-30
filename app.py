import pandas as pd
import plotly.express as px
import streamlit as st

import collector

# Streamlit layout and config
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

st.set_page_config(page_title="Data Dashboard", page_icon="📊", layout="wide")
st.title("📊 Data Collection Dashboard")

# Sidebar
mode = st.sidebar.radio("View:", ("Saved sources", "Try a new source"))
tables = {}

# Saved sources: load from the database
if mode == "Saved sources":
    try:
        sources = {s["name"]: s for s in collector.load_sources()}
    except Exception as e:
        st.error(f"Could not read sources.json: {e}")
        st.stop()
    if not sources:
        st.info("Add a source to sources.json.")
        st.stop()
    name = st.sidebar.selectbox("Source:", list(sources))
    if st.sidebar.button("🔄 Collect now", type="primary"):
        try:
            with st.spinner("Collecting..."):
                collector.collect(sources[name])
        except Exception as e:
            st.error(f"Collection failed: {e}")
    fetched_at, tables = collector.latest(name)
    if fetched_at:
        st.caption(f"Last collected: {fetched_at[:19].replace('T', ' ')} UTC")
    else:
        st.info("Nothing collected yet.")
# Try a new source: preview a URL or file
else:
    target = st.sidebar.text_input("URL or file path:")
    key = st.sidebar.text_input("API Key (Optional):", type="password")
    if st.sidebar.button("Preview", type="primary") and target:
        field = "url" if target.startswith(("http://", "https://")) else "path"
        try:
            with st.spinner("Fetching..."):
                st.session_state.preview = (target, collector.fetch({field: target}, key))
        except Exception as e:
            st.session_state.pop("preview", None)
            st.error(f"Could not load source: {e}")
    if "preview" in st.session_state:
        shown, tables = st.session_state.preview
        st.caption(f"Preview of {shown}")

# Main dashboard
if tables:
    choice = st.selectbox(
        "Table:", list(tables),
        format_func=lambda n: f"{n} ({len(tables[n])} rows × {tables[n].shape[1]} cols)")
    df = tables[choice]
    st.dataframe(df, width="stretch")
    st.download_button("📥 Download as CSV", df.to_csv(index=False).encode("utf-8"),
                       file_name=f"{choice}.csv", mime="text/csv")

    # Extra charts for market schedule data
    if "dayofweek" in df.columns:
        weekly = df[df["dayofweek"].notna()].copy()
        weekly["day_name"] = weekly["dayofweek"].map(dict(enumerate(DAYS, 1)))
        weekly["session"] = (weekly["name"].fillna("regular")
                             if "name" in weekly else "regular")
        if not weekly.empty:
            left, right = st.columns(2)
            fig = px.histogram(weekly, x="day_name", color="session", barmode="group",
                               title="Trading Windows by Day of Week",
                               category_orders={"day_name": DAYS})
            left.plotly_chart(fig, width="stretch")
            right.plotly_chart(px.pie(weekly, names="session", hole=0.4,
                                      title="Proportion of Session Allocations"),
                               width="stretch")
