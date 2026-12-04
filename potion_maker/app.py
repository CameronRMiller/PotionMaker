"""Flask web app for Potion Maker."""

from __future__ import annotations

import os
import time
import traceback
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

from potion_maker.inventory import (
    clean_items,
    load_state,
    match_inventory,
    parse_iso,
    token_error,
    update_state,
    utc_now,
)
from potion_maker.models import Potion
from potion_maker.sheets import SheetLoader
from potion_maker.solver import (
    analyze_stock,
    catalog_potions,
    stocking_list,
    combo_to_dict,
    combos_for_potion,
    combos_for_slot,
    find_undiscovered_slots,
)

load_dotenv()

app = Flask(__name__, template_folder="../templates", static_folder="../static")
app.json.ensure_ascii = False

_STATIC_ROOT = Path(__file__).resolve().parent.parent / "static"


def static_version(filename: str) -> str:
    """Change the script URL when the file changes so browsers drop a cached copy."""
    path = _STATIC_ROOT / filename
    try:
        return str(int(path.stat().st_mtime))
    except OSError:
        return "1"


@app.context_processor
def inject_static_version():
    return {"static_v": static_version}

_data_cache: dict | None = None
_data_error: str | None = None

POTION_TYPE_ORDER = ("combat", "utility", "whimsy")
REFRESH_WAIT_SECONDS = 15


def group_potions_by_type(potions: list[Potion]) -> list[dict]:
    """Group discovered potions: Combat → Utility → Whimsy, each sorted by score."""
    by_type: dict[str, list[Potion]] = {t: [] for t in POTION_TYPE_ORDER}
    for p in potions:
        if p.potion_type in by_type:
            by_type[p.potion_type].append(p)

    groups: list[dict] = []
    for potion_type in POTION_TYPE_ORDER:
        items = sorted(by_type[potion_type], key=lambda p: p.required_score)
        if items:
            groups.append(
                {
                    "type": potion_type,
                    "label": potion_type.title(),
                    "potions": items,
                }
            )
    return groups


def load_game_data(force: bool = False) -> dict:
    global _data_cache, _data_error
    if _data_cache is not None and not force:
        return _data_cache

    try:
        loader = SheetLoader()
        ingredients, potions = loader.load()
        discovered = [p for p in potions if p.discovered]
        _data_error = None
        _data_cache = {
            "ingredients": ingredients,
            "potions": potions,
            "discovered_potions": discovered,
            "potion_groups": group_potions_by_type(discovered),
        }
        return _data_cache
    except Exception as e:
        _data_error = str(e)
        raise


