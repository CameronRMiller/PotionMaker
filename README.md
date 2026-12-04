# Potion Maker

A web app for a D&D homebrew **potion crafting** system. It reads ingredient and potion data from a Google Sheet, then finds the **cheapest three-ingredient combinations** to craft a known potion or experiment toward undiscovered (`???`) slots.

**Live app (planned):** [potion.cameronrmiller.com](https://potion.cameronrmiller.com)  
**Reference sheet (view only):** [Dante's Potion/Ingredient List](https://docs.google.com/spreadsheets/d/119oKDpgvaEQTyk7SVlhNzn1EdYFtYc2FqnvyMkcjPm4/edit?usp=sharing)

This project is **actively used** at our table. You're welcome to browse the sheet to see how the mechanics work and to take inspiration for your own games. The spreadsheet is shared as **view only** — only the DM can edit it, so visitors can't tamper with campaign data.

---

## How crafting is calculated

1. Pick **three different ingredients** (no duplicates in one mix).
2. **Add** Combat, Utility, and Whimsy scores.
3. The **highest** total decides the potion **type** (Combat, Utility, or Whimsy).
4. That highest value is the **required score** for the potion (e.g. 5C / 3U / 4W → **Combat 5** → Spirit Armor if that slot exists).

**Ties:** If two or more totals are equal, **the crafter chooses** which tied potion to make. The app lists mixes where your target type is tied for highest at the required score.

## Features

- **Craft known potion** — Grouped list (Combat → Utility → Whimsy, by score); hover for effect text; cheapest mixes first.
- **Discover new potions** — `???` slots from the sheet with cheapest experiment mixes.
- **Custom experiment** — Enter type + score manually.

Data reloads when you click **Reload sheet data** or restart the server.

- **On hand** — With the Foundry game open, reads Dante's Alchemy Ingredients container and lists potions that stock can craft, plus the cheapest ingredients to buy next.

## Foundry inventory

Foundry does not publish inventory over HTTP. A userscript in your open game tab reads the container and sends it to this app.

1. Set `FOUNDRY_SYNC_TOKEN` in `.env` (local) or the Render environment (potion.cameronrmiller.com). Use a long random string.
2. Install [Tampermonkey](https://www.tampermonkey.net/) or Violentmonkey.
3. Add `foundry/potion-maker.user.js` as a new script. It runs on `https://elthan.forge-vtt.com/game`.
4. Reload the world. Paste the same token when the script asks.
5. On Potion Maker, open **On hand** and click **Check ingredients**.

For a local server, set `SERVER_ORIGIN` at the top of the userscript to `http://127.0.0.1:5000` before loading the game.

The script has to be running in a Foundry tab that is awake. If a check sits until it times out, click the Foundry tab once and try again. Quantity `0` does not count as owned. Each potion is judged on its own: the list means you could make that potion once, and it does not spend one stack across every potion at the same time.

---

## Run locally

### 1. Install dependencies

```powershell
cd "C:\Users\Username\path_to_project_folder"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure environment

```powershell
copy .env.example .env
```

Edit `.env` — see [Configuration](#configuration-env) below.

### 3. Start the app

```powershell
.\.venv\Scripts\python.exe run.py
```

Open **http://127.0.0.1:5000**.

---

## Sheet layout

| Tab | Layout |
|-----|--------|
| Ingredients | A: name · B: cost · C–E: Combat/Utility/Whimsy · F: type |
| COMMON POTIONS | Combat (A–C), Utility (D–F), Whimsy (G–I) — score, name, effect; `???` = undiscovered |

Rows with hidden ingredient scores are skipped.

---

## Configuration (.env)

| Variable | Description |
|----------|-------------|
| `SPREADSHEET_ID` | ID from the sheet URL |
| `INGREDIENTS_SHEET` | Tab name for ingredients |
| `POTIONS_SHEET` | Tab name for potions |
| `USE_PUBLIC_CSV` | `true` for CSV export (no API key) |
| `INGREDIENTS_GID` / `POTIONS_GID` | Required when `USE_PUBLIC_CSV=true` |
| `GOOGLE_CREDENTIALS_FILE` | Local path to service account JSON (optional) |
| `PORT` | Local dev port (default `5000`; Render sets this automatically) |

---

## Troubleshooting

- **Could not load spreadsheet** — Check env vars on Render, tab names, and that the sheet is link-viewable.
- **No combinations found** — Need at least 3 ingredients with visible scores; target score may be unreachable.
- **Garbled apostrophes** — Fixed via UTF-8 CSV decode; hard-refresh after deploy.
- **Cold start on free Render** — First request after idle may take 30–60s; upgrade or accept for a hobby tool.

---

## Stack

Python · Flask · Google Sheets (CSV or API) · HTML/CSS/JS
