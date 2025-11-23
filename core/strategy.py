import pandas as pd
import numpy as np
import streamlit as st
from scipy.optimize import minimize
from core.constants import asset_colors, regime_bg_colors

def optimize_max_sharpe(ret, risk_free_rate=0.02 / 12):
    def sharpe_func(weights):
        # ret is DataFrame of returns
        # weights is 1D array
        port_ret = np.dot(weights, ret.mean()) * 12
        # covariance
        cov = ret.cov()
        port_std = np.sqrt(np.dot(weights, np.dot(cov, weights)) * 12)
        
        if port_std == 0: return 0
        return -1 * (port_ret - risk_free_rate) / port_std

    def weight_cons(weights):
        return np.sum(weights) - 1

    n_assets = len(ret.columns)
    bounds_lim = [(0, 1) for _ in range(n_assets)]
    init = [1 / n_assets for _ in range(n_assets)]
    constraint = {'type': 'eq', 'fun': weight_cons}

    try:
        optimal = minimize(fun=sharpe_func, x0=init, bounds=bounds_lim, constraints=constraint, method='SLSQP')
        return optimal.x
    except:
        return init # Fallback

def optimize_min_variance(ret):
    def find_port_variance(weights):
        cov = ret.cov()
        port_var = np.sqrt(np.dot(weights, np.dot(cov, weights))) * np.sqrt(12)
        return port_var

    def weight_cons(weights):
        return np.sum(weights) - 1

    n_assets = len(ret.columns)
    bounds_lim = [(0, 1) for _ in range(n_assets)]
    init = [1 / n_assets for _ in range(n_assets)]
    constraint = {'type': 'eq', 'fun': weight_cons}
    
    try:
        optimal = minimize(fun=find_port_variance, x0=init, bounds=bounds_lim, constraints=constraint, method='SLSQP')
        return optimal.x
    except:
        return init

