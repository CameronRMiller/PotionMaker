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
