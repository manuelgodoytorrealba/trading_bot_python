from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, List
from binance.client import Client
from dotenv import load_dotenv
import math

load_dotenv()

@dataclass
class BinanceModeConfig:
    mode: str  # "LIVE" | "TESTNET"
    api_key: str
    api_secret: str

def make_client(cfg: BinanceModeConfig) -> Client:
    client = Client(cfg.api_key, cfg.api_secret)
    if cfg.mode == "TESTNET":
        client.API_URL = "https://testnet.binance.vision/api"
    return client

def get_spot_wallet_snapshot(client: Client, omit_zero: bool = True) -> Dict[str, Any]:
    acc = client.get_account()
    balances = acc.get("balances", [])

    cleaned: List[Dict[str, Any]] = []
    for b in balances:
        free = float(b.get("free", 0))
        locked = float(b.get("locked", 0))
        if omit_zero and free == 0 and locked == 0:
            continue
        cleaned.append({
            "asset": b.get("asset"),
            "free": free,
            "locked": locked,
            "total": free + locked,
        })

    return {"balances": cleaned, "raw": acc}

def _safe_float(x, default=0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default

def get_price_map_usdt(client: Client) -> dict:
    tickers = client.get_all_tickers()
    return {t["symbol"]: _safe_float(t["price"]) for t in tickers}

def value_wallet_in_usdt(
    balances: list[dict],
    price_map: dict,
    quote: str = "USDT",
) -> dict:
    rows = []
    unpriced = []
    total_usdt = 0.0

    btcusdt = price_map.get("BTCUSDT")

    for b in balances:
        asset = b["asset"]
        qty = _safe_float(b.get("total", 0.0))

        if asset == quote:
            value = qty
            price_used = 1.0
            route = "USDT"
        elif asset == "BTC" and btcusdt:
            value = qty * btcusdt
            price_used = btcusdt
            route = "BTCUSDT"
        else:
            sym_direct = f"{asset}{quote}"
            sym_via_btc = f"{asset}BTC"

            if sym_direct in price_map:
                px = price_map[sym_direct]
                value = qty * px
                price_used = px
                route = sym_direct
            elif btcusdt and sym_via_btc in price_map:
                px_assetbtc = price_map[sym_via_btc]
                value = qty * px_assetbtc * btcusdt
                price_used = px_assetbtc
                route = f"{sym_via_btc} * BTCUSDT"
            else:
                unpriced.append({**b, "reason": "no price route"})
                continue

        total_usdt += value
        rows.append({
            "asset": asset,
            "free": _safe_float(b.get("free", 0.0)),
            "locked": _safe_float(b.get("locked", 0.0)),
            "total": qty,
            "value_usdt": value,
            "price_used": price_used,
            "route": route,
        })

    for r in rows:
        r["weight_pct"] = (r["value_usdt"] / total_usdt * 100.0) if total_usdt > 0 else 0.0

    rows = sorted(rows, key=lambda x: x["value_usdt"], reverse=True)
    return {"total_usdt": total_usdt, "rows": rows, "unpriced": unpriced}

def _get_lot_step(client: Client, symbol: str) -> float:
    info = client.get_symbol_info(symbol)
    if not info:
        raise ValueError(f"No symbol info for {symbol}")
    for f in info.get("filters", []):
        if f.get("filterType") == "LOT_SIZE":
            return float(f["stepSize"])
    return 0.000001

def _floor_step(qty: float, step: float) -> float:
    if step <= 0:
        return qty
    return math.floor(qty / step) * step

def market_buy_quote_usdt(client: Client, symbol: str, quote_amount: float) -> dict:
    return client.create_order(
        symbol=symbol,
        side="BUY",
        type="MARKET",
        quoteOrderQty=str(quote_amount),
    )

def market_sell_quote_usdt(client: Client, symbol: str, quote_amount: float) -> dict:
    px = float(client.get_symbol_ticker(symbol=symbol)["price"])
    step = _get_lot_step(client, symbol)
    qty = _floor_step(quote_amount / px, step)
    if qty <= 0:
        raise ValueError("Computed qty is 0 after step rounding")

    return client.create_order(
        symbol=symbol,
        side="SELL",
        type="MARKET",
        quantity=str(qty),
    )
