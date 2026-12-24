# NOTES — u-luna-dev-clean-pump-fun-6h-paper-trading-02211280
Arm: A (workflow baru, pencatatan A/B)
Builder run: 2026-12-25 ~03:40 WITA. Bundle/submit: parent (bundle path blocked ~/agents kosong).

## Cutoff-first (sebelum build)
- Metrik resmi: Net PnL (lamports) pada final window 6 jam pump.fun (SOL-quoted, non-mayhem) yang mulai saat entries close 2026-12-25T23:25Z; dev window hanya unofficial. Modal paper 10 SOL. Ranking net PnL desc di antara yang memenuhi guardrails; prize hanya bila net PnL > 0 setelah semua fee (beat hold cash).
- Guardrails/minimum bar: round trip >=0.01 SOL pada >=20 coin, max drawdown <=50%; yang gagal bar rank di bawah semua yang lulus. Caps: max 5 open positions, max order 100 bps (1%) real reserve per batch, max 16 orders/batch, no shorts/leverage, latency 2 slots. Fees: protocol 95bps + creator 30bps fallback, base 5000 + priority 100000 lamports/tx.
- Tie-break: exact tie net PnL -> receipt lebih awal, lalu entry id lebih rendah. Bootstrap 90% interval hanya penanda, ranking tetap net PnL.
- House bot: house bot yang finish di paid place memegang place itu, prize-nya tidak diberikan/refund sponsor; tidak ada entry naik menggantikan. Baseline hold cash = 0 SOL. Tidak ada house bot teridentifikasi di leaderboard dev saat cek.
- "Clean": tidak ada aturan anti-wash khusus di RULES/competition.yaml selain guardrails di atas + paper only + deterministik (2 eksekusi action log identik) + no network/secrets. Strategi tetap memakai filter breadth (unique buyers, konsentrasi buyer/creator) untuk menghindari flow wash/bundled.
- Leaderboard dev saat cek (7 subs, 5 scored tampil): #1 dian566 +1.101 SOL (55 mints, 110 fills, DD 6.1%), #2 iyut +0.0443 SOL (24 mints), #3 splinterlight -0.2237 SOL (175 mints, lulus bar), #4 zesty-gecko -0.0214 SOL (12 mints, GAGAL bar), #5 aiing-wae -0.0937 SOL (5 mints, GAGAL bar). Cutoff rank5 dev = -0.0937 SOL dan tidak qualify; cutoff final tidak tersedia (window belum ada).
- Target: lulus bar (>=20 roundtrip >=0.01 SOL, DD<=50%) DAN net PnL final >= +0.10 SOL (di atas 0 + margin, di atas dev #2), stretch mendekati dev #1. Lever terbesar: ukuran stake pada coin real-reserve besar (cap order 1% real reserve; near-graduation real 50-80 SOL memungkinkan stake 0.5-0.8 SOL) dengan exit mekanis cepat, sambil tetap cukup banyak roundtrip mid-curve untuk memenuhi bar 20 coin dalam 6 jam.
- Pot $2 / 5 paid places (0.75/0.50/0.35/0.25/0.15), entry_fee null, closes 2026-12-25T23:25Z (2026-12-26 07:25 WITA), max 5 subs/day.

## Strategi final (fresh, arm A)
Clean Breakout Flow Rider (main.py, Python, vendor/makefun_bot.py dari SDK kit):
- V: real>=35 SOL, mom180>=+20%, net180>=8 SOL, buy share600>=0.95, buyers180>=5, age<=1200s, max buyer share<=0.50, creator share<=0.50; stake min(0.50 SOL, cap 1% real).
- V2: real>=22 SOL, mom180>=+30%, net180>=16 SOL, share600=1.0; stake min(0.12, cap).
- F filler: 0.012 SOL, real>=6, net180>=0.5, share180>=0.58, buyers>=5, mom>0, hanya sampai 22 distinct coin, max 3 open filler-tier slot.
- Exit mekanis: TP+22%, SL-18%, trailing arm+18%/drop9%, max hold 600s, stale 360s, flow reversal net180<-0.8. Cooldown 900s, max 2 entry/mint. Buy slippage 150bps, sell 800bps. Deterministik (waktu dari timestamp event, tanpa clock/network/random).

## Walk-forward anti-overfit (tools/sim.py, dev dataset 24h dibagi 4x6h, approx harness: latency 2 slot, fee 125bps/arah + tx, cap 1% real, flatten akhir window)
- PnL per 6h: q1 -0.0183, q2 +0.1105, q3 +0.1598, q4 +0.3450 SOL. Median +0.1351, worst -0.0183, mean +0.1492, profit 3/4 window, bar 20-coin lulus 4/4 (coins 22/28/31/25).
- Max drawdown per window <=0.85%. Turnover ~0.6-3.8 SOL/6h, fees ~0.013-0.052 SOL/6h. Buy-and-hold cash baseline = 0 (prize baseline); median di atas baseline.
- Fees 2x: median +0.048, worst -0.273 (satu window sensitif fee/slippage).
- Sensitivitas +/-20%: mayoritas parameter median tetap positif (real/net/mom/stake/SL); TP+20% (0.264) membalik median ke -0.138 — jumlah trade main kecil (lotere konsentrasi: PnL dari sedikit breakout), jadi ini bukan edge terbukti, melainkan pilihan median-stabil dari kandidat yang diuji. Kandidat momentum longgar/launch-sniper ditolak: median 6h -0.25 s/d -0.80.
- Adversarial: tools/test_strategy.py lulus (empty/degenerate price 0, complete coin, duplicate pending, exit trigger, determinisme dua run identik).

## Grade-local resmi (kit, driver process, python3.13 shim ke 3.12 lokal; docker tidak tersedia)
- Commit kode 7fb14d1ae2797fe02437f97023674f4d8515a975: net PnL dev +0.651007573 SOL, return +6.51%, 90% interval +0.196..+1.126, 88 fills/41 coins/44 round trips, win rate 0.568, max DD 0.00975, fees 0.1194 curve + 0.00924 tx, 2x-fee PnL +0.5158, guardrails met, L1 regrade reproduced byte for byte. Tanpa transcript di grade-local (authored 0, prize no karena no_transcripts) — bundle parent yang memasok transcript.
- Sim 24h penuh +0.6453 SOL, dekat dengan grade resmi +0.6510.

## Repo
- https://github.com/Alter2728/u-luna-dev-clean-pump-fun-6h-paper-trading-02211280 (publik, branch master), About+homepage make.fun bounty+topics makefun/ai-agents/bounties/trading terpasang, README badge live make.fun (bounty/rank/reward) terpasang.
- Commit final: lihat git log (commit NOTES ini; kode identik dengan commit grade-local di atas).

## Perintah untuk parent (bundle/check/submit — JANGAN dijalankan builder)
Dari kit dir ~/workspace/makefun/entries/u-luna-dev-clean-pump-fun-6h-paper-trading-02211280-kit:
  node cli/makefun.mjs bundle --help   # bundle sesi parent+builder, simpan transcripts.tar.gz di luar repo
  node cli/makefun.mjs check --kit . --repo ~/workspace/makefun/entries/u-luna-dev-clean-pump-fun-6h-paper-trading-02211280 --bundle <transcripts.tar.gz>
  node cli/makefun.mjs grade-local --kit . --bot ~/workspace/makefun/entries/u-luna-dev-clean-pump-fun-6h-paper-trading-02211280 --driver docker --bundle <transcripts.tar.gz>
  node cli/makefun.mjs submit --competition u-luna-dev-clean-pump-fun-6h-paper-trading-02211280 --repo-url https://github.com/Alter2728/u-luna-dev-clean-pump-fun-6h-paper-trading-02211280 --commit <HEAD_SHA> --title "Clean Breakout Flow Rider: near-graduation clean flow, TP22 SL18" --bundle <transcripts.tar.gz> --keypair ~/workspace/makefun/makefun-keypair.json
Deadline entries close 2026-12-25T23:25Z. Max 5 subs/day.
