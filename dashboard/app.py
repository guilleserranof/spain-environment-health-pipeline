from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from dtc_project.config import get_settings
from dtc_project.warehouse import get_warehouse_loader


st.set_page_config(page_title="Spain Environment & Health", layout="wide")


st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&family=IBM+Plex+Serif:wght@400;600;700&display=swap');

    :root {
        --bg: #f5efe3;
        --panel: rgba(255, 252, 246, 0.88);
        --panel-strong: rgba(255, 252, 246, 0.97);
        --ink: #1e2a2f;
        --muted: #5c696d;
        --accent: #d96c47;
        --accent-dark: #bf5a37;
        --teal: #2f8f83;
        --navy: #243b53;
        --gold: #caa556;
        --line: rgba(30, 42, 47, 0.08);
        --shadow: 0 18px 38px rgba(39, 29, 21, 0.08);
    }

    .stApp {
        font-family: 'Space Grotesk', sans-serif;
        color: var(--ink);
        background:
            radial-gradient(circle at top left, rgba(217, 108, 71, 0.14), transparent 28%),
            radial-gradient(circle at top right, rgba(47, 143, 131, 0.18), transparent 25%),
            radial-gradient(circle at bottom center, rgba(202, 165, 86, 0.10), transparent 24%),
            linear-gradient(180deg, #f8f3eb 0%, #f0e9dc 100%);
    }

    h1, h2, h3 {
        font-family: 'IBM Plex Serif', serif;
        letter-spacing: -0.02em;
        color: var(--ink);
    }

    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, rgba(24, 36, 40, 0.98) 0%, rgba(36, 58, 65, 0.98) 100%);
        border-right: 1px solid rgba(255,255,255,0.05);
    }

    section[data-testid="stSidebar"] * {
        color: #f8f3eb !important;
    }

    section[data-testid="stSidebar"] [data-testid="stMarkdown"] p,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        color: rgba(248, 243, 235, 0.88) !important;
    }

    section[data-testid="stSidebar"] div[data-baseweb="select"] > div,
    section[data-testid="stSidebar"] div[data-baseweb="base-input"] > div,
    section[data-testid="stSidebar"] div[data-testid="stDateInput"] > div > div {
        background: rgba(255, 252, 246, 0.96) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        color: #1e2a2f !important;
        box-shadow: none !important;
    }

    section[data-testid="stSidebar"] div[data-baseweb="select"] input,
    section[data-testid="stSidebar"] div[data-baseweb="base-input"] input,
    section[data-testid="stSidebar"] div[data-baseweb="select"] span,
    section[data-testid="stSidebar"] div[data-testid="stDateInput"] input {
        color: #1e2a2f !important;
    }

    section[data-testid="stSidebar"] div[data-baseweb="select"] svg,
    section[data-testid="stSidebar"] div[data-testid="stDateInput"] svg {
        fill: #243b53 !important;
    }

    section[data-testid="stSidebar"] label {
        color: #f8f3eb !important;
        font-weight: 600 !important;
    }

    div[data-testid="metric-container"] {
        background: var(--panel-strong);
        border: 1px solid var(--line);
        border-radius: 1rem;
        box-shadow: var(--shadow);
        padding: 0.95rem 1rem;
    }

    .hero-shell {
        position: relative;
        overflow: hidden;
        background:
            linear-gradient(132deg, rgba(20, 32, 36, 0.97) 0%, rgba(34, 60, 66, 0.93) 52%, rgba(217, 108, 71, 0.92) 100%);
        border-radius: 1.45rem;
        padding: 1.8rem 1.9rem 1.55rem 1.9rem;
        color: #f8f3eb;
        box-shadow: 0 28px 52px rgba(29, 23, 19, 0.15);
        margin-bottom: 1rem;
    }

    .hero-shell::after {
        content: "";
        position: absolute;
        right: -2rem;
        top: -1rem;
        width: 280px;
        height: 280px;
        background: radial-gradient(circle, rgba(255,255,255,0.14) 0%, transparent 68%);
        pointer-events: none;
    }

    .hero-kicker {
        text-transform: uppercase;
        letter-spacing: 0.2em;
        font-size: 0.74rem;
        opacity: 0.82;
    }

    .hero-title {
        font-family: 'IBM Plex Serif', serif;
        font-size: 3.1rem;
        line-height: 0.98;
        margin: 0.55rem 0 0 0;
        max-width: 14ch;
    }

    .hero-copy {
        max-width: 58ch;
        margin-top: 0.95rem;
        color: rgba(248, 243, 235, 0.88);
        font-size: 1rem;
    }

    .hero-strip {
        display: flex;
        gap: 0.7rem;
        flex-wrap: wrap;
        margin-top: 1.1rem;
    }

    .hero-pill {
        border: 1px solid rgba(255,255,255,0.14);
        background: rgba(255,255,255,0.08);
        border-radius: 999px;
        padding: 0.42rem 0.84rem;
        font-size: 0.84rem;
    }

    .story-card, .note-card {
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 1.1rem;
        box-shadow: var(--shadow);
        padding: 1rem 1.1rem;
        height: 100%;
        backdrop-filter: blur(8px);
    }

    .story-label {
        color: var(--muted);
        text-transform: uppercase;
        letter-spacing: 0.14em;
        font-size: 0.72rem;
        margin-bottom: 0.4rem;
    }

    .story-value {
        font-family: 'IBM Plex Serif', serif;
        font-size: 2rem;
        line-height: 1;
        margin-bottom: 0.32rem;
    }

    .story-copy {
        color: var(--muted);
        font-size: 0.95rem;
    }

    .subtle-label {
        color: var(--muted);
        text-transform: uppercase;
        letter-spacing: 0.14em;
        font-size: 0.73rem;
        margin-bottom: 0.45rem;
    }

    .note-card {
        background: rgba(47, 143, 131, 0.08);
        color: #21443d;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


settings = get_settings()
table = settings.relation_name("gold", "mart_dashboard_tiles")

POLLUTION_COLORS = {
    "low": "#8cbf9f",
    "moderate": "#e4bb5b",
    "high": "#e07a5f",
    "very_high": "#b23a48",
}

POLLUTANT_REFERENCE = {
    "01": "SO2 - Sulfur dioxide",
    "06": "CO - Carbon monoxide",
    "07": "NO - Nitric oxide",
    "08": "NO2 - Nitrogen dioxide",
    "09": "PM2.5 - Fine particulate matter",
    "10": "PM10 - Particulate matter",
    "12": "NOx - Nitrogen oxides",
    "14": "O3 - Ozone",
    "15": "Benzene",
    "20": "Toluene",
    "30": "Ethylbenzene",
    "35": "Xylenes",
    "42": "THC - Total hydrocarbons",
    "43": "CH4 - Methane",
    "44": "NMHC - Non-methane hydrocarbons",
}


@st.cache_data(ttl=600)
def load_data(limit: int = 5000) -> pd.DataFrame:
    try:
        frame = get_warehouse_loader().fetch_dataframe(table, limit=limit)
    except Exception:
        return pd.DataFrame()
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"])
    for column in [
        "daily_avg_value",
        "daily_max_value",
        "valid_measurements",
        "mean_temperature_c",
        "precipitation_mm",
        "ira_rate",
    ]:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def format_number(value: float | int | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"{value:,.{digits}f}"


def compute_delta(current: float | None, previous: float | None) -> str | None:
    if current is None or previous is None or pd.isna(current) or pd.isna(previous):
        return None
    sign = "+" if current >= previous else ""
    return f"{sign}{current - previous:.1f} vs previous window"


def build_pollution_context_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    source["date"] = source["date"].dt.strftime("%Y-%m-%d")
    return {
        "height": 350,
        "data": {"values": source.to_dict(orient="records")},
        "resolve": {"scale": {"y": "independent"}},
        "layer": [
            {
                "mark": {"type": "area", "opacity": 0.17, "color": "#d96c47"},
                "encoding": {
                    "x": {"field": "date", "type": "temporal", "axis": {"title": None, "labelAngle": 0}},
                    "y": {"field": "daily_avg_value", "type": "quantitative", "axis": {"title": "Pollution"}},
                },
            },
            {
                "mark": {"type": "line", "strokeWidth": 3.2, "color": "#d96c47"},
                "encoding": {
                    "x": {"field": "date", "type": "temporal"},
                    "y": {"field": "daily_avg_value", "type": "quantitative", "axis": {"title": "Pollution"}},
                    "tooltip": [
                        {"field": "date", "type": "temporal", "title": "Date"},
                        {"field": "daily_avg_value", "type": "quantitative", "title": "Mean pollution", "format": ".2f"},
                        {"field": "daily_max_value", "type": "quantitative", "title": "Peak pollution", "format": ".2f"},
                        {"field": "ira_rate", "type": "quantitative", "title": "IRA rate", "format": ".2f"},
                    ],
                },
            },
            {
                "mark": {"type": "line", "strokeWidth": 2.4, "color": "#2f8f83", "strokeDash": [8, 5]},
                "encoding": {
                    "x": {"field": "date", "type": "temporal"},
                    "y": {"field": "ira_rate", "type": "quantitative", "axis": {"title": "Weekly IRA context"}},
                },
            },
        ],
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"gridColor": "rgba(30,42,47,0.08)", "domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


def build_regime_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    source["color"] = source["pollution_category"].map(POLLUTION_COLORS).fillna("#95a5a6")
    return {
        "height": 320,
        "data": {"values": source.to_dict(orient="records")},
        "layer": [
            {
                "mark": {"type": "bar", "cornerRadiusTopLeft": 12, "cornerRadiusTopRight": 12},
                "encoding": {
                    "x": {"field": "pollution_category", "type": "nominal", "axis": {"title": None, "labelAngle": 0}},
                    "y": {"field": "days", "type": "quantitative", "axis": {"title": "Days"}},
                    "color": {"field": "color", "type": "nominal", "scale": None, "legend": None},
                    "tooltip": [
                        {"field": "pollution_category", "type": "nominal", "title": "Category"},
                        {"field": "days", "type": "quantitative", "title": "Days"},
                    ],
                },
            },
            {
                "mark": {"type": "text", "dy": -10, "fontSize": 13, "color": "#314047"},
                "encoding": {
                    "x": {"field": "pollution_category", "type": "nominal"},
                    "y": {"field": "days", "type": "quantitative"},
                    "text": {"field": "days", "type": "quantitative"},
                },
            },
        ],
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"gridColor": "rgba(30,42,47,0.08)", "domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


def build_weather_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    source["date"] = source["date"].dt.strftime("%Y-%m-%d")
    folded = source.melt(
        id_vars=["date"],
        value_vars=["mean_temperature_c", "precipitation_mm"],
        var_name="metric",
        value_name="value",
    )
    return {
        "height": 320,
        "data": {"values": folded.to_dict(orient="records")},
        "mark": {"type": "line", "strokeWidth": 3},
        "encoding": {
            "x": {"field": "date", "type": "temporal", "axis": {"title": None, "labelAngle": 0}},
            "y": {"field": "value", "type": "quantitative", "axis": {"title": "Weather signal"}},
            "color": {
                "field": "metric",
                "type": "nominal",
                "scale": {"domain": ["mean_temperature_c", "precipitation_mm"], "range": ["#2f8f83", "#243b53"]},
                "legend": {"title": None, "orient": "top"},
            },
            "tooltip": [
                {"field": "date", "type": "temporal", "title": "Date"},
                {"field": "metric", "type": "nominal", "title": "Metric"},
                {"field": "value", "type": "quantitative", "format": ".2f"},
            ],
        },
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"gridColor": "rgba(30,42,47,0.08)", "domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


def build_station_rank_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    return {
        "height": 330,
        "data": {"values": source.to_dict(orient="records")},
        "mark": {"type": "bar", "cornerRadiusEnd": 10, "color": "#243b53"},
        "encoding": {
            "y": {
                "field": "label",
                "type": "nominal",
                "sort": "-x",
                "axis": {"title": None, "labelLimit": 260},
            },
            "x": {"field": "daily_avg_value", "type": "quantitative", "axis": {"title": "Mean pollution"}},
            "tooltip": [
                {"field": "city", "type": "nominal", "title": "City"},
                {"field": "station_id", "type": "nominal", "title": "Station"},
                {"field": "station_name", "type": "nominal", "title": "Name"},
                {"field": "daily_avg_value", "type": "quantitative", "title": "Mean pollution", "format": ".2f"},
            ],
        },
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"gridColor": "rgba(30,42,47,0.08)", "domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


def build_station_daily_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    source["date"] = source["date"].dt.strftime("%Y-%m-%d")
    return {
        "height": 360,
        "data": {"values": source.to_dict(orient="records")},
        "mark": {"type": "line", "strokeWidth": 3},
        "encoding": {
            "x": {"field": "date", "type": "temporal", "axis": {"title": None, "labelAngle": 0}},
            "y": {"field": "daily_avg_value", "type": "quantitative", "axis": {"title": "Pollution"}},
            "color": {
                "field": "pollutant",
                "type": "nominal",
                "legend": {"title": "Pollutant", "orient": "top"},
                "scale": {"scheme": "tableau10"},
            },
            "tooltip": [
                {"field": "date", "type": "temporal", "title": "Date"},
                {"field": "pollutant", "type": "nominal", "title": "Pollutant"},
                {"field": "daily_avg_value", "type": "quantitative", "title": "Mean pollution", "format": ".2f"},
                {"field": "daily_max_value", "type": "quantitative", "title": "Peak pollution", "format": ".2f"},
            ],
        },
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"gridColor": "rgba(30,42,47,0.08)", "domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


def build_pollutant_heatmap_spec(frame: pd.DataFrame) -> dict:
    source = frame.copy()
    source["date"] = source["date"].dt.strftime("%Y-%m-%d")
    return {
        "height": 360,
        "data": {"values": source.to_dict(orient="records")},
        "mark": {"type": "rect", "cornerRadius": 4},
        "encoding": {
            "x": {"field": "date", "type": "ordinal", "axis": {"title": None, "labelAngle": -35}},
            "y": {"field": "pollutant", "type": "nominal", "axis": {"title": None}},
            "color": {
                "field": "daily_avg_value",
                "type": "quantitative",
                "scale": {"scheme": "orangered"},
                "legend": {"title": "Mean pollution"},
            },
            "tooltip": [
                {"field": "date", "type": "ordinal", "title": "Date"},
                {"field": "pollutant", "type": "nominal", "title": "Pollutant"},
                {"field": "daily_avg_value", "type": "quantitative", "title": "Mean pollution", "format": ".2f"},
            ],
        },
        "config": {
            "background": None,
            "view": {"stroke": None},
            "axis": {"domain": False, "labelColor": "#45545a", "titleColor": "#45545a"},
        },
    }


data = load_data()
if data.empty:
    st.warning("No data available yet. Run an ingest plus dbt build first, then reload the dashboard.")
    st.stop()

min_date = data["date"].min().date()
max_date = data["date"].max().date()

st.sidebar.markdown("## Control room")
st.sidebar.caption("Start with the national urban picture, then narrow to a city, station, or pollutant when you want operational detail.")

sidebar_range = st.sidebar.date_input(
    "Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)
if isinstance(sidebar_range, tuple):
    start_date, end_date = sidebar_range
else:
    start_date = sidebar_range
    end_date = sidebar_range

filtered = data[(data["date"] >= pd.Timestamp(start_date)) & (data["date"] <= pd.Timestamp(end_date))].copy()

city_options = sorted(filtered["city"].dropna().unique().tolist()) if "city" in filtered.columns else []
selected_city = st.sidebar.selectbox("City", ["all"] + city_options)
if selected_city != "all":
    filtered = filtered[filtered["city"] == selected_city]

station_options = sorted(filtered["station_id"].dropna().unique().tolist())
pollutant_options = sorted(filtered["pollutant"].dropna().unique().tolist())

selected_station = st.sidebar.selectbox("Station", ["all"] + station_options)
selected_pollutant = st.sidebar.selectbox("Pollutant", ["all"] + pollutant_options)

if selected_station != "all":
    filtered = filtered[filtered["station_id"] == selected_station]
if selected_pollutant != "all":
    filtered = filtered[filtered["pollutant"] == selected_pollutant]

if filtered.empty:
    st.warning("The current filter combination returned no rows.")
    st.stop()

latest_date = filtered["date"].max()
latest_slice = filtered[filtered["date"] == latest_date].copy()

daily_timeline = (
    filtered.sort_values("date")
    .groupby("date", as_index=False)
    .agg(
        daily_avg_value=("daily_avg_value", "mean"),
        daily_max_value=("daily_max_value", "max"),
        mean_temperature_c=("mean_temperature_c", "mean"),
        precipitation_mm=("precipitation_mm", "mean"),
        ira_rate=("ira_rate", "mean"),
        valid_measurements=("valid_measurements", "sum"),
    )
)

category_counts = (
    filtered.groupby("pollution_category", dropna=False)
    .size()
    .reindex(["low", "moderate", "high", "very_high"], fill_value=0)
    .rename("days")
    .reset_index()
)

station_rank = (
    filtered.groupby(["city", "station_id", "station_name"], dropna=False)["daily_avg_value"]
    .mean()
    .reset_index()
    .sort_values("daily_avg_value", ascending=False)
    .head(8)
)
station_rank["label"] = (
    station_rank["city"].fillna("Unknown city")
    + " | "
    + station_rank["station_name"].fillna("unknown")
    + " ("
    + station_rank["station_id"]
    + ")"
)

station_daily = (
    filtered.groupby(["date", "pollutant"], as_index=False)
    .agg(daily_avg_value=("daily_avg_value", "mean"), daily_max_value=("daily_max_value", "max"))
    .sort_values(["date", "pollutant"])
)

pollutant_heatmap = (
    filtered.groupby(["date", "pollutant"], as_index=False)["daily_avg_value"]
    .mean()
    .sort_values(["date", "pollutant"])
)

pollutant_reference = (
    filtered[["pollutant"]]
    .dropna()
    .drop_duplicates()
    .sort_values("pollutant")
    .assign(description=lambda frame: frame["pollutant"].map(POLLUTANT_REFERENCE).fillna("Unknown / not yet labeled"))
)

window_size = max(1, math.floor(len(daily_timeline) / 2))
current_window = daily_timeline.tail(window_size)
previous_window = daily_timeline.head(window_size)

mean_pollution = daily_timeline["daily_avg_value"].mean()
peak_pollution = daily_timeline["daily_max_value"].max()
latest_ira = daily_timeline["ira_rate"].dropna().iloc[-1] if daily_timeline["ira_rate"].notna().any() else None
station_count = filtered["station_id"].nunique()
pollutant_count = filtered["pollutant"].nunique()
city_count = filtered["city"].nunique() if "city" in filtered.columns else 1

pollution_delta = compute_delta(mean_pollution, previous_window["daily_avg_value"].mean() if not previous_window.empty else None)
peak_delta = compute_delta(peak_pollution, previous_window["daily_max_value"].max() if not previous_window.empty else None)
ira_delta = compute_delta(latest_ira, previous_window["ira_rate"].dropna().iloc[-1] if previous_window["ira_rate"].notna().any() else None)

dominant_category = category_counts.sort_values("days", ascending=False).iloc[0]["pollution_category"]

st.markdown(
    f"""
    <div class="hero-shell">
      <div class="hero-kicker">Spain urban environment x respiratory context</div>
      <div class="hero-title">Spain's urban environment, read through air quality, weather, and surveillance</div>
      <div class="hero-copy">
        This dashboard blends daily pollution and weather observations with weekly SiVIRA respiratory surveillance,
        so major Spanish urban areas can be read both as environmental systems and as public-health context.
      </div>
      <div class="hero-strip">
        <div class="hero-pill">{pd.Timestamp(start_date).date()} to {pd.Timestamp(end_date).date()}</div>
        <div class="hero-pill">Cities in view: {city_count}</div>
        <div class="hero-pill">Stations in view: {station_count}</div>
        <div class="hero-pill">Pollutants in view: {pollutant_count}</div>
        <div class="hero-pill">Dominant regime: {dominant_category.replace('_', ' ')}</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

scope_city = selected_city if selected_city != "all" else "national urban network"
scope_station = selected_station if selected_station != "all" else "network-wide"
scope_pollutant = selected_pollutant if selected_pollutant != "all" else "all pollutants"
st.caption(f"Showing {len(filtered):,} mart rows. Current scope: {scope_city} / {scope_station} / {scope_pollutant}.")

home_tab, station_tab, guide_tab = st.tabs(["Executive Briefing", "Station Explorer", "Guide"])

with home_tab:
    metric_1, metric_2, metric_3, metric_4 = st.columns(4)
    metric_1.metric("Mean daily pollution", format_number(mean_pollution), pollution_delta)
    metric_2.metric("Peak daily pollution", format_number(peak_pollution), peak_delta)
    metric_3.metric("Weekly IRA context", format_number(latest_ira), ira_delta)
    metric_4.metric("Latest date", latest_date.strftime("%d %b %Y"))

    insight_1, insight_2, insight_3 = st.columns(3)
    with insight_1:
        st.markdown(
            f"""
            <div class="story-card">
              <div class="story-label">Briefing read</div>
              <div class="story-value">{selected_city if selected_city != 'all' else 'National urban network'}</div>
              <div class="story-copy">Use the wide view to compare cities, then move to a single station when you want to inspect local pressure and operational hotspots.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with insight_2:
        st.markdown(
            f"""
            <div class="story-card">
              <div class="story-label">Environmental tone</div>
              <div class="story-value">{dominant_category.replace('_', ' ').title()}</div>
              <div class="story-copy">The selected period spends most of its time in this pollution regime, which sets the background mood for the window.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with insight_3:
        st.markdown(
            f"""
            <div class="story-card">
              <div class="story-label">Network reach</div>
              <div class="story-value">{station_count}</div>
              <div class="story-copy">Distinct stations contribute to this filtered view, helping separate broad system behavior from a single monitor's profile.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    top_left, top_right = st.columns((1.55, 1))
    with top_left:
        st.subheader("Pollution pressure vs respiratory context")
        st.vega_lite_chart(daily_timeline, build_pollution_context_spec(daily_timeline), use_container_width=True)
    with top_right:
        st.subheader("Pollution regime mix")
        st.vega_lite_chart(category_counts, build_regime_spec(category_counts), use_container_width=True)

    bottom_left, bottom_right = st.columns((1.05, 1.45))
    with bottom_left:
        st.subheader("Weather backdrop")
        st.vega_lite_chart(daily_timeline, build_weather_spec(daily_timeline), use_container_width=True)
    with bottom_right:
        st.subheader("Stations under the highest mean load")
        st.vega_lite_chart(station_rank, build_station_rank_spec(station_rank), use_container_width=True)

    latest_col, daily_col = st.columns((1.2, 1))
    with latest_col:
        st.subheader("Latest slice")
        latest_view = latest_slice[
            [
                "date",
                "city",
                "province",
                "station_id",
                "station_name",
                "pollutant",
                "daily_avg_value",
                "daily_max_value",
                "mean_temperature_c",
                "precipitation_mm",
                "ira_rate",
                "pollution_category",
            ]
        ].sort_values(["city", "pollutant", "station_id"])
        st.dataframe(latest_view, use_container_width=True, hide_index=True)
    with daily_col:
        st.subheader("Daily roll-up")
        st.dataframe(daily_timeline.sort_values("date", ascending=False), use_container_width=True, hide_index=True)

    st.subheader("Pollutant reference")
    st.dataframe(pollutant_reference, use_container_width=True, hide_index=True)

with station_tab:
    left, right = st.columns((1.35, 1))
    with left:
        st.subheader("Station time series by pollutant")
        st.vega_lite_chart(station_daily, build_station_daily_spec(station_daily), use_container_width=True)
    with right:
        st.markdown(
            f"""
            <div class="note-card">
              <div class="subtle-label">Explorer mode</div>
              <h3 style="margin:0 0 0.55rem 0;">How to read this view</h3>
              <p style="margin:0; color:#36544e;">
                Use this tab to compare pollutant signatures over time. It is especially useful after narrowing to a
                single station or pollutant in the sidebar, because it makes spikes and relative behavior much easier to spot.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.subheader("Pollutant heatmap")
        st.vega_lite_chart(pollutant_heatmap, build_pollutant_heatmap_spec(pollutant_heatmap), use_container_width=True)

    explorer_table = (
        filtered[
            [
                "date",
                "city",
                "province",
                "station_id",
                "station_name",
                "pollutant",
                "daily_avg_value",
                "daily_max_value",
                "valid_measurements",
                "mean_temperature_c",
                "precipitation_mm",
                "ira_rate",
                "pollution_category",
            ]
        ]
        .sort_values(["date", "city", "station_id", "pollutant"], ascending=[False, True, True, True])
    )
    st.subheader("Filtered detail")
    st.dataframe(explorer_table, use_container_width=True, hide_index=True)

with guide_tab:
    note_left, note_right = st.columns((1.15, 1))
    with note_left:
        st.markdown(
            """
            <div class="note-card">
              <div class="subtle-label">What this is</div>
              <h3 style="margin:0 0 0.55rem 0;">A contextual dashboard, not a clinical surveillance system</h3>
              <p style="margin:0; color:#36544e;">
                Environmental signals are daily and station-based. SiVIRA is weekly and national in scope, so it is used here
                as respiratory context rather than as daily local incidence for each city.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with note_right:
        st.markdown(
            """
            <div class="note-card">
              <div class="subtle-label">How to use it</div>
              <h3 style="margin:0 0 0.55rem 0;">Read wide first, then zoom in</h3>
              <p style="margin:0; color:#36544e;">
                Start from the Executive Briefing to understand the overall shape of the selected window.
                Then use Station Explorer to inspect local signatures, outliers, and pollutant-specific behavior.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(
        """
        <div class="story-card" style="margin-top:1rem;">
          <div class="story-label">Interpretation guide</div>
          <div class="story-copy">
            Start with the Executive Briefing to understand the overall shape of the selected period.
            Then move to Station Explorer when you want to inspect individual stations or pollutant signatures.
            Weekly SiVIRA values should be interpreted as epidemiological context, not literal daily case counts.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.subheader("Pollutant code guide")
    st.dataframe(pollutant_reference, use_container_width=True, hide_index=True)
