"""Walk-forward simulator over the kit dev dataset (not run by the grader).

Approximates the harness: 10 SOL capital, max 5 open positions, order cap
1% of real reserves, 2-slot latency, 125bps protocol+creator fee each way
plus 0.000105 SOL tx fee per order, bonding-curve price impact from the
virtual reserves, positions flattened at the window end (or on curve
completion). Our own trades do not move the historical flow. This is a
selection tool, not the official grade: choose parameters by median and
worst 6h window, never by the best window.

Usage: python3 tools/sim.py <kit_dir> [params_json]
"""
import gzip
import glob
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import Strategy, LAMPORTS  # noqa: E402

FEE = 0.0125
TX = 105_000


def load_events(kit):
    import pickle
    cache = "/tmp/makefun-dev-events.pkl"
    if os.path.exists(cache):
        return pickle.load(open(cache, "rb"))
    ev = []
    for f in sorted(glob.glob(os.path.join(kit, "dataset/events/*.ndjson.gz"))):
        for line in gzip.open(f, "rt"):
            ev.append(json.loads(line))
    ev.sort(key=lambda e: (e["slot"], e.get("chain_seq", 0)))
    import pickle
    pickle.dump(ev, open(cache, "wb"))
    return ev


def run_window(ev, t_lo, t_hi, params=None, fee_mult=1.0):
    strat = Strategy(params)
    cash = 10 * LAMPORTS
    positions = {}          # mint -> [tokens, cost]
    pending = []            # (exec_slot, order, decision_price)
    curves = {}             # mint -> (vq, vt, real)
    fills = 0
    fees_paid = 0
    turnover = 0
    round_trips = {}        # mint -> max buy lamports completed
    buy_sizes = {}
    equity_peak = cash
    max_dd = 0.0
    rejected = 0
    closed = []
    open_info = {}

    def equity():
        total = cash
        for mint, (tokens, _cost) in positions.items():
            vq, vt, _real = curves.get(mint, (0, 1, 0))
            if vt:
                gross = vq * tokens / (vt + tokens)
                total += gross * (1 - FEE * fee_mult) - TX
        return total

    def execute(order):
        nonlocal cash, fills, fees_paid, turnover, rejected
        mint = order["mint"]
        vq, vt, real = curves.get(mint, (0, 0, 0))
        cash -= TX
        fees_paid += TX
        if order["side"] == "buy":
            gross = order["quote_lamports"]
            if vt == 0 or gross > real * 0.01 * 1.02 or cash < gross \
                    or (mint not in positions and len(positions) >= 5):
                rejected += 1
                return
            net_in = gross * (1 - FEE * fee_mult)
            tokens = vt * net_in / (vq + net_in)
            cash -= gross
            fees_paid += gross * FEE * fee_mult
            turnover += gross
            fills += 1
            buy_sizes[mint] = max(buy_sizes.get(mint, 0), gross)
            if mint in positions:
                positions[mint][0] += tokens
                positions[mint][1] += gross + TX
            else:
                positions[mint] = [tokens, gross + TX]
                open_info[mint] = (gross, vq / vt if vt else 0)
        else:
            if mint not in positions or vt == 0:
                rejected += 1
                return
            tokens, _cost = positions.pop(mint)
            gross_out = vq * tokens / (vt + tokens)
            net_out = gross_out * (1 - FEE * fee_mult)
            cash += net_out
            fees_paid += gross_out * FEE * fee_mult
            turnover += gross_out
            fills += 1
            if buy_sizes.get(mint, 0) >= 10_000_000:
                round_trips[mint] = buy_sizes[mint]
            if mint in open_info:
                g0, p0 = open_info.pop(mint)
                closed.append((mint, g0, net_out - TX, p0, vq / vt if vt else 0))

    i = 0
    n = len(ev)
    while i < n:
        slot = ev[i]["slot"]
        batch = []
        while i < n and ev[i]["slot"] == slot:
            batch.append(ev[i])
            i += 1
        ts = batch[0]["block_time"]
        if ts < t_lo:
            # still observe pre-window flow for coins created before? No:
            # final window starts cold, so skip entirely.
            continue
        if ts >= t_hi:
            break
        # execute due orders on reserves known before this batch
        due = [(o, dp) for s, o, dp in pending if s <= slot]
        pending = [(s, o, dp) for s, o, dp in pending if s > slot]
        for o, dp in due:
            # slippage guard: price moved too far since the decision
            vq, vt, _r = curves.get(o["mint"], (0, 0, 0))
            if dp and vt:
                moved = (vq / vt) / dp - 1.0
                bps = o.get("max_slippage_bps", 10000) / 10000.0
                if (o["side"] == "buy" and moved > bps) or \
                        (o["side"] == "sell" and moved < -bps):
                    cash -= TX
                    rejected += 1
                    continue
            execute(o)
        for e in batch:
            mint = e["mint"]
            ets = int(e.get("timestamp") or ts)
            if e["event"] == "CreateEvent":
                vt = int(e["virtual_token_reserves"])
                vq = int(e["virtual_quote_reserves"])
                curves[mint] = (vq, vt, 0)
                strat.observe_create(mint, ets, e.get("creator"),
                                     vq / vt if vt else 0.0)
            elif e["event"] == "TradeEvent":
                vt = int(e["virtual_token_reserves"])
                vq = int(e["virtual_quote_reserves"])
                real = int(e["real_quote_reserves"])
                curves[mint] = (vq, vt, real)
                strat.observe_trade(mint, ets, bool(e["is_buy"]),
                                    int(e["sol_amount"]) / LAMPORTS,
                                    e.get("user"), vq / vt if vt else 0.0,
                                    real / LAMPORTS)
            else:
                strat.observe_complete(mint, ets)
                if mint in positions:  # harness closes on completion
                    execute({"side": "sell", "mint": mint})
        pos = {m: (v[0], v[1]) for m, v in positions.items()}
        pend = {o["mint"] for _s, o, _dp in pending}
        free = cash - sum(o.get("quote_lamports", 0) + TX for _s, o, _dp in pending)
        orders = strat.decide(pos, pend, free, 5, 16,
                              lambda m: int(curves.get(m, (0, 0, 0))[2] * 0.01),
                              TX)
        for o in orders:
            coin = strat.coins.get(o["mint"])
            pending.append((slot + 2, o, coin.price if coin else 0.0))
        if i % 2000 < len(batch):
            eq = equity()
            equity_peak = max(equity_peak, eq)
            if equity_peak > 0:
                max_dd = max(max_dd, 1 - eq / equity_peak)
    # flatten
    for _s, o, _dp in pending:
        if o["side"] == "sell":
            execute(o)
    for mint in list(positions):
        execute({"side": "sell", "mint": mint})
    pnl = (cash - 10 * LAMPORTS) / LAMPORTS
    return {
        "pnl_sol": round(pnl, 4),
        "fills": fills,
        "coins": len(round_trips),
        "max_dd": round(max_dd, 4),
        "turnover_sol": round(turnover / LAMPORTS, 2),
        "fees_sol": round(fees_paid / LAMPORTS, 4),
        "rejected": rejected,
        "bar": len(round_trips) >= 20 and max_dd <= 0.5,
        "_closed": closed,
    }


