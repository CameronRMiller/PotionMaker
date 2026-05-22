"""Flask web app for Potion Maker."""

from __future__ import annotations

import os
import traceback
from functools import lru_cache

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

from potion_maker.models import Potion
from potion_maker.sheets import SheetLoader
from potion_maker.solver import (
    combo_to_dict,
    combos_for_potion,
    combos_for_slot,
    find_undiscovered_slots,
)

load_dotenv()

app = Flask(__name__, template_folder="../templates", static_folder="../static")
app.json.ensure_ascii = False

_data_cache: dict | None = None
_data_error: str | None = None

POTION_TYPE_ORDER = ("combat", "utility", "whimsy")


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


@app.errorhandler(500)
def handle_500(e):
    return jsonify({"ok": False, "error": str(e), "trace": traceback.format_exc()}), 500


def main():
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.getenv("FLASK_DEBUG", "").lower() in ("1", "true"))


if __name__ == "__main__":
    main()
