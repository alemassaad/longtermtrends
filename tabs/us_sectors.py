import hashlib
import streamlit as st
from core.constants import asset_list_tab5, asset_colors, regime_bg_colors, regime_labels_dict
from core.processing import merge_asset_with_regimes
from core.asset_analysis import render_asset_analysis_tab
from core.charts import plot_asset_performance_over_time, plot_metrics_bar_charts
from core.performance import generate_trade_log_df
from core.utils import has_gray_trades_due_to_late_start

def render(tab, asset_ts_data, sp_inflation_data, session_state, merged_asset_data_metrics):
    # 1. Establish a single source of truth for successfully loaded assets
    # This is the definitive list of assets that have data.
    loaded_assets = [a for a in asset_list_tab5 if a in merged_asset_data_metrics.columns]

    # 2. Determine cutoff dates and checkbox states
    asset_start_dates = {asset: asset_ts_data.loc[asset_ts_data[asset].notna(), 'DateTime'].min().date() for asset in loaded_assets}
    cutoff_date = min(asset_start_dates.values()) if asset_start_dates else None

    trade_log_df = generate_trade_log_df(merged_asset_data_metrics, sp_inflation_data, loaded_assets, regime_labels_dict)
    has_gray_late_asset_trades = has_gray_trades_due_to_late_start(trade_log_df, loaded_assets, asset_ts_data, cutoff_date)
    
    include_late_assets = False
    if has_gray_late_asset_trades:
        tab_key = f"include_late_assets_sectors_{hashlib.md5(str(loaded_assets).encode()).hexdigest()}"
        include_late_assets = st.checkbox(
            "also include assets with later start dates in aggregations and bar charts.",
            value=session_state.get(tab_key, False), key=tab_key
        )

    # 3. Determine the final list of eligible assets based on checkbox state
    eligible_assets = loaded_assets
    if not include_late_assets and cutoff_date:
        # Filter out assets that start after the cutoff date
        eligible_assets = [asset for asset, start_date in asset_start_dates.items() if start_date <= cutoff_date]

        # Fallback: if filtering removes all assets, find the earliest starting ones
        if not eligible_assets and loaded_assets:
            min_date = min(asset_start_dates.values())
            eligible_assets = [asset for asset, start_date in asset_start_dates.items() if start_date == min_date]

    # 4. Render the analysis tab with the correctly filtered list of assets
    render_asset_analysis_tab(
        tab,
        "Performance of US Sector ETFs Across Regimes",
        eligible_assets,  # This is the crucial filtered list
        asset_colors,
        regime_bg_colors,
        regime_labels_dict,
        sp_inflation_data,
        asset_ts_data,
        include_late_assets=include_late_assets,
        eligible_assets=eligible_assets, # This kwarg is expected by the function
        tab_title="US Sectors"
    )
