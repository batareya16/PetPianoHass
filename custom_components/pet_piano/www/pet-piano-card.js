class PetPianoCard extends HTMLElement {
  constructor() {
    super();
    this._initialized = false;
    this._dragging = {};
    this._pending = false;
    this._pendingTimer = null;
    // entity_id -> expected state; pending clears when HA reports them
    this._expected = {};
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    if (!this._initialized) {
      this._buildDOM();
      this._attachHandlers();
      this._initialized = true;
    }
    this._update();
  }

  setConfig(config) {
    this._config = config;
  }

  static getStubConfig() {
    return { entity_prefix: "pet_piano" };
  }

  // ── helpers ────────────────────────────────────────────────────────────────

  _id(domain, name) {
    return `${domain}.${this._config.entity_prefix || "pet_piano"}_${name}`;
  }

  _state(id, fallback = null) {
    const e = this._hass.states[id];
    return e ? e.state : fallback;
  }

  _num(id, fallback = 0) {
    const v = parseFloat(this._state(id));
    return isNaN(v) ? fallback : v;
  }

  _known(id) {
    const s = this._state(id);
    return s !== null && s !== "unknown" && s !== "unavailable";
  }

  _call(domain, service, data, expect) {
    this._markPending(expect);
    // the service call returns only after the BLE write was verified
    return this._hass.callService(domain, service, data)
      .then(() => setTimeout(() => this._clearPending(), 1500))
      .catch(() => this._clearPending());
  }

  _ago(iso) {
    const t = Date.parse(iso);
    if (isNaN(t)) return "never";
    const s = Math.max(0, Math.round((Date.now() - t) / 1000));
    if (s < 90) return "just now";
    if (s < 5400) return `${Math.round(s / 60)} min ago`;
    if (s < 129600) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
  }

  // ── pending indicator ──────────────────────────────────────────────────────

  _markPending(expect) {
    if (expect) Object.assign(this._expected, expect);
    this._pending = true;
    clearTimeout(this._pendingTimer);
    this._pendingTimer = setTimeout(() => this._clearPending(), 20000);
    this._renderStatus();
  }

  _clearPending() {
    this._pending = false;
    this._expected = {};
    clearTimeout(this._pendingTimer);
    this._pendingTimer = null;
    this._renderStatus();
  }

  _checkPendingResolved() {
    const keys = Object.keys(this._expected);
    if (!this._pending || !keys.length) return;
    const ok = keys.every((id) => {
      const cur = this._state(id);
      return cur !== null && String(cur) === String(this._expected[id]);
    });
    if (ok) this._clearPending();
  }

  // ── DOM ────────────────────────────────────────────────────────────────────

  _buildDOM() {
    const box = "background:var(--secondary-background-color,#f5f5f5);border-radius:8px";
    this.innerHTML = `
<style>
  @keyframes pp-pulse { 0%,100% { opacity:1 } 50% { opacity:.45 } }
  .pp-syncing { animation: pp-pulse 1.2s ease-in-out infinite }
  .pp-chip { flex:1;padding:6px 0;font-size:11px;border-radius:6px;cursor:pointer;font-family:inherit;transition:all .15s }
  .pp-meal input { font-family:inherit;font-size:13px;color:var(--primary-text-color);background:transparent;border:1px solid var(--divider-color,#e0e0e0);border-radius:6px;padding:3px 4px }
  .pp-meal input[type=number] { width:42px;text-align:center }
</style>
<ha-card>
  <div style="padding:16px;font-family:var(--paper-font-body1_-_font-family,Roboto)">

    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px">
      <div style="display:flex;align-items:center;gap:10px">
        <div style="width:38px;height:38px;border-radius:10px;background:var(--primary-color);display:flex;align-items:center;justify-content:center">
          <svg width="22" height="22" viewBox="0 0 20 20" fill="none">
            <rect x="2" y="5" width="16" height="10" rx="1.5" fill="white" opacity=".2"/>
            <rect x="3.5" y="5" width="2" height="7" rx=".4" fill="white" opacity=".9"/>
            <rect x="6.5" y="5" width="2" height="7" rx=".4" fill="white" opacity=".9"/>
            <rect x="9.5" y="5" width="2" height="7" rx=".4" fill="white" opacity=".9"/>
            <rect x="12.5" y="5" width="2" height="7" rx=".4" fill="white" opacity=".9"/>
            <rect x="15.5" y="5" width="1.5" height="7" rx=".4" fill="white" opacity=".9"/>
            <rect x="5" y="5" width="1.5" height="4.5" rx=".3" fill="white"/>
            <rect x="8" y="5" width="1.5" height="4.5" rx=".3" fill="white"/>
            <rect x="13.5" y="5" width="1.5" height="4.5" rx=".3" fill="white"/>
          </svg>
        </div>
        <div>
          <div style="font-size:15px;font-weight:500;color:var(--primary-text-color)">Pet Piano</div>
          <div class="pp-subtitle" style="font-size:11px;color:var(--secondary-text-color)"></div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:6px">
        <button class="pp-clearjam" style="display:none;font-size:11px;padding:3px 8px;border-radius:20px;border:1px solid #e65100;background:transparent;color:#e65100;cursor:pointer;font-family:inherit">Clear jam</button>
        <div class="pp-status" style="font-size:11px;padding:3px 10px;border-radius:20px;font-weight:500"></div>
      </div>
    </div>

    <div style="display:flex;gap:4px;margin-bottom:14px">
      <button class="pp-chip" data-mode="Normal">Normal</button>
      <button class="pp-chip" data-mode="Tutor">Tutor</button>
      <button class="pp-chip" data-mode="Concert">Concert</button>
    </div>

    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
      <div style="${box};padding:10px 12px">
        <div style="font-size:11px;color:var(--secondary-text-color);margin-bottom:4px">Battery</div>
        <div class="pp-bat-val" style="font-size:20px;font-weight:500;color:var(--primary-text-color);line-height:1"></div>
        <div style="height:3px;background:var(--divider-color,#e0e0e0);border-radius:2px;margin-top:6px">
          <div class="pp-bat-bar" style="height:3px;border-radius:2px;width:0%"></div>
        </div>
      </div>
      <div style="${box};padding:10px 12px">
        <div style="font-size:11px;color:var(--secondary-text-color);margin-bottom:4px">Grams today</div>
        <div class="pp-grams-val" style="font-size:20px;font-weight:500;color:var(--primary-text-color);line-height:1"></div>
        <div class="pp-grams-unit" style="font-size:11px;color:var(--secondary-text-color);margin-top:2px">g</div>
      </div>
      <div style="${box};padding:10px 12px">
        <div style="font-size:11px;color:var(--secondary-text-color);margin-bottom:4px">Today</div>
        <div class="pp-portions-val" style="font-size:20px;font-weight:500;color:var(--primary-text-color);line-height:1"></div>
        <div class="pp-limit" style="font-size:11px;color:var(--secondary-text-color);margin-top:2px"></div>
      </div>
    </div>
    <div class="pp-lastfed" style="font-size:11px;color:var(--secondary-text-color);margin-bottom:14px"></div>

    <div style="margin-bottom:14px;padding:10px 14px;${box}">
      <div style="display:flex;align-items:center;gap:10px">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--secondary-text-color)" stroke-width="2" stroke-linecap="round">
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>
        </svg>
        <input class="pp-vol-slider" type="range" min="0" max="7" style="flex:1;accent-color:var(--primary-color);height:4px">
        <div class="pp-vol-label" style="font-size:13px;font-weight:500;color:var(--primary-text-color);min-width:18px;text-align:right"></div>
      </div>
      <div class="pp-vol-bars" style="display:flex;justify-content:space-between;margin-top:4px;padding:0 2px"></div>
    </div>

    <div class="pp-tutor-wrap" style="display:none;margin-bottom:14px;padding:10px 12px;${box}">
      <div style="display:flex;justify-content:space-between;margin-bottom:6px">
        <div style="font-size:12px;color:var(--secondary-text-color)">Tutor level</div>
        <div class="pp-level-label" style="font-size:12px;font-weight:500;color:var(--primary-text-color)"></div>
      </div>
      <input class="pp-level-slider" type="range" min="0" max="7" style="width:100%;accent-color:var(--primary-color)">
    </div>

    <div style="display:flex;gap:6px;margin-bottom:14px">
      <button class="pp-chip" data-opt="melody_assist">Melody assist</button>
      <button class="pp-chip" data-opt="double_note">Double note</button>
    </div>

    <div style="font-size:11px;color:var(--secondary-text-color);margin-bottom:8px;display:flex;align-items:center;justify-content:space-between">
      <span style="text-transform:uppercase;letter-spacing:.05em">Schedule</span>
      <label style="display:flex;align-items:center;gap:6px;cursor:pointer">
        <span class="pp-sched-label" style="font-size:11px"></span>
        <div class="pp-sched-toggle" style="width:28px;height:16px;border-radius:8px;position:relative;cursor:pointer;transition:background .2s">
          <div class="pp-sched-knob" style="position:absolute;top:2px;width:12px;height:12px;border-radius:50%;background:#fff;transition:left .2s"></div>
        </div>
      </label>
    </div>
    <div class="pp-meals" style="display:flex;flex-direction:column;gap:6px;margin-bottom:14px"></div>

    <div style="display:flex;gap:8px">
      <button class="pp-dispense" style="flex:2;padding:9px;border:none;border-radius:8px;background:var(--primary-color);color:#fff;font-size:13px;font-weight:500;cursor:pointer;font-family:inherit;transition:opacity .15s">Dispense now</button>
      <button class="pp-sync" style="flex:1;padding:9px;border:1px solid var(--divider-color,#e0e0e0);border-radius:8px;background:transparent;color:var(--primary-text-color);font-size:13px;cursor:pointer;font-family:inherit">Sync time</button>
    </div>

  </div>
</ha-card>`;

    const barsEl = this.querySelector(".pp-vol-bars");
    this._volBars = [];
    for (let i = 0; i < 8; i++) {
      const b = document.createElement("div");
      b.style.cssText = `width:3px;height:${4 + i * 3}px;border-radius:2px;align-self:flex-end`;
      barsEl.appendChild(b);
      this._volBars.push(b);
    }

    const mealsEl = this.querySelector(".pp-meals");
    for (let n = 1; n <= 3; n++) {
      const row = document.createElement("div");
      row.className = "pp-meal";
      row.dataset.meal = n;
      row.style.cssText = "display:flex;align-items:center;gap:10px;padding:8px 10px;border:1px solid var(--divider-color,#e0e0e0);border-radius:8px";
      row.innerHTML = `
        <div class="meal-dot" title="Enable / disable" style="width:12px;height:12px;border-radius:50%;flex-shrink:0;cursor:pointer"></div>
        <div style="font-size:12px;color:var(--secondary-text-color);width:44px;flex-shrink:0">Meal ${n}</div>
        <input class="meal-time" type="time" step="900" style="flex:1">
        <div style="font-size:11px;color:var(--secondary-text-color)">portions</div>
        <input class="meal-size" type="number" min="0" max="31">`;
      mealsEl.appendChild(row);
    }
  }

  _attachHandlers() {
    const q = (s) => this.querySelector(s);

    const dispense = q(".pp-dispense");
    dispense.onclick = () => {
      dispense.textContent = "Dispensing…";
      dispense.disabled = true;
      this._call("button", "press", { entity_id: this._id("button", "dispense_now") })
        .finally(() => setTimeout(() => { dispense.textContent = "Dispense now"; dispense.disabled = false; }, 2000));
    };

    const sync = q(".pp-sync");
    sync.onclick = () => {
      sync.textContent = "Syncing…";
      this._call("button", "press", { entity_id: this._id("button", "sync_rtc") })
        .finally(() => setTimeout(() => { sync.textContent = "Sync time"; }, 1500));
    };

    q(".pp-clearjam").onclick = () =>
      this._call("button", "press", { entity_id: this._id("button", "clear_motor_jam") });

    q(".pp-sched-toggle").onclick = () => this._toggle(this._id("switch", "schedule"));

    this.querySelectorAll("[data-opt]").forEach((btn) => {
      btn.onclick = () => this._toggle(this._id("switch", btn.dataset.opt));
    });

    const slider = (cls, key, entity, onInput) => {
      const el = q(cls);
      const start = () => (this._dragging[key] = true);
      el.addEventListener("mousedown", start);
      el.addEventListener("touchstart", start);
      if (onInput) el.oninput = (e) => onInput(parseInt(e.target.value));
      el.onchange = (e) => {
        this._dragging[key] = false;
        const value = parseInt(e.target.value);
        this._call("number", "set_value", { entity_id: this._id("number", entity), value },
          { [this._id("number", entity)]: value });
      };
    };
    slider(".pp-vol-slider", "vol", "volume", (v) => this._updateVolUI(v));
    slider(".pp-level-slider", "level", "tutor_level", (v) => {
      q(".pp-level-label").textContent = v + "/7";
    });

    this.querySelectorAll("[data-mode]").forEach((btn) => {
      btn.onclick = () =>
        this._call("select", "select_option",
          { entity_id: this._id("select", "mode"), option: btn.dataset.mode },
          { [this._id("select", "mode")]: btn.dataset.mode });
    });

    this.querySelectorAll(".pp-meal").forEach((row) => {
      const n = row.dataset.meal;
      row.querySelector(".meal-dot").onclick = () => this._toggle(this._id("switch", `meal_${n}`));
      row.querySelector(".meal-time").onchange = (e) => {
        if (!e.target.value) return;
        this._call("time", "set_value",
          { entity_id: this._id("time", `meal_${n}_time`), time: e.target.value + ":00" });
      };
      row.querySelector(".meal-size").onchange = (e) => {
        const value = Math.max(0, Math.min(31, parseInt(e.target.value) || 0));
        this._call("number", "set_value",
          { entity_id: this._id("number", `meal_${n}_portion_size`), value },
          { [this._id("number", `meal_${n}_portion_size`)]: value });
      };
    });
  }

  _toggle(id) {
    const on = this._state(id) === "on";
    this._call("switch", on ? "turn_off" : "turn_on", { entity_id: id }, { [id]: on ? "off" : "on" });
  }

  _updateVolUI(val) {
    this.querySelector(".pp-vol-label").textContent = val;
    this._volBars.forEach((b, i) => {
      b.style.background = i <= val ? "var(--primary-color)" : "var(--divider-color,#e0e0e0)";
    });
  }

  // ── render ─────────────────────────────────────────────────────────────────

  _update() {
    this._checkPendingResolved();
    const q = (s) => this.querySelector(s);

    const mode = this._state(this._id("select", "mode"), "Normal");
    this._offline = mode === "unavailable";

    const wallPower = this._state(this._id("binary_sensor", "wall_power")) === "on";
    const battery = this._known(this._id("sensor", "battery")) ? this._num(this._id("sensor", "battery")) : null;
    const volume = this._num(this._id("number", "volume"), 0);
    const level = this._num(this._id("number", "tutor_level"), 0);
    const portions = this._num(this._id("sensor", "portions_today"), 0);
    const total = this._num(this._id("sensor", "portions_total"), 0);
    const maxPortions = this._num(this._id("number", "max_portions_per_day"), 255);
    const gramsId = this._id("sensor", "grams_today");
    const schedOn = this._state(this._id("switch", "schedule")) === "on";
    const lastFedId = this._id("sensor", "last_fed");

    q(".pp-subtitle").textContent = `${wallPower ? "Wall power" : "Battery"} · Vol ${volume}/7`;
    this._motorJam = this._state(this._id("binary_sensor", "motor_jam")) === "on";
    q(".pp-clearjam").style.display = this._motorJam ? "" : "none";
    this._renderStatus();

    this.querySelectorAll("[data-mode]").forEach((btn) => {
      this._styleChip(btn, mode === btn.dataset.mode);
    });
    this.querySelectorAll("[data-opt]").forEach((btn) => {
      this._styleChip(btn, this._state(this._id("switch", btn.dataset.opt)) === "on");
    });

    // battery: the device reports nothing useful while on the adapter
    const batVal = q(".pp-bat-val");
    const batBar = q(".pp-bat-bar");
    if (battery === null) {
      batVal.innerHTML = wallPower ? `<span style="font-size:14px">AC</span>` : "—";
      batBar.style.width = wallPower ? "100%" : "0%";
      batBar.style.background = "var(--success-color,#4caf50)";
    } else {
      batVal.innerHTML = `${battery}<span style="font-size:12px">%</span>`;
      batBar.style.width = battery + "%";
      batBar.style.background = battery > 30 ? "var(--success-color,#4caf50)" : battery > 15 ? "#ff9800" : "#f44336";
    }

    const grams = this._known(gramsId) ? parseFloat(this._state(gramsId)) : null;
    q(".pp-grams-val").textContent = grams !== null ? grams : "—";
    q(".pp-grams-unit").style.visibility = grams !== null ? "visible" : "hidden";

    q(".pp-portions-val").textContent = portions;
    q(".pp-limit").textContent = maxPortions >= 255 ? "no limit" : `of ${maxPortions}`;

    q(".pp-lastfed").textContent = this._known(lastFedId)
      ? `Last fed ${this._ago(this._state(lastFedId))} · ${total} portions in total`
      : `No feeding seen yet · ${total} portions in total`;

    if (!this._dragging.vol) {
      q(".pp-vol-slider").value = volume;
      this._updateVolUI(volume);
    }

    q(".pp-tutor-wrap").style.display = mode === "Tutor" ? "" : "none";
    if (mode === "Tutor" && !this._dragging.level) {
      q(".pp-level-slider").value = level;
      q(".pp-level-label").textContent = level + "/7";
    }

    q(".pp-sched-label").textContent = schedOn ? "On" : "Off";
    q(".pp-sched-toggle").style.background = schedOn ? "var(--primary-color)" : "var(--divider-color,#ccc)";
    q(".pp-sched-knob").style.left = schedOn ? "14px" : "2px";

    this.querySelectorAll(".pp-meal").forEach((row) => {
      const n = row.dataset.meal;
      const on = this._state(this._id("switch", `meal_${n}`)) === "on";
      row.querySelector(".meal-dot").style.background = on ? "var(--primary-color)" : "var(--divider-color,#e0e0e0)";
      row.style.opacity = on ? "1" : ".6";
      const timeEl = row.querySelector(".meal-time");
      const sizeEl = row.querySelector(".meal-size");
      const t = this._state(this._id("time", `meal_${n}_time`));
      if (t && document.activeElement !== timeEl && /^\d\d:\d\d/.test(t)) timeEl.value = t.slice(0, 5);
      if (document.activeElement !== sizeEl) sizeEl.value = this._num(this._id("number", `meal_${n}_portion_size`), 0);
    });
  }

  _styleChip(btn, active) {
    btn.style.border = `1px solid ${active ? "var(--primary-color)" : "var(--divider-color,#e0e0e0)"}`;
    btn.style.background = active ? "var(--primary-color)" : "transparent";
    btn.style.color = active ? "#fff" : "var(--secondary-text-color)";
  }

  _renderStatus() {
    const status = this.querySelector(".pp-status");
    if (!status) return;
    status.className = "pp-status";
    let text, bg, fg;
    if (this._pending) {
      text = "Syncing…"; bg = "#fff8e1"; fg = "#f57f17";
      status.className = "pp-status pp-syncing";
    } else if (this._offline) {
      text = "Offline"; bg = "#fbe9e7"; fg = "#b71c1c";
    } else if (this._motorJam) {
      text = "Motor jam!"; bg = "#fff3e0"; fg = "#e65100";
    } else {
      text = "Online"; bg = "#e8f5e9"; fg = "#2e7d32";
    }
    status.textContent = text;
    status.style.cssText = `font-size:11px;padding:3px 10px;border-radius:20px;font-weight:500;background:${bg};color:${fg}`;
  }

  getCardSize() { return 7; }
}

customElements.define("pet-piano-card", PetPianoCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "pet-piano-card",
  name: "Pet Piano",
  description: "Control card for Pet Piano BLE device",
  preview: true,
});
