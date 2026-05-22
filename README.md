# Potion Maker

A local web app that reads your **Dante's Potion/Ingredient List** Google Sheet, then finds the **cheapest three-ingredient combinations** to craft a potion or to hit an undiscovered potion slot.

## How crafting is calculated

1. Pick **three different ingredients** (no duplicates in one mix).
2. **Add** Combat, Utility, and Whimsy scores.
3. The **highest** total decides the potion **type** (Combat, Utility, or Whimsy).
4. That highest value is the **required score** for the potion (e.g. 5C / 3U / 4W → **Combat 5** → Spirit Armor if that slot exists).

**Ties:** If two or more totals are equal, **you choose** which tied potion to craft. The app lists any mix where your target type is tied for highest at the required score (e.g. 5C / 5U / 4W can become either Combat 5 or Utility 5).

## Features

- **Craft known potion** — Select a potion by name; see all valid mixes sorted by gold cost (cheapest first).
- **Discover new potions** — Lists undiscovered slots from your sheet plus achievable scores not yet discovered, with cheapest mixes.
- **Custom experiment** — Enter a type + score manually to plan experiments.

Data reloads from Google Sheets whenever you click **Reload sheet data** or restart the app.

---

## Setup

### 1. Install Python dependencies

```powershell
cd "C:\Users\Cameron's HotRod\Desktop\GITHUB Projects\PotionMaker"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Connect to your Google Sheet

Copy `.env.example` to `.env` and edit if your tab names differ.

```powershell
copy .env.example .env
```

Your sheet: [Dante's Potion/Ingredient List](https://docs.google.com/spreadsheets/d/119oKDpgvaEQTyk7SVlhNzn1EdYFtYc2FqnvyMkcjPm4/edit)

Expected tabs (names must match exactly):

| Tab | Layout |
|-----|--------|
| `Ingredients` | A: Ingredient · B: Cost (G) · C: Combat · D: Utility · E: Whimsy · F: Type |
| `COMMON POTIONS` | Three blocks per row: Combat (A–C), Utility (D–F), Whimsy (G–I) — each has score, name, effect. `???` = undiscovered. |

#### Option A — Google Service Account (recommended, works on private sheets)

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project → enable **Google Sheets API** and **Google Drive API**.
3. Create a **Service Account** → download JSON key → save as `credentials.json` in this folder.
4. Open your spreadsheet → **Share** → add the service account email (from the JSON, `client_email`) as **Viewer**.
5. In `.env`, set `GOOGLE_CREDENTIALS_FILE=credentials.json`.

#### Option B — Public CSV export (no API key)

1. Share the sheet: **Anyone with the link can view**.
2. Open each tab; copy the `gid` from the URL (`#gid=123456789`).
3. In `.env`:

```env
USE_PUBLIC_CSV=true
INGREDIENTS_GID=your_ingredients_gid
POTIONS_GID=your_potions_gid
```

### 3. Run the app

```powershell
python run.py
```

Open **http://127.0.0.1:5000** in your browser.

---

## Sheet format tips

**Ingredients** — Rows with empty Combat/Utility/Whimsy (hidden/undiscovered ingredients) are skipped automatically.

**COMMON POTIONS** — Each row can list up to three slots (one per type). Use `???` for undiscovered names; the **Discover** tab targets those slots.

---

## Configuration (.env)

| Variable | Description |
|----------|-------------|
| `SPREADSHEET_ID` | ID from the sheet URL |
| `INGREDIENTS_SHEET` | Tab name for ingredients |
| `POTIONS_SHEET` | Tab name for potions |
| `GOOGLE_CREDENTIALS_FILE` | Path to service account JSON |
| `USE_PUBLIC_CSV` | `true` to skip API and use CSV export |
| `INGREDIENTS_GID` / `POTIONS_GID` | Required when using public CSV |

---

## Troubleshooting

- **Could not load spreadsheet** — Check credentials, sharing, and tab names in `.env`.
- **No combinations found** — The potion’s type/score may not be reachable with three ingredients from your list; add ingredients or verify scores in the sheet.
- **Wrong tab names** — Set `INGREDIENTS_SHEET` and `POTIONS_SHEET` in `.env` to match your sheet tab names exactly.
