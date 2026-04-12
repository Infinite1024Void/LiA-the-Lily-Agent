// lily-hmip-schedule-card.js — lily-agent
// HmIP Schedule Card: Tagesansicht + Editor-Dialog + Wochenuebersicht
// Design: Clean, linear, HmIP-App-nah. Gruen #10B981.
// Write: homematicip_local.set_schedule_weekday · P1–P6, Default: aktives Profil, Fallback P1.

class LilyHmipScheduleCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._selectedDay = null;
    this._saving = false;
    this._error = "";
    this._dirty = false;
    this._initialRenderDone = false;
    this._view = "day"; // "day" | "week" | "editor" | "paste-target"
    this._historyData = null;
    this._editorPeriods = [];
    this._editorBase = 17;
    this._selectedProfile = null; // wird beim ersten hass-Update gesetzt
    this._profileLoading = false;
    this._profileTimeoutId = null;
    this._pendingSave = false;
    this._pendingSaveTimeout = null;
    this._pasteTargets = null;
    this._historyRetried = false;
    this._lastScheduleKey = null;
    this._copySourceDay = null;
  }

  _esc(s) {
    if (s == null) return "";
    return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity erforderlich");
    this._config = { title: "", ...config };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._selectedDay) this._selectedDay = this._todayKey();
    // Default-Profil aus Entity setzen (einmalig)
    if (!this._selectedProfile) {
      this._selectedProfile = this._activeProfile() || "P1";
    }
    if (!this._initialRenderDone) {
      if (!this._stateObj()) return; // Entity noch nicht verfuegbar
      this._initialRenderDone = true;
      this._render();
      this._fetchHistory();
      return;
    }
    // Profilwechsel — warten bis neue schedule_data da sind, dann einmal voll rendern
    // Pills immer live updaten (auch während Profilwechsel)
    if (this._view === "day") this._updatePills();
    if (this._profileLoading) {
      const current = this._activeProfile();
      if (current === this._selectedProfile) {
        this._profileLoading = false;
        if (this._profileTimeoutId) { clearTimeout(this._profileTimeoutId); this._profileTimeoutId = null; }
        this._render();
      }
      return;
    }
    // schedule_data Change Detection — viewunabhaengig
    const schedKey = JSON.stringify(this._attrs().schedule_data || {});
    if (schedKey !== this._lastScheduleKey) {
      this._lastScheduleKey = schedKey;
      if (this._pendingSave) this._pendingSave = false;
      if (this._view === "day" || this._view === "week") this._render();
    }
  }

  _updatePills() {
    const stateObj = this._stateObj();
    if (!stateObj) return;
    const attrs = this._attrs();
    const pills = this.shadowRoot.querySelectorAll(".pill .value");
    if (pills.length >= 3) {
      pills[0].textContent = (attrs.current_temperature ?? "–") + " °C";
      pills[1].textContent = (attrs.temperature ?? "–") + " °C";
      pills[2].textContent = stateObj.state || "–";
    }
  }

  disconnectedCallback() {
    if (this._profileTimeoutId) { clearTimeout(this._profileTimeoutId); this._profileTimeoutId = null; }
    if (this._pendingSaveTimeout) { clearTimeout(this._pendingSaveTimeout); this._pendingSaveTimeout = null; }
    if (this._historyRetryTimeout) { clearTimeout(this._historyRetryTimeout); this._historyRetryTimeout = null; }
  }

  getCardSize() {
    const mode = this._config?.mode || "full";
    return mode === "compact" ? 2 : mode === "medium" ? 3 : 6;
  }

  _stateObj() { return this._hass?.states?.[this._config.entity] || null; }
  _attrs()    { return this._stateObj()?.attributes || {}; }

  _todayKey() {
    return ["SUNDAY","MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY"][new Date().getDay()];
  }

  _dayLabels() {
    return { MONDAY:"Mo", TUESDAY:"Di", WEDNESDAY:"Mi", THURSDAY:"Do",
             FRIDAY:"Fr", SATURDAY:"Sa", SUNDAY:"So" };
  }

  _displayDay(day) {
    return { MONDAY:"Montag", TUESDAY:"Dienstag", WEDNESDAY:"Mittwoch",
             THURSDAY:"Donnerstag", FRIDAY:"Freitag", SATURDAY:"Samstag",
             SUNDAY:"Sonntag" }[day] || day;
  }

  _availableProfiles() {
    const profiles = this._attrs().available_profiles;
    const valid = /^P[1-6]$/;
    if (Array.isArray(profiles) && profiles.length)
      return profiles.map(String).filter(p => valid.test(p)).sort();
    return ["P1", "P2", "P3", "P4", "P5", "P6"];
  }

  _activeProfile() {
    return this._attrs().current_schedule_profile || this._attrs().active_profile || null;
  }

  _profile() { return this._selectedProfile; }

  _isWired() {
    const iface = this._attrs().interface_id || "";
    const model = this._attrs().model || "";
    return iface.includes("Wired") || model.startsWith("HmIPW");
  }

  _schedule() { return this._attrs().schedule_data || {}; }

  _dayData(day) {
    const d = this._schedule()[day];
    return (d && typeof d === "object" && !Array.isArray(d)) ? d : { base_temperature: 17.0, periods: [] };
  }

  _timeToMin(v) {
    if (!/^\d{2}:\d{2}$/.test(v || "")) return null;
    const [hh, mm] = v.split(":").map(Number);
    if (hh === 24 && mm === 0) return 1440;
    if (hh > 23 || mm > 59) return null;
    return hh * 60 + mm;
  }

  _minToTime(m) {
    const c = Math.max(0, Math.min(1440, Number(m) || 0));
    if (c === 1440) return "24:00";
    return `${String(Math.floor(c/60)).padStart(2,"0")}:${String(c%60).padStart(2,"0")}`;
  }

  _normalizePeriods(periods) {
    return [...(periods||[])]
      .map(p => ({ starttime: p.starttime, endtime: p.endtime, temperature: Number(p.temperature) }))
      .filter(p => this._timeToMin(p.starttime) !== null
                && this._timeToMin(p.endtime)   !== null
                && !Number.isNaN(p.temperature))
      .sort((a,b) => this._timeToMin(a.starttime) - this._timeToMin(b.starttime));
  }

  _buildSegments(dayData) {
    const base = Number(dayData.base_temperature ?? 17);
    const periods = this._normalizePeriods(dayData.periods);
    const segs = [];
    let cursor = 0;
    for (const p of periods) {
      const s = this._timeToMin(p.starttime), e = this._timeToMin(p.endtime);
      if (s === null || e === null || e <= s) continue;
      if (s > cursor) segs.push({ start: cursor, end: s, temperature: base, kind: "base" });
      segs.push({ start: s, end: e, temperature: Number(p.temperature), kind: "period" });
      cursor = e;
    }
    if (!segs.length) return [{ start: 0, end: 1440, temperature: base, kind: "base" }];
    if (cursor < 1440) segs.push({ start: cursor, end: 1440, temperature: base, kind: "base" });
    return segs;
  }

  // ── History API ──
  async _fetchHistory() {
    // Config-Override oder automatische Ableitung aus Entity-Name
    const sensor = this._config.temperature_sensor
      || this._config.entity.replace(/^climate\./, "sensor.") + "_temperatur";
    const state = this._hass?.states?.[sensor];
    if (!state) {
      // Sensor noch nicht geladen — einmal nach 5s erneut versuchen
      if (!this._historyRetried) {
        this._historyRetried = true;
        this._historyRetryTimeout = setTimeout(() => this._fetchHistory(), 5000);
      }
      return;
    }
    try {
      const now = new Date();
      const start = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0).toISOString();
      const resp = await this._hass.callApi("GET", `history/period/${start}?filter_entity_id=${encodeURIComponent(sensor)}&minimal_response&no_attributes`);
      if (resp && resp[0]) {
        this._historyData = resp[0]
          .map(s => {
            const ts = new Date(s.lc || s.last_changed || s.lu || s.last_updated);
            return { min: ts.getHours()*60 + ts.getMinutes(), temp: Number(s.s || s.state) };
          })
          .filter(d => !isNaN(d.temp) && !isNaN(d.min));
        // History kam nach Initial-Render — einmal nachrendern fuer Ist-Kurve (nur wenn nicht im Editor)
        if (this._view === "day" || this._view === "week") this._render();
      }
    } catch(e) { console.warn("lily-hmip-schedule-card: History fetch failed:", e?.message || e); }
  }

  // ── SVG Graph ──
  // mode: "compact" (Wochenübersicht), "medium" (Raum-Dashboard), "full" (Day-View/Editor) · boolean legacy: true→compact, false→full
  _graph(dayData, mode) {
    if (typeof mode === "boolean") mode = mode ? "compact" : "full"; // Rückwärtskompatibilität
    const segs = this._buildSegments(dayData);
    const temps = segs.map(s => s.temperature);
    // History-Temps nur einbeziehen wenn Ist-Kurve gezeichnet wird (nicht compact, nur heute)
    const isToday = (this._selectedDay === this._todayKey());
    const showIst = this._historyData && this._historyData.length > 1 && mode !== "compact" && isToday;
    const histTemps = showIst ? this._historyData.map(h => h.temp) : [];
    const allTemps = [...temps, ...histTemps];
    const minT = Math.min(...allTemps, 15), maxT = Math.max(...allTemps, 25);
    const sizes = { compact: { W:280, H:60, pL:22, pR:4, pT:4, pB:14 },
                    medium:  { W:320, H:90, pL:22, pR:8, pT:6, pB:18 },
                    full:    { W:320, H:120, pL:24, pR:8, pT:8, pB:20 } };
    const s = sizes[mode] || sizes.full;
    const sX = s.W-s.pL-s.pR, sY = s.H-s.pT-s.pB;
    const now = new Date(), nowMin = now.getHours()*60 + now.getMinutes();
    const x = m => s.pL + (m/1440)*sX;
    const y = t => s.pT + (maxT===minT ? sY/2 : ((maxT-t)/(maxT-minT))*sY);

    // Soll-Kurve (gruen, Stufen)
    let sollPath = ""; let first = true;
    for (const seg of segs) {
      const x1=x(seg.start), x2=x(seg.end), yy=y(seg.temperature);
      if (first) { sollPath += `M ${x1} ${yy} `; first=false; }
      sollPath += `L ${x1} ${yy} L ${x2} ${yy} `;
    }

    // Ist-Kurve — medium + full, nur fuer heute
    let istPath = "";
    if (showIst) {
      istPath = `M ${x(this._historyData[0].min)} ${y(this._historyData[0].temp)} `;
      for (let i = 1; i < this._historyData.length; i++) {
        istPath += `L ${x(this._historyData[i].min)} ${y(this._historyData[i].temp)} `;
      }
    }

    const ticks=[0,360,720,1080,1440], labels=["00","06","12","18","24"];
    // Y-Achse: Temperatur-Ticks
    let yTicks = "";
    if (mode === "full") {
      const step = (maxT - minT) <= 6 ? 1 : 2;
      for (let t = Math.ceil(minT); t <= Math.floor(maxT); t += step) {
        const yy = y(t);
        yTicks += `<line x1="${s.pL-3}" y1="${yy}" x2="${s.pL}" y2="${yy}" class="tick"/>`;
        yTicks += `<text x="${s.pL-5}" y="${yy+3}" class="tick-label" text-anchor="end">${t}°</text>`;
      }
    } else {
      yTicks += `<text x="${s.pL-3}" y="${y(maxT)+3}" class="tick-label" text-anchor="end">${Math.round(maxT)}°</text>`;
      yTicks += `<text x="${s.pL-3}" y="${y(minT)+3}" class="tick-label" text-anchor="end">${Math.round(minT)}°</text>`;
    }
    return `<svg viewBox="0 0 ${s.W} ${s.H}" class="graph" role="img" aria-label="Tagesverlauf">
      <line x1="${s.pL}" y1="${s.H-s.pB}" x2="${s.W-s.pR}" y2="${s.H-s.pB}" class="axis"/>
      ${mode === "full" ? `<line x1="${s.pL}" y1="${s.pT}" x2="${s.pL}" y2="${s.H-s.pB}" class="axis"/>` : ""}
      ${yTicks}
      ${ticks.map((t,i) => `
        <line x1="${x(t)}" y1="${s.H-s.pB}" x2="${x(t)}" y2="${s.H-s.pB+3}" class="tick"/>
        <text x="${x(t)}" y="${s.H-1}" class="tick-label" text-anchor="middle">${labels[i]}</text>
      `).join("")}
      ${istPath ? `<path d="${istPath}" class="ist-curve"/>` : ""}
      <path d="${sollPath}" class="curve"/>
      ${mode !== "compact" ? `<line x1="${x(nowMin)}" y1="${s.pT}" x2="${x(nowMin)}" y2="${s.H-s.pB}" class="now"/>` : ""}
    </svg>`;
  }

  // ── Phasen-Zusammenfassung ──
  _phasesSummary(dayData) {
    const periods = this._normalizePeriods(dayData.periods);
    if (!periods.length) return "";
    return periods.map(p =>
      `<span class="phase-item">${this._esc(p.starttime)}–${this._esc(p.endtime)} ${Number(p.temperature).toFixed(1)}°</span>`
    ).join("");
  }

  // ── Validation ──
  _validateRows(base, rows) {
    if (Number.isNaN(base) || base < 5 || base > 30)
      throw new Error("Basistemperatur muss zwischen 5 und 30 °C liegen");
    const norm = rows
      .map(r => ({ ...r, start: this._timeToMin(r.starttime), end: this._timeToMin(r.endtime) }))
      .sort((a,b) => a.start - b.start);
    for (const r of norm) {
      if (r.start === null || r.end === null) throw new Error("Zeiten im Format HH:MM");
      if (r.end <= r.start) throw new Error(`Endzeit vor Startzeit (${r.starttime}–${r.endtime})`);
      if (Number.isNaN(r.temperature) || r.temperature < 5 || r.temperature > 30)
        throw new Error(`Temperatur ungültig: ${r.temperature}`);
    }
    for (let i=1; i<norm.length; i++) {
      if (norm[i].start < norm[i-1].end)
        throw new Error(`Überlappung: ${norm[i-1].endtime} / ${norm[i].starttime}`);
    }
    return norm.map(({ starttime, endtime, temperature }) => ({ starttime, endtime, temperature }));
  }

  // ── Save ──
  _withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise((_, reject) => setTimeout(() => reject(new Error("Timeout — keine Antwort vom Gerät")), ms)),
    ]);
  }

  async _save() {
    if (this._profileLoading) { this._error = "Profilwechsel läuft — bitte warten"; this._render(); return; }
    const attrs = this._attrs();
    const raw = attrs.address || this._config.device_address || "";
    const address = raw.includes(":") ? raw.split(":")[0] : raw;
    if (!address) { this._error = "Keine HmIP-Adresse"; this._render(); return; }
    try {
      this._saving = true; this._error = ""; this._render();
      const base = this._editorBase;
      const profile = this._profile();
      const simpleWeekdayList = this._validateRows(base, this._editorPeriods);

      // Diff-Check
      const dayData = this._dayData(this._selectedDay);
      const origBase = Number(dayData.base_temperature ?? 17);
      const origPeriods = this._normalizePeriods(dayData.periods);
      const tempEq = (a, b) => Math.abs(a - b) < 0.05;
      const hasChanges = !tempEq(base, origBase)
        || simpleWeekdayList.length !== origPeriods.length
        || simpleWeekdayList.some((p, i) =>
             p.starttime !== origPeriods[i]?.starttime
          || p.endtime   !== origPeriods[i]?.endtime
          || !tempEq(p.temperature, origPeriods[i]?.temperature ?? 0));

      const hasPasteTargets = this._pasteTargets && this._pasteTargets.length > 0;
      if (!hasChanges && !hasPasteTargets) {
        this._view = "day"; this._saving = false; this._dirty = false;
        this._pasteTargets = null;
        this._render(); return;
      }

      // Aktuellen Tag schreiben (nur wenn geändert)
      if (hasChanges) {
        await this._withTimeout(this._hass.callService("homematicip_local", "set_schedule_weekday", {
          device_address: address, profile: profile,
          weekday: this._selectedDay, base_temperature: base,
          simple_weekday_list: simpleWeekdayList,
        }), 30000);
      }
      // Zusätzliche Paste-Zieltage schreiben (falls "In andere Tage kopieren" genutzt)
      if (hasPasteTargets) {
        const written = [], failed = [];
        for (const day of this._pasteTargets) {
          if (day === this._selectedDay) continue;
          try {
            await this._withTimeout(this._hass.callService("homematicip_local", "set_schedule_weekday", {
              device_address: address, profile: profile,
              weekday: day, base_temperature: base,
              simple_weekday_list: simpleWeekdayList,
            }), 30000);
            written.push(this._displayDay(day));
          } catch(pasteErr) {
            failed.push(this._displayDay(day));
          }
        }
        if (failed.length) {
          this._error = written.length
            ? `${written.join(", ")} OK — Fehler bei: ${failed.join(", ")}`
            : `Kopieren fehlgeschlagen: ${failed.join(", ")}`;
        }
        this._pasteTargets = null;
      }
      // Aktives Profil setzen — nur wenn nicht bereits aktiv
      if (profile !== this._activeProfile()) {
        const presetMode = "week_program_" + profile.replace("P", "");
        await this._withTimeout(this._hass.callService("climate", "set_preset_mode", {
          entity_id: this._config.entity, preset_mode: presetMode,
        }), 30000);
      }
      this._view = "day";
      this._pendingSave = true;
      // Altes Timeout clearen falls mehrfach gespeichert wird
      if (this._pendingSaveTimeout) clearTimeout(this._pendingSaveTimeout);
      this._pendingSaveTimeout = setTimeout(() => {
        if (this._pendingSave) {
          this._pendingSave = false;
          this._pendingSaveTimeout = null;
          this._render();
        }
      }, 60000);
    } catch(err) {
      this._error = err?.message || String(err);
    } finally {
      this._saving = false;
      if (!this._error) this._dirty = false;
      this._render();
    }
  }

  // ── Editor helpers ──
  _openEditor(day) {
    if (this._profileLoading) { this._error = "Profildaten werden geladen…"; this._render(); return; }
    this._selectedDay = day || this._selectedDay;
    const dayData = this._dayData(this._selectedDay);
    this._editorBase = Number(dayData.base_temperature ?? 17);
    this._editorPeriods = this._normalizePeriods(dayData.periods).map(p => ({...p}));
    this._dirty = false;
    this._error = "";
    this._pasteTargets = null;
    this._view = "editor";
    this._render();
  }

  _editorAddPeriod() {
    if (this._editorPeriods.length >= 6) { this._error = "Max. 6 Heizphasen pro Tag"; this._render(); return; }
    // Perioden chronologisch sortieren bevor neue Phase angehängt wird
    this._editorPeriods.sort((a, b) => (this._timeToMin(a.starttime) ?? 0) - (this._timeToMin(b.starttime) ?? 0));
    const last = this._editorPeriods[this._editorPeriods.length - 1];
    // Neue Phase nach dem chronologisch letzten Ende
    const maxEnd = last ? Math.max(...this._editorPeriods.map(p => this._timeToMin(p.endtime) ?? 0)) : 0;
    const sMin = maxEnd || 360;
    if (sMin >= 1440) { this._error = "Kein Platz mehr — Tag ist voll belegt"; this._render(); return; }
    const endMin = Math.min(1440, sMin + 120);
    this._editorPeriods.push({ starttime: this._minToTime(sMin), endtime: this._minToTime(endMin), temperature: last ? last.temperature : 21.0 });
    this._dirty = true;
    this._render();
  }

  _editorRemovePeriod(idx) {
    this._editorPeriods.splice(idx, 1);
    this._dirty = true;
    this._render();
  }

  _editorReadFromDom() {
    const rows = this.shadowRoot.querySelectorAll(".ed-row");
    rows.forEach((row, i) => {
      if (this._editorPeriods[i]) {
        this._editorPeriods[i].starttime = row.querySelector(".ed-start").value;
        this._editorPeriods[i].endtime = row.querySelector(".ed-end").value;
        this._editorPeriods[i].temperature = Number(row.querySelector(".ed-temp").value);
      }
    });
    // Phase mit hoechster Endzeit: 23:59 → 24:00 (HmIP Tagesende)
    // Nur die chronologisch letzte Phase, nicht die Array-letzte
    const latest = this._editorPeriods.reduce((max, p) =>
      (!max || (this._timeToMin(p.endtime) || 0) > (this._timeToMin(max.endtime) || 0)) ? p : max, null);
    if (latest && latest.endtime === "23:59") latest.endtime = "24:00";
    const baseEl = this.shadowRoot.querySelector(".ed-base");
    if (baseEl) this._editorBase = Number(baseEl.value);
  }

  _copyToDay() {
    this._editorReadFromDom();
    this._copySourceDay = this._selectedDay;
    this._view = "paste-target";
    this._error = "";
    this._render();
  }

  _confirmPasteTargets() {
    const checkboxes = this.shadowRoot.querySelectorAll(".paste-cb:checked");
    const targets = [...checkboxes].map(cb => cb.value);
    if (!targets.length) { this._error = "Keine Tage ausgewählt"; this._render(); return; }
    // Zieltage merken, zurück zum Editor
    this._pasteTargets = targets;
    this._dirty = true;
    this._view = "editor";
    this._error = "";
    this._render();
  }

  // ── CSS ──
  _styles() {
    return `
      :host { display:block; }
      ha-card { padding:16px; }
      .header { display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:10px; }
      .title  { font-size:1.1rem; font-weight:600; }
      .meta   { color:var(--secondary-text-color); font-size:0.85rem; }
      .pills  { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-bottom:10px; }
      .pill   { background:var(--secondary-background-color); border-radius:10px; padding:6px 10px; }
      .pill .label { font-size:0.7rem; color:var(--secondary-text-color); }
      .pill .value { font-size:0.95rem; font-weight:600; }
      .days   { display:flex; gap:5px; margin-bottom:10px; flex-wrap:wrap; }
      .day    { border:1px solid var(--divider-color); background:transparent; color:var(--primary-text-color);
                border-radius:8px; padding:5px 9px; cursor:pointer; font-size:0.85rem; }
      .day.active { background:#10B981; color:#fff; border-color:#10B981; }
      .graph-wrap { border:1px solid var(--divider-color); border-radius:12px; padding:6px 6px 2px; margin-bottom:10px; }
      .medium-graph:hover { border-color:#10B981; }
      .graph  { width:100%; height:auto; }
      .axis,.tick { stroke:var(--divider-color); stroke-width:1; }
      .tick-label { fill:var(--secondary-text-color); font-size:9px; }
      .curve  { fill:none; stroke:#10B981; stroke-width:2.5; stroke-linejoin:round; }
      .ist-curve { fill:none; stroke:rgba(255,152,0,0.5); stroke-width:1.5; stroke-linejoin:round; }
      .now    { stroke:#db4437; stroke-width:1.5; stroke-dasharray:3 3; }
      .base-info { font-size:0.85rem; color:var(--secondary-text-color); margin-bottom:8px; }
      .base-info strong { color:var(--primary-text-color); }
      .phases-summary { display:flex; flex-direction:column; gap:4px; margin-bottom:10px; }
      .phase-item { font-size:0.8rem; color:var(--primary-text-color); background:var(--secondary-background-color);
                    border-radius:8px; padding:5px 10px; }
      .actions { display:flex; gap:8px; }
      .btn    { flex:1; border:1px solid var(--divider-color); border-radius:10px; padding:8px 12px;
                background:transparent; color:var(--primary-text-color); cursor:pointer; text-align:center; font-size:0.9rem; }
      .btn.primary { background:#10B981; color:#fff; border-color:#10B981; }
      .btn.primary:disabled { background:var(--divider-color); border-color:var(--divider-color); cursor:default; opacity:0.5; }
      .error  { margin-top:8px; font-size:0.85rem; color:var(--error-color,#db4437); }
      .profile-select { border:1px solid var(--divider-color); border-radius:8px; padding:5px 8px;
                         background:var(--card-background-color); color:var(--primary-text-color); font-size:0.85rem; cursor:pointer; }
      .profile-loading { font-size:0.85rem; color:#10B981; margin-bottom:10px; }
      .dc-hint { font-size:0.75rem; color:var(--secondary-text-color); margin-top:6px; text-align:center; }
      .paste-info { font-size:0.8rem; color:#10B981; margin:8px 0; padding:6px 10px;
                    background:rgba(16,185,129,0.1); border-radius:8px; }

      /* Week view */
      .week-back { cursor:pointer; font-size:0.9rem; color:#10B981; margin-bottom:10px; display:inline-block; }
      .week-day  { cursor:pointer; border:1px solid var(--divider-color); border-radius:12px; padding:8px; margin-bottom:8px; }
      .week-day:hover { border-color:#10B981; }
      .week-day-label { font-size:0.9rem; font-weight:600; margin-bottom:4px; }

      /* Editor */
      .ed-back { cursor:pointer; font-size:0.9rem; color:#10B981; margin-bottom:10px; display:inline-block; }
      .ed-section { font-size:0.9rem; font-weight:600; margin:12px 0 6px; }
      .ed-base-row { display:flex; gap:8px; align-items:center; margin-bottom:8px; }
      .ed-base-row input, .ed-base-row select { width:80px; border:1px solid var(--divider-color); border-radius:8px; padding:6px 8px;
                           background:var(--card-background-color); color:var(--primary-text-color); }
      .ed-row  { display:grid; grid-template-columns:1fr auto 1fr 70px auto; gap:6px; align-items:center; margin-bottom:6px; }
      .ed-row input, .ed-row select { border:1px solid var(--divider-color); border-radius:8px; padding:6px 8px;
                      background:var(--card-background-color); color:var(--primary-text-color); width:100%; box-sizing:border-box; }
      .ed-sep  { color:var(--secondary-text-color); text-align:center; }
      .ed-rm   { cursor:pointer; color:var(--error-color,#db4437); font-size:1.1rem; background:none; border:none; padding:4px 8px; }
      .ed-actions { display:flex; gap:8px; margin-top:12px; }
      .ed-link { font-size:0.85rem; color:#10B981; cursor:pointer; margin-top:8px; display:inline-block; }
      .paste-day { display:flex; align-items:center; gap:8px; padding:8px 10px; border:1px solid var(--divider-color);
                   border-radius:10px; margin-bottom:6px; cursor:pointer; font-size:0.9rem; }
      .paste-day:hover { border-color:#10B981; }
      .paste-cb { accent-color:#10B981; }
    `;
  }

  // ── Render: Medium view (Raum-Dashboard) ──
  _renderMedium() {
    const stateObj = this._stateObj();
    if (!stateObj) return "";
    this._selectedDay = this._todayKey();
    const dayData = this._dayData(this._selectedDay);
    const navPath = this._config.nav || "/heizung-wochenprogramme/wochenprogramme";
    return `
      <div class="graph-wrap medium-graph" data-nav="${this._esc(navPath)}">
        ${this._graph(dayData, "medium")}
      </div>`;
  }

  // ── Render: Day view (default) ──
  _renderDay() {
    const stateObj = this._stateObj();
    if (!stateObj) return `<div style="padding:16px">Entity nicht gefunden: ${this._esc(this._config.entity)}</div>`;
    const attrs = this._attrs();
    const day = this._selectedDay;
    const dayData = this._dayData(day);
    const base = Number(dayData.base_temperature ?? 17).toFixed(1);
    const title = this._config.title || attrs.friendly_name || this._config.entity;
    const dayBtns = Object.entries(this._dayLabels())
      .map(([k,l]) => `<button class="day ${k===day?"active":""}" data-day="${k}">${l}</button>`).join("");

    const profiles = this._availableProfiles();
    const activeP = this._activeProfile();
    const selP = this._profile();
    const profileOpts = profiles.map(p =>
      `<option value="${p}" ${p===selP?"selected":""}>${p}${p===activeP?" ✓":""}</option>`
    ).join("");

    return `
      <div class="header">
        <div>
          <div class="title">${this._esc(title)}</div>
          <div class="meta">${this._esc(this._displayDay(day))}</div>
        </div>
        <select class="profile-select" data-action="profile-change">${profileOpts}</select>
      </div>
      ${this._profileLoading ? `<div class="profile-loading">Profildaten werden geladen…</div>` : ""}
      ${this._pendingSave ? `<div class="profile-loading">Änderung gesendet — warte auf Gerätebestätigung…</div>` : ""}
      <div class="pills">
        <div class="pill"><div class="label">Ist</div><div class="value">${this._esc(attrs.current_temperature ?? "–")} °C</div></div>
        <div class="pill"><div class="label">Soll</div><div class="value">${this._esc(attrs.temperature ?? "–")} °C</div></div>
        <div class="pill"><div class="label">Modus</div><div class="value">${this._esc(stateObj.state || "–")}</div></div>
      </div>
      <div class="days">${dayBtns}</div>
      <div class="graph-wrap">${this._graph(dayData, "full")}</div>
      <div class="base-info">Basis: <strong>${base} °C</strong></div>
      <div class="phases-summary">${this._phasesSummary(dayData)}</div>
      <div class="actions">
        <button class="btn" data-action="edit">Bearbeiten</button>
        <button class="btn" data-action="week">Woche</button>
      </div>
      ${this._error ? `<div class="error">${this._esc(this._error)}</div>` : ""}`;
  }

  // ── Render: Week view ──
  _renderWeek() {
    const days = ["MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY","SUNDAY"];
    const labels = this._dayLabels();
    const today = this._todayKey();
    let html = `<span class="week-back" data-action="back-day">← Zurück</span>`;
    for (const day of days) {
      const dayData = this._dayData(day);
      const isToday = day === today;
      html += `
        <div class="week-day" data-edit-day="${day}" style="${isToday ? "border-color:#10B981;" : ""}">
          <div class="week-day-label">${this._displayDay(day)}${isToday ? " (heute)" : ""}</div>
          ${this._graph(dayData, "compact")}
        </div>`;
    }
    return html;
  }

  // ── Render: Editor ──
  _timeForInput(t) {
    // <input type="time"> akzeptiert kein 24:00 — auf 23:59 mappen
    return (t === "24:00") ? "23:59" : (t || "06:00");
  }

  _tempOptions(selected) {
    let html = "";
    for (let t = 5; t <= 30; t += 0.5) {
      const val = t.toFixed(1);
      html += `<option value="${val}" ${Math.abs(t - selected) < 0.05 ? "selected" : ""}>${val}°</option>`;
    }
    return html;
  }

  _renderEditor() {
    const day = this._selectedDay;
    const periods = this._editorPeriods;
    let rowsHtml = "";
    periods.forEach((p, i) => {
      rowsHtml += `
        <div class="ed-row">
          <input type="time" class="ed-start" value="${this._timeForInput(p.starttime)}" data-idx="${i}"/>
          <span class="ed-sep">–</span>
          <input type="time" class="ed-end" value="${this._timeForInput(p.endtime)}" data-idx="${i}"/>
          <select class="ed-temp" data-idx="${i}">${this._tempOptions(Number(p.temperature))}</select>
          <button class="ed-rm" data-rm="${i}">✕</button>
        </div>`;
    });

    return `
      <span class="ed-back" data-action="cancel">← Abbrechen</span>
      <div class="header">
        <div class="title">${this._displayDay(day)} bearbeiten</div>
      </div>
      <div class="ed-section">Basistemperatur</div>
      <div class="ed-base-row">
        <select class="ed-base">${this._tempOptions(Number(this._editorBase))}</select>
      </div>
      <div class="graph-wrap ed-graph">${this._graph({ base_temperature: this._editorBase, periods: this._editorPeriods }, "full")}</div>
      <div class="ed-section">Heizphasen</div>
      ${rowsHtml}
      <span class="ed-link" data-action="add-period">+ Phase hinzufügen</span>
      <span class="ed-link" data-action="copy-day" style="margin-left:16px">In andere Tage kopieren</span>
      ${this._pasteTargets ? `<div class="paste-info">Speichern für: ${this._displayDay(this._selectedDay)}, ${this._pasteTargets.map(d => this._displayDay(d)).join(", ")}</div>` : ""}
      <div class="ed-actions">
        <button class="btn" data-action="cancel">Abbrechen</button>
        <button class="btn primary" data-action="save" ${!this._dirty ? "disabled" : ""}>${this._saving ? "Speichert…" : this._dirty ? "Speichern" : "Keine Änderungen"}</button>
      </div>
      ${!this._isWired() && this._dirty ? `<div class="dc-hint">Funk — jeder Save belastet den Dutycycle</div>` : ""}
      ${this._error ? `<div class="error">${this._esc(this._error)}</div>` : ""}`;
  }

  // ── Render: Paste target picker (Mehrfachauswahl) ──
  _renderPasteTarget() {
    const days = ["MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY","SUNDAY"];
    const src = this._copySourceDay;
    let html = `<span class="week-back" data-action="cancel">← Abbrechen</span>`;
    html += `<div class="ed-section">${this._displayDay(src)} einfügen in:</div>`;
    for (const day of days) {
      if (day === src) continue;
      html += `
        <label class="paste-day">
          <input type="checkbox" class="paste-cb" value="${day}"/>
          <span>${this._displayDay(day)}</span>
        </label>`;
    }
    html += `<div class="ed-actions"><button class="btn" data-action="cancel">Abbrechen</button><button class="btn primary" data-action="paste-selected">${this._saving ? "Speichert…" : "Einfügen"}</button></div>`;
    html += this._error ? `<div class="error">${this._esc(this._error)}</div>` : "";
    return html;
  }

  // ── Main render ──
  _render() {
    if (!this._hass || !this._config) return;
    try {
      let content;
      const cardMode = this._config.mode || "full";
      if (cardMode === "medium") content = this._renderMedium();
      else if (this._view === "week") content = this._renderWeek();
      else if (this._view === "editor") content = this._renderEditor();
      else if (this._view === "paste-target") content = this._renderPasteTarget();
      else content = this._renderDay();

      this.shadowRoot.innerHTML = `<style>${this._styles()}</style><ha-card>${content}</ha-card>`;
      this._bind();
    } catch(e) {
      console.error("lily-hmip-schedule-card: Render error:", e);
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px;color:var(--error-color,#db4437)">Render-Fehler: ${this._esc(e?.message || String(e))}</div></ha-card>`;
    }
  }

  // ── Event binding ──
  _bind() {
    // Medium-Graph Tap → Navigation zum Wochenprogramm-Dashboard
    const medGraph = this.shadowRoot.querySelector(".medium-graph");
    if (medGraph) {
      medGraph.style.cursor = "pointer";
      medGraph.onclick = () => { const nav = medGraph.dataset.nav; if (nav && nav.startsWith("/")) window.location.href = nav; };
    }
    // Day buttons
    this.shadowRoot.querySelectorAll("[data-day]").forEach(btn => {
      btn.onclick = () => { this._selectedDay = btn.dataset.day; this._error = ""; this._render(); };
    });
    // Actions
    this.shadowRoot.querySelectorAll("[data-action]").forEach(el => {
      el.onclick = () => {
        const a = el.dataset.action;
        if (a === "edit") this._openEditor();
        else if (a === "week") { this._view = "week"; this._render(); }
        else if (a === "back-day") { this._view = "day"; this._render(); }
        else if (a === "cancel") {
          if (this._view === "paste-target") {
            this._view = "editor"; this._error = "";
            this._pendingSave = false;
            if (this._pendingSaveTimeout) { clearTimeout(this._pendingSaveTimeout); this._pendingSaveTimeout = null; }
          } else {
            this._view = "day"; this._dirty = false; this._error = ""; this._pasteTargets = null;
            this._pendingSave = false;
            if (this._pendingSaveTimeout) { clearTimeout(this._pendingSaveTimeout); this._pendingSaveTimeout = null; }
          }
          this._render();
        }
        else if (a === "save") { if (!this._saving) { this._editorReadFromDom(); this._save(); } }
        else if (a === "add-period") { this._editorReadFromDom(); this._editorAddPeriod(); }
        else if (a === "copy-day") { this._copyToDay(); }
        else if (a === "paste-selected") { this._confirmPasteTargets(); }
      };
    });
    // Week day tap → open editor
    this.shadowRoot.querySelectorAll("[data-edit-day]").forEach(el => {
      el.onclick = () => this._openEditor(el.dataset.editDay);
    });
    // Editor remove buttons
    this.shadowRoot.querySelectorAll("[data-rm]").forEach(btn => {
      btn.onclick = (e) => { e.stopPropagation(); this._editorReadFromDom(); this._editorRemovePeriod(Number(btn.dataset.rm)); };
    });
    // Profil-Selector
    const profSel = this.shadowRoot.querySelector(".profile-select");
    if (profSel) {
      profSel.onchange = () => {
        const newProfile = profSel.value;
        this._selectedProfile = newProfile;
        // Profil auf dem Geraet umschalten damit schedule_data die richtigen Daten liefert
        if (newProfile !== this._activeProfile()) {
          this._profileLoading = true;
          const presetMode = "week_program_" + newProfile.replace("P", "");
          const prevProfile = this._activeProfile();
          this._hass.callService("climate", "set_preset_mode", {
            entity_id: this._config.entity, preset_mode: presetMode,
          }).catch(() => {
            if (this._selectedProfile === newProfile) {
              this._profileLoading = false;
              this._selectedProfile = prevProfile || "P1";
              this._error = "Profilwechsel fehlgeschlagen";
              this._render();
            }
          });
          // Timeout: nach 10s aufgeben falls Entity-Update ausbleibt
          if (this._profileTimeoutId) clearTimeout(this._profileTimeoutId);
          this._profileTimeoutId = setTimeout(() => {
            if (this._profileLoading && this._selectedProfile === newProfile) {
              this._profileLoading = false;
              this._selectedProfile = this._activeProfile() || prevProfile || "P1";
              this._profileTimeoutId = null;
              this._error = "Profilwechsel: Timeout";
              this._render();
            }
          }, 10000);
        }
        this._render();
      };
    }
    // Editor inputs → dirty + Save-Button + Live-Graph-Update
    const saveBtn = this.shadowRoot.querySelector("[data-action='save']");
    const edGraph = this.shadowRoot.querySelector(".ed-graph");
    this.shadowRoot.querySelectorAll(".ed-start,.ed-end,.ed-temp,.ed-base").forEach(input => {
      input.addEventListener("input", () => {
        this._dirty = true;
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.textContent = "Speichern";
        }
        // Live-Vorschau: Graph aus aktuellen Editor-Werten neu zeichnen
        if (edGraph) {
          this._editorReadFromDom();
          edGraph.innerHTML = this._graph({ base_temperature: this._editorBase, periods: this._editorPeriods }, "full");
        }
      });
    });
  }
}

if (!customElements.get("lily-hmip-schedule-card")) {
  customElements.define("lily-hmip-schedule-card", LilyHmipScheduleCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "lily-hmip-schedule-card",
  name: "Lily HmIP Schedule Card",
  description: "HmIP Wochenprogramm — Tagesansicht + Editor + Wochenübersicht · lily-agent",
});
