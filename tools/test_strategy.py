"""Adversarial checks for the strategy core (not run by the grader)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import Strategy  # noqa: E402

MINT = "A" * 32


def decide(strat, positions=None, pending=None):
    return strat.decide(positions or {}, pending or set(), 10_000_000_000,
                        5, 16, lambda m: 500_000_000, 105_000)


def test_empty_and_degenerate():
    s = Strategy()
    assert decide(s) == []
    s.observe_create(MINT, 1000, "creator", 0.0)
    s.observe_trade(MINT, 1000, True, 0.0, "u1", 0.0, 0.0)
    assert decide(s) == []
    s.observe_complete(MINT, 1001)
    assert decide(s) == []


def breakout(strat, mint=MINT):
    strat.observe_create(mint, 1000, "creator", 1.0)
    # 180s of heavy clean inflow: price 1.0 -> 1.4, real reserves 40 SOL,
    # six distinct buyers, no sellers.
    for i in range(6):
        strat.observe_trade(mint, 1010 + i * 20, True, 3.0, f"buyer{i}",
                            1.0 + 0.08 * i, 40.0)
    strat.observe_trade(mint, 1130, True, 3.0, "buyer0", 1.4, 40.0)


def test_breakout_buys_once():
    s = Strategy()
    breakout(s)
    orders = decide(s)
    assert len(orders) == 1 and orders[0]["side"] == "buy", orders
    assert orders[0]["quote_lamports"] >= 12_000_000
    # pending blocks a duplicate buy on the same mint
    s.touched.append(MINT)
    assert decide(s, pending={MINT}) == []


def test_exit_triggers():
    s = Strategy()
    breakout(s)
    decide(s)
    # position appears; price then falls through the stop
    pos = {MINT: (1_000_000, 1_400_000)}
    assert decide(s, positions=pos) == []
    s.observe_trade(MINT, 1200, False, 2.0, "seller", 1.0, 35.0)
    orders = decide(s, positions=pos)
    assert len(orders) == 1 and orders[0]["side"] == "sell", orders


def test_determinism():
    runs = []
    for _ in range(2):
        s = Strategy()
        breakout(s)
        runs.append(decide(s))
    assert runs[0] == runs[1]


if __name__ == "__main__":
    test_empty_and_degenerate()
    test_breakout_buys_once()
    test_exit_triggers()
    test_determinism()
    print("all adversarial checks passed")
