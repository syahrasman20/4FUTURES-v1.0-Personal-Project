import pandas as pd
import numpy as np

class PerformanceMetrics:
    """
    Calculates key performance indicators (KPIs) from a trade history DataFrame.
    """
    def __init__(self, trade_history_df):
        if not isinstance(trade_history_df, pd.DataFrame) or trade_history_df.empty:
            self.trades = pd.DataFrame(columns=['pnl'])
        else:
            self.trades = trade_history_df.copy()
            
        if 'pnl' not in self.trades.columns:
            raise ValueError("Trade history DataFrame must contain a 'pnl' column.")
        
        # Ensure pnl is numeric
        self.trades['pnl'] = pd.to_numeric(self.trades['pnl'], errors='coerce').fillna(0)

    def total_trades(self):
        """Calculates the total number of completed trades (exits)."""
        return len(self.trades[self.trades['type'] == 'EXIT'])

    def total_pnl(self):
        """Calculates the sum of Profit and Loss."""
        return self.trades['pnl'].sum()

    def win_rate(self):
        """Calculates the percentage of profitable trades."""
        exit_trades = self.trades[self.trades['type'] == 'EXIT']
        if exit_trades.empty:
            return 0.0
        winning_trades = exit_trades[exit_trades['pnl'] > 0]
        return len(winning_trades) / len(exit_trades)

    def profit_factor(self):
        """Calculates the ratio of gross profit to gross loss."""
        gross_profit = self.trades[self.trades['pnl'] > 0]['pnl'].sum()
        gross_loss = abs(self.trades[self.trades['pnl'] < 0]['pnl'].sum())
        if gross_loss == 0:
            return np.inf
        return gross_profit / gross_loss

    def sharpe_ratio(self, risk_free_rate=0.0):
        """
        Calculates the Sharpe Ratio of the trading strategy on a per-trade basis.
        """
        exit_trades = self.trades[self.trades['type'] == 'EXIT']
        if exit_trades.empty or exit_trades['pnl'].std() == 0:
            return 0.0
        
        excess_returns = exit_trades['pnl'] - risk_free_rate
        return excess_returns.mean() / excess_returns.std()

    def cumulative_pnl(self):
        """Calculates the cumulative PnL over time."""
        exit_trades = self.trades[self.trades['type'] == 'EXIT'].copy()
        if 'timestamp' in exit_trades.columns:
            exit_trades['timestamp'] = pd.to_datetime(exit_trades['timestamp'])
            exit_trades.sort_values('timestamp', inplace=True)
        
        exit_trades['cumulative_pnl'] = exit_trades['pnl'].cumsum()
        return exit_trades[['timestamp', 'cumulative_pnl']].set_index('timestamp')

    def max_drawdown(self):
        """Calculates the maximum drawdown from the peak PnL."""
        cum_pnl = self.trades['pnl'].cumsum()
        if cum_pnl.empty:
            return 0.0
        peak = cum_pnl.cummax()
        drawdown = (cum_pnl - peak)
        return drawdown.min()