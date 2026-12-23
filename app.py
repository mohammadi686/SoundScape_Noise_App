import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# 1. Page Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="SoundScape | Mysuru Noise Pollution & Urban Control",
    page_icon="🔊",
    layout="wide",
)

# CPCB Statutory Limits (Day: 6 AM - 10 PM, Night: 10 PM - 6 AM)
CPCB_LIMITS = {
    "Silence": {"day": 50, "night": 40},
    "Residential": {"day": 55, "night": 45},
    "Commercial": {"day": 65, "night": 55},
    "Industrial": {"day": 75, "night": 70},
}

# Five Urban Control Interventions
INTERVENTIONS = {
    "Acoustic Noise Barriers": {
        "reduction": 6.5,
        "zones": ["Silence", "Commercial", "Industrial"],
        "cost": "High",
        "desc": "Physical sound diffraction & absorption walls along arterial edges.",
    },
    "Strict No-Honking & AI Decibel Cameras": {
        "reduction": 4.5,
        "zones": ["Silence", "Commercial", "Residential"],
        "cost": "Medium",
        "desc": "Automated acoustic-camera challans curbing impulsive horn peaks.",
    },
    "Green Vegetation Buffer Belts": {
        "reduction": 3.0,
        "zones": ["Silence", "Residential", "Commercial", "Industrial"],
        "cost": "Low",
        "desc": "Multi-row dense roadside foliage scattering high-frequency noise.",
    },
    "Heavy Vehicle Night Diversion": {
        "reduction": 5.0,
        "zones": ["Residential", "Commercial", "Silence"],
        "cost": "Low",
        "desc": "Rerouting trucks & interstate buses onto Ring Road bypasses.",
    },
    "Low-Noise Porous Asphalt": {
        "reduction": 3.5,
        "zones": ["Commercial", "Industrial", "Residential"],
        "cost": "High",
        "desc": "Open-graded rubberized pavement reducing tire-road friction noise.",
    },
}


# ---------------------------------------------------------------------------
# 2. Core Compliance & GeoJSON Helper Functions
# ---------------------------------------------------------------------------
def evaluate_compliance(df: pd.DataFrame) -> pd.DataFrame:
    """Compute daytime average, CPCB exceedances, and compliance status."""
    data = df.copy()
    data["avg_day_db"] = (
        (data["morning_db"] + data["afternoon_db"] + data["evening_db"]) / 3.0
    ).round(1)
    data["day_exceedance_db"] = (data["avg_day_db"] - data["day_limit_db"]).clip(lower=0.0).round(1)
    data["night_exceedance_db"] = (data["night_db"] - data["night_limit_db"]).clip(lower=0.0).round(1)

    def classify(row):
        if row["day_exceedance_db"] == 0 and row["night_exceedance_db"] == 0:
            return "Compliant"
        elif row["day_exceedance_db"] <= 5.0 and row["night_exceedance_db"] <= 5.0:
            return "Moderate Violation"
        return "Critical Violation"

    data["status"] = data.apply(classify, axis=1)
    return data


def simulate_interventions(df: pd.DataFrame, selected_controls: list) -> pd.DataFrame:
    """Apply zone-specific attenuation capped at 14.0 dB with a 35.0 dB ambient floor."""
    sim_df = df.copy()
    post_day = []
    for _, row in sim_df.iterrows():
        total_reduction = 0.0
        for ctrl in selected_controls:
            if row["land_use"] in INTERVENTIONS[ctrl]["zones"]:
                total_reduction += INTERVENTIONS[ctrl]["reduction"]
        capped_reduction = min(total_reduction, 14.0)
        post_day.append(round(max(35.0, row["avg_day_db"] - capped_reduction), 1))
    sim_df["post_day_db"] = post_day
    sim_df["post_day_compliant"] = sim_df["post_day_db"] <= sim_df["day_limit_db"]
    return sim_df


def dataframe_to_geojson(df: pd.DataFrame) -> str:
    """Export monitoring stations to RFC 7946 (CRS84) GeoJSON for QGIS."""
    features = []
    for _, row in df.iterrows():
        properties = {
            col: (row[col].item() if hasattr(row[col], "item") else row[col])
            for col in df.columns
            if col not in ["latitude", "longitude"]
        }
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(row["longitude"]), float(row["latitude"])],
                },
                "properties": properties,
            }
        )
    geojson = {"type": "FeatureCollection", "features": features}
    return json.dumps(geojson, indent=2)