def run_strategy_backtest(aggregated_metrics, sp_inflation_data, asset_ts_data, regime_labels_dict, optimization_metric='Annualized Return (Aggregated)', walk_forward=False):
    """
    Runs a backtest for a strategy that invests in the best performing asset for each regime.
    Matches the logic of generate_trade_log_df for period definitions.
    """
    
    # 1. Identify Best Asset per Regime
    if aggregated_metrics.empty:
        return None
        
    # Filter out 'Unknown' regime if present
    metrics_df = aggregated_metrics[aggregated_metrics['Regime'] != 'Unknown'].copy()
    eligible_assets = metrics_df['Asset'].unique().tolist()
    
    # Prepare data for optimization (Needed for Portfolio Mode OR Walk-Forward)
    # We need to group asset_ts_data by regime
    merged = pd.merge(asset_ts_data, sp_inflation_data[['DateTime', 'Regime']], on='DateTime', how='inner')
    
    # Calculate returns for all eligible assets
    merged_returns = merged.copy()
    for asset in eligible_assets:
        merged_returns[asset] = merged_returns[asset].pct_change()
    merged_returns = merged_returns.dropna(subset=eligible_assets)

    best_assets = {} # For single asset strategy
    best_assets_info = []
    regime_weights = {} # For optimization strategy: {regime_code: {asset: weight}}
    
    regimes = metrics_df['Regime'].unique()
    
    # Determine Mode
    is_portfolio_mode = "Dynamic Portfolio Optimization" in optimization_metric
    
    # --- STEP 1: Global Optimization (In-Sample / Current Target) ---
    # This calculates the "Static" strategy based on full history.
    # We use this for the "Best Assets" display table (showing current targets).
    # If walk_forward=False, we also use this for the backtest.
    
    if is_portfolio_mode:
        # Iterate regimes by CODE
        for code, label in regime_labels_dict.items():
            if label not in regimes: continue
            
            regime_data = merged_returns[merged_returns['Regime'] == code]
            if regime_data.empty: continue
            
            returns_slice = regime_data[eligible_assets]
            
            # Always calculate Maximize Sharpe Ratio
            weights = optimize_max_sharpe(returns_slice)
            objective = "Max Sharpe Ratio"
                
            # Store weights
            regime_weights[label] = dict(zip(eligible_assets, weights))
            
            # Find top assets for display
            # Show assets with > 0.1% allocation
            top_indices = np.argsort(weights)[::-1]
            top_assets_str = ", ".join([f"{eligible_assets[i]} ({weights[i]:.1%})" for i in top_indices if weights[i] > 0.001])
            
            # Calculate Sharpe Ratio for Display
            port_ret = np.dot(weights, returns_slice.mean()) * 12
            cov = returns_slice.cov()
            port_std = np.sqrt(np.dot(weights, np.dot(cov, weights)) * 12)
            
            sharpe_val = (port_ret - 0.02) / port_std if port_std > 0 else 0
            
            best_assets_info.append({
                'Regime': label,
                'Best Asset': top_assets_str, 
                'Metric Value': sharpe_val,
                'Metric Name': objective
            })
            
    else:
        # Standard Single Asset Selection (Global)
        for regime in regimes:
            regime_data = metrics_df[metrics_df['Regime'] == regime]
            if regime_data.empty:
                continue
                
            if optimization_metric not in regime_data.columns:
                 target_col = 'Annualized Return (Aggregated)'
            else:
                 target_col = optimization_metric
                 
            best_row = regime_data.loc[regime_data[target_col].idxmax()]
            best_asset = best_row['Asset']
            best_val = best_row[target_col]
            
            best_assets[regime] = best_asset
            best_assets_info.append({
                'Regime': regime,
                'Best Asset': best_asset,
                'Metric Value': best_val,
                'Metric Name': target_col
            })
        
    best_assets_df = pd.DataFrame(best_assets_info)
    
    # 2. Identify Regime Periods (Logic from generate_trade_log_df)
    dfp = sp_inflation_data.dropna(subset=['Regime'])
    dfp = dfp[dfp['Regime'] != 'Unknown'].copy()
    
    # Ensure DateTime
    dfp['DateTime'] = pd.to_datetime(dfp['DateTime'])
    asset_ts_data['DateTime'] = pd.to_datetime(asset_ts_data['DateTime'])
    
    change = dfp['Regime'].ne(dfp['Regime'].shift())
    periods = dfp.loc[change, ['DateTime', 'Regime']].copy()
    periods['Start'] = periods['DateTime']
    periods['End'] = periods['Start'].shift(-1)
    periods.at[periods.index[-1], 'End'] = dfp['DateTime'].iloc[-1]
    
    # Map regime codes to labels for lookup in best_assets
    # best_assets keys are Labels (e.g. 'Goldilocks')
    
    # Create a mapping from Code to Asset (or Weights) - Only used if NOT walk_forward
    regime_code_to_strategy = {}
    used_assets_for_filter = set()
    
    if not walk_forward:
        for code, label in regime_labels_dict.items():
            if is_portfolio_mode:
                if label in regime_weights:
                    regime_code_to_strategy[code] = regime_weights[label]
                    used_assets_for_filter.update([a for a, w in regime_weights[label].items() if w > 0])
            else:
                if label in best_assets:
                    regime_code_to_strategy[code] = best_assets[label]
                    used_assets_for_filter.add(best_assets[label])
                
    # Determine earliest data point among used assets to set error filter baseline
    # For Walk-Forward, this is less relevant as we check history per period, 
    # but we can use the global eligible assets start dates as a baseline.
    filter_cutoff_date = None
    if not walk_forward and used_assets_for_filter:
        dates = []
        for a in used_assets_for_filter:
             if a in asset_ts_data.columns:
                 valid_dates = asset_ts_data.loc[asset_ts_data[a].notna(), 'DateTime']
                 if not valid_dates.empty:
                     dates.append(valid_dates.min())
        if dates:
            filter_cutoff_date = min(dates)
            
    trades = []
    strategy_returns_list = []
    backtest_errors = []
    
    # Iterate through periods
    for row in periods.itertuples(index=False):
        start, end, regime_code = row.Start, row.End, row.Regime
        regime_label = regime_labels_dict.get(regime_code, str(regime_code))
        
        strategy_config = None
        
        if walk_forward:
            # WALK-FORWARD LOGIC: Determine strategy based on history < start
            
            # Filter history: Data for this regime BEFORE 'start'
            # merged_returns contains ALL returns with Regime column (Code)
            history = merged_returns[
                (merged_returns['Regime'] == regime_code) & 
                (merged_returns['DateTime'] < start)
            ]
            
            # Check sufficiency (e.g. min 12 months of regime history)
            if len(history) < 12:
                # backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')}): Not enough history ({len(history)} months).")
                # Silent skip or specific error? Silent skip avoids clutter for early years.
                continue
            
            returns_slice = history[eligible_assets]
            
            if is_portfolio_mode:
                weights = optimize_max_sharpe(returns_slice)
                strategy_config = dict(zip(eligible_assets, weights))
            else:
                # Single Asset Selection on the fly
                # Calculate metrics for all assets in history
                means = returns_slice.mean() * 12
                stds = returns_slice.std() * np.sqrt(12)
                
                # Handle zero volatility
                stds = stds.replace(0, np.inf)
                sharpes = (means - 0.02) / stds
                
                if 'Return' in optimization_metric:
                    best_asset = means.idxmax()
                else:
                    best_asset = sharpes.idxmax()
                
                strategy_config = best_asset
                
        else:
            # IN-SAMPLE LOGIC: Use pre-calculated strategy
            strategy_config = regime_code_to_strategy.get(regime_code)

        if not strategy_config:
            continue
            
        if is_portfolio_mode:
            # strategy_config is a dict of weights {asset: weight}
            current_weights = strategy_config
            required_assets = [a for a, w in current_weights.items() if w > 0]
            
            # Get Asset Data for this period
            # We need data for ALL assets in the portfolio
            df_a = asset_ts_data[['DateTime'] + required_assets].dropna()
            
            if df_a.empty:
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): No common data for portfolio {required_assets}")
                continue
            
            first_date = df_a['DateTime'].min()
            
            if end < first_date:
                # Identify which asset is causing the delay
                late_assets = []
                for asset in required_assets:
                    a_date = asset_ts_data.loc[asset_ts_data[asset].notna(), 'DateTime'].min()
                    if a_date > end:
                        late_assets.append(f"{asset} (starts {a_date.strftime('%Y-%m-%d')})")
                
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): Portfolio data starts {first_date.strftime('%Y-%m-%d')}. Missing: {', '.join(late_assets)}")
                continue
                
            start_eff = max(start, first_date)
            
            seg = df_a[(df_a['DateTime'] >= start_eff) & (df_a['DateTime'] <= end)].copy()
            if seg.empty: 
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): No valid data in period")
                continue
            
            # Calculate Portfolio Returns for this segment
            seg = seg.set_index('DateTime')
            seg_returns = seg.pct_change().dropna()
            
            if seg_returns.empty:
                 # Might happen if only 1 data point
                 continue
            
            # Apply weights
            # returns is DataFrame (T x N), weights is Dict (N)
            # We need to align weights to columns
            w_vector = [current_weights[col] for col in seg_returns.columns]
            
            # Portfolio Return = dot product of returns and weights
            port_returns = seg_returns.dot(w_vector)
            
            # Metrics for Trade Log
            # For hybrid, "Asset" column will say "Portfolio"
            # We define Period Return as Cumulative Return of the portfolio over the period
            
            cum_port = (1 + port_returns).cumprod()
            ret = cum_port.iloc[-1] - 1
            
            vol = port_returns.std() * np.sqrt(12)
            
            dd = cum_port / cum_port.cummax() - 1
            mdd = dd.min()
            
            sharpe = ret / vol if vol > 0 else 0
            
            trades.append({
                'Start Date': start_eff,
                'End Date': end,
                'Asset': 'Optimized Portfolio',
                'Regime': regime_label,
                'Period Return': ret,
                'Volatility': vol,
                'Max Drawdown': mdd,
                'Sharpe Ratio': sharpe
            })
            
            strategy_returns_list.append(port_returns)
            
        else:
            # Single Asset Logic
            asset = strategy_config
            
            df_a = asset_ts_data[['DateTime', asset]].dropna()
            if df_a.empty:
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): No data for {asset}")
                continue
                
            first_date = df_a['DateTime'].min()
            
            if end < first_date:
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): {asset} starts {first_date.strftime('%Y-%m-%d')}")
                continue
                
            start_eff = max(start, first_date)
            
            # We need the segment to include the start date (for P0) and end date (for P1)
            seg = df_a[(df_a['DateTime'] >= start_eff) & (df_a['DateTime'] <= end)].copy()
            
            if seg.empty:
                backtest_errors.append(f"Regime {regime_label} ({start.strftime('%Y-%m-%d')} - {end.strftime('%Y-%m-%d')}): No data for {asset} in period")
                continue
                
            # Calculate Trade Metrics
            p0 = seg[asset].iloc[0]
            p1 = seg[asset].iloc[-1]
            
            # Period Return
            ret = (p1 - p0) / p0 if p0 else 0
            
            # Returns for Volatility and Cumulative Series
            seg_returns = seg.set_index('DateTime')[asset].pct_change().dropna()
            
            vol = seg_returns.std() * np.sqrt(12) if not seg_returns.empty else 0
            
            cum = (1 + seg_returns).cumprod()
            dd = cum / cum.cummax() - 1
            mdd = dd.min() if not dd.empty else 0
            
            sharpe = ret / vol if vol > 0 else 0
            
            trades.append({
                'Start Date': start_eff,
                'End Date': end,
                'Asset': asset,
                'Regime': regime_label,
                'Period Return': ret,
                'Volatility': vol,
                'Max Drawdown': mdd,
                'Sharpe Ratio': sharpe
            })
            
            strategy_returns_list.append(seg_returns)
        
    trade_log_df = pd.DataFrame(trades)
    if not trade_log_df.empty or backtest_errors:
        if not trade_log_df.empty:
            trade_log_df = trade_log_df.sort_values('Start Date', ascending=False).reset_index(drop=True)
        
        # Filter out errors that occurred before the strategy could theoretically start
        # Priority 1: The date of the first actual successful trade.
        # Priority 2: The earliest asset availability date (fallback if no trades).
        cutoff_date = None
        
        if not trade_log_df.empty:
             cutoff_date = trade_log_df['Start Date'].min()
        elif filter_cutoff_date is not None:
             cutoff_date = filter_cutoff_date
        
        if cutoff_date is not None:
            # Parse error strings to extract dates and filter
            filtered_errors = []
            for err in backtest_errors:
                # Extract date range from error string: "Regime ... (YYYY-MM-DD - YYYF-MM-DD)..."
                try:
                    import re
                    match = re.search(r'\((\d{4}-\d{2}-\d{2}) -', err)
                    if match:
                        err_start_date = pd.to_datetime(match.group(1))
                        # Keep error only if it's on or after the cutoff date
                        if err_start_date >= cutoff_date:
                            filtered_errors.append(err)
                    else:
                        filtered_errors.append(err)
                except:
                    filtered_errors.append(err)
            backtest_errors = filtered_errors
        
    # 3. Construct Strategy Time Series
    if strategy_returns_list:
        full_strategy_returns = pd.concat(strategy_returns_list)
        # Handle duplicate indices if any (shouldn't be if periods are clean)
        full_strategy_returns = full_strategy_returns[~full_strategy_returns.index.duplicated(keep='first')]
        full_strategy_returns = full_strategy_returns.sort_index()
        
        # --- FIX: Fill gaps with 0 (Cash) ---
        # Ensure we have a continuous timeline between start and end of the backtest
        min_dt = full_strategy_returns.index.min()
        max_dt = full_strategy_returns.index.max()
        
        # Filter master timeline to the backtest range
        master_timeline = asset_ts_data[
            (asset_ts_data['DateTime'] >= min_dt) & 
            (asset_ts_data['DateTime'] <= max_dt)
        ]['DateTime'].sort_values().drop_duplicates()
        
        # Create DataFrame and reindex to master timeline
        strat_df = pd.DataFrame({'StrategyReturn': full_strategy_returns})
        strat_df = strat_df.reindex(master_timeline, fill_value=0.0)
        
        backtest_df = strat_df.copy()
        backtest_df['StrategyCumulative'] = (1 + backtest_df['StrategyReturn']).cumprod()
        backtest_df = backtest_df.reset_index().rename(columns={'index': 'DateTime'}) # DateTime is index name from reindex
        # If index name was DateTime, reset_index makes it a column 'DateTime'. 
        # However, reindex(series) sets the index name to the series name if available?
        # Let's be safe:
        if 'DateTime' not in backtest_df.columns:
             backtest_df = backtest_df.rename(columns={'index': 'DateTime'})
    else:
        backtest_df = pd.DataFrame()

    # 4. Calculate Overall Strategy Metrics
    # ... (rest is similar)
    total_return_cumulative = backtest_df['StrategyCumulative'].iloc[-1] - 1 if not backtest_df.empty else 0
    
    # Annualized Return
    if not backtest_df.empty:
        # n_months should be based on the time span, not just count of rows if there are gaps
        # But usually we use len(backtest_df) for monthly data
        n_months = len(backtest_df)
        ann_return = (1 + total_return_cumulative) ** (12 / n_months) - 1
        ann_vol = backtest_df['StrategyReturn'].std() * np.sqrt(12)
        sharpe = ann_return / ann_vol if ann_vol > 0 else 0
        
        cum_series = backtest_df['StrategyCumulative']
        dd_series = cum_series / cum_series.cummax() - 1
        max_dd = dd_series.min()
        
        # --- Benchmark: S&P 500 ---
        sp500_metrics = {}
        sp500_col = 'S&P 500'
        if sp500_col in asset_ts_data.columns:
             sp500_prices = asset_ts_data.set_index('DateTime')[sp500_col]
             sp500_returns = sp500_prices.pct_change()
             
             # Merge into backtest_df
             backtest_df = backtest_df.merge(sp500_returns.rename('SP500Return'), on='DateTime', how='left')
             
             # Calculate Cumulative
             # Rebase S&P 500 to start at 1.0 at the beginning of the strategy
             # We can just cumprod the returns that align with strategy returns
             
             # Filter S&P returns to match strategy dates
             # backtest_df already has the dates
             
             backtest_df['S&P 500'] = (1 + backtest_df['SP500Return']).cumprod()
             backtest_df['S&P 500'] = backtest_df['S&P 500'].fillna(1.0)
             
             # Calculate S&P 500 Metrics over the same period
             if not backtest_df.empty:
                 sp_cum_return = backtest_df['S&P 500'].iloc[-1] - 1
                 sp_ann_return = (1 + sp_cum_return) ** (12 / n_months) - 1
                 sp_ann_vol = backtest_df['SP500Return'].std() * np.sqrt(12)
                 sp_sharpe = sp_ann_return / sp_ann_vol if sp_ann_vol > 0 else 0
                 
                 sp_cum_series = backtest_df['S&P 500']
                 sp_dd_series = sp_cum_series / sp_cum_series.cummax() - 1
                 sp_max_dd = sp_dd_series.min()
                 
                 sp500_metrics = {
                     'Annualized Return': sp_ann_return,
                     'Annualized Volatility': sp_ann_vol,
                     'Sharpe Ratio': sp_sharpe,
                     'Max Drawdown': sp_max_dd
                 }
        else:
             backtest_df['S&P 500'] = np.nan

    else:
        ann_return = 0
        ann_vol = 0
        sharpe = 0
        max_dd = 0
        sp500_metrics = {}
        
    metrics = {
        'Annualized Return': ann_return,
        'Annualized Volatility': ann_vol,
        'Sharpe Ratio': sharpe,
        'Max Drawdown': max_dd
    }
    
    return {
        'metrics': metrics,
        'sp500_metrics': sp500_metrics,
        'trade_log': trade_log_df,
        'cumulative_return': backtest_df[['DateTime', 'StrategyCumulative', 'S&P 500']],
        'best_assets': best_assets_df,
        'errors': backtest_errors
    }
