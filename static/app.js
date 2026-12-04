function typeClass(t) {
  return `type-${t}`;
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatSynced(iso) {
  if (!iso) return "not yet";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

function formatGold(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return `${number} gp`;
}

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok || !data.ok) {
    throw new Error(data.error || res.statusText);
  }
  return data;
}

let latestStock = null;

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`panel-${btn.dataset.tab}`).classList.add("active");
  });
});

document.getElementById("refresh-btn")?.addEventListener("click", async () => {
  const status = document.getElementById("status");
  status.textContent = "Reloading…";
  try {
    await api("/api/refresh", { method: "POST" });
    status.textContent = "Reloaded — refresh the page to update the sheet.";
    setTimeout(() => (status.textContent = ""), 4000);
  } catch (e) {
    status.textContent = e.message;
  }
});

function effectDetails(effect) {
  const text = (effect || "").trim();
  if (!text) return "";
  return `<details class="effect"><summary>Effect</summary><p>${escapeHtml(text)}</p></details>`;
}

function typePill(type) {
  return `<span class="type-pill type-${type}">${escapeHtml(type)}</span>`;
}

function scoreStats(combo) {
  return `<span class="${typeClass("combat")}">${combo.combat}C</span>
    <span class="${typeClass("utility")}">${combo.utility}U</span>
    <span class="${typeClass("whimsy")}">${combo.whimsy}W</span>`;
}

function markedMix(path) {
  const buy = new Map((path.missing || []).map((row) => [row.name, row.cost]));
  return path.combo.ingredients
    .map((name) => {
      const safe = escapeHtml(name);
      if (buy.has(name)) {
        return `<span class="ing buy">${safe} <span class="need">${formatGold(buy.get(name))}</span></span>`;
      }
      return `<span class="ing owned">${safe}</span>`;
    })
    .join('<span class="plus">+</span>');
}

function sameMix(left, right) {
  if (!left || !right) return false;
  return left.combo.ingredients.join("\0") === right.combo.ingredients.join("\0");
}

function mixCostLabel(path) {
  const sheet = formatGold(path.combo.cost);
  if (path.marginalCost === 0) return `Ready · ${sheet}`;
  return `Buy ${formatGold(path.marginalCost)} · ${sheet}`;
}

function mixBlock(label, path) {
  return `<div class="mix">
    <div class="mix-head">
      <span class="mix-label">${label}</span>
      <span class="scan-aside">${mixCostLabel(path)}</span>
    </div>
    <div class="mix-ings">${markedMix(path)}</div>
    <div class="stats">${scoreStats(path.combo)}</div>
  </div>`;
}

function valueOf(id) {
  return document.getElementById(id)?.value || "";
}

function renderSync(stock) {
  const line = document.getElementById("sync-line");
  if (!line) return;
  if (!stock) {
    line.textContent = "";
    return;
  }
  if (!stock.connected) {
    line.textContent = "No inventory yet. Open the Foundry game with the helper script, then Check ingredients. Prices below assume you are holding nothing.";
    return;
  }
  const who = stock.actorName || "Character";
  const box = stock.containerName || "Alchemy Ingredients";
  line.textContent = `${who} · ${box} · synced ${formatSynced(stock.syncedAt)}`;
}

function renderCraftable() {
  const el = document.getElementById("craftable-results");
  if (!el) return;
  const stock = latestStock;
  if (!stock) return;
  const type = valueOf("craftable-type");
  const sort = valueOf("craftable-sort");
  let rows = (stock.catalog || []).filter((row) => row.ready);
  if (type !== "all") rows = rows.filter((row) => row.potion.type === type);
  rows.sort((a, b) => {
    if (sort === "name") return a.potion.name.localeCompare(b.potion.name);
    if (sort === "score") {
      return a.potion.required_score - b.potion.required_score || a.potion.name.localeCompare(b.potion.name);
    }
    const cost = (a.withStock?.combo.cost || 0) - (b.withStock?.combo.cost || 0);
    return cost || a.potion.name.localeCompare(b.potion.name);
  });

  if (!rows.length) {
    el.innerHTML = "<p class='meta'>Nothing you can make from what you are holding.</p>";
    return;
  }

  const html = rows
    .map((row) => {
      const potion = row.potion;
      const path = row.withStock;
      return `<details class="fold-row">
        <summary class="scan-row">
          <span class="score-badge type-${potion.type}">${potion.required_score}</span>
          <span class="scan-main">
            <span class="scan-title"><span class="twist"></span>${escapeHtml(potion.name)} ${typePill(potion.type)}</span>
            <span class="scan-sub">${markedMix(path)}</span>
          </span>
          <span class="scan-aside">${formatGold(path.combo.cost)}</span>
        </summary>
        <div class="fold-body">${effectDetails(potion.effect) || "<p class='meta'>No effect on the sheet.</p>"}</div>
      </details>`;
    })
    .join("");
  el.innerHTML = `<p class="meta">${rows.length} can be made from what you are holding. Each one is judged on its own.</p>${html}`;
}

