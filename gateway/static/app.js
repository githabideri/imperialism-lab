// Imperialism Lab — browser client (v0: polling; no game logic in JS).
const BASE = location.origin + location.pathname.replace(/\/$/, "");
const $ = (id) => document.getElementById(id);

const TERRAIN_COLORS = {
  water: "#123c5e", forest: "#1e4d2b", plain: "#3d5223",
  hills: "#4d4433", mountain: "#5a5650", desert: "#6b5a2e",
  tundra: "#5d6d6d", ice: "#7f93a3", swamp: "#2e4436",
};
const NATION_COLORS = [
  "#4f7dd9", "#d94f4f", "#e8e8e8", "#c9a227",
  "#7a5299", "#d97d4f", "#3fae8a",
];

const state = {
  token: localStorage.getItem("imp-token") || "",
  map: null,
  phase: null,
  civilians: [],
  moveUnit: null,
};
if (state.token) $("token").value = state.token;
$("token").addEventListener("change", () => {
  state.token = $("token").value.trim();
  localStorage.setItem("imp-token", state.token);
});

async function api(path, body) {
  const res = await fetch(BASE + path, {
    method: body ? "POST" : "GET",
    headers: {
      "content-type": "application/json",
      ...(state.token ? { authorization: "Bearer " + state.token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const j = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(j.error || res.status), { status: res.status, j });
  return j;
}

function drawMap() {
  const c = $("map"), ctx = c.getContext("2d");
  ctx.clearRect(0, 0, c.width, c.height);
  if (!state.map) return;
  const { width, height, tiles } = state.map;
  const cw = c.width / width, ch = c.height / height;
  for (const t of tiles) {
    ctx.fillStyle =
      t.owner !== null && t.owner >= 0 && t.owner < 7 ? NATION_COLORS[t.owner]
      : (TERRAIN_COLORS[t.terrain] || "#333");
    ctx.fillRect(t.x * cw, t.y * ch, cw, ch);
    if (t.city) {
      ctx.fillStyle = "#fff";
      ctx.fillRect(t.x * cw + cw / 2 - 1, t.y * ch + ch / 2 - 1, 2, 2);
    }
  }
}

$("map").addEventListener("click", (e) => {
  if (!state.map) return;
  const r = $("map").getBoundingClientRect();
  const x = Math.floor(((e.clientX - r.left) / r.width) * state.map.width);
  const y = Math.floor(((e.clientY - r.top) / r.height) * state.map.height);
  if (x < 0 || y < 0 || x >= state.map.width || y >= state.map.height) return;
  const tile = y * state.map.width + x;
  if (state.phase === "CapitalSelection") {
    sendCommand("confirm_capital_site", { tile });
    return;
  }
  if (state.moveUnit) {
    moveCivilian(state.moveUnit, tile);
  }
});

async function moveCivilian(unit, tile) {
  const hint = $("movehint");
  try {
    const a = await api(`/v1/games/local/civilians/${unit}/action/${tile}`);
    if (!a.is_move) {
      hint.textContent = `tile ${tile}: not a move — ${a.detail || a.action} (no unit moved)`;
      return;
    }
    const r = await api("/v1/games/local/commands", {
      action: "move_civilian",
      args: { unit, tile },
      request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()),
    });
    hint.textContent = `unit ${unit} moved to tile ${tile} (rev ${r.revision})`;
  } catch (err) {
    const d = (err.j && err.j.detail) ? err.j.detail
      : (err.j && err.j.phase) ? (err.j.error + " in phase " + err.j.phase)
      : err.message;
    hint.textContent = `move failed: ${d}`;
  }
  refresh();
}

function renderCivilians(list) {
  state.civilians = list || [];
  const sel = $("moveunit");
  if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = '<option value="">—</option>' + state.civilians
    .map((c) => `<option value="${c.unit}">${c.unit} ${c.type} (${c.x},${c.y}) o${c.owner} ${c.order}</option>`)
    .join("");
  sel.value = cur;
  state.moveUnit = sel.value === "" ? null : parseInt(sel.value, 10);
}

function sendCommand(action, args) {
  const req = {
    action,
    args: args || {},
    request_id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()),
  };
  api("/v1/games/local/commands", req)
    .then((r) => { $("status").textContent = "ok rev " + r.revision + " → " + ((r.body && r.body.stop_after) || "applied"); refresh(); })
    .catch((e) => { $("status").textContent = "rejected: " + (e.j && e.j.detail || e.message || e.status); });
}

function renderTurn(obs) {
  const t = obs.turn;
  $("turninfo").innerHTML = [
    ["turn", t.economic_turn],
    ["year", t.diplomacy_year_term_raw],
    ["difficulty", t.difficulty],
    ["nation", t.active_nation_name + " (" + t.active_nation + ")"],
    ["revision", obs.revision],
  ].map(([k, v]) => `<dt>${k}</dt><dd>${v ?? "—"}</dd>`).join("");
  $("meta").textContent = "s" + t.scenario_map + " · " + t.phase;
  $("stopbox").textContent =
    "phase " + t.phase + " (" + t.phase_code + ")" +
    (obs.continuation_active ? " · continuation active" : "");
  if (obs.pending_decision && obs.pending_decision !== null) {
    $("stopbox").textContent += "\n" + JSON.stringify(obs.pending_decision);
  }
  const box = $("actions");
  box.innerHTML = "";
  for (const a of obs.legal_actions || []) {
    const btn = document.createElement("button");
    btn.textContent = a.action;
    btn.title = a.effect || "";
    if (a.action === "confirm_capital_site") {
      btn.textContent = "click the map to place the capital";
      btn.classList.add("hint");
      box.appendChild(btn);
      const hint = document.createElement("div");
      hint.className = "hint";
      hint.textContent = "click a tile owned by your nation to place the capital there";
      box.appendChild(hint);
    } else if (a.action === "finish_player_orders") {
      btn.onclick = () => sendCommand(a.action, { turn_alerts: false });
      box.appendChild(btn);
    } else if (a.action === "name_pending_town") {
      const suggested = document.createElement("button");
      suggested.textContent = "name the new town (use suggested name)";
      suggested.onclick = () => sendCommand(a.action, { use_suggestion: true });
      box.appendChild(suggested);
      const custom = document.createElement("button");
      custom.textContent = "name the new town (custom name)";
      custom.onclick = () => {
        const name = prompt("Name for the new town:", "");
        if (name && name.trim()) sendCommand(a.action, { name: name.trim() });
      };
      box.appendChild(custom);
    } else if (a.action === "answer_trade_offer") {
      btn.onclick = () => sendCommand(a.action, { quantity: 0, stop_buying: true });
      box.appendChild(btn);
    } else if (a.action === "set_city_order") {
      btn.textContent = "set city order";
      btn.title = a.effect || "";
      box.appendChild(btn);
      const sel = document.createElement("select");
      for (const name of ["item:fabric","item:lumber","item:paper","item:steel","item:fuel","item:clothing","item:furniture","item:hardware","item:arms","food_processing","power_plant","transport_capacity","population_growth"]) {
        const opt = document.createElement("option");
        opt.value = name;
        opt.textContent = name;
        sel.appendChild(opt);
      }
      box.appendChild(sel);
      const qty = document.createElement("input");
      qty.type = "number";
      qty.min = "0";
      qty.value = "1";
      qty.style.width = "60px";
      box.appendChild(qty);
      const go = document.createElement("button");
      go.textContent = "apply order";
      go.onclick = () => sendCommand(a.action, { order: sel.value, quantity: parseInt(qty.value || "0", 10) });
      box.appendChild(go);
    } else {
      btn.onclick = () => sendCommand(a.action, {});
      box.appendChild(btn);
    }
  }
  // Read-only city-order readout (quantities vs. retail limits).
  const co = $("cityorders");
  if (co) {
    co.innerHTML = (obs.city_orders || [])
      .map((o2) => `<li>${o2.order}: ${o2.quantity}/${o2.maximum} (${o2.constraint})</li>`)
      .join("");
  }
  // Deal book summary on demand (read-only report).
  const db = $("dealbook");
  if (db && !db._wired) {
    db._wired = true;
    db.onclick = async () => {
      try {
        const j = await api("/v1/observation/deal-book");
        const t = j.totals || {};
        $("stopbox").textContent = "deal book totals: " + JSON.stringify(t) +
          " · sold groups: " + (j.sold || []).length + " · bought groups: " + (j.bought || []).length;
      } catch (e) {
        $("stopbox").textContent = "deal book error: " + e.message;
      }
    };
  }
}

function renderEvents(ev) {
  const ol = $("events");
  ol.innerHTML = (ev.events || [])
    .slice(-30)
    .map((e) => `<li>#${e.seq} ${e.action} → ${e.stop_after}</li>`)
    .join("");
}

async function refresh() {
  try {
    const [obs, map, ev, civ] = await Promise.all([
      api("/v1/games/local/observation"),
      api("/v1/games/local/map"),
      api("/v1/games/local/events"),
      api("/v1/games/local/civilians").catch(() => ({ civilians: [] })),
    ]);
    state.phase = obs.turn.phase;
    state.map = map;
    renderCivilians(civ.civilians);
    renderTurn(obs);
    drawMap();
    renderEvents(ev);
    $("status").textContent = "ok · rev " + obs.revision;
  } catch (e) {
    $("status").textContent = e.status === 401 ? "token required" : "error: " + e.message;
  }
}

async function health() {
  try {
    const h = await api("/v1/health");
    $("status").textContent = "up · " + h.phase + " · turn " + h.economic_turn;
  } catch (e) {
    $("status").textContent = "down";
  }
}

$("moveunit").addEventListener("change", () => {
  state.moveUnit = $("moveunit").value === "" ? null : parseInt($("moveunit").value, 10);
  $("movehint").textContent = state.moveUnit ? `unit ${state.moveUnit}: click a destination tile on the map` : "pick a unit, then click a destination tile on the map";
});
refresh();
health();
setInterval(refresh, 3000);
setInterval(health, 10000);
