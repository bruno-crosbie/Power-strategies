"""The original rule: fade extreme, uncertain D-1 wind forecasts in the day-ahead auction."""
import pandas as pd

from backtest import baseline_positions

NAME = "baseline_fade"
THESIS = "Day-ahead over-prices extreme wind forecasts when the weather models disagree. The forecast is faded and the position closed intraday."


def positions(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"position": baseline_positions(df), "entry": df.da, "exit": df.mid}, index=df.index)