# ---------------------------------------------------------------------------
# 3. Load Data into Session State
# ---------------------------------------------------------------------------
if "noise_df" not in st.session_state:
    raw_df = pd.read_csv("data/mysuru_noise_data.csv")
    st.session_state.noise_df = evaluate_compliance(raw_df)

df = st.session_state.noise_df

# ---------------------------------------------------------------------------
# 4. Sidebar Filters
# ---------------------------------------------------------------------------
st.sidebar.title("🔊 SoundScape Controls")
st.sidebar.caption("Mysuru Urban Noise Assessment (CPCB India)")

time_slot_map = {
    "Daytime Average": "avg_day_db",
    "Morning (6 AM - 12 PM)": "morning_db",
    "Afternoon (12 PM - 5 PM)": "afternoon_db",
    "Evening (5 PM - 10 PM)": "evening_db",
    "Night (10 PM - 6 AM)": "night_db",
}
selected_time_label = st.sidebar.selectbox("Time Period", list(time_slot_map.keys()))
selected_time_col = time_slot_map[selected_time_label]

all_zones = sorted(df["land_use"].unique().tolist())
selected_zones = st.sidebar.multiselect("Land-Use Zone", all_zones, default=all_zones)

all_statuses = ["Compliant", "Moderate Violation", "Critical Violation"]
selected_statuses = st.sidebar.multiselect(
    "Compliance Status", all_statuses, default=all_statuses
)

filtered_df = df[
    df["land_use"].isin(selected_zones) & df["status"].isin(selected_statuses)
].copy()

# ---------------------------------------------------------------------------
# 5. Header & Top-Level KPI Cards
# ---------------------------------------------------------------------------
st.title("SoundScape: Noise Pollution Mapping & Urban Control Assessment")
st.markdown(
    "Location-based environmental monitoring dashboard for **Mysuru, Karnataka**, "
    "benchmarked against **CPCB India** statutory ambient noise limits."
)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Monitored Locations", len(filtered_df))
avg_noise = round(filtered_df[selected_time_col].mean(), 1) if not filtered_df.empty else 0.0
col2.metric(f"Avg Noise ({selected_time_label.split()[0]})", f"{avg_noise} dB(A)")
critical_count = int((filtered_df["status"] == "Critical Violation").sum())
col3.metric("Critical Violation Zones", critical_count)
total_complaints = int(filtered_df["complaints"].sum()) if not filtered_df.empty else 0
col4.metric("Total Citizen Complaints", total_complaints)

st.divider()

# ---------------------------------------------------------------------------
# 6. Four Interactive Tabs
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "🗺️ Interactive Noise Map",
        "📊 Temporal & Zone Analytics",
        "📝 Log Reading & Complaint",
        "🛠️ Urban Control & QGIS Export",
    ]
)

