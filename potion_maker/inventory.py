"""Foundry inventory snapshots and sheet name matching."""

from __future__ import annotations

import difflib
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from potion_maker.models import Ingredient

_APOSTROPHES = ("'", "\u2019", "\u2018", "`", "\u00b4")


def normalize_name(name: str) -> str:
    """Lowercase, drop apostrophes, and collapse punctuation to single spaces."""
    text = name.strip().lower()
    for mark in _APOSTROPHES:
        text = text.replace(mark, "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def snapshot_path() -> Path:
    raw = os.getenv("FOUNDRY_SNAPSHOT_PATH", "data/foundry_snapshot.json")
    return Path(raw)


def _empty_state() -> dict[str, Any]:
    return {"snapshot": None, "refreshRequestedAt": None}


def load_state() -> dict[str, Any]:
    path = snapshot_path()
    if not path.is_file():
        return _empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_state()
    if not isinstance(data, dict):
        return _empty_state()
    data.setdefault("snapshot", None)
    data.setdefault("refreshRequestedAt", None)
    return data


def save_state(state: dict[str, Any]) -> None:
    path = snapshot_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def update_state(mutator: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    """Read-modify-write the snapshot file under a cross-process lock."""
    path = snapshot_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(".lock")
    deadline = time.time() + 3
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            break
        except FileExistsError:
            if time.time() > deadline:
                try:
                    os.remove(lock_path)
                except OSError:
                    pass
                deadline = time.time() + 3
                continue
            time.sleep(0.02)
    try:
        state = load_state()
        mutator(state)
        save_state(state)
        return state
    finally:
        os.close(fd)
        try:
            os.remove(lock_path)
        except OSError:
            pass


def sync_token() -> str:
    return os.getenv("FOUNDRY_SYNC_TOKEN", "").strip()


def token_error(provided: str | None) -> str | None:
    expected = sync_token()
    if not expected:
        return "FOUNDRY_SYNC_TOKEN is not set on the server"
    given = (provided or "").strip()
    if not given or not secrets.compare_digest(expected, given):
        return "Invalid sync token"
    return None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def clean_items(raw: Any) -> list[dict[str, Any]] | None:
    if not isinstance(raw, list):
        return None
    items: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        try:
            qty = int(item.get("quantity") if item.get("quantity") is not None else 0)
        except (TypeError, ValueError):
            qty = 0
        items.append({"name": name, "quantity": qty})
    return items


def match_inventory(ingredients: list[Ingredient], items: list[dict]) -> dict[str, Any]:
    """Match container stacks to sheet ingredients. Close names are hints only."""
    by_norm: dict[str, Ingredient] = {}
    for ing in ingredients:
        by_norm.setdefault(normalize_name(ing.name), ing)

    stacked: dict[str, int] = {}
    display: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        try:
            qty = int(item.get("quantity") if item.get("quantity") is not None else 0)
        except (TypeError, ValueError):
            qty = 0
        key = normalize_name(name)
        if not key:
            continue
        stacked[key] = stacked.get(key, 0) + qty
        display.setdefault(key, name)

    owned: dict[str, int] = {}
    on_hand: list[dict[str, Any]] = []
    out_of_stock: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    sheet_keys = list(by_norm.keys())

    for key, qty in stacked.items():
        ing = by_norm.get(key)
        raw_name = display[key]
        if ing is None:
            suggestion = None
            close = difflib.get_close_matches(key, sheet_keys, n=1, cutoff=0.75)
            if close:
                suggestion = by_norm[close[0]].name
            unmatched.append({"name": raw_name, "quantity": qty, "suggestion": suggestion})
            continue
        owned[ing.name] = owned.get(ing.name, 0) + qty
        entry = {
            "name": ing.name,
            "quantity": qty,
            "foundryName": raw_name,
            "cost": round(ing.cost, 2),
        }
        if qty >= 1:
            on_hand.append(entry)
        else:
            out_of_stock.append(entry)

    on_hand.sort(key=lambda e: e["name"].lower())
    out_of_stock.sort(key=lambda e: e["name"].lower())
    unmatched.sort(key=lambda e: e["name"].lower())
    return {
        "owned": owned,
        "onHand": on_hand,
        "outOfStock": out_of_stock,
        "unmatched": unmatched,
    }