@app.route("/")
def index():
    error = _data_error
    potion_groups: list[dict] = []
    ingredients_count = 0
    try:
        data = load_game_data()
        potion_groups = data["potion_groups"]
        ingredients_count = len(data["ingredients"])
    except Exception:
        error = error or _data_error or "Could not load sheet data."

    return render_template(
        "index.html",
        potion_groups=potion_groups,
        ingredients_count=ingredients_count,
        error=error,
        spreadsheet_id=os.getenv("SPREADSHEET_ID", ""),
    )


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    global _data_cache
    _data_cache = None
    try:
        data = load_game_data(force=True)
        return jsonify(
            {
                "ok": True,
                "ingredients": len(data["ingredients"]),
                "potions": len(data["potions"]),
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/combos/<path:potion_name>")
def api_combos(potion_name: str):
    try:
        data = load_game_data()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    potion = next(
        (p for p in data["discovered_potions"] if p.name.lower() == potion_name.lower()),
        None,
    )
    if not potion:
        return jsonify({"ok": False, "error": f"Potion not found: {potion_name}"}), 404

    combos = combos_for_potion(data["ingredients"], potion)
    return jsonify(
        {
            "ok": True,
            "potion": {
                "name": potion.name,
                "type": potion.potion_type,
                "required_score": potion.required_score,
                "effect": potion.effect,
            },
            "combos": [combo_to_dict(c) for c in combos],
            "count": len(combos),
        }
    )


@app.route("/api/discovery")
def api_discovery():
    try:
        data = load_game_data()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    slots = find_undiscovered_slots(data["potions"])
    results = []
    for slot in slots[:50]:
        combos = combos_for_slot(data["ingredients"], slot.potion_type, slot.required_score, max_results=5)
        results.append(
            {
                "slot": {
                    "name": slot.name,
                    "type": slot.potion_type,
                    "required_score": slot.required_score,
                },
                "cheapest": [combo_to_dict(c) for c in combos[:3]],
                "total_combos": len(
                    combos_for_slot(data["ingredients"], slot.potion_type, slot.required_score, max_results=500)
                ),
            }
        )

    return jsonify({"ok": True, "slots": results, "count": len(slots)})


@app.route("/api/experiment", methods=["POST"])
def api_experiment():
    """Find cheapest combo for a specific type + score (manual experiment)."""
    body = request.get_json(force=True, silent=True) or {}
    potion_type = (body.get("type") or "").strip().lower()
    try:
        score = int(body.get("score", 0))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid score"}), 400

    if potion_type not in ("combat", "utility", "whimsy"):
        return jsonify({"ok": False, "error": "Type must be combat, utility, or whimsy"}), 400

    try:
        data = load_game_data()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    combos = combos_for_slot(data["ingredients"], potion_type, score)  # type: ignore[arg-type]
    return jsonify(
        {
            "ok": True,
            "type": potion_type,
            "score": score,
            "combos": [combo_to_dict(c) for c in combos],
            "count": len(combos),
        }
    )


def _request_token() -> str:
    header = request.headers.get("X-Potion-Token", "")
    if header:
        return header
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.args.get("token") or "").strip()


def _reject_token():
    message = token_error(_request_token())
    if not message:
        return None
    return jsonify({"ok": False, "error": message}), 401


def _ingredient_rows(ingredients, owned: dict[str, int]) -> list[dict]:
    rows = [
        {
            "name": item.name,
            "quantity": int(owned.get(item.name, 0)),
            "cost": round(item.cost, 2),
            "combat": item.combat,
            "utility": item.utility,
            "whimsy": item.whimsy,
        }
        for item in ingredients
    ]
    rows.sort(key=lambda row: row["name"].lower())
    return rows


def build_stock_response() -> dict:
    state = load_state()
    snap = state.get("snapshot") if isinstance(state.get("snapshot"), dict) else None
    data = load_game_data()
    matched = match_inventory(data["ingredients"], (snap or {}).get("items") or [])
    owned = matched["owned"]
    analysis = analyze_stock(data["ingredients"], data["potions"], owned)
    return {
        "connected": snap is not None,
        "actorName": (snap or {}).get("actorName") or "",
        "containerName": (snap or {}).get("containerName") or "",
        "syncedAt": (snap or {}).get("syncedAt"),
        "onHand": matched["onHand"],
        "outOfStock": matched["outOfStock"],
        "unmatched": matched["unmatched"],
        "matchedCount": len(matched["onHand"]) + len(matched["outOfStock"]),
        "onHandCount": len(matched["onHand"]),
        "ingredients": _ingredient_rows(data["ingredients"], owned),
        "catalog": catalog_potions(data["ingredients"], data["potions"], owned),
        "pantry": stocking_list(data["ingredients"], data["potions"], owned),
        "craftable": analysis["craftable"],
        "stockUp": analysis["stockUp"],
        "further": analysis["further"],
    }


@app.route("/api/foundry/sync", methods=["POST"])
def api_foundry_sync():
    rejected = _reject_token()
    if rejected:
        return rejected

    body = request.get_json(force=True, silent=True) or {}
    items = clean_items(body.get("items"))
    if items is None:
        return jsonify({"ok": False, "error": "items must be a list"}), 400

    snapshot = {
        "actorName": str(body.get("actorName") or "").strip(),
        "containerName": str(body.get("containerName") or "").strip(),
        "items": items,
        "syncedAt": utc_now().isoformat(),
    }
    clear_refresh = body.get("reason") == "refresh"

    def mutate(state: dict) -> None:
        state["snapshot"] = snapshot
        if clear_refresh:
            state["refreshRequestedAt"] = None

    update_state(mutate)
    return jsonify({"ok": True, "syncedAt": snapshot["syncedAt"], "items": len(items)})


@app.route("/api/foundry/poll")
def api_foundry_poll():
    rejected = _reject_token()
    if rejected:
        return rejected
    requested = load_state().get("refreshRequestedAt")
    return jsonify({"ok": True, "refresh": bool(requested), "refreshRequestedAt": requested})


@app.route("/api/foundry/refresh", methods=["POST"])
def api_foundry_refresh():
    """Ask the open Foundry tab for a fresh read, then wait for it."""
    requested_at = utc_now()

    def request_refresh(state: dict) -> None:
        state["refreshRequestedAt"] = requested_at.isoformat()

    update_state(request_refresh)

    fresh = False
    deadline = time.time() + REFRESH_WAIT_SECONDS
    while time.time() < deadline:
        state = load_state()
        snap = state.get("snapshot") if isinstance(state.get("snapshot"), dict) else None
        synced = parse_iso(snap.get("syncedAt") if snap else None)
        if state.get("refreshRequestedAt") is None and synced is not None and synced >= requested_at:
            fresh = True
            break
        time.sleep(0.4)

    try:
        stock = build_stock_response()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    if not fresh:
        return jsonify(
            {
                "ok": False,
                "error": (
                    "The Foundry tab did not answer. Open the game and confirm the Potion Maker "
                    "helper script is running. If that tab has been in the background, click it "
                    "once and try again."
                ),
                "stock": stock,
            }
        ), 504

    return jsonify({"ok": True, "stock": stock})


@app.route("/api/foundry/stock")
def api_foundry_stock():
    try:
        return jsonify({"ok": True, "stock": build_stock_response()})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.errorhandler(500)
def handle_500(e):
    return jsonify({"ok": False, "error": str(e), "trace": traceback.format_exc()}), 500


def main():
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.getenv("FLASK_DEBUG", "").lower() in ("1", "true"))


if __name__ == "__main__":
    main()