def main():
    kit = sys.argv[1]
    params = json.loads(sys.argv[2]) if len(sys.argv) > 2 else None
    ev = load_events(kit)
    t0 = min(e["block_time"] for e in ev)
    windows = []
    for q in range(4):
        r = run_window(ev, t0 + q * 21600, t0 + (q + 1) * 21600, params)
        r["window"] = f"6h-q{q + 1}"
        windows.append(r)
        cl = r.pop("_closed")
        if cl:
            rets = [(net - g) / g for _m, g, net, _p0, _p1 in cl]
            print(r, "trade_ret mean", round(sum(rets) / len(rets), 3),
                  "med", round(sorted(rets)[len(rets) // 2], 3),
                  "win", round(sum(x > 0 for x in rets) / len(rets), 2),
                  "avg_stake", round(sum(g for _m, g, _n, _a, _b in cl) / len(cl) / 1e9, 3))
        else:
            print(r)
    full = run_window(ev, t0, t0 + 86400, params)
    full["window"] = "24h-full"
    full.pop("_closed", None)
    print(full)
    pnls = [w["pnl_sol"] for w in windows]
    print(json.dumps({
        "median_6h": round(statistics.median(pnls), 4),
        "worst_6h": min(pnls), "best_6h": max(pnls),
        "mean_6h": round(statistics.mean(pnls), 4),
        "windows_profit": sum(1 for x in pnls if x > 0),
        "windows_bar": sum(1 for w in windows if w["bar"]),
        "buy_and_hold_cash": 0.0,
    }))


if __name__ == "__main__":
    main()
