from .backtesting import run_backtest


def main() -> None:
    sample_events = [
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 102.0},
        {"timestamp": 3, "price": 101.0},
    ]
    result = run_backtest(sample_events, initial_cash=1000.0)
    print(
        "strategy-py: backtest skeleton "
        f"final_cash={result.final_cash} trades={result.trades_executed} hash={result.result_hash}"
    )


if __name__ == "__main__":
    main()
