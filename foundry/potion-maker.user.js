// ==UserScript==
// @name         Potion Maker Foundry Link
// @namespace    https://potion.cameronrmiller.com
// @version      1.0.0
// @description  Push the Alchemy Ingredients container to Potion Maker while this Foundry tab is open
// @match        https://elthan.forge-vtt.com/game*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        unsafeWindow
// @connect      potion.cameronrmiller.com
// @connect      127.0.0.1
// @connect      localhost
// ==/UserScript==

/*
 * Install once in Tampermonkey or Violentmonkey, then reload the Foundry game.
 * The script asks for FOUNDRY_SYNC_TOKEN the first time. Set that same value
 * on the Potion Maker server (Render env var, or .env locally).
 *
 * Local testing: change SERVER_ORIGIN to http://127.0.0.1:5000
 */
(function () {
  "use strict";

  const ACTOR_ID = "MUWqVluqwRhNCv7V";
  const CONTAINER_ID = "EeuKkypisW2w7xtV";
  const SERVER_ORIGIN = "https://potion.cameronrmiller.com";

  let started = false;
  let askedForToken = false;
  let authFailed = false;
  let inFlight = 0;
  let pushChain = Promise.resolve();

  function getToken() {
    let token = GM_getValue("token", "");
    if (!token && !askedForToken) {
      askedForToken = true;
      token = (prompt("Potion Maker sync token (FOUNDRY_SYNC_TOKEN from the server):", "") || "").trim();
      if (token) GM_setValue("token", token);
    }
    return (token || "").trim();
  }

  function request(method, path, body) {
    const token = getToken();
    if (!token) return Promise.resolve(null);
    return new Promise((resolve) => {
      GM_xmlhttpRequest({
        method,
        url: SERVER_ORIGIN.replace(/\/$/, "") + path,
        headers: {
          "Content-Type": "application/json",
          "X-Potion-Token": token,
        },
        data: body ? JSON.stringify(body) : undefined,
        timeout: 10000,
        onload: (res) => {
          if (res.status === 401 && !authFailed) {
            authFailed = true;
            GM_setValue("token", "");
            alert("Potion Maker rejected the sync token. Reload the game and enter the token that matches FOUNDRY_SYNC_TOKEN.");
          }
          try {
            resolve(JSON.parse(res.responseText));
          } catch (e) {
            resolve(null);
          }
        },
        onerror: () => resolve(null),
        ontimeout: () => resolve(null),
      });
    });
  }

  function readContainer() {
    const game = unsafeWindow.game;
    if (!game || !game.ready || !game.actors) return null;
    const actor = game.actors.get(ACTOR_ID);
    if (!actor) return null;
    const container = actor.items.get(CONTAINER_ID);
    if (!container) return null;

    const all = actor.items.contents || Array.from(actor.items);
    const inside = new Set();
    let grew = true;
    while (grew) {
      grew = false;
      for (const item of all) {
        if (!item || inside.has(item.id)) continue;
        const parent = item.system && item.system.container;
        if (!parent) continue;
        if (parent === CONTAINER_ID || inside.has(parent)) {
          inside.add(item.id);
          grew = true;
        }
      }
    }

    const totals = new Map();
    for (const id of inside) {
      const item = actor.items.get(id);
      if (!item || item.type === "container") continue;
      const name = (item.name || "").trim();
      if (!name) continue;
      const qty = Number(item.system && item.system.quantity != null ? item.system.quantity : 0);
      totals.set(name, (totals.get(name) || 0) + (Number.isFinite(qty) ? qty : 0));
    }

    return {
      actorName: actor.name || "",
      containerName: container.name || "Alchemy Ingredients",
      items: Array.from(totals, ([name, quantity]) => ({ name, quantity })),
    };
  }

  function pushNow(reason) {
    const payload = readContainer();
    if (!payload) return Promise.resolve(null);
    if (reason) payload.reason = reason;
    return request("POST", "/api/foundry/sync", payload).then((data) => {
      if (data && data.ok) {
        console.info("[Potion Maker] synced " + payload.items.length + " ingredient stacks");
      }
      return data;
    });
  }

  function push(reason) {
    if (inFlight && reason !== "refresh") return pushChain;
    inFlight += 1;
    pushChain = pushChain
      .then(() => pushNow(reason))
      .finally(() => {
        inFlight -= 1;
      });
    return pushChain;
  }

  function poll() {
    request("GET", "/api/foundry/poll").then((data) => {
      if (data && data.refresh) push("refresh");
    });
  }

  function start() {
    if (started) return;
    started = true;
    push();
    setInterval(() => push(), 5000);
    setInterval(poll, 2000);
    const Hooks = unsafeWindow.Hooks;
    if (Hooks) {
      Hooks.on("createItem", () => push());
      Hooks.on("updateItem", () => push());
      Hooks.on("deleteItem", () => push());
    }
  }

  function boot() {
    const game = unsafeWindow.game;
    const Hooks = unsafeWindow.Hooks;
    if (!game || !Hooks) {
      setTimeout(boot, 1000);
      return;
    }
    if (game.ready) start();
    else Hooks.once("ready", start);
  }

  boot();
})();
