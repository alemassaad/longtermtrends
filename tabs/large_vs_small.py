import streamlit as st
import pandas as pd
import hashlib
from core.constants import asset_list_tab3, asset_colors, regime_bg_colors, regime_labels_dict
from core.processing import merge_asset_with_regimes
from core.performance import generate_trade_log_df
from core.asset_analysis import get_dynamic_cutoff_date_from_trade_log, render_asset_analysis_tab
from core.charts import plot_asset_performance_over_time, plot_metrics_bar_charts
from core.utils import has_gray_trades_due_to_pre_cutoff, has_gray_trades_due_to_late_start

def render(tab, asset_ts_data, sp_inflation_data, session_state, merged_asset_data_metrics):
    min_assets_required = 3

    # 1. Establish a single source of truth for successfully loaded assets
    # This is the definitive list of assets that have data.
    loaded_assets = [a for a in asset_list_tab3 if a in merged_asset_data_metrics.columns]

    # 2. Generate trade log using only the loaded assets
    trade_log_df = generate_trade_log_df(merged_asset_data_metrics, sp_inflation_data, loaded_assets, regime_labels_dict)

    # 3. Determine cutoff dates and checkbox states
    dynamic_cutoff_date = get_dynamic_cutoff_date_from_trade_log(trade_log_df, min_assets_required)
    cutoff_date = dynamic_cutoff_date if dynamic_cutoff_date is not None else session_state.get('ma_start_date')

    has_excluded_trades = has_gray_trades_due_to_pre_cutoff(trade_log_df, loaded_assets, asset_ts_data, cutoff_date)
    include_pre_cutoff_trades = False
    if has_excluded_trades:
        # Count affected rows for transparency
        pre_cutoff_rows = trade_log_df.copy()
        pre_cutoff_rows['Start Date'] = pd.to_datetime(pre_cutoff_rows['Start Date'], errors='coerce')
        pre_affected = pre_cutoff_rows[pre_cutoff_rows['Start Date'] < pd.Timestamp(cutoff_date)].shape[0]
        checkbox_label = (
            f"Also include trades before {cutoff_date.strftime('%Y-%m-%d')} in Aggregated Performance Metrics."
        )
        pre_cutoff_checkbox_key = f"include_pre_cutoff_trades_large_small_{hashlib.md5(str(loaded_assets).encode()).hexdigest()}"
        include_pre_cutoff_trades = st.checkbox(
            checkbox_label, value=session_state.get(pre_cutoff_checkbox_key, False), key=pre_cutoff_checkbox_key
        )
        # caption removed; message embedded in label per request

    has_gray_late_asset_trades = has_gray_trades_due_to_late_start(trade_log_df, loaded_assets, asset_ts_data, cutoff_date)
    include_late_assets = False
    if has_gray_late_asset_trades:
        tab_key = f"include_late_assets_large_small_{hashlib.md5(str(loaded_assets).encode()).hexdigest()}"
        # Count how many assets begin after cutoff
        asset_start_dates = {asset: asset_ts_data.loc[asset_ts_data[asset].notna(), 'DateTime'].min().date() for asset in loaded_assets}
        late_count = sum(1 for d in asset_start_dates.values() if d > cutoff_date)
        late_label = (
            f"Also include assets with later start dates in Aggregated Performance Metrics."
        )
        include_late_assets = st.checkbox(late_label, value=session_state.get(tab_key, False), key=tab_key)
        # caption removed; message embedded in label per request

    # 4. Determine the final list of eligible assets based on checkbox state
    eligible_assets = loaded_assets
    if not include_late_assets:
        # Filter out assets that start after the cutoff date
        asset_start_dates = {asset: asset_ts_data.loc[asset_ts_data[asset].notna(), 'DateTime'].min().date() for asset in loaded_assets}
        eligible_assets = [asset for asset, start_date in asset_start_dates.items() if start_date <= cutoff_date]

        # Fallback: if filtering removes all assets, find the earliest starting ones and use them
        if not eligible_assets and loaded_assets:
            min_date = min(asset_start_dates.values())
            eligible_assets = [asset for asset, start_date in asset_start_dates.items() if start_date == min_date]

    # 5. Render the analysis tab with the correctly filtered list of assets
    render_asset_analysis_tab(
        tab,
        "Performance of Large, Mid, Small, and Micro Cap Stocks Across Regimes",
        loaded_assets,  # Use full list so late-start assets appear (greyed if ineligible)
        asset_colors,
        regime_bg_colors,
        regime_labels_dict,
        sp_inflation_data,
        asset_ts_data,
        include_pre_cutoff_trades=include_pre_cutoff_trades,
        include_late_assets=include_late_assets,
        cutoff_date=cutoff_date,
        eligible_assets=eligible_assets,  # Filter set for inclusion/aggregation
        tab_title="Large vs. Small Cap"
    )
