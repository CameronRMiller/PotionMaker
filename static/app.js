function typeClass(t) {
  return `type-${t}`;
}

function formatCraftable(c) {
  if (!c.craftable_options || c.craftable_options.length <= 1) {
    return `<span class="${typeClass(c.dominant_type)}">${c.dominant_type} ${c.dominant_score}</span>`;
  }
  const opts = c.craftable_options
    .map((o) => `<span class="${typeClass(o.type)}">${o.type} ${o.score}</span>`)
    .join(", ");
  return `Tied — choose: ${opts}`;
}

function renderCombos(container, combos, potionInfo) {
  if (!combos.length) {
    container.innerHTML = "<p class='meta'>No combinations found for this potion. Check sheet scores or add more ingredients.</p>";
    return;
  }

  const html = combos
    .map((c, i) => {
      const best = i === 0 ? " best" : "";
      const rank = i === 0 ? "<span class='rank'>Cheapest</span>" : `<span class='rank'>#${i + 1}</span>`;
      return `
        <li class="combo-card${best}">
          ${rank}
          <div class="ingredients">${c.ingredients.join(" + ")}</div>
          <div class="stats">
            Totals: <span class="${typeClass("combat")}">${c.combat}C</span>
            <span class="${typeClass("utility")}">${c.utility}U</span>
            <span class="${typeClass("whimsy")}">${c.whimsy}W</span>
            → ${formatCraftable(c)}
          </div>
          <div class="cost">${c.cost} gp</div>
        </li>`;
    })
    .join("");

  let header = "";
  if (potionInfo) {
    header = `<p><strong>${potionInfo.name}</strong> — ${potionInfo.type} ${potionInfo.required_score}${potionInfo.effect ? `<br><span class="meta">${potionInfo.effect}</span>` : ""}</p>`;
  }

  container.innerHTML = `${header}<p class="meta">${combos.length} combination(s) found</p><ul class="combo-list">${html}</ul>`;
}

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok || !data.ok) {
    throw new Error(data.error || res.statusText);
  }
  return data;
}

// Tabs
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`panel-${btn.dataset.tab}`).classList.add("active");
  });
});

// Refresh
document.getElementById("refresh-btn")?.addEventListener("click", async () => {
  const status = document.getElementById("status");
  status.textContent = "Reloading…";
  try {
    await api("/api/refresh", { method: "POST" });
    status.textContent = "Reloaded — refresh the page to update the potion list.";
    setTimeout(() => (status.textContent = ""), 4000);
  } catch (e) {
    status.textContent = e.message;
  }
});

// Craft known potion — grouped picker with hover tooltips
const picker = document.getElementById("potion-picker");
const pickerToggle = document.getElementById("potion-picker-toggle");
const pickerMenu = document.getElementById("potion-picker-menu");
const pickerTooltip = document.getElementById("potion-tooltip");
const craftResults = document.getElementById("craft-results");
const potionInfo = document.getElementById("potion-info");
function showPotionTooltip(option, clientX, clientY) {
  const effect = option.dataset.effect?.trim();
  pickerTooltip.textContent = effect || "No description in sheet.";
  pickerTooltip.hidden = false;
  const pad = 12;
  let left = clientX + pad;
  let top = clientY + pad;
  pickerTooltip.style.left = `${left}px`;
  pickerTooltip.style.top = `${top}px`;
  requestAnimationFrame(() => {
    const rect = pickerTooltip.getBoundingClientRect();
    if (rect.right > window.innerWidth - 8) {
      left = clientX - rect.width - pad;
      pickerTooltip.style.left = `${Math.max(8, left)}px`;
    }
    if (rect.bottom > window.innerHeight - 8) {
      top = clientY - rect.height - pad;
      pickerTooltip.style.top = `${Math.max(8, top)}px`;
    }
  });
}

function hidePotionTooltip() {
  pickerTooltip.hidden = true;
}

function closePotionMenu() {
  if (!pickerMenu) return;
  pickerMenu.hidden = true;
  pickerToggle?.setAttribute("aria-expanded", "false");
}

function openPotionMenu() {
  if (!pickerMenu || pickerToggle?.disabled) return;
  pickerMenu.hidden = false;
  pickerToggle.setAttribute("aria-expanded", "true");
}

async function selectPotion(name, labelText) {
  pickerToggle.textContent = labelText;
  closePotionMenu();
  hidePotionTooltip();

  document.querySelectorAll(".potion-picker-option").forEach((el) => {
    el.classList.toggle("selected", el.dataset.name === name);
  });

  craftResults.innerHTML = "";
  potionInfo.classList.add("hidden");
  if (!name) return;

  craftResults.innerHTML = "<p class='meta'>Searching combinations…</p>";
  try {
    const data = await api(`/api/combos/${encodeURIComponent(name)}`);
    potionInfo.classList.remove("hidden");
    const effectLine = data.potion.effect
      ? `<br><span class="meta">${data.potion.effect}</span>`
      : "";
    potionInfo.innerHTML = `<strong>${data.potion.name}</strong> — <span class="${typeClass(data.potion.type)}">${data.potion.type} ${data.potion.required_score}</span>${effectLine}`;
    renderCombos(craftResults, data.combos, data.potion);
  } catch (e) {
    craftResults.innerHTML = `<p class="alert">${e.message}</p>`;
  }
}

