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

---

## Run locally

### 1. Install dependencies

```powershell
cd "C:\Users\Cameron's HotRod\Desktop\GITHUB Projects\PotionMaker"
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

## Deploy to potion.cameronrmiller.com (Render + Cloudflare)

Your portfolio at **cameronrmiller.com** stays on **GitHub Pages + Cloudflare** (static React). Potion Maker runs separately on **Render** and uses a **subdomain** — same Cloudflare account, different origin.

### Step 1 — Push this project to GitHub

1. Create a new repo on GitHub (e.g. `PotionMaker`).
2. In this folder:

```powershell
cd "C:\Users\Cameron's HotRod\Desktop\GITHUB Projects\PotionMaker"
git init
git add .
git commit -m "Initial Potion Maker deploy"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/PotionMaker.git
git push -u origin main
```

Do **not** commit `.env`, `credentials.json`, or `.venv` (they're in `.gitignore`).

### Step 2 — Create a Render web service

1. Sign in at [render.com](https://render.com) (GitHub login is easiest).
2. **New → Web Service** → connect the `PotionMaker` repo.
3. Settings:
   - **Name:** `potion-maker` (or similar)
   - **Region:** pick one close to you
   - **Branch:** `main`
   - **Runtime:** Python 3
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `gunicorn --bind 0.0.0.0:$PORT --workers 2 potion_maker.app:app`
4. **Instance type:** Free works for testing (app may sleep after ~15 min idle; first visit can be slow). Paid tier stays always warm.

### Step 3 — Add environment variables on Render

In the service → **Environment**, add the same values as your local `.env`:

| Key | Example / notes |
|-----|-----------------|
| `SPREADSHEET_ID` | `119oKDpgvaEQTyk7SVlhNzn1EdYFtYc2FqnvyMkcjPm4` |
| `INGREDIENTS_SHEET` | Your tab name (e.g. `Dante's Known Ingredients` or `Ingredients`) |
| `POTIONS_SHEET` | Your tab name (e.g. `Dante's Potion List` or `COMMON POTIONS`) |
| `USE_PUBLIC_CSV` | `true` (matches local setup; sheet must be **anyone with link can view**) |
| `INGREDIENTS_GID` | From ingredient tab URL `#gid=...` |
| `POTIONS_GID` | From potions tab URL `#gid=...` |

If you use a service account instead of public CSV, paste the **entire** `credentials.json` contents into an env var (e.g. `GOOGLE_CREDENTIALS_JSON`) — that requires a small code change; public CSV is simpler for deploy.

Click **Save** and deploy. Wait until status is **Live**. Note the URL, e.g. `https://potion-maker-xxxx.onrender.com` — open it and confirm the app loads.

### Step 4 — Add custom domain on Render

1. Render service → **Settings → Custom Domains**.
2. Add **`potion.cameronrmiller.com`**.
3. Render shows a **CNAME target** (e.g. `potion-maker-xxxx.onrender.com`). Keep that tab open.

### Step 5 — DNS in Cloudflare

1. [dash.cloudflare.com](https://dash.cloudflare.com) → zone **cameronrmiller.com** → **DNS**.
2. **Add record:**
   - **Type:** `CNAME`
   - **Name:** `potion`
   - **Target:** the Render hostname from Step 4 (no `https://`)
   - **Proxy status:** **Proxied** (orange cloud) is fine
3. Save.

SSL usually provisions within a few minutes (Render + Cloudflare both terminate HTTPS).

### Step 6 — Verify

1. Visit **https://potion.cameronrmiller.com**
2. Confirm ingredient count loads, pick a potion, check combos.
3. On your portfolio, link **Live** to that URL (see `Portfolio/src/data/projects.ts`).

### Step 7 — Keep the sheet viewable

Render has no Google login for your app — it pulls CSV over HTTPS. The sheet must remain **Anyone with the link can view** (read-only). DM-only edit is unchanged.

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
