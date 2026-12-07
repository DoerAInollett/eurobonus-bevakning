"""Läser config.yaml och låter miljövariabler (GitHub-hemligheter/variabler) gå före."""
from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: str | os.PathLike | None = None) -> dict:
    path = Path(path or os.environ.get("BEVAKNING_CONFIG", ROOT / "config.yaml"))
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Värden från webbsidans inställningar (GitHub-variabler/hemligheter)
    if os.environ.get("THRESHOLD_PERCENT"):
        cfg["threshold_percent"] = float(os.environ["THRESHOLD_PERCENT"])
    if os.environ.get("BEVAKNING_SOURCE"):
        cfg["source"] = os.environ["BEVAKNING_SOURCE"]
    cfg["mail_to"] = [
        a.strip() for a in os.environ.get("MAIL_TO", "").replace(";", ",").split(",") if a.strip()
    ]

    cfg.setdefault("always_include", {})
    cfg.setdefault("destinations", {})
    return cfg


def all_destinations(cfg: dict) -> dict[str, str]:
    """Bevakade destinationer + de som alltid ska med (t.ex. Aruba)."""
    d = dict(cfg["destinations"])
    d.update(cfg["always_include"])
    return d


def search_dates(cfg: dict, today: date | None = None) -> list[date]:
    today = today or date.today()
    out = []
    d = cfg["days_ahead_min"]
    while d <= cfg["days_ahead_max"]:
        out.append(today + timedelta(days=d))
        d += cfg["date_step_days"]
    return out
