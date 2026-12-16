"""Public Pages snapshot. Never serialize monitor state, exceptions or raw responses."""
import json
import shutil
from pathlib import Path

import pandas as pd

from scoring import LABELS


def snapshot(data, zone, quality, threshold):
    row = data.row
    return {
        "shadow": data.shadow,
        "close": row.name.date().isoformat(),
        "price": float(data.price),
        "zone": LABELS[zone] if zone is not None else None,
        "quality": quality,
        "threshold": threshold,
        "fng": None if pd.isna(row.get("sentiment")) else int(row["fng"]),
        "metrics": [float(row[key]) for key in ("x200w", "mayer", "drawdown")],
        "history": [[day.date().isoformat(), None if pd.isna(v) else int(v)]
                    for day, v in data.history["score"].items()],
    }


def build_site(now, coins, target=Path("_site")):
    payload = json.dumps({"updated": now.isoformat(), "coins": coins}, allow_nan=False)
    target.mkdir(exist_ok=True)
    for name in ("index.html", "style.css", "app.js"):
        shutil.copyfile(Path(__file__).parent / "dashboard" / name, target / name)
    (target / "data.json").write_text(payload, encoding="utf-8")