# --- TAB 1: Interactive Noise Map ---
with tab1:
    st.subheader(f"Spatial Noise Distribution — {selected_time_label}")
    if filtered_df.empty:
        st.warning("No monitoring stations match the selected sidebar filters.")
    else:
        fig_map = px.scatter_mapbox(
            filtered_df,
            lat="latitude",
            lon="longitude",
            color=selected_time_col,
            size="complaints",
            hover_name="location",
            hover_data={
                "station_id": True,
                "land_use": True,
                selected_time_col: ":.1f",
                "day_limit_db": True,
                "day_exceedance_db": ":.1f",
                "status": True,
                "primary_source": True,
                "recommended_control": True,
                "latitude": False,
                "longitude": False,
            },
            color_continuous_scale=["#2E7D6F", "#F4A261", "#D62828"],
            range_color=[40, 85],
            size_max=28,
            zoom=11.5,
            center={"lat": 12.313, "lon": 76.640},
            mapbox_style="carto-positron",
            height=520,
        )
        fig_map.update_layout(margin={"r": 0, "t": 0, "l": 0, "b": 0})
        st.plotly_chart(fig_map, use_container_width=True)

        st.dataframe(
            filtered_df[
                [
                    "station_id",
                    "location",
                    "land_use",
                    "avg_day_db",
                    "day_limit_db",
                    "night_db",
                    "night_limit_db",
                    "complaints",
                    "status",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

# --- TAB 2: Temporal & Zone Analytics ---
with tab2:
    st.subheader("Zone-Wise Compliance & Diurnal Trends")
    if filtered_df.empty:
        st.warning("No data available for the current filter selection.")
    else:
        c1, c2 = st.columns(2)

        # Grouped Bar Chart: Measured Day/Night vs CPCB Limits
        zone_summary = (
            filtered_df.groupby("land_use", as_index=False)
            .agg(
                avg_day_db=("avg_day_db", "mean"),
                day_limit_db=("day_limit_db", "first"),
                night_db=("night_db", "mean"),
                night_limit_db=("night_limit_db", "first"),
            )
            .round(1)
        )

        fig_bar = go.Figure()
        fig_bar.add_trace(go.Bar(name="Measured Day", x=zone_summary["land_use"], y=zone_summary["avg_day_db"], marker_color="#2E7D6F"))
        fig_bar.add_trace(go.Bar(name="CPCB Day Limit", x=zone_summary["land_use"], y=zone_summary["day_limit_db"], marker_color="#A8D5BA"))
        fig_bar.add_trace(go.Bar(name="Measured Night", x=zone_summary["land_use"], y=zone_summary["night_db"], marker_color="#D62828"))
        fig_bar.add_trace(go.Bar(name="CPCB Night Limit", x=zone_summary["land_use"], y=zone_summary["night_limit_db"], marker_color="#F4A261"))
        fig_bar.update_layout(
            barmode="group",
            title="Measured Noise vs. CPCB Limits by Zone",
            yaxis_title="Noise Level dB(A)",
        )
        c1.plotly_chart(fig_bar, use_container_width=True)

        # Multi-Line Diurnal Trend Chart
        diurnal = (
            filtered_df.groupby("land_use")[["morning_db", "afternoon_db", "evening_db", "night_db"]]
            .mean()
            .reset_index()
            .melt(id_vars="land_use", var_name="Time Slot", value_name="Mean dB(A)")
        )
        diurnal["Time Slot"] = diurnal["Time Slot"].map(
            {
                "morning_db": "Morning",
                "afternoon_db": "Afternoon",
                "evening_db": "Evening",
                "night_db": "Night",
            }
        )
        fig_line = px.line(
            diurnal,
            x="Time Slot",
            y="Mean dB(A)",
            color="land_use",
            markers=True,
            title="Diurnal Noise Variation Across Zones",
        )
        c2.plotly_chart(fig_line, use_container_width=True)

        st.markdown("#### Statutory CPCB India Ambient Noise Standards")
        cpcb_table = pd.DataFrame(
            [
                {"Zone Category": k, "Day Limit dB(A)": v["day"], "Night Limit dB(A)": v["night"]}
                for k, v in CPCB_LIMITS.items()
            ]
        )
        st.table(cpcb_table)

# --- TAB 3: Log Reading & Complaint ---
with tab3:
    st.subheader("Log a New Field Reading or Citizen Complaint")
    with st.form("log_noise_form", clear_on_submit=True):
        f1, f2, f3 = st.columns(3)
        location_name = f1.text_input("Location Name", placeholder="e.g., Saraswathipuram Circle")
        land_use = f2.selectbox("Land-Use Zone", list(CPCB_LIMITS.keys()))
        complaints_in = f3.number_input("Citizen Complaints", min_value=0, max_value=500, value=5)

        g1, g2 = st.columns(2)
        lat_in = g1.number_input("Latitude (WGS 84)", value=12.3050, format="%.4f")
        lon_in = g2.number_input("Longitude (WGS 84)", value=76.6400, format="%.4f")

        s1, s2, s3, s4 = st.columns(4)
        morning_in = s1.slider("Morning dB(A)", 35.0, 95.0, 58.0, 0.5)
        afternoon_in = s2.slider("Afternoon dB(A)", 35.0, 95.0, 62.0, 0.5)
        evening_in = s3.slider("Evening dB(A)", 35.0, 95.0, 65.0, 0.5)
        night_in = s4.slider("Night dB(A)", 30.0, 85.0, 48.0, 0.5)

        source_in = st.text_input("Primary Noise Source", value="Urban Traffic & Honking")
        control_in = st.text_input("Recommended Control", value="Green Buffer Belts & No-Honking")

        submitted = st.form_submit_button("Add Station to SoundScape", type="primary")
        if submitted:
            if not location_name.strip():
                st.error("Please enter a location name.")
            else:
                new_id = f"MYS-{len(st.session_state.noise_df) + 1:02d}"
                new_row = pd.DataFrame(
                    [
                        {
                            "station_id": new_id,
                            "location": location_name.strip(),
                            "land_use": land_use,
                            "latitude": lat_in,
                            "longitude": lon_in,
                            "morning_db": morning_in,
                            "afternoon_db": afternoon_in,
                            "evening_db": evening_in,
                            "night_db": night_in,
                            "day_limit_db": CPCB_LIMITS[land_use]["day"],
                            "night_limit_db": CPCB_LIMITS[land_use]["night"],
                            "complaints": int(complaints_in),
                            "primary_source": source_in.strip(),
                            "recommended_control": control_in.strip(),
                        }
                    ]
                )
                updated = pd.concat([st.session_state.noise_df, new_row], ignore_index=True)
                st.session_state.noise_df = evaluate_compliance(updated)
                st.success(f"Added {new_id} ({location_name})! Maps and KPIs have been updated.")
                st.rerun()

# --- TAB 4: Urban Control Simulator & QGIS Export ---
with tab4:
    st.subheader("Urban Control Intervention Simulator")
    selected_controls = st.multiselect(
        "Select Urban Noise-Control Policies to Simulate:",
        list(INTERVENTIONS.keys()),
        default=["Green Vegetation Buffer Belts", "Heavy Vehicle Night Diversion"],
    )

    sim_df = simulate_interventions(df, selected_controls)

    base_mean = round(sim_df["avg_day_db"].mean(), 1)
    post_mean = round(sim_df["post_day_db"].mean(), 1)
    drop_db = round(base_mean - post_mean, 1)
    base_comp = int((sim_df["avg_day_db"] <= sim_df["day_limit_db"]).sum())
    post_comp = int(sim_df["post_day_compliant"].sum())

    m1, m2, m3 = st.columns(3)
    m1.metric("Baseline Mean Day Noise", f"{base_mean} dB(A)")
    m2.metric("Simulated Mean Day Noise", f"{post_mean} dB(A)", delta=f"-{drop_db} dB(A)", delta_color="inverse")
    m3.metric("Daytime CPCB Compliance", f"{post_comp}/{len(sim_df)}", delta=f"+{post_comp - base_comp} stations")

    fig_sim = go.Figure()
    fig_sim.add_trace(go.Bar(name="Baseline Day dB(A)", x=sim_df["station_id"], y=sim_df["avg_day_db"], marker_color="#D62828"))
    fig_sim.add_trace(go.Bar(name="Simulated Post-Control dB(A)", x=sim_df["station_id"], y=sim_df["post_day_db"], marker_color="#2E7D6F"))
    fig_sim.add_trace(
        go.Scatter(
            name="CPCB Day Limit",
            x=sim_df["station_id"],
            y=sim_df["day_limit_db"],
            mode="lines+markers",
            line=dict(color="#1B3A34", dash="dash"),
        )
    )
    fig_sim.update_layout(
        barmode="group",
        title="Baseline vs. Simulated Daytime Noise Across Monitoring Stations",
        yaxis_title="Daytime Noise Level dB(A)",
        xaxis_title="Monitoring Station ID",
    )
    st.plotly_chart(fig_sim, use_container_width=True)

    st.divider()
    st.subheader("Export Spatial Data for QGIS Cartography")
    d1, d2 = st.columns(2)
    d1.download_button(
        label="⬇️ Download CRS84 GeoJSON (.geojson)",
        data=dataframe_to_geojson(sim_df),
        file_name="mysuru_noise_zones.geojson",
        mime="application/geo+json",
    )
    d2.download_button(
        label="⬇️ Download Updated Dataset (.csv)",
        data=sim_df.to_csv(index=False),
        file_name="mysuru_noise_data_updated.csv",
        mime="text/csv",
    )