function stockMatches(row, filter, query) {
  if (query && !row.name.toLowerCase().includes(query)) return false;
  if (filter === "hand") return row.quantity >= 1;
  if (filter === "out") return row.quantity < 1;
  return true;
}

function renderStockList() {
  const el = document.getElementById("stock-results");
  if (!el) return;
  const stock = latestStock;
  if (!stock) return;
  const query = valueOf("stock-search").trim().toLowerCase();
  const filter = valueOf("stock-filter");
  const sort = valueOf("stock-sort");
  let rows = (stock.ingredients || []).filter((row) => stockMatches(row, filter, query));
  rows.sort((a, b) => {
    if (sort === "quantity") return b.quantity - a.quantity || a.name.localeCompare(b.name);
    if (sort === "cost") return a.cost - b.cost || a.name.localeCompare(b.name);
    return a.name.localeCompare(b.name);
  });

  const list = rows.length
    ? `<ul class="scan-list">${rows
        .map((row) => {
          const dim = row.quantity < 1 ? " dim" : "";
          return `<li class="scan-row stock-row${dim}">
            <div class="scan-main">
              <div class="scan-title">${escapeHtml(row.name)} <span class="qty">×${row.quantity}</span></div>
              <div class="scan-sub">
                <span class="type-combat">${row.combat}C</span>
                <span class="type-utility">${row.utility}U</span>
                <span class="type-whimsy">${row.whimsy}W</span>
              </div>
            </div>
            <div class="scan-aside">${formatGold(row.cost)}</div>
          </li>`;
        })
        .join("")}</ul>`
    : "<p class='meta'>No ingredients match.</p>";

  const unmatched = (stock.unmatched || []).filter((row) => stockMatches(row, filter, query));
  const unmatchedHtml = unmatched.length
    ? `<h2 class="section-title">Not on the sheet</h2>
      <ul class="scan-list">${unmatched
        .map((row) => {
          const hint = row.suggestion ? `<div class="scan-sub">Close to ${escapeHtml(row.suggestion)}, not counted</div>` : "";
          return `<li class="scan-row stock-row">
            <div class="scan-main">
              <div class="scan-title">${escapeHtml(row.name)} <span class="qty">×${row.quantity}</span></div>
              ${hint}
            </div>
          </li>`;
        })
        .join("")}</ul>`
    : "";

  const onHand = (stock.ingredients || []).filter((row) => row.quantity >= 1).length;
  el.innerHTML = `<p class="meta">${onHand} on hand · ${rows.length} shown</p>${list}${unmatchedHtml}`;
}

function potionStatus(row) {
  if (row.ready) return `<span class="tag ready">Ready</span>`;
  if (row.marginalCost == null) return `<span class="tag">No mix</span>`;
  return `<span class="tag buy">${formatGold(row.marginalCost)}</span>`;
}

