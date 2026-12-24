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
