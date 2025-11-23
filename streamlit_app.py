# streamlit_app.py

import streamlit as st
import pandas as pd
import numpy as np
import time
import plotly.graph_objects as go
import matplotlib.colors as mcolors
import re
import concurrent.futures
import datetime  # for default dates and cutoffs
import hashlib
import logging
import os
import tabs.all_weather  # New import
import tabs.us_sectors  # New import
import tabs.factor_investing  # New import
import tabs.large_vs_small  # New import
import tabs.cyclical_vs_defensive  # New import
import tabs.asset_classes  # New import
import tabs.regime  # New import
import requests  # For making API calls
from urllib.parse import quote  # For URL encoding

from core.fetch import fetch_and_decode, decode_base64_data
from core.processing import (
    merge_asset_with_regimes,
    compute_moving_average,
    compute_growth,
    assign_regimes,
)
from core.charts import plot_asset_performance_over_time, plot_metrics_bar_charts
from core.performance import generate_aggregated_metrics
from core.constants import (
    asset_colors,
    regime_bg_colors,
    regime_legend_colors,
    regime_labels_dict,
    asset_list_tab2,
    asset_list_tab3,
    asset_list_tab4,
    asset_list_tab5,
    asset_list_tab6,
    asset_list_tab7,
    regime_definitions,
    REGIME_BG_ALPHA,
)
from core.loader import load_data
from core.asset_analysis import (
    get_dynamic_cutoff_date_from_trade_log,
    render_asset_analysis_tab,
)


# --- User Authentication ---
from config import API_BASE_URL, DEBUG

# Configure logging only for authentication
log_dir = "logs"
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

# Create a specific logger for authentication
auth_logger = logging.getLogger("auth")
auth_logger.setLevel(logging.INFO)

# Create file handler for authentication logs
auth_handler = logging.FileHandler(os.path.join(log_dir, "auth.log"))
auth_handler.setLevel(logging.INFO)