function potionPaths(row) {
  const withStock = row.withStock;
  const cheapest = row.cheapest;
  if (!withStock && !cheapest) {
    return "<p class='meta'>No three ingredients on the sheet reach this potion.</p>";
  }
  let blocks = "";
  if (withStock && cheapest && sameMix(withStock, cheapest)) {
    blocks = mixBlock("With what you have · cheapest on the sheet", withStock);
  } else {
    if (withStock) blocks += mixBlock("With what you have", withStock);
    if (cheapest) blocks += mixBlock("Cheapest on the sheet", cheapest);
  }
  const alternatives = row.alternatives || [];
  if (!alternatives.length) return blocks;
  const extra = alternatives
    .map(
      (path) => `<li class="alt-row">
        <span class="mix-ings">${markedMix(path)}</span>
        <span class="scan-aside">${mixCostLabel(path)}</span>
      </li>`
    )
    .join("");
  return `${blocks}<h3 class="mix-label alt-title">Other mixes</h3><ul class="alt-list">${extra}</ul>`;
}

function renderPotions() {
  const el = document.getElementById("potion-results");
  if (!el) return;
  const stock = latestStock;
  if (!stock) return;
  const query = valueOf("potion-search").trim().toLowerCase();
  const type = valueOf("potion-type");
  const known = valueOf("potion-known");
  const ready = valueOf("potion-ready");
  const sort = valueOf("potion-sort");

  let rows = (stock.catalog || []).slice();
  rows = rows.filter((row) => {
    if (query && !row.potion.name.toLowerCase().includes(query)) return false;
    if (type !== "all" && row.potion.type !== type) return false;
    if (known === "known" && !row.discovered) return false;
    if (known === "unknown" && row.discovered) return false;
    if (ready === "ready" && !row.ready) return false;
    if (ready === "buy" && !(row.marginalCost > 0)) return false;
    return true;
  });

  const missingLast = (value) => (value == null ? Number.POSITIVE_INFINITY : value);
  rows.sort((a, b) => {
    const name = a.potion.name.localeCompare(b.potion.name);
    if (sort === "name") return name;
    if (sort === "score") return a.potion.required_score - b.potion.required_score || name;
    if (sort === "sheet") return missingLast(a.sheetCost) - missingLast(b.sheetCost) || name;
    if (sort === "owned") return (b.ownedCount || 0) - (a.ownedCount || 0) || missingLast(a.marginalCost) - missingLast(b.marginalCost) || name;
    if (sort === "buy") return missingLast(a.marginalCost) - missingLast(b.marginalCost) || name;
    const readyRank = Number(b.ready) - Number(a.ready);
    const knownRank = Number(b.discovered) - Number(a.discovered);
    return readyRank || knownRank || missingLast(a.marginalCost) - missingLast(b.marginalCost) || name;
  });

  if (!rows.length) {
    el.innerHTML = "<p class='meta'>No potions match.</p>";
    return;
  }

  const html = rows
    .map((row) => {
      const potion = row.potion;
      const knownTag = row.discovered ? "" : `<span class="tag unknown">Unknown</span>`;
      return `<details class="fold-row">
        <summary class="scan-row">
          <span class="score-badge type-${potion.type}">${potion.required_score}</span>
          <span class="scan-main">
            <span class="scan-title"><span class="twist"></span>${escapeHtml(potion.name)} ${typePill(potion.type)} ${knownTag}</span>
          </span>
          <span class="scan-aside">${potionStatus(row)}</span>
        </summary>
        <div class="fold-body">
          ${effectDetails(potion.effect)}
          ${potionPaths(row)}
        </div>
      </details>`;
    })
    .join("");
  el.innerHTML = `<p class="meta">${rows.length} potions</p>${html}`;
}

