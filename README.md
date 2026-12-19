# jcm-racing
JCM Information

## Pick publication requirement

Every new pick must retain its timestamped pre-race reasoning and counterargument and include a verified clickable racecard. The shared card must provide results and video access; if the exact result page is not verified or the race is pending, use an explicitly labelled date-results link, never invent an exact race URL. Run `python3 scripts/validate_data.py` and browser regressions before publishing. Keep full research outcome counts separate from narrower historical financial snapshots when a price is missing. Do not replace an original pre-race assessment with hindsight.

## Current visible run from 6 November 2026

Each fictional strategy starts at £0 and has an unlimited simulated overdraft. Carry all gains and losses forward, including negative totals. There are no deposits, top-ups, withdrawals or balance caps. Earlier outcome records remain intact, outside this priced trial.

Results contain exactly three data columns per strategy: starting tally (£0), current tally and variance against the retained £10,000 comparison benchmark. Percentage = cumulative net profit/loss / £10,000 × 100; it is not a return on zero capital. Keep Results free of explanatory paragraphs and wrap text for mobile. Keep the last fully settled daily tally visible until all selected races have finished and every outcome and price is available; then publish the daily snapshot and graph point. Never infer missing outcomes.

The current run starts at £0 on Friday 6 November 2026. Only dated files from that day onward appear in the active manifests, date selector, result totals and carried balances. Earlier dated files and the prior manifests in `data/archive/pre-2026-11-06-run-indexes.json` remain immutable history. Preserve device choices within the active run. Published racing simulations use £500 liability per race and frozen approved prices. The app replays successful racing lays at 6% commission from 19 December 2026, including historical displayed P/L. Retain the originally frozen commission and exact cash settlements in their source records. Run `node tests/bankroll.cjs` and `node tests/current-run.cjs`.

## Racing and football views

The switch beside the logo connects `index.html` (navy racing) and `football.html` (dark-green BTTS). Both share `scripts/jcm-shell.css` and `scripts/sport-switch.css`. Football loads only `football-results-days.json` and its dated football records; it must never read racing balances or write racing storage. Saturday 7 November's five BTTS YES selections were frozen unpriced. On 9 November the user supplied settled Betfair Sportsbook receipts and explicitly authorised an appended £100 historical accumulator simulation. Retain original unpriced records and actual import times: do not backdate evidence capture. The receipt's accepted five-fold price is 12.05, while the displayed leg prices multiply to 11.8873282248; preserve both. The original receipt stake is £10, separate from the £100 simulation. One failed BTTS leg settles the acca to £0 returned and −£100 net. Football uses its own zero-start tally and £10k comparison benchmark. No football schedule or paid service is enabled.

## Watch List

Record clearly identified passed candidates in `data/watch-list.json` with the original assessment, actual race identity, scheduled off time and verified racecard. Add pre-race Betfair lay odds only when the recorded price can be traced to a pre-race observation. Historical imports are marked separately. Use the same eligible morning or fresh same-day pre-race Betfair capture as Picks. Freeze each recorded Watch List price and retain the snapshot identifier, market and selection IDs, actual retrieval times, displayed GBP amount and delay status. The Watch List paper replay covers the published ledger from 21 October at £250 liability per race, using the original recorded Lay odds and the app commission rate. Without recorded odds, the original +£75 net estimate is restated at the app commission rate and a loss contributes −£250. Pending and void entries contribute £0. Original paper booking records are preserved, and the Sporting Life updater publishes weighed-in results from ten minutes after the verified finish (scheduled off plus ten minutes when actual timing is unavailable). The Watch List feed is separate from the Picks and Bet Builder feeds.
