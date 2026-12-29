# Fees

Status: `active baseline`  
Updated: `2026-12-29`  
Purpose: Current fee policy used by simulation and metrics.

## Futures Current Policy

Realistic Binance USDT-M Futures (VIP 0, without BNB discount) model:

```text
open position = taker (0.0500%)
TP close      = maker (0.0200%, limit take-profit)
SL close      = taker (0.0500%, STOP_MARKET)
profit lock   = taker (0.0500%, STOP_MARKET)
force close   = taker (0.0500%, MARKET)
```

Example for $500 notional:

```text
entry taker fee              = $0.25
TP maker exit fee            = $0.10  -> TP round-trip = $0.35
SL / profit-lock taker exit  = $0.25  -> SL/Lock round-trip = $0.50
force close taker exit       = $0.25  -> force close round-trip = $0.50
```

## Spot Current Policy

Standard Binance Spot (VIP 0, without BNB discount) symmetric model:

```text
buy / sell = 0.1000% per side (0.2000% round-trip)
```

Verified directly against live Binance Spot execution (`0.10%` on both buy and sell).

## Known Simplifications

- Slippage (`0%`) and 8-hour Futures Funding Rate (`0%`) are not modeled yet.
- Historical Futures positions closed before `2026-12-29` retain their originally recorded fee fields.
