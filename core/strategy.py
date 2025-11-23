import pandas as pd
import numpy as np
import streamlit as st
from core.constants import asset_colors, regime_bg_colors

def run_strategy_backtest(aggregated_metrics, sp_inflation_data, asset_ts_data, regime_labels_dict, optimization_metric='Annualized Return (Aggregated)'):
    """
    Runs a backtest for a strategy that invests in the best performing asset for each regime.
    Matches the logic of generate_trade_log_df for period definitions.
    """
    
    # 1. Identify Best Asset per Regime
    if aggregated_metrics.empty:
        return None
        
    # Filter out 'Unknown' regime if present
    metrics_df = aggregated_metrics[aggregated_metrics['Regime'] != 'Unknown'].copy()
    
    # Find asset with max metric for each regime
    best_assets = {}
    best_assets_info = []
    
    regimes = metrics_df['Regime'].unique()
    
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
    # periods['Regime'] are likely codes (1, 2, 3...) or labels depending on input
    # sp_inflation_data usually has codes.
    
    # Create a mapping from Code to Asset
    regime_code_to_asset = {}
    for code, label in regime_labels_dict.items():
        if label in best_assets:
            regime_code_to_asset[code] = best_assets[label]
            
    trades = []
    strategy_returns_list = []
    
    # Iterate through periods
    for row in periods.itertuples(index=False):
        start, end, regime_code = row.Start, row.End, row.Regime
        
        # Get Best Asset
        asset = regime_code_to_asset.get(regime_code)
        if not asset:
            continue
            
        # Get Asset Data for this period
        # Logic from generate_trade_log_df:
        # seg = df_a[(df_a['DateTime'] >= start_eff) & (df_a['DateTime'] <= end)]
        
        df_a = asset_ts_data[['DateTime', asset]].dropna()
        if df_a.empty:
            continue
            
        first_date = df_a['DateTime'].min()
        start_eff = max(start, first_date)
        
        # We need the segment to include the start date (for P0) and end date (for P1)
        seg = df_a[(df_a['DateTime'] >= start_eff) & (df_a['DateTime'] <= end)].copy()
        
        if seg.empty:
            continue
            
        # Calculate Trade Metrics
        p0 = seg[asset].iloc[0]
        p1 = seg[asset].iloc[-1]
        
        # Period Return
        ret = (p1 - p0) / p0 if p0 else 0
        
        # Returns for Volatility and Cumulative Series
        # pct_change gives return at T based on T-1.
        # The first row in seg is T_start. pct_change will be NaN.
        # The second row is T_start+1. pct_change is (P_start+1 - P_start)/P_start.
        # This is exactly what we want for the period (Start, End].
        seg_returns = seg.set_index('DateTime')[asset].pct_change().dropna()
        
        vol = seg_returns.std() * np.sqrt(12) if not seg_returns.empty else 0
        
        cum = (1 + seg_returns).cumprod()
        dd = cum / cum.cummax() - 1
        mdd = dd.min() if not dd.empty else 0
        
        sharpe = ret / vol if vol > 0 else 0
        
        regime_label = regime_labels_dict.get(regime_code, str(regime_code))
        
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
        
        # Collect returns for the continuous time series
        # We want to append these returns to the strategy series.
        # Note: If periods are contiguous (End_i == Start_i+1), 
        # seg_i includes End_i. seg_i+1 includes Start_i+1 (=End_i).
        # seg_returns_i has return at End_i.
        # seg_returns_i+1 has return at Start_i+1 + 1.
        # So we don't double count returns.
        # seg_returns index is DateTime.
        
        strategy_returns_list.append(seg_returns)
        
    trade_log_df = pd.DataFrame(trades)
    if not trade_log_df.empty:
        trade_log_df = trade_log_df.sort_values('Start Date', ascending=False).reset_index(drop=True)
        
    # 3. Construct Strategy Time Series
    if strategy_returns_list:
        full_strategy_returns = pd.concat(strategy_returns_list)
        # Handle duplicate indices if any (shouldn't be if periods are clean)
        full_strategy_returns = full_strategy_returns[~full_strategy_returns.index.duplicated(keep='first')]
        full_strategy_returns = full_strategy_returns.sort_index()
        
        backtest_df = pd.DataFrame({'StrategyReturn': full_strategy_returns})
        backtest_df['StrategyCumulative'] = (1 + backtest_df['StrategyReturn']).cumprod()
        backtest_df = backtest_df.reset_index().rename(columns={'index': 'DateTime'})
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
        'best_assets': best_assets_df
    }
