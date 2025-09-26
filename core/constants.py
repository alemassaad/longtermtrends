# Color maps for assets and regimes
asset_colors = {
    #asset classes tab
    'S&P 500': '#1f77b4',
    'Gold': 'gold',
    'Bonds': 'black',
    #regime calculation tab
    'Inflation Rate': '#e15759',
    'S&P 500 MA': '#1f77b4',
    'Inflation Rate MA': '#b22222',
    #large-cap / small-cap tab
    'MSCI USA Large Cap': '#1f77b4',
    'MSCI USA Mid Cap': '#ff7f0e',
    'MSCI USA Small Cap': '#2ca02c',
    'MSCI USA Micro Cap': '#17becf',
    #cyclical / defensive sectors tab
    'MSCI USA Cyclical Sectors': '#e15759',
    'MSCI USA Defensive Sectors': '#59a14f',
    # US Sector ETFs
    'US Communication Services': '#7B68EE',
    'US Basic Materials': '#CD853F',
    'US Energy': '#556B2F',
    'US Financial': '#4682B4',
    'US Industrial': '#708090',
    'US Technology': '#8A2BE2',
    'US Consumer Discretionary': '#FF4500',
    'US Consumer Staples': '#228B22',
    'US Utilities': '#20B2AA',
    'US Health Care': '#B22222',
    'US Real Estate': '#DAA520',
    # MSCI World Factor Strategies
    'MSCI World Momentum': '#1b9e77',
    'MSCI World Growth': '#d95f02',
    'MSCI World Quality': '#7570b3',
    'MSCI World Governance Quality': '#e7298a',
    'MSCI World Dividend Masters': '#66a61e',
    'MSCI World High Dividend Yield': '#e6ab02',
    'MSCI World Buyback Yield': '#a6761d',
    'MSCI World Total Shareholder Yield': '#666666',
    'MSCI World Small Cap': '#1f78b4',
    'MSCI World Equal Weighted': '#b2df8a',
    'MSCI World Enhanced Value': '#fb9a99',
    'MSCI World Prime Value': '#fdbf6f',
    'MSCI World Minimum Volatility (USD)': '#cab2d6',
    'MSCI World Risk Weighted': '#6a3d9a',
    # Add All-Weather Portfolio asset colors
    'SPDR S&P 500 ETF (SPY)': '#1f77b4',
    'Vanguard Total World Stock Index Fund ETF Shares (VT)': '#2ca02c',
    'iShares 20+ Year Treasury Bond ETF (TLT)': '#000000',
    'iShares 7-10 Year Treasury Bond ETF (IEF)': '#7f7f7f',
    'iShares TIPS Bond ETF (TIP)': '#d62728',
    'Invesco DB Commodity Index Tracking Fund (DBC)': '#ff7f0e',
    'SPDR Gold Shares (GLD)': 'gold'
}

REGIME_BG_ALPHA = 0.13  # Use the same alpha for all charts and tables

_regime_rgba_tpl = lambda alpha: {
    1: f'rgba(255, 0, 0, {alpha})',     # Reflation - Red
    2: f'rgba(0, 255, 0, {alpha})',     # Goldilocks - Green
    3: f'rgba(255, 255, 0, {alpha})',   # Stagflation - Yellow
    4: f'rgba(0, 128, 255, {alpha})',   # Deflation - Blue
    'Unknown': 'rgba(220, 220, 220, 0.5)'
}

regime_bg_colors = _regime_rgba_tpl(REGIME_BG_ALPHA)
regime_legend_colors = _regime_rgba_tpl(REGIME_BG_ALPHA)

regime_labels_dict = {
    1: '🎈 Reflation: Rising growth, rising inflation',
    2: '👧🏼 Goldilocks: Rising growth, falling inflation',
    3: '✋ Stagflation: Falling growth, rising inflation',
    4: '💨 Deflation: Falling growth, falling inflation',
    'Unknown': 'Unknown'
}

asset_list_tab2 = ['S&P 500', 'Bonds', 'Gold']
asset_list_tab3 = [
    'MSCI USA Large Cap',
    'MSCI USA Mid Cap',
    'MSCI USA Small Cap',
    'MSCI USA Micro Cap'
]

asset_list_tab4 = [
    'MSCI USA Cyclical Sectors',
    'MSCI USA Defensive Sectors'
]

asset_list_tab5 = [
    'US Technology',
    'US Energy',
    'US Financials',  # Display as "Financials" in UI if needed
    'US Industrials',  # Display as "Industrials" in UI if needed
    'US Utilities',
    'US Health Care',
    'US Consumer Discretionary',
    'US Consumer Staples',
    'US Basic Materials',
    'US Communication Services',
    'US Real Estate'
]

asset_list_tab6 = [
    'MSCI World Minimum Volatility (USD)',
    'MSCI World Momentum',
    'MSCI World Quality',
    'MSCI World High Dividend Yield',
    'MSCI World Growth',
    'MSCI World Value',
    'MSCI World Small Cap'
]

asset_list_tab7 = [
    'SPDR S&P 500 ETF (SPY)',
    'iShares 20+ Year Treasury Bond ETF (TLT)',
    'iShares 7-10 Year Treasury Bond ETF (IEF)',
    'iShares TIPS Bond ETF (TIP)',
    'SPDR Gold Shares (GLD)',
    'Invesco DB Commodity Index Tracking Fund (DBC)',
    'Vanguard Total World Stock Index Fund ETF Shares (VT)'
]

regime_definitions = [
    {
        'Regime': 1,
        'S&P 500 Lower': 0,
        'S&P 500 Upper': float('inf'),
        'Inflation Lower': 0,
        'Inflation Upper': float('inf'),
        'Label': 'Rising Growth & Rising Inflation'
    },
    {
        'Regime': 2,
        'S&P 500 Lower': 0,
        'S&P 500 Upper': float('inf'),
        'Inflation Lower': float('-inf'),
        'Inflation Upper': 0,
        'Label': 'Rising Growth & Falling Inflation'
    },
    {
        'Regime': 3,
        'S&P 500 Lower': float('-inf'),
        'S&P 500 Upper': 0,
        'Inflation Lower': 0,
        'Inflation Upper': float('inf'),
        'Label': 'Falling Growth & Rising Inflation'
    },
    {
        'Regime': 4,
        'S&P 500 Lower': float('-inf'),
        'S&P 500 Upper': 0,
        'Inflation Lower': float('-inf'),
        'Inflation Upper': 0,
        'Label': 'Falling Growth & Falling Inflation'
    }
]
