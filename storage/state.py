
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime
from typing import Any

STATE_PATH = Path("storage/state.json")
STATE_PATH.parent.mkdir(parents=True, exist_ok=True)

def save_state(wallet: dict, trades: list[dict], stats: dict, params: dict | None = None, orders: list[dict] | None = None) -> None:
    payload = {
        "updated_at": datetime.utcnow().isoformat(),
        "wallet": wallet,
        "trades": trades,
        "stats": stats,
        "params": params or {},
        "orders": orders or [],
    }

    STATE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")



def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"wallet": {}, "trades": [], "stats": {}, "params": {}, "orders": [], "updated_at": None}

    return json.loads(STATE_PATH.read_text(encoding="utf-8"))