if (picker && pickerToggle && pickerMenu) {
  pickerToggle.addEventListener("click", (e) => {
    e.stopPropagation();
    if (pickerMenu.hidden) openPotionMenu();
    else closePotionMenu();
  });

  document.querySelectorAll(".potion-picker-option").forEach((option) => {
    option.addEventListener("mouseenter", (e) => {
      showPotionTooltip(option, e.clientX, e.clientY);
    });
    option.addEventListener("mousemove", (e) => {
      showPotionTooltip(option, e.clientX, e.clientY);
    });
    option.addEventListener("mouseleave", hidePotionTooltip);
    option.addEventListener("click", (e) => {
      e.stopPropagation();
      const score = option.dataset.score;
      const potionName = option.dataset.name;
      const displayName = option.querySelector(".potion-picker-name")?.textContent || potionName;
      const type = option.dataset.type;
      selectPotion(potionName, `${displayName} (${type} ${score})`);
    });
  });

  document.addEventListener("click", (e) => {
    if (!picker.contains(e.target)) closePotionMenu();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closePotionMenu();
      hidePotionTooltip();
    }
  });
}

// Discovery
document.getElementById("load-discovery")?.addEventListener("click", async () => {
  const el = document.getElementById("discovery-results");
  el.innerHTML = "<p class='meta'>Analyzing undiscovered slots…</p>";
  try {
    const data = await api("/api/discovery");
    if (!data.slots.length) {
      el.innerHTML = "<p class='meta'>No undiscovered slots found. All achievable scores may already be discovered.</p>";
      return;
    }
    el.innerHTML = data.slots
      .map((s) => {
        const combos = (s.cheapest || [])
          .map(
            (c, i) => `
          <li class="combo-card${i === 0 ? " best" : ""}">
            ${i === 0 ? "<span class='rank'>Cheapest</span>" : ""}
            <div class="ingredients">${c.ingredients.join(" + ")}</div>
            <div class="stats">${c.combat}C ${c.utility}U ${c.whimsy}W → ${c.dominant_type} ${c.dominant_score}</div>
            <div class="cost">${c.cost} gp</div>
          </li>`
          )
          .join("");
        return `
          <div class="discovery-slot">
            <h3 class="${typeClass(s.slot.type)}">${s.slot.name}</h3>
            <p class="meta">${s.total_combos} possible mix(es)</p>
            <ul class="combo-list">${combos || "<li class='meta'>No mix found</li>"}</ul>
          </div>`;
      })
      .join("");
  } catch (e) {
    el.innerHTML = `<p class="alert">${e.message}</p>`;
  }
});

// Experiment
document.getElementById("run-experiment")?.addEventListener("click", async () => {
  const el = document.getElementById("experiment-results");
  const type = document.getElementById("exp-type").value;
  const score = parseInt(document.getElementById("exp-score").value, 10);
  el.innerHTML = "<p class='meta'>Searching…</p>";
  try {
    const data = await api("/api/experiment", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type, score }),
    });
    renderCombos(el, data.combos, { name: `Experiment: ${type} ${score}`, type, required_score: score });
  } catch (e) {
    el.innerHTML = `<p class="alert">${e.message}</p>`;
  }
});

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

function ingredientLine(names, using, missing) {
  const have = new Map((using || []).map((row) => [row.name, row.quantity]));
  const buy = new Map((missing || []).map((row) => [row.name, row.cost]));
  return names
    .map((name) => {
      const safe = escapeHtml(name);
      if (have.has(name)) return `${safe} <span class="qty">×${have.get(name)}</span>`;
      if (buy.has(name)) return `${safe} <span class="need">buy ${buy.get(name)} gp</span>`;
      return safe;
    })
    .join(" + ");
}

function potionLabel(potion) {
  const effect = potion.effect
    ? `<div class="meta">${escapeHtml(potion.effect)}</div>`
    : "";
  return `<strong class="${typeClass(potion.type)}">${escapeHtml(potion.name)}</strong> — ${escapeHtml(potion.type)} ${potion.required_score}${effect}`;
}

function renderPills(rows, className, format) {
  if (!rows.length) return "";
  return `<ul class="ingredient-pills">${rows.map((row) => `<li class="pill ${className}">${format(row)}</li>`).join("")}</ul>`;
}

