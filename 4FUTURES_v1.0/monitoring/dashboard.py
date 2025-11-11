import sys
from pathlib import Path
import streamlit as st
import pandas as pd
import time
from datetime import datetime, timezone

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from monitoring.metrics_calculator import PerformanceMetrics
from connectors.okx_futures import OKXFuturesConnector
from utils.config_loader import config
from utils.heartbeat import check_heartbeat

st.set_page_config(layout="wide", page_title="4FUTURES Bot Dashboard")

# --- Data Loading and Caching ---

@st.cache_data(ttl=30)
def get_live_data(_connector):
    """Fetches live data like balance and open positions."""
    total_value = _connector.get_total_account_value_usd()
    positions_data = _connector.get_open_positions()
    return total_value, positions_data

@st.cache_data(ttl=30)
def load_trade_history():
    """Loads the trade history from the CSV file."""
    history_file = project_root / 'data' / 'trade_history.csv'
    if history_file.exists():
        try:
            return pd.read_csv(history_file)
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    return pd.DataFrame()

@st.cache_data(ttl=30)
def load_equity_history():
    """Loads the equity history from the CSV file."""
    equity_file = project_root / 'data' / 'equity_history.csv'
    if equity_file.exists():
        try:
            df = pd.read_csv(equity_file)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            return df
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    return pd.DataFrame()

# --- UI Components ---

def display_bot_status():
    """Checks the heartbeat file and displays the bot's running status."""
    is_running, last_heartbeat = check_heartbeat()
    
    if is_running:
        st.sidebar.success("🟢 Bot Status: Running")
        st.sidebar.caption(f"Last heartbeat: {last_heartbeat.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    else:
        st.sidebar.error("🔴 Bot Status: Not Running / Stalled")
        if last_heartbeat:
            st.sidebar.caption(f"Last seen: {last_heartbeat.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        else:
            st.sidebar.caption("No heartbeat file found.")

def display_equity_curve(equity_history):
    """Displays the account equity over time."""
    st.subheader("Equity Curve (USDT)")
    if not equity_history.empty:
        st.line_chart(equity_history['total_equity_usd'])
    else:
        st.info("No equity history available yet.")

def display_live_data(total_value, positions_data):
    """Displays live account equity and open positions."""
    st.header("🔴 Live Status")
    
    col1, col2 = st.columns(2)

    with col1:
        st.metric("Estimated Total Value (USDT)", f"${total_value:,.2f}" if total_value is not None else "$0.00")

    with col2:
        open_positions = [pos for pos in positions_data.get('data', []) if float(pos.get('pos', 0)) != 0]
        st.metric("Open Positions", len(open_positions))

    if open_positions:
        st.subheader("Current Open Positions")
        pos_df = pd.DataFrame(open_positions)
        display_df = pos_df[['instId', 'posSide', 'pos', 'avgPx', 'upl', 'lever']]
        display_df.columns = ['Instrument', 'Side', 'Size', 'Entry Price', 'Unrealized PnL', 'Leverage']
        st.dataframe(display_df, use_container_width=True)

def display_performance_metrics(trade_history):
    """Calculates and displays historical performance metrics."""
    st.header("📊 Historical Performance")
    
    if trade_history.empty:
        st.info("No trade history available to calculate performance metrics.")
        return

    metrics = PerformanceMetrics(trade_history)
    
    cols = st.columns(4)
    cols[0].metric("Total Trades", f"{metrics.total_trades()}")
    cols[1].metric("Win Rate", f"{metrics.win_rate():.2%}")
    cols[2].metric("Profit Factor", f"{metrics.profit_factor():.2f}")
    cols[3].metric("Sharpe Ratio", f"{metrics.sharpe_ratio():.2f}")

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Total Net PnL (USDT)", f"${metrics.total_pnl():,.2f}")
        st.metric("Max Drawdown (USDT)", f"${metrics.max_drawdown():,.2f}")
    
    with col2:
        exit_trades = trade_history[trade_history['type'] == 'EXIT']
        if not exit_trades.empty:
            st.subheader("PnL Distribution")
            pnl_values = exit_trades['pnl'].dropna()
            st.bar_chart(pnl_values)

    st.subheader("Cumulative PnL Over Time")
    cum_pnl_chart = metrics.cumulative_pnl()
    if not cum_pnl_chart.empty:
        st.line_chart(cum_pnl_chart)

def main():
    st.title("📈 4FUTURES AI Trading Bot Dashboard")
    display_bot_status()

    try:
        connector = OKXFuturesConnector()
    except Exception as e:
        st.error(f"Failed to initialize OKX Connector. Error: {e}")
        return

    total_value, positions_data = get_live_data(connector)
    trade_history = load_trade_history()
    equity_history = load_equity_history()

    display_live_data(total_value, positions_data)
    
    if not equity_history.empty:
        display_equity_curve(equity_history)
        
    display_performance_metrics(trade_history)

    with st.expander("📜 View Full Trade History"):
        st.dataframe(trade_history, use_container_width=True)

    time.sleep(30)
    st.rerun()

if __name__ == '__main__':
    main()