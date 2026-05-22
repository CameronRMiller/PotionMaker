"""Load ingredients and potions from Google Sheets."""

from __future__ import annotations

import csv
import io
import os
from typing import Any

import requests

from potion_maker.models import Ingredient, Potion, PotionType

TYPE_ALIASES = {
    "c": "combat",
    "combat": "combat",
    "u": "utility",
    "utility": "utility",
    "w": "whimsy",
    "whimsy": "whimsy",
}

UNDISCOVERED_NAMES = {"???", "??", "?", ""}


def _normalize_text(val: Any) -> str:
    """Fix UTF-8 text that was misread as Windows-1252/Latin-1 (e.g. Rabbitâ€™s → Rabbit's)."""
    if val is None:
        return ""
    text = str(val).strip()
    if not text:
        return text
    if "â" not in text and "Ã" not in text:
        return text
    for encoding in ("cp1252", "latin-1"):
        try:
            repaired = text.encode(encoding).decode("utf-8")
            if repaired != text and "\ufffd" not in repaired:
                return repaired.strip()
        except (UnicodeDecodeError, UnicodeEncodeError):
            continue
    return text


def _norm_type(raw: str) -> PotionType | None:
    key = raw.strip().lower()
    return TYPE_ALIASES.get(key)  # type: ignore[return-value]


def _parse_int(val: Any, default: int | None = None) -> int | None:
    if val is None or str(val).strip() == "":
        return default
    try:
        return int(float(str(val).strip()))
    except ValueError:
        return default


def _parse_float(val: Any, default: float = 0.0) -> float:
    if val is None or str(val).strip() == "":
        return default
    try:
        return float(str(val).strip().replace(",", ""))
    except ValueError:
        return default


def _clean_name(cell: str) -> str:
    text = _normalize_text(cell)
    if "|" in text:
        text = text.split("|", 1)[0].strip()
    return text


def _is_undiscovered_name(name: str) -> bool:
    n = name.strip()
    if not n or n in UNDISCOVERED_NAMES:
        return True
    return n.lower().startswith("undiscovered")


def _cell(row: list[str], index: int) -> str:
    if index >= len(row):
        return ""
    return _normalize_text(row[index])


def _pad_row(row: list[str], length: int) -> list[str]:
    return row + [""] * (length - len(row)) if len(row) < length else row


def parse_ingredients(rows: list[list[str]]) -> list[Ingredient]:
    """
    Standard layout (from your Ingredients tab):
      A: Ingredient | B: Cost (G) | C: Combat | D: Utility | E: Whimsy | F: Type
    Skips rows with hidden/unknown scores (empty C/D/E).
    """
    ingredients: list[Ingredient] = []
    start_row = 0

    for i, row in enumerate(rows[:5]):
        lower = [c.strip().lower() for c in row]
        if "ingredient" in lower and ("cost" in " ".join(lower) or "combat" in lower):
            start_row = i + 1
            break

    for row in rows[start_row:]:
        row = _pad_row(row, 6)
        name = _clean_name(row[0])
        if not name:
            continue
        if name.lower() in ("ingredient", "combat", "utility", "whimsy", "cost (g)", "type"):
            continue

        combat = _parse_int(row[2], default=None)
        utility = _parse_int(row[3], default=None)
        whimsy = _parse_int(row[4], default=None)
        if combat is None or utility is None or whimsy is None:
            continue

        cost = _parse_float(row[1])
        ingredient_type = _cell(row, 5)

        ingredients.append(
            Ingredient(
                name=name,
                combat=combat,
                utility=utility,
                whimsy=whimsy,
                cost=cost,
                ingredient_type=ingredient_type,
            )
        )

    return ingredients