function renderPantry() {
  const el = document.getElementById("pantry-results");
  if (!el) return;
  const stock = latestStock;
  if (!stock) return;
  const pantry = stock.pantry;
  if (!pantry) {
    el.innerHTML = "<p class='meta'>No stocking list yet.</p>";
    return;
  }

  const sort = valueOf("pantry-sort");
  const rows = (pantry.ingredients || []).slice();
  rows.sort((a, b) => {
    const name = a.name.localeCompare(b.name);
    if (sort === "name") return name;
    if (sort === "cost") return a.cost - b.cost || name;
    if (sort === "potions") return (b.potions || 0) - (a.potions || 0) || name;
    return Number(a.owned) - Number(b.owned) || a.cost - b.cost || name;
  });

  const list = rows.length
    ? `<ul class="scan-list">${rows
        .map((row) => {
          const used = row.potions === 1 ? "1 potion" : `${row.potions} potions`;
          const aside = row.owned
            ? `<span class="tag ready">Have ×${row.quantity}</span>`
            : `<span class="tag buy">Buy ${formatGold(row.cost)}</span>`;
          return `<li class="scan-row stock-row">
            <div class="scan-main">
              <div class="scan-title">${escapeHtml(row.name)}</div>
              <div class="scan-sub">
                <span class="type-combat">${row.combat}C</span>
                <span class="type-utility">${row.utility}U</span>
                <span class="type-whimsy">${row.whimsy}W</span>
                <span>· ${used}</span>
              </div>
            </div>
            <div class="scan-aside">${aside}</div>
          </li>`;
        })
        .join("")}</ul>`
    : "<p class='meta'>No ingredient set covers a potion yet.</p>";

  const uncovered = pantry.uncovered || [];
  const uncoveredHtml = uncovered.length
    ? `<details class="fold">
        <summary>No mix on the sheet <span class="meta">${uncovered.length}</span></summary>
        <ul class="scan-list">${uncovered
          .map(
            (row) => `<li class="scan-row stock-row">
              <span class="scan-main"><span class="scan-title"><span class="score-badge type-${row.type}">${row.required_score}</span> ${escapeHtml(row.name)} ${typePill(row.type)}</span></span>
            </li>`
          )
          .join("")}</ul>
      </details>`
    : "";

  const buyCount = rows.filter((row) => !row.owned).length;
  el.innerHTML = `
    <div class="stat-row">
      <div class="stat"><span class="stat-num">${rows.length}</span><span class="stat-label">to keep</span></div>
      <div class="stat"><span class="stat-num">${formatGold(pantry.totalCost)}</span><span class="stat-label">for the set</span></div>
      <div class="stat"><span class="stat-num">${formatGold(pantry.buyCost)}</span><span class="stat-label">still to buy</span></div>
    </div>
    <p class="meta">One of each covers ${pantry.covered} potions. You already hold ${pantry.haveCount}, and ${buyCount} still have to be bought. Each potion is judged on its own.</p>
    ${list}
    ${uncoveredHtml}
  `;
}

function renderAll() {
  renderSync(latestStock);
  renderCraftable();
  renderStockList();
  renderPantry();
  renderPotions();
}

document.querySelectorAll(".subtab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".subtab").forEach((other) => other.classList.remove("active"));
    btn.classList.add("active");
    const view = btn.dataset.stockView;
    document.getElementById("stock-view-ingredients").hidden = view !== "ingredients";
    document.getElementById("stock-view-pantry").hidden = view !== "pantry";
  });
});

["craftable-type", "craftable-sort"].forEach((id) => {
  document.getElementById(id)?.addEventListener("change", renderCraftable);
});
["stock-search", "stock-filter", "stock-sort"].forEach((id) => {
  const el = document.getElementById(id);
  el?.addEventListener("input", renderStockList);
  el?.addEventListener("change", renderStockList);
});
document.getElementById("pantry-sort")?.addEventListener("change", renderPantry);
["potion-search", "potion-type", "potion-known", "potion-ready", "potion-sort"].forEach((id) => {
  const el = document.getElementById(id);
  el?.addEventListener("input", renderPotions);
  el?.addEventListener("change", renderPotions);
});

async function loadStock() {
  try {
    const data = await api("/api/foundry/stock");
    latestStock = data.stock;
    renderAll();
  } catch (e) {
    const message = `<p class="alert">${escapeHtml(e.message)}</p>`;
    ["craftable-results", "stock-results", "potion-results"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = message;
    });
  }
}

document.getElementById("check-stock")?.addEventListener("click", async () => {
  const button = document.getElementById("check-stock");
  const status = document.getElementById("stock-status");
  if (!button || button.disabled) return;
  button.disabled = true;
  status.textContent = "Asking the Foundry tab…";
  try {
    const res = await fetch("/api/foundry/refresh", { method: "POST" });
    const data = await res.json();
    if (data.stock) {
      latestStock = data.stock;
      renderAll();
    }
    status.textContent = data.ok ? "Updated from Foundry." : data.error || "Foundry did not answer.";
  } catch (e) {
    status.textContent = e.message;
  } finally {
    button.disabled = false;
  }
});

loadStock();
