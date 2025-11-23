import pandas as pd
import datetime
import re
import streamlit as st
from core.processing import merge_asset_with_regimes
from core.performance import generate_trade_log_df, generate_aggregated_metrics
from core.charts import plot_asset_performance_over_time, plot_metrics_bar_charts

# --- Helper: Compute dynamic cutoff date based on trade log (regime start with N assets) ---
def get_dynamic_cutoff_date_from_trade_log(trade_log_df, min_assets_required):
    # For each date (not regime), count number of unique assets present in the trade log
    if trade_log_df is None or trade_log_df.empty or 'Start Date' not in trade_log_df.columns:
        return None
    # Ensure datetime for proper chronological ordering
    df = trade_log_df.copy()
    df['Start Date'] = pd.to_datetime(df['Start Date'], errors='coerce')
    df = df.dropna(subset=['Start Date'])
    if df.empty:
        return None
    df = df.sort_values('Start Date')
    asset_counts = df.groupby('Start Date')['Asset'].nunique()
    # Find the earliest date with enough assets available
    eligible = asset_counts[asset_counts >= min_assets_required]
    if not eligible.empty:
        earliest_dt = eligible.index.min()
        return earliest_dt.date()
    return None

# --- Main Tab Rendering Logic ---
def render_asset_analysis_tab(tab, title, asset_list, asset_colors, regime_bg_colors, regime_labels_dict, sp_inflation_data, asset_ts_data, include_pre_cutoff_trades=False, include_late_assets=False, cutoff_date=None, eligible_assets=None, tab_title=""):
    tab.markdown(f"""
    <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>{title}</h2>
    """, unsafe_allow_html=True)
    # Use the passed include_late_assets argument in filtering logic
    with st.spinner('Merging asset data with regimes...'):
        merged_asset_data = merge_asset_with_regimes(asset_ts_data, sp_inflation_data)
    # Compute regime_periods for consistent chart shading and trade log
    df_periods = sp_inflation_data.dropna(subset=['Regime'])
    df_periods = df_periods[df_periods['Regime'] != 'Unknown']
    change_mask2 = df_periods['Regime'].ne(df_periods['Regime'].shift())
    df_start2 = df_periods.loc[change_mask2, ['DateTime', 'Regime']].copy()
    # Format start dates
    df_start2['Start'] = df_start2['DateTime']
    df_start2['End'] = df_start2['Start'].shift(-1)
    df_start2.at[df_start2.index[-1], 'End'] = df_periods['DateTime'].iloc[-1]
    df_start2['Regime'] = df_start2['Regime'].map(regime_labels_dict)
    regime_periods = df_start2[['Regime', 'Start', 'End']].to_dict(orient='records')
    # Set xaxis range for normalized asset charts if tab-specific cutoff is used
    xaxis_range = None
    from core.constants import asset_list_tab3, asset_list_tab6
    if asset_list == asset_list_tab3:
        xaxis_range = ["1994-06-30", None]
    elif asset_list == asset_list_tab6:
        xaxis_range = ["1977-03-31", None]
    plot_asset_performance_over_time(
        merged_asset_data,
        asset_list,
        asset_colors,
        regime_bg_colors,
        regime_labels_dict,
        title + ' (Normalized to 100 at First Available Date)',
        regime_periods=regime_periods,
        xaxis_range=xaxis_range
    )
    tab.markdown("""
    <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>Trade Log</h2>
    """, unsafe_allow_html=True)
    merged_asset_data_metrics = merged_asset_data.copy()
    trade_log_df = generate_trade_log_df(merged_asset_data_metrics, sp_inflation_data, asset_list, regime_labels_dict)
    # --- Asset filtering for aggregated metrics/bar charts ---
    # Compute first available date for each asset
    asset_first_date = {
        asset: asset_ts_data.loc[asset_ts_data[asset].notna(), 'DateTime'].min().date()
        for asset in asset_list if asset in asset_ts_data.columns
    }


    # Use the tab-specific include_late_assets value
    passed_cutoff_date = cutoff_date # Rename argument to avoid confusion
    from core.constants import asset_list_tab3 # Remove asset_list_tab6 import here

    if passed_cutoff_date is not None:
        cutoff_date = passed_cutoff_date # Use the date calculated externally and passed in

    elif asset_list == asset_list_tab3:
        cutoff_date = datetime.date(1994, 6, 30) # Hardcoded for Tab 3 (Large vs Small)

    # REMOVED: elif asset_list == asset_list_tab6: condition
    else:
        cutoff_date = st.session_state.get('ma_start_date') # Fallback to MA start date





    if not include_late_assets and cutoff_date is not None:
        eligible_assets = [a for a, d in asset_first_date.items() if d <= cutoff_date]
        if not eligible_assets:
            if asset_first_date:
                min_date = min(asset_first_date.values())
                eligible_assets = [a for a, d in asset_first_date.items() if d == min_date]
            else:
                eligible_assets = []
    else:
        eligible_assets = [a for a in asset_list if a in asset_ts_data.columns]


    # --- Central eligibility function for trade inclusion ---
    def is_trade_eligible(row, eligible_assets, cutoff_date, pre_cutoff_override):
        asset = row.get('Asset', None)
        trade_start_date = row.get('Start Date', None)
        # Try to parse trade_start_date as date if it's a string
        if isinstance(trade_start_date, str):
            try:
                trade_start_date = pd.to_datetime(trade_start_date).date()
            except Exception:
                trade_start_date = None
        if asset not in eligible_assets:
            return False
        if trade_start_date is not None and trade_start_date < cutoff_date and not pre_cutoff_override:
            return False
        return True

    # Determine pre_cutoff_override for this tab
    pre_cutoff_override = include_pre_cutoff_trades

    # --- AGGREGATION: filter trades for metrics/bar charts based on eligibility function ---
    if 'Asset' in trade_log_df:
        trade_log_df = trade_log_df[trade_log_df['Asset'].isin(asset_list)].copy()
    else:
        trade_log_df = trade_log_df.copy()
    eligible_mask = trade_log_df.apply(lambda row: is_trade_eligible(row, eligible_assets, cutoff_date, pre_cutoff_override), axis=1)
    filtered_trade_log_df = trade_log_df[eligible_mask].copy()

    # --- Trade log highlighting uses the same function ---
    def highlight_trade(row):
        if not is_trade_eligible(row, eligible_assets, cutoff_date, pre_cutoff_override):
            return ['background-color: #e0e0e0'] * len(row)
        # Otherwise, use regime background color
        regime_label = row.get('Regime', None)
        regime_num = None
        for k, v in regime_labels_dict.items():
            if v == regime_label:
                regime_num = k
                break
        css_rgba = regime_bg_colors.get(regime_num, '#eeeeee')
        if css_rgba.startswith('rgba'):
            match = re.match(r'rgba\((\d+),\s*(\d+),\s*(\d+),\s*([0-9.]+)\)', css_rgba)
            if match:
                r,g,b,_ = match.groups()
                from core.constants import REGIME_BG_ALPHA
                color = f"rgba({r},{g},{b},{REGIME_BG_ALPHA})"
            else:
                color = f"rgba(200,200,200,{REGIME_BG_ALPHA})" # Fallback
        else:
            color = '#eeeeee'
        return [f'background-color: {color}'] * len(row)

    tab.dataframe(
        trade_log_df.style
            .format({
                'Start Price': '{:.2f}',
                'End Price': '{:.2f}',
                'Period Return': '{:.2%}',
                'Volatility': '{:.2%}',
                'Sharpe Ratio': '{:.2f}',
                'Max Drawdown': '{:.2%}'
            })
            .apply(highlight_trade, axis=1),
        use_container_width=True
    )
    # --- FOOTNOTES for Trade Log ---
    tab.markdown(r"""
    **Column Definitions:**
    - **Period Return**: (End Price - Start Price) / Start Price
    - **Volatility**: Standard deviation of monthly returns within the period, annualized (multiplied by $\sqrt{12}$)
    - **Sharpe Ratio**: Annualized mean monthly return divided by annualized volatility, assuming risk-free rate = 0
    - **Max Drawdown**: Maximum observed loss from a peak to a trough during the period, based on monthly closing prices (as a percentage of the peak)
    
    *Volatility and Sharpe ratio cannot be calculated for 1-month periods.*
    """, unsafe_allow_html=True)

    # Keep conditional footnote from upstream
    from core.constants import asset_list_tab3, asset_list_tab5, asset_list_tab6
    if asset_list in [asset_list_tab3, asset_list_tab5, asset_list_tab6]:
        tab.markdown(
            '*If the background color is gray, the trade is not included in the aggregations and the bar charts.*',
            unsafe_allow_html=True
        )

    # --- AGGREGATED METRICS TABLE --- (Keep title, use upstream logic for avg_metrics_table)

    show_aggregated_metrics = st.session_state.is_premium_user

    tab.markdown("""
        <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>Aggregated Performance Metrics</h2>
        """, unsafe_allow_html=True)
    if show_aggregated_metrics:


        avg_metrics_table = generate_aggregated_metrics(filtered_trade_log_df, merged_asset_data_metrics, eligible_assets, regime_labels_dict)
        avg_metrics_table = avg_metrics_table[avg_metrics_table['Regime'] != 'Unknown']
        avg_metrics_table = avg_metrics_table[avg_metrics_table['Asset'].isin(eligible_assets)]
        avg_metrics_table = avg_metrics_table.reset_index(drop=True)
        regime_order = [regime_labels_dict[k] for k in [2,1,4,3]]
        asset_order = eligible_assets  # Use eligible assets for ordering

        avg_metrics_table['Regime'] = pd.Categorical(avg_metrics_table['Regime'], categories=regime_order, ordered=True)
        avg_metrics_table['Asset'] = pd.Categorical(avg_metrics_table['Asset'], categories=asset_order, ordered=True)
        avg_metrics_table = avg_metrics_table.sort_values(['Regime','Asset']).reset_index(drop=True)

        def highlight_regime_avg(row):
            regime_label = row['Regime']
            regime_num = None
            for k, v in regime_labels_dict.items():
                if v == regime_label:
                    regime_num = k
                    break
            css_rgba = regime_bg_colors.get(regime_num, '#eeeeee')
            if css_rgba.startswith('rgba'):
                match = re.match(r'rgba\((\d+),\s*(\d+),\s*(\d+),\s*([0-9.]+)\)', css_rgba)
                if match:
                    r, g, b, _ = match.groups()
                    from core.constants import REGIME_BG_ALPHA
                    color = f"rgba({r},{g},{b},{REGIME_BG_ALPHA})"
                else:
                    color = f"rgba(200,200,200,{REGIME_BG_ALPHA})"  # Fallback
            else:
                color = '#eeeeee'
            return [f'background-color: {color}'] * len(row)

        tab.dataframe(
            avg_metrics_table.style
                .format({
                    'Annualized Return (Aggregated)': '{:.2%}',
                    'Annualized Volatility (Aggregated)': '{:.2%}',
                    'Sharpe Ratio (Aggregated)': '{:.2f}',
                    'Average Max Drawdown (Period Avg)': '{:.2%}'
                })
                .apply(highlight_regime_avg, axis=1),
            use_container_width=True
        )

        tab.markdown("""
        **Aggregation & Calculation Notes:**
        - **Annualized Return (Aggregated):** Average of all monthly returns across all periods for each asset–regime group, annualized by multiplying by 12.
        - **Annualized Volatility (Aggregated):** Standard deviation of those monthly returns, annualized by multiplying by √12.
        - **Sharpe Ratio (Aggregated):** Annualized return divided by annualized volatility (risk-free rate assumed 0%).
        - **Average Max Drawdown:** Average of the maximum drawdowns observed in each period for each asset–regime group.
        """, unsafe_allow_html=True)

        plot_metrics_bar_charts(avg_metrics_table, asset_colors, regime_bg_colors, regime_labels_dict, tab_title)
        
        # --- STRATEGY & BACKTEST SECTION ---
        tab.markdown("""
        <hr style="margin: 3rem 0;">
        <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>Strategy & Backtest</h2>
        <p style='margin-bottom: 1.5rem;'>Simulate a dynamic investment strategy that adapts to the economic environment. Compare "Winner-Takes-All" single asset strategies against "Optimized Portfolios" to see the theoretical maximum performance.</p>
        """, unsafe_allow_html=True)
        
        from core.strategy import run_strategy_backtest
        
        # Strategy Selector
        col_strat, col_bias = st.columns([2, 1])
        with col_strat:
            strategy_objective = st.radio(
                "Strategy Objective",
                ["Maximize Annualized Return", "Maximize Sharpe Ratio", "Dynamic Portfolio Optimization"],
                horizontal=True,
                key=f"strategy_objective_{tab_title}",
                help="Choose the metric to optimize for when selecting the best asset per regime."
            )
        with col_bias:
            st.write("") # Spacing
            st.write("") 
            use_walk_forward = st.checkbox(
                "Walk-Forward Optimization",
                value=True,
                key=f"walk_forward_{tab_title}",
                help="Removes Look-Ahead Bias. Decisions for a period are made using ONLY data available before that period starts. Strict and realistic."
            )
        
        optimization_metric = 'Annualized Return (Aggregated)'
        if strategy_objective == "Maximize Sharpe Ratio":
            optimization_metric = 'Sharpe Ratio (Aggregated)'
        elif strategy_objective == "Dynamic Portfolio Optimization":
            optimization_metric = "Dynamic Portfolio Optimization"
        
        with st.spinner(f"Running Strategy Backtest ({strategy_objective})..."):
            strategy_results = run_strategy_backtest(
                avg_metrics_table, 
                sp_inflation_data, 
                asset_ts_data, 
                regime_labels_dict,
                optimization_metric=optimization_metric,
                walk_forward=use_walk_forward
            )
            
        if strategy_results:
            # 1. Display Best Assets
            # Adjust title based on mode
            if "Dynamic Portfolio Optimization" in optimization_metric:
                section_title = "### Target Allocation per Regime (Max Sharpe Ratio)"
            else:
                section_title = f"### Best Asset per Regime (Based on {optimization_metric})"
            
            st.markdown(section_title)
            best_assets_df = strategy_results['best_assets']
            
            # Format for display
            best_assets_display = best_assets_df.copy()
            # Format metric value based on type
            if 'Return' in optimization_metric:
                 best_assets_display['Metric Value'] = best_assets_display['Metric Value'].apply(lambda x: f"{x:.2%}")
            else:
                 best_assets_display['Metric Value'] = best_assets_display['Metric Value'].apply(lambda x: f"{x:.2f}")
            
            # Create a visual representation (cards or table)
            cols = tab.columns(len(best_assets_display))
            for idx, row in best_assets_display.iterrows():
                regime = row['Regime']
                asset = row['Best Asset']
                val = row['Metric Value']
                
                # Get regime color
                regime_num = None
                for k, v in regime_labels_dict.items():
                    if v == regime:
                        regime_num = k
                        break
                bg_color = regime_bg_colors.get(regime_num, '#eeeeee')
                
                metric_name = row.get('Metric Name', optimization_metric).split('(')[0]
                
                with cols[idx]:
                    st.markdown(f"""
                    <div style="background-color: {bg_color}; padding: 1rem; border-radius: 0.5rem; text-align: center; color: black;">
                        <div style="font-weight: bold; margin-bottom: 0.5rem;">{regime}</div>
                        <div style="font-size: 1.2rem; font-weight: bold;">{asset}</div>
                        <div style="font-size: 0.9rem; opacity: 0.8;">{metric_name}: {val}</div>
                    </div>
                    """, unsafe_allow_html=True)
            
            # 1.5 Display Backtest Errors (Missing Data)
            if strategy_results.get('errors'):
                st.markdown("### Data Availability Issues")
                for err in strategy_results['errors']:
                    st.error(err)

            # 2. Strategy Performance Metrics
            st.markdown("### Strategy Performance (Backtest)")
            metrics = strategy_results['metrics']
            sp500_metrics = strategy_results.get('sp500_metrics', {})
            
            # Display metrics with comparison
            m_cols = tab.columns(4)
            
            def display_metric_with_sp500(col, label, key, format_str):
                val = metrics.get(key, 0)
                sp_val = sp500_metrics.get(key, None)
                
                col.metric(label, format_str.format(val))
                if sp_val is not None:
                    col.markdown(f"<div style='font-size: 0.8rem; color: gray;'>S&P 500: {format_str.format(sp_val)}</div>", unsafe_allow_html=True)

            display_metric_with_sp500(m_cols[0], "Annualized Return", 'Annualized Return', "{:.2%}")
            display_metric_with_sp500(m_cols[1], "Annualized Volatility", 'Annualized Volatility', "{:.2%}")
            display_metric_with_sp500(m_cols[2], "Sharpe Ratio", 'Sharpe Ratio', "{:.2f}")
            display_metric_with_sp500(m_cols[3], "Max Drawdown", 'Max Drawdown', "{:.2%}")
            
            # 3. Cumulative Return Chart
            st.markdown("### Cumulative Return")
            cum_df = strategy_results['cumulative_return']
            if not cum_df.empty:
                import plotly.graph_objects as go
                
                fig = go.Figure()
                
                # Add regime shading
                shapes = []
                # regime_periods is already calculated in this function scope
                for seg in regime_periods:
                    regime = seg['Regime']
                    # Accept both string and numeric regime keys
                    regime_key = next((k for k, v in regime_labels_dict.items() if v == regime or k == regime), regime)
                    if pd.isna(regime_key) or regime_key == 'Unknown':
                        continue
                    color = regime_bg_colors.get(regime_key, 'rgba(200,200,200,0.10)')
                    
                    x0 = seg['Start']
                    x1 = seg['End']
                    # Ensure datetime
                    if hasattr(x0, 'to_pydatetime'): x0 = x0.to_pydatetime()
                    if hasattr(x1, 'to_pydatetime'): x1 = x1.to_pydatetime()
                    
                    shapes.append(dict(
                        type="rect", xref="x", yref="paper",
                        x0=x0, x1=x1,
                        y0=0, y1=1, fillcolor=color, opacity=1.0, layer="below", line_width=0
                    ))
                fig.update_layout(shapes=shapes)
                
                # Prepare data (normalize to 0% start)
                # The data in cum_df is cumulative return factor (e.g. 1.0, 1.1, etc.)
                # We want percentage change (0%, 10%, etc.)
                
                # Strategy Trace
                fig.add_trace(go.Scatter(
                    x=cum_df['DateTime'],
                    y=(cum_df['StrategyCumulative'] - 1) * 100,
                    mode='lines',
                    name='Strategy',
                    line=dict(color='blue', width=2)
                ))
                
                # S&P 500 Trace
                if 'S&P 500' in cum_df.columns:
                     fig.add_trace(go.Scatter(
                        x=cum_df['DateTime'],
                        y=(cum_df['S&P 500'] - 1) * 100,
                        mode='lines',
                        name='S&P 500',
                        line=dict(color='gray', width=2)
                    ))
                
                fig.update_layout(
                    title={
                        'text': 'Strategy vs S&P 500 Cumulative Return',
                        'x': 0.5,
                        'xanchor': 'center',
                        'yanchor': 'top',
                    },
                    xaxis=dict(title='Date'),
                    yaxis=dict(title='Cumulative Return (%)', tickformat=".0f"),
                    hovermode='x unified',
                    width=1200,
                    height=700,
                    margin=dict(l=50, r=50, t=100, b=100),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="right",
                        x=1
                    )
                )
                st.plotly_chart(fig, use_container_width=False)
            
            # 4. Strategy Trade Log
            st.markdown("### Strategy Trade Log")
            if use_walk_forward:
                st.caption("ℹ️ **Note:** Gaps in the trade log may occur if the strategy skips a regime due to insufficient historical data (learning phase).")
            
            trade_log = strategy_results['trade_log']
            
            if not trade_log.empty:
                # Reuse highlight function logic
                def highlight_strategy_trade(row):
                    regime_label = row.get('Regime', None)
                    regime_num = None
                    for k, v in regime_labels_dict.items():
                        if v == regime_label:
                            regime_num = k
                            break
                    css_rgba = regime_bg_colors.get(regime_num, '#eeeeee')
                    
                    # Ensure RGBA format for consistency
                    if css_rgba.startswith('rgba'):
                        match = re.match(r'rgba\((\d+),\s*(\d+),\s*(\d+),\s*([0-9.]+)\)', css_rgba)
                        if match:
                            r,g,b,_ = match.groups()
                            from core.constants import REGIME_BG_ALPHA
                            color = f"rgba({r},{g},{b},{REGIME_BG_ALPHA})"
                        else:
                            color = f"rgba(200,200,200,{REGIME_BG_ALPHA})"
                    else:
                        color = '#eeeeee'
                    return [f'background-color: {color}'] * len(row)

                tab.dataframe(
                    trade_log.style.format({
                        'Start Date': '{:%Y-%m-%d}',
                        'End Date': '{:%Y-%m-%d}',
                        'Period Return': '{:.2%}',
                        'Volatility': '{:.2%}',
                        'Max Drawdown': '{:.2%}',
                        'Sharpe Ratio': '{:.2f}'
                    }).apply(highlight_strategy_trade, axis=1),
                    use_container_width=True
                )
            else:
                tab.info("No trades generated.")
                
        else:
            tab.warning("Could not run backtest. Insufficient data.")

        # Dynamic Text based on mode
        if use_walk_forward:
            allocation_text = "The \"Best Asset\" or \"Optimal Weights\" are <b>re-determined</b> at the start of each period using only the historical data available at that time (Walk-Forward)."
            risk_text = """<li><b>Walk-Forward Analysis (Look-Ahead Bias Removed):</b>
    <ul>
        <li><b>How it works:</b> The simulation moves through time step-by-step. For any given period (e.g., 1995), it determines the "Best Asset" or "Optimal Weights" using <i>only</i> data available prior to that date (e.g., 1970–1994). It does not "know" about future crashes or rallies.</li>
        <li><b>The "Learning Phase":</b> Because the strategy relies on past data to identify patterns, it requires a minimum history (12 months of a specific regime) to make a decision. If a regime occurs early in history without enough prior examples, the strategy stays in cash (skips the trade) until it has "learned" enough. This causes gaps in the early years of the trade log.</li>
        <li><b>Evolving Portfolios:</b> Unlike the static In-Sample approach, the "Optimal Portfolio" for a regime will change over time as new data (e.g., the 2008 crisis) is added to the model's memory.</li>
    </ul>
</li>"""
        else:
            allocation_text = "The portfolio weights are calculated based on the full historical correlation and return data for that regime (In-Sample Optimization)."
            risk_text = """<li><b>Look-Ahead Bias (In-Sample Testing):</b>
    <ul>
        <li><b>The Issue:</b> The "Best Asset" or "Optimal Weights" are determined using the <i>entire</i> historical dataset (up to present day).</li>
        <li><b>Why it matters:</b> This means the strategy "knows" the future. For example, it trades in 1990 using knowledge of which assets performed best in 2020. This results in overly optimistic performance numbers that are theoretically possible but practically impossible to achieve in real-time.</li>
        <li><b>Use Case:</b> This mode is useful for identifying the <i>theoretical maximum potential</i> of an asset class in a specific regime. <b>Use "Walk-Forward Optimization" to remove this bias for a more realistic simulation.</b></li>
    </ul>
</li>"""

        # --- RISK DISCLOSURE (Moved Up) ---
        tab.markdown(f"""
        <hr style="margin: 3rem 0;">
        <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>Important Considerations</h2>
        <ul>
{risk_text}
          <li><b>Regime Lag:</b> Regime changes are identified with a lag (moving averages).</li>
          <li><b>Optimization Sensitivity:</b> (Dynamic Portfolio) The Mean-Variance optimization process can be sensitive to small changes in historical inputs, potentially leading to significant shifts in portfolio weights between periods.</li>
          <li><b>Transaction Costs:</b> The simulation does not account for transaction costs, taxes, or slippage associated with switching assets or rebalancing the portfolio.</li>
        </ul>
        """, unsafe_allow_html=True)

        # --- STRATEGY METHODOLOGY DESCRIPTION ---
        tab.markdown(f"""
        <h2 style='text-align:left; font-size:2.0rem; font-weight:600;'>Strategy Methodology</h2>

        <p><b>1. Strategy Objective:</b><br>
        The goal is to maximize risk-adjusted returns by adapting the investment strategy to the prevailing economic regime (Growth/Inflation dynamics).</p>

        <p><b>2. Regime Identification:</b><br>
        Regimes (Goldilocks, Reflation, Stagflation, Deflation) are determined by the trends of S&P 500 and Inflation Moving Averages (as shown in the Regime Visualization tab).</p>

        <p><b>3. Allocation Logic:</b><br>
        The strategy switches its allocation at the end of every month based on the identified regime.</p>

        <ul>
          <li><b>Single Asset Strategies:</b>
            <ul>
                <li><b>Selection:</b> For each regime, the algorithm picks the <i>one</i> asset from your selection that performed best historically (highest Annualized Return or Sharpe Ratio).</li>
                <li><b>Allocation:</b> 100% allocation to that single winning asset during that regime.</li>
            </ul>
          </li>
          <li><b>Dynamic Portfolio Optimization:</b>
             <ul>
               <li><b>Selection:</b> Instead of picking one asset, the algorithm constructs an <i>optimal portfolio</i> of assets for each regime using <a href="https://www.investopedia.com/terms/m/meanvariance-analysis.asp" target="_blank">Mean-Variance Optimization</a>.</li>
               <li><b>Optimization Goal:</b> Maximize Sharpe Ratio (Risk-Free Rate = 2%). This identifies the "Tangency Portfolio" on the Efficient Frontier.</li>
               <li><b>Constraints:</b> Long-only (no short selling), No Leverage (sum of weights = 100%).</li>
               <li><b>Allocation:</b> {allocation_text}</li>
             </ul>
          </li>
        </ul>

        <p><b>4. Backtest Execution:</b><br>
        Performance metrics (Return, Volatility, Drawdown) are calculated by chaining the monthly returns of the selected asset or portfolio.</p>

        """, unsafe_allow_html=True)

    else:
        from config import API_BASE_URL
        # Create proper redirection to the community page
        tab.markdown(f"""
        <div style="padding: 2rem; display: flex; flex-direction: column; align-items: center; justify-content: center; background-color: #F6F6F6; border-radius: 0.5rem; height: 24rem; margin: 1rem 0;">
            <div style="margin-bottom: 1rem;">
                <svg xmlns="http://www.w3.org/2000/svg" width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round" stroke-linejoin="round">
                    <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                    <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
                </svg>
            </div>
            <div style="font-weight: 300; text-align: center; margin-bottom: 1.5rem;">
                Unlock aggregated performance metrics!
            </div>
            <a href="{API_BASE_URL}/community/" target="_blank"
               style="background-color: #2563eb; color: white; padding: 0.75rem 2.5rem; border-radius: 0.75rem; font-weight: 300; text-decoration: none; display: inline-block; cursor: pointer;">
                Become a Member
            </a>
        </div>
        """, unsafe_allow_html=True)