def parse_common_potions(rows: list[list[str]]) -> list[Potion]:
    """
    COMMON POTIONS layout — three blocks per row:
      Combat:   A=score, B=name, C=effect
      Utility:  D=score, E=name, F=effect
      Whimsy:   G=score, H=name, I=effect
    """
    potions: list[Potion] = []
    blocks: list[tuple[int, int, int, PotionType]] = [
        (0, 1, 2, "combat"),
        (3, 4, 5, "utility"),
        (6, 7, 8, "whimsy"),
    ]

    for row in rows:
        row = _pad_row(row, 9)
        for score_col, name_col, effect_col, potion_type in blocks:
            score = _parse_int(_cell(row, score_col), default=None)
            if score is None or score < 1 or score > 30:
                continue
            name = _clean_name(_cell(row, name_col))
            effect = _cell(row, effect_col)
            discovered = not _is_undiscovered_name(name)
            display_name = name if discovered else f"??? ({potion_type.title()} {score})"
            potions.append(
                Potion(
                    name=display_name,
                    potion_type=potion_type,
                    required_score=score,
                    effect=effect if discovered else "",
                    discovered=discovered,
                )
            )

    return potions


def parse_potions(rows: list[list[str]]) -> list[Potion]:
    """Parse potions; prefers COMMON POTIONS three-column layout."""
    common = parse_common_potions(rows)
    if common:
        return common
    return _parse_potions_legacy(rows)


def _parse_potion_row_legacy(row: list[str]) -> Potion | None:
    cells = [str(c).strip() for c in row]
    if sum(1 for c in cells if c) < 2:
        return None

    first_type = _norm_type(cells[0])
    if first_type and len(cells) >= 3:
        score = _parse_int(cells[2], default=None)
        if score is None:
            return None
        name = _clean_name(cells[1])
        discovered = not _is_undiscovered_name(name)
        return Potion(
            name=name or f"??? ({first_type.title()} {score})",
            potion_type=first_type,
            required_score=score,
            effect=cells[3] if len(cells) > 3 else "",
            discovered=discovered,
        )
    return None


def _parse_potions_legacy(rows: list[list[str]]) -> list[Potion]:
    potions: list[Potion] = []
    for row in rows:
        if not row or all(str(c).strip() == "" for c in row):
            continue
        potion = _parse_potion_row_legacy(row)
        if potion:
            potions.append(potion)
    return potions


def _fetch_public_csv(spreadsheet_id: str, gid: str) -> list[list[str]]:
    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/export?format=csv&gid={gid}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    # Google Sheets CSV is UTF-8; force decode so Windows doesn't guess cp1252
    text = resp.content.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text))
    return [[_normalize_text(cell) for cell in row] for row in reader]


def _fetch_gspread(spreadsheet_id: str, sheet_name: str, creds_file: str) -> list[list[str]]:
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_file(creds_file, scopes=scopes)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(spreadsheet_id).worksheet(sheet_name)
    return sheet.get_all_values()


class SheetLoader:
    def __init__(self) -> None:
        self.spreadsheet_id = os.getenv("SPREADSHEET_ID", "119oKDpgvaEQTyk7SVlhNzn1EdYFtYc2FqnvyMkcjPm4")
        self.ingredients_sheet = os.getenv("INGREDIENTS_SHEET", "Ingredients")
        self.potions_sheet = os.getenv("POTIONS_SHEET", "COMMON POTIONS")
        self.creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
        self.use_public = os.getenv("USE_PUBLIC_CSV", "").lower() in ("1", "true", "yes")
        self.ingredients_gid = os.getenv("INGREDIENTS_GID", "")
        self.potions_gid = os.getenv("POTIONS_GID", "")

    def load(self) -> tuple[list[Ingredient], list[Potion]]:
        if self.use_public:
            if not self.ingredients_gid or not self.potions_gid:
                raise ValueError(
                    "USE_PUBLIC_CSV requires INGREDIENTS_GID and POTIONS_GID in .env. "
                    "Open each tab in the sheet; the gid is in the URL (#gid=...)."
                )
            ing_rows = _fetch_public_csv(self.spreadsheet_id, self.ingredients_gid)
            pot_rows = _fetch_public_csv(self.spreadsheet_id, self.potions_gid)
        else:
            if not os.path.isfile(self.creds_file):
                raise FileNotFoundError(
                    f"Missing {self.creds_file}. See README for Google API setup, "
                    "or set USE_PUBLIC_CSV=true with tab gids."
                )
            ing_rows = _fetch_gspread(self.spreadsheet_id, self.ingredients_sheet, self.creds_file)
            pot_rows = _fetch_gspread(self.spreadsheet_id, self.potions_sheet, self.creds_file)

        return parse_ingredients(ing_rows), parse_potions(pot_rows)
