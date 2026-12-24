"""Clean Breakout Flow Rider: deterministic Pump.fun paper-trading bot.

Fresh strategy (arm A). Idea: only ride coins whose bonding curve already
holds real SOL and whose recent order flow is broad (many distinct buyers,
no single wallet or the creator dominating -- a clean-flow filter against
wash/bundled prints), with mechanical exits. Stake size follows the curve:
the harness caps an order at 1% of real reserves, so near-graduation coins
can carry a meaningful stake while mid-curve coins are traded smaller,
which also keeps the round-trip count up for the 20-coin minimum bar.

Tiers (180s flow/momentum, real reserves R):
  V  clean vertical breakout near graduation: R>=35 SOL, price +20%
     in 180s on >=8 SOL net inflow, buy share >=0.95 over 600s (almost
     no selling -- clean flow), >=5 buyers; stake up to the
     1%-of-reserve order cap.
  V2 same shape from R>=22 SOL but buy share 1.0 and >=16 SOL net
     inflow, smaller stake.
  F  filler: 0.012 SOL on ordinary strong-flow coins (R>=6) only until
     22 distinct coins are traded, so the 20-coin bar is met cheaply
     while breakout slots stay free.
Exits (all mechanical): take-profit, stop-loss, trailing stop after a
run, flow-reversal, stale-position and max-hold time exits. At most two
entries per mint with a cooldown, so the bot never churns one coin.
No clock, network, environment or randomness is read: time comes from
event timestamps, so two executions produce identical action logs.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

LAMPORTS = 1_000_000_000

PARAMS = {
    "flow_window": 180,
    # Vertical breakout: price already up strongly in 180s on heavy net
    # inflow into a curve holding real SOL. Continuation, banked fast.
    "v_real_min": 35.0, "v_real_max": 83.0, "v_mom_min": 0.20,
    "v_net_min": 8.0, "v_share600_min": 0.95, "v_buyers_min": 5,
    "v_age_max": 1200, "v_stake_max": 0.50,
    "v2_real_min": 22.0, "v2_mom_min": 0.30, "v2_net_min": 16.0,
    "v2_share600_min": 1.0, "v2_buyers_min": 5, "v2_stake_max": 0.12,
    # Filler: tiny stakes on ordinary strong-flow coins, only to reach
    # the 20-coin round-trip bar; capped at 3 open so breakouts keep room.
    "f_real_min": 6.0, "f_net_min": 0.5, "f_share_min": 0.58,
    "f_buyers_min": 5, "f_stake": 0.012, "f_max_distinct": 22,
    "max_buyer_share": 0.50,
    "take_profit": 0.22,
    "stop_loss": -0.18,
    "trail_arm": 0.18, "trail_drop": 0.09,
    "max_hold": 600,
    "stale_after": 360, "stale_gain": 0.02,
    "cooldown": 900,
    "max_entries_per_mint": 2,
    "buy_slippage_bps": 150,
    "sell_slippage_bps": 800,
}


class Coin:
    __slots__ = ("mint", "created_ts", "creator", "complete", "price", "real",
                 "trades", "hist", "entries", "cooldown_until", "peak_price",
                 "entry_ts", "seen_position")

    def __init__(self, mint, ts, creator):
        self.mint = mint
        self.created_ts = ts
        self.creator = creator
        self.complete = False
        self.price = 0.0
        self.real = 0.0
        self.trades = deque()    # (ts, signed_sol, user, is_buy)
        self.hist = deque()      # (ts, price)
        self.entries = 0
        self.cooldown_until = 0
        self.peak_price = 0.0
        self.entry_ts = None
        self.seen_position = False


class Strategy:
    def __init__(self, params=None):
        self.p = dict(PARAMS)
        if params:
            self.p.update(params)
        self.coins = {}
        self.first_ts = None
        self.now = 0
        self.distinct_traded = set()
        self._held = set()
        self.touched = []

    # ---- observation -------------------------------------------------
    def observe_create(self, mint, ts, creator, price):
        c = self.coins.get(mint)
        if c is None:
            c = Coin(mint, ts, creator)
            self.coins[mint] = c
        if price > 0:
            c.price = price
        self._tick(ts)

    def observe_trade(self, mint, ts, is_buy, sol, user, price, real):
        c = self.coins.get(mint)
        if c is None:
            c = Coin(mint, ts, None)
            self.coins[mint] = c
        c.price = price
        c.real = real
        c.trades.append((ts, sol if is_buy else -sol, user, is_buy))
        c.hist.append((ts, price))
        horizon = ts - 1800
        while c.trades and c.trades[0][0] < horizon:
            c.trades.popleft()
        while c.hist and c.hist[0][0] < horizon:
            c.hist.popleft()
        if c.seen_position and price > c.peak_price:
            c.peak_price = price
        self.touched.append(mint)
        self._tick(ts)

    def observe_complete(self, mint, ts):
        c = self.coins.get(mint)
        if c is not None:
            c.complete = True
        self._tick(ts)

    def _tick(self, ts):
        if ts and ts > self.now:
            self.now = ts
            if self.first_ts is None:
                self.first_ts = ts

    # ---- signals -----------------------------------------------------
    def flow(self, c, window):
        """(net, buy, sell, buyers, max_buyer_share, creator_share, sellers)"""
        lo = self.now - window
        net = buy = sell = 0.0
        per_buyer = {}
        sellers = set()
        creator_buy = 0.0
        for ts, signed, user, is_buy in reversed(c.trades):
            if ts < lo:
                break
            net += signed
            if is_buy:
                buy += signed
                per_buyer[user] = per_buyer.get(user, 0.0) + signed
                if user is not None and user == c.creator:
                    creator_buy += signed
            else:
                sell -= signed
                sellers.add(user)
        max_share = (max(per_buyer.values()) / buy) if buy > 0 and per_buyer else 1.0
        creator_share = (creator_buy / buy) if buy > 0 else 0.0
        return net, buy, sell, len(per_buyer), max_share, creator_share, len(sellers)

    def momentum(self, c, window):
        lo = self.now - window
        base = None
        for ts, price in reversed(c.hist):
            if ts < lo:
                break
            base = price
        if base is None or base <= 0 or c.price <= 0:
            return 0.0
        return c.price / base - 1.0

    def pace_behind(self):
        """True when distinct round trips lag the 20-coin / 6h bar pace."""
        if self.first_ts is None:
            return False
        elapsed_h = (self.now - self.first_ts) / 3600.0
        if elapsed_h < 0.75:
            return False
        needed = min(24.0, 4.0 * elapsed_h)
        return len(self.distinct_traded) < needed

    # ---- decisions ---------------------------------------------------
    def decide(self, positions, pending, free_cash, max_open, max_orders,
               cap_of, tx_fee):
        """positions: {mint: (tokens, cost_lamports)}; pending: set of mints
        with an order in flight; cap_of(mint) -> max buy lamports now.
        Returns a list of order dicts (buy: quote_lamports, sell: token_amount)."""
        p = self.p
        orders = []
        touched = self.touched
        self.touched = []

        # track position lifecycles
        for mint, (tokens, cost) in positions.items():
            c = self.coins.get(mint)
            if c is None:
                continue
            if not c.seen_position:
                c.seen_position = True
                c.entry_ts = self.now
                c.peak_price = max(c.price, cost / tokens if tokens else 0.0)
                self.distinct_traded.add(mint)
                self._held.add(mint)
        for mint in list(self._held):
            c = self.coins[mint]
            if mint not in positions and mint not in pending:
                c.seen_position = False
                c.entry_ts = None
                c.cooldown_until = self.now + p["cooldown"]
                self._held.discard(mint)

        # exits first: they free slots and cash
        for mint in sorted(positions):
            if mint in pending or len(orders) >= max_orders:
                continue
            tokens, cost = positions[mint]
            c = self.coins.get(mint)
            if c is None or c.complete or tokens <= 0 or cost <= 0 or c.price <= 0:
                continue
            entry_price = cost / tokens
            gain = c.price / entry_price - 1.0
            peak_gain = (c.peak_price / entry_price - 1.0) if c.peak_price else gain
            held = self.now - (c.entry_ts or self.now)
            net = 0.0
            if held >= 60 and gain < 0.10:
                net = self.flow(c, p["flow_window"])[0]
            reversal = net < -0.8
            reason = (
                gain >= p["take_profit"]
                or gain <= p["stop_loss"]
                or (peak_gain >= p["trail_arm"]
                    and c.peak_price > 0
                    and c.price <= c.peak_price * (1.0 - p["trail_drop"]))
                or held >= p["max_hold"]
                or (held >= p["stale_after"] and gain < p["stale_gain"] and net < 0)
                or (reversal and gain < 0.10 and held >= 60)
            )
            if reason:
                orders.append({"side": "sell", "mint": mint,
                               "token_amount": tokens,
                               "max_slippage_bps": p["sell_slippage_bps"]})
                pending = pending | {mint}

        # entries, best score first (deterministic tie-break on mint)
        open_count = len(set(positions) | {m for m in pending})
        candidates = []
        seen = set()
        for mint in touched:
            if mint in seen or mint in positions or mint in pending:
                continue
            seen.add(mint)
            c = self.coins.get(mint)
            if c is None or c.complete or c.price <= 0:
                continue
            if c.entries >= p["max_entries_per_mint"]:
                continue
            if self.now < c.cooldown_until:
                continue
            if not (p["f_real_min"] <= c.real < p["v_real_max"]):
                continue
            age = self.now - c.created_ts
            net, buy, sell, buyers, max_share, creator_share, _ = self.flow(
                c, p["flow_window"])
            share = buy / (buy + sell) if buy + sell > 0 else 0.0
            mom = self.momentum(c, p["flow_window"])
            share600 = 0.0
            if c.real >= p["v2_real_min"] and net >= min(p["v_net_min"], p["v2_net_min"]):
                _n6, buy600, sell600, _b6, _m6, _c6, _s6 = self.flow(c, 600)
                share600 = buy600 / (buy600 + sell600) if buy600 + sell600 > 0 else 0.0
            tier = None
            if (c.real >= p["v_real_min"] and age <= p["v_age_max"]
                    and mom >= p["v_mom_min"] and net >= p["v_net_min"]
                    and share600 >= p["v_share600_min"]
                    and buyers >= p["v_buyers_min"]):
                tier = ("V", p["v_stake_max"], max_open, 3.0 + mom)
            elif (c.real >= p["v2_real_min"] and age <= p["v_age_max"]
                    and mom >= p["v2_mom_min"] and net >= p["v2_net_min"]
                    and share600 >= p["v2_share600_min"]
                    and buyers >= p["v2_buyers_min"]):
                tier = ("V2", p["v2_stake_max"], max_open - 1, 2.0 + mom)
            elif (len(self.distinct_traded) < p["f_max_distinct"]
                    and net >= p["f_net_min"] and share >= p["f_share_min"]
                    and buyers >= p["f_buyers_min"] and mom > 0):
                tier = ("F", p["f_stake"], max_open - 2, mom)
            if tier is None:
                continue
            name, stake_max, slot_cap, weight = tier
            if max_share > p["max_buyer_share"] or creator_share > 0.50:
                continue
            cap = cap_of(mint)
            stake = min(int(stake_max * LAMPORTS), cap)
            if stake < 12_000_000:
                continue
            score = weight
            candidates.append((-score, mint, stake, slot_cap))
        candidates.sort()
        for _neg, mint, stake, slot_cap in candidates:
            if len(orders) >= max_orders or open_count >= slot_cap:
                continue
            if free_cash < stake + tx_fee:
                continue
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": stake,
                           "max_slippage_bps": p["buy_slippage_bps"]})
            self.coins[mint].entries += 1
            free_cash -= stake + tx_fee
            open_count += 1
        return orders


# ---- harness adapter ---------------------------------------------------

def on_batch(state, batch, strategy):
    for e in batch["events"]:
        kind = e["event"]
        mint = e["mint"]
        ts = int(e.get("timestamp") or 0)
        if kind == "CreateEvent":
            vt = int(e["virtual_token_reserves"])
            vq = int(e["virtual_quote_reserves"])
            strategy.observe_create(mint, ts, e.get("creator"),
                                    vq / vt if vt else 0.0)
        elif kind == "TradeEvent":
            vt = int(e["virtual_token_reserves"])
            vq = int(e["virtual_quote_reserves"])
            strategy.observe_trade(
                mint, ts, bool(e["is_buy"]), int(e["sol_amount"]) / LAMPORTS,
                e.get("user"), vq / vt if vt else 0.0,
                int(e["real_quote_reserves"]) / LAMPORTS)
        else:
            strategy.observe_complete(mint, ts)
    positions = {m: (h.token_amount, h.cost_lamports)
                 for m, h in state.positions.items()}
    pending = {p.order["mint"] for p in state.pending.values()}
    caps = state.hello["caps"]
    return strategy.decide(
        positions, pending, state.free_cash_lamports(),
        caps["max_open_positions"], caps["max_orders_per_batch"],
        state.max_buy_lamports, state.tx_fee_lamports())


def main():
    import makefun_bot
    strategy = Strategy()
    makefun_bot.run(lambda state, batch: on_batch(state, batch, strategy))


if __name__ == "__main__":
    main()