function renderStock(stock) {
  const el = document.getElementById("stock-results");
  if (!el) return;
  if (!stock || !stock.connected) {
    el.innerHTML = "<p class='meta'>No ingredients yet. Open the Foundry game with the helper script installed, then click Check ingredients.</p>";
    return;
  }

  const status = `<p class="meta">${escapeHtml(stock.actorName || "Character")} · ${escapeHtml(stock.containerName || "Alchemy Ingredients")} · ${stock.matchedCount} matched · synced ${escapeHtml(formatSynced(stock.syncedAt))}</p>`;

  const onHand = renderPills(stock.onHand || [], "", (row) => `${escapeHtml(row.name)} <span class="qty">×${row.quantity}</span>`);
  const out = renderPills(stock.outOfStock || [], "out", (row) => `${escapeHtml(row.name)} <span class="qty">×${row.quantity}</span>`);
  const unmatched = renderPills(stock.unmatched || [], "unmatched", (row) => {
    const hint = row.suggestion ? ` <span class="meta">· close to ${escapeHtml(row.suggestion)}</span>` : "";
    return `${escapeHtml(row.name)} <span class="qty">×${row.quantity}</span>${hint}`;
  });

  const craftable = stock.craftable || [];
  const craftableHtml = craftable.length
    ? `<ul class="combo-list">${craftable
        .map((entry, i) => {
          const c = entry.combo;
          return `<li class="combo-card${i === 0 ? " best" : ""}">
            ${i === 0 ? "<span class='rank'>Cheapest</span>" : `<span class='rank'>#${i + 1}</span>`}
            <div>${potionLabel(entry.potion)}</div>
            <div class="ingredients">${ingredientLine(c.ingredients, entry.using, entry.missing)}</div>
            <div class="stats">${c.combat}C ${c.utility}U ${c.whimsy}W → ${formatCraftable(c)}</div>
            <div class="cost">${c.cost} gp in ingredients you have</div>
          </li>`;
        })
        .join("")}</ul>`
    : "<p class='meta'>No discovered potion can be made from what you are holding.</p>";

  const held = (stock.onHand || []).map((row) => ({ name: row.name, quantity: row.quantity }));
  const stockUp = stock.stockUp || [];
  const stockUpHtml = stockUp.length
    ? stockUp
        .map((buy) => {
          const potions = (buy.potions || [])
            .map((entry) => `<li>${potionLabel(entry.potion)}<div class="ingredients">${ingredientLine(entry.combo.ingredients, held, [{ name: buy.name, cost: buy.cost }])}</div></li>`)
            .join("");
          const label = buy.potionsUnlocked === 1 ? "1 potion" : `${buy.potionsUnlocked} potions`;
          return `<article class="combo-card buy-card">
            <h3>${escapeHtml(buy.name)} <span class="cost">${buy.cost} gp</span></h3>
            <p class="meta">Buying one unlocks ${label}</p>
            <ul>${potions}</ul>
          </article>`;
        })
        .join("")
    : "<p class='meta'>No single purchase unlocks another potion.</p>";

  const further = stock.further || [];
  const furtherHtml = further.length
    ? `<ul class="combo-list">${further
        .map((entry) => {
          const missing = (entry.missing || [])
            .map((row) => `${escapeHtml(row.name)} (${row.cost} gp)`)
            .join(", ");
          return `<li class="combo-card">
            <div>${potionLabel(entry.potion)}</div>
            <div class="ingredients">${ingredientLine(entry.combo.ingredients, entry.using, entry.missing)}</div>
            <div class="meta">Buy ${missing}</div>
            <div class="cost">${entry.marginalCost} gp still to spend</div>
          </li>`;
        })
        .join("")}</ul>`
    : "";

  const furtherBlock = further.length
    ? `<h2 class="section-title">Other potions</h2><p class="meta">These need more than one ingredient you do not have. The mix is the smallest gold amount left to spend.</p>${furtherHtml}`
    : "";

  el.innerHTML = `
    ${status}
    <h2 class="section-title">On hand</h2>
    ${onHand || "<p class='meta'>Nothing in the container with quantity 1 or more matches the sheet.</p>"}
    ${out ? `<h2 class="section-title">Out</h2>${out}` : ""}
    ${unmatched ? `<h2 class="section-title">Not on the sheet</h2><p class="meta">These names did not match an ingredient. A close name is only a hint.</p>${unmatched}` : ""}
    <h2 class="section-title">Can craft now</h2>
    ${craftableHtml}
    <h2 class="section-title">Buy next</h2>
    <p class="meta">Ranked by how many potions one purchase unlocks, then by cost.</p>
    ${stockUpHtml}
    ${furtherBlock}
  `;
}

async function loadStock() {
  const el = document.getElementById("stock-results");
  if (!el) return;
  try {
    const data = await api("/api/foundry/stock");
    renderStock(data.stock);
  } catch (e) {
    el.innerHTML = `<p class="alert">${escapeHtml(e.message)}</p>`;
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
    if (data.stock) renderStock(data.stock);
    status.textContent = data.ok ? "Updated from Foundry." : data.error || "Foundry did not answer.";
  } catch (e) {
    status.textContent = e.message;
  } finally {
    button.disabled = false;
  }
});

loadStock();