# Create formatter
auth_formatter = logging.Formatter(
    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
auth_handler.setFormatter(auth_formatter)

# Add handler to logger
if not auth_logger.handlers:
    auth_logger.addHandler(auth_handler)

query_params = st.query_params

email = query_params["email"] if "email" in query_params else None
auth_logger.info(f"User email from query params: {email}")

# If DEBUG is true, allow all emails to access premium content
if DEBUG:
    st.session_state.is_premium_user = True
    auth_logger.info(
        f"DEBUG mode enabled - setting premium access to True for email: {email}"
    )
else:
    # URL encode the email to handle special characters like +
    encoded_email = quote(email) if email else ""
    verify_endpoint = (
        f"{API_BASE_URL}/community/verify-user-membership/?email={encoded_email}"
        if API_BASE_URL
        else f"http://localhost:8000/community/verify-user-membership?email={encoded_email}"
    )
    auth_logger.info(f"Original email: {email}")
    auth_logger.info(f"URL encoded email: {encoded_email}")
    auth_logger.info(f"Making API call to verify user membership: {verify_endpoint}")

    try:
        
        response = requests.get(verify_endpoint, verify=False)
        auth_logger.info(f"API response status: {response.status_code}")
        auth_logger.debug(f"API response content: {response.text}")

        response_data = response.json()
        st.session_state.is_premium_user = response_data.get("is_premium_member", False)
        auth_logger.info(
            f"Extracted is_premium_member: {st.session_state.is_premium_user}"
        )

    except Exception as e:
        auth_logger.error(f"Error during membership verification: {str(e)}")
        st.session_state.is_premium_user = False
        auth_logger.info("Setting premium access to False due to error")

auth_logger.info(
    f"Final user membership status - Email: {email}, Is Premium: {st.session_state.is_premium_user}"
)


# Set page configuration
st.set_page_config(
    page_title="The Macro Compass",
    layout="wide",
    page_icon="https://www.longtermtrends.net/static/my_app/images/FAVICON_114x114.svg",
)

# --- Add meta tags for SEO and social sharing ---
meta_title = "The Macro Compass"
meta_description = "The Macro Compass is a quantitative tool that helps investors navigate economic cycles. It identifies regimes (Goldilocks, Reflation, Stagflation, Deflation), analyzes historical asset performance, and simulates dynamic strategies—from \"Winner-Takes-All\" selection to advanced Walk-Forward Portfolio Optimization."
st.markdown(
    f"""
    <meta name='title' content='{meta_title}'>
    <meta name='description' content='{meta_description}'>
    <meta property='og:title' content='{meta_title}'>
    <meta property='og:description' content='{meta_description}'>
    <meta property='og:type' content='website'>
    <meta property='og:image' content='https://www.longtermtrends.net/static/my_app/images/macro-regimes-asset-allocation.png'>
""",
    unsafe_allow_html=True,
)

# Custom CSS to move the sidebar toggle button down
st.markdown(
    """
    <style>
    /* Shift entire sidebar header (logo spacer + hide button) downward */
    div[data-testid="stSidebarHeader"] {
        padding-top: 75px !important; 
    }

    /* Align the show-sidebar button (when sidebar is collapsed) */
    div[data-testid="stSidebarCollapsedControl"] {
        top: 70px !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Title and Description
st.title("The Macro Compass")
st.write(
    """
The Macro Compass is a quantitative tool that helps investors navigate economic cycles. It identifies regimes (Goldilocks, Reflation, Stagflation, Deflation), analyzes historical asset performance, and simulates dynamic strategies—from "Winner-Takes-All" selection to advanced Walk-Forward Portfolio Optimization.
"""
)

# Sidebar User Inputs
st.sidebar.header("User Input")
# Single moving average input for both S&P 500 and Inflation
ma_length = st.sidebar.number_input(
    "Moving Average Length (Months)",
    min_value=1,
    max_value=24,
    value=12,
    step=1,
    key="ma_length",
    help="Number of months for the moving average window for both S&P 500 and Inflation.",
)
sp500_n = ma_length
inflation_n = ma_length

# Global checkbox for asset start override
if "include_late_assets" not in st.session_state:
    st.session_state["include_late_assets"] = False
include_late_assets = st.session_state["include_late_assets"]

# Checkbox for S&P 500 inflation adjustment in the sidebar
if 'adjust_sp500_for_inflation' not in st.session_state:
    st.session_state.adjust_sp500_for_inflation = True # Default to True

st.session_state.adjust_sp500_for_inflation = st.sidebar.checkbox(
    "Adjust S&P 500 for inflation (for regime calculation)",
    value=st.session_state.adjust_sp500_for_inflation,
    key='adjust_sp500_for_inflation_sidebar_checkbox',
    help="If checked, the S&P 500 series used for regime definition will be divided by CPI to get real values."
)


# Data Loading & Caching
with st.spinner("Loading data..."):
    sp_inflation_data, asset_ts_data = load_data()

# Determine date range
min_date = min(
    sp_inflation_data["DateTime"].min(), asset_ts_data["DateTime"].min()
).date()
max_date = max(
    sp_inflation_data["DateTime"].max(), asset_ts_data["DateTime"].max()
).date()

# Separate sidebar inputs
start_date = st.sidebar.date_input(
    "Start Date",
    value=datetime.date(1972, 1, 31),
    min_value=min_date,
    max_value=max_date,
    key="start_date",
)
end_date = st.sidebar.date_input(
    "End Date", value=max_date, min_value=min_date, max_value=max_date, key="end_date"
)
if start_date > end_date:
    st.sidebar.error("Start Date must be on or before End Date")
    st.stop()
# Debug logging

# Convert to Timestamps
start_date, end_date = pd.to_datetime(start_date), pd.to_datetime(end_date)
# Filter both datasets
sp_inflation_data = sp_inflation_data[
    (sp_inflation_data["DateTime"] >= start_date)
    & (sp_inflation_data["DateTime"] <= end_date)
].copy()
asset_ts_data = asset_ts_data[
    (asset_ts_data["DateTime"] >= start_date) & (asset_ts_data["DateTime"] <= end_date)
].copy()


# --- Apply S&P 500 Inflation Adjustment if selected ---
# The key used here must match the key of the checkbox in the sidebar
if st.session_state.get('adjust_sp500_for_inflation_sidebar_checkbox', False):
    if 'CPI' in sp_inflation_data.columns and not sp_inflation_data['CPI'].dropna().empty: # Check if there is ANY non-NaN CPI data
        if 'S&P 500' in sp_inflation_data.columns and not sp_inflation_data['S&P 500'].isnull().all():
            # Forward-fill the CPI series. This uses the last known CPI for recent S&P 500 dates
            # where current CPI might be NaN due to data lag.
            cpi_series_filled = sp_inflation_data['CPI'].ffill()
            # After forward-filling, replace any 0s with NaN to avoid division by zero.
            # This is a safeguard in case 0 is a valid reported CPI value (unlikely for broad indices) or if ffill propagates a 0.
            cpi_series_filled = cpi_series_filled.replace(0, np.nan)

            # Check if the forward-filled CPI series has any valid (non-NaN) data to use for adjustment.
            if not cpi_series_filled.dropna().empty:
                sp_inflation_data['S&P 500 Original (Nominal)'] = sp_inflation_data['S&P 500'].copy()
                sp_inflation_data['S&P 500'] = sp_inflation_data['S&P 500'] / cpi_series_filled

            else:
                st.warning("Cannot adjust S&P 500 for inflation: Forward-filled CPI series resulted in no valid data (e.g., all zeros or NaNs). Using unadjusted S&P 500.")
        else:
            st.warning("Cannot adjust S&P 500 for inflation: 'S&P 500' data is missing or empty. Using unadjusted S&P 500.")
    else:
        st.warning("Cannot adjust S&P 500 for inflation: 'CPI' data is missing, empty, or contains no valid numbers. Using unadjusted S&P 500.")
else:
    # Ensure the original S&P 500 is used if adjustment is not selected or was previously applied
    if 'S&P 500 Original (Nominal)' in sp_inflation_data.columns:
        sp_inflation_data['S&P 500'] = sp_inflation_data['S&P 500 Original (Nominal)'].copy()
        # Optionally remove the temporary column if no longer needed, 
        # but it's good to keep it if the user might toggle the checkbox back and forth.
        # del sp_inflation_data['S&P 500 Original (Nominal)'] 



# --- Logging for Moving Average Computation ---
t0 = time.time()
with st.spinner("Computing Moving Averages..."):
    sp_inflation_data["S&P 500 MA"] = compute_moving_average(
        sp_inflation_data["S&P 500"], window_size=sp500_n
    )
    sp_inflation_data["Inflation Rate MA"] = compute_moving_average(
        sp_inflation_data["Inflation Rate"], window_size=inflation_n
    )

    # Compute moving-average-derived cutoff date
    ma_start_date = (
        sp_inflation_data.loc[sp_inflation_data["S&P 500 MA"].notna(), "DateTime"]
        .min()
        .date()
    )
    st.session_state["ma_start_date"] = ma_start_date
t1 = time.time()


# --- Logging for Growth Computation ---
t0 = time.time()
with st.spinner("Computing Growth..."):
    sp_inflation_data["S&P 500 MA Growth"] = compute_growth(
        sp_inflation_data["S&P 500 MA"]
    )
    sp_inflation_data["Inflation Rate MA Growth"] = compute_growth(
        sp_inflation_data["Inflation Rate MA"]
    )

    # --- DEBUG PRINTS FOR GROWTH COLUMNS ---




    # --- DO NOT DROP ROWS WITH NANs IN MA OR GROWTH COLUMNS BEFORE REGIME ASSIGNMENT OR PLOTTING (MATCH OLD BEHAVIOR) ---
    # sp_inflation_data = sp_inflation_data.dropna(subset=[
    #     'S&P 500 MA', 'Inflation Rate MA', 'S&P 500 MA Growth', 'Inflation Rate MA Growth'
    # ]).copy()
    # print("DEBUG: After dropna, sp_inflation_data shape:", sp_inflation_data.shape)
t1 = time.time()


# Now that we have the growth, we can get min and max values
sp500_growth = sp_inflation_data["S&P 500 MA Growth"].dropna()
inflation_growth = sp_inflation_data["Inflation Rate MA Growth"].dropna()

sp500_min = float(sp500_growth.min())
sp500_max = float(sp500_growth.max())
inflation_min = float(inflation_growth.min())
inflation_max = float(inflation_growth.max())

# --- Logging for Regime Assignment ---
t0 = time.time()
with st.spinner("Assigning Regimes..."):
    sp_inflation_data = assign_regimes(sp_inflation_data, regime_definitions)

t1 = time.time()


# Handle any NaN regimes (should not happen)
sp_inflation_data["Regime"] = sp_inflation_data["Regime"].fillna("Unknown")

# --- Logging for Tab Rendering ---
t0 = time.time()

tab_objs = st.tabs(
    [
        "Regime Visualization",
        "Asset Classes",
        "Large vs. Small Cap",
        "Cyclical vs. Defensive",
        "US Sectors",
        "Factor Investing",
        "All-Weather Portfolio",
    ]
)
t1 = time.time()


# Tab 1: Regime Visualization
import tabs.regime

with tab_objs[0]:
    tabs.regime.render(tab_objs[0], sp_inflation_data)




# --- Merge asset data with regime data ---
merged_asset_data_metrics = merge_asset_with_regimes(asset_ts_data, sp_inflation_data)


# Tab 2: Asset Classes
with tab_objs[1]:
    tabs.asset_classes.render(
        tab_objs[1],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )

# Tab 6: Factor Investing
with tab_objs[5]:
    tabs.factor_investing.render(
        tab_objs[5],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )

# Tab 3: Large vs. Small Cap
with tab_objs[2]:
    tabs.large_vs_small.render(
        tab_objs[2],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )

# Tab 4: Cyclical vs. Defensive
with tab_objs[3]:
    tabs.cyclical_vs_defensive.render(
        tab_objs[3],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )

# Tab 5: US Sectors
with tab_objs[4]:
    import tabs.us_sectors

    tabs.us_sectors.render(
        tab_objs[4],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )

# Tab 7: All-Weather Portfolio
with tab_objs[6]:
    tabs.all_weather.render(
        tab_objs[6],
        asset_ts_data=asset_ts_data,
        sp_inflation_data=sp_inflation_data,
        session_state=st.session_state,
        merged_asset_data_metrics=merged_asset_data_metrics,
    )
