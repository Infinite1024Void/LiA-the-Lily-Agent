/**
 * lily-ccu-migration-card.js v1.0
 * Custom Card für die CCU→HA Migration.
 *
 * Features:
 *   - Fortschrittsanzeige pro Phase (✅/🔄/⬜)
 *   - Programme-Checkliste mit Checkboxen (Touch-friendly)
 *   - Gruppierung nach Kategorie (klappbar)
 *   - Tap-to-Copy für CLI-Befehle
 *   - Speichert Auswahl per HA Service (ccu_migration.save_selection)
 *   - Responsive: funktioniert auf Handy mit dicken Fingern
 *
 * Keine Dependencies. Kein HACS.
 * Deployed als /local/lily-agent/lily-ccu-migration-card.js
 */

const CARD_VERSION = "1.0.0";

class LilyCcuMigrationCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._hass = null;
    this._state = null;
    this._selection = new Set();
    this._expandedGroups = new Set();
  }

  // XSS-Schutz: HTML-Zeichen escapen
  _esc(s) {
    if (!s) return "";
    return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
  }

  setConfig(config) {
    this._config = config;
    this._sensorEntity = config.entity || "sensor.ccu_migration_status";
  }

  set hass(hass) {
    this._hass = hass;
    this._loadState();
    this._render();
  }

  _loadState() {
    if (!this._hass) return;
    const entity = this._hass.states[this._sensorEntity];
    if (!entity) return;

    try {
      this._state = JSON.parse(entity.attributes.state_json || "{}");
    } catch {
      this._state = null;
    }

    // Selection aus Attribut laden
    try {
      const sel = JSON.parse(entity.attributes.selection_json || "[]");
      this._selection = new Set(sel);
    } catch {
      // keep existing
    }
  }

  _render() {
    // Guard: Integration nicht installiert
    if (this._hass && !this._hass.services?.ccu_migration) {
      this.innerHTML = `
        <ha-card header="CCU Migration">
          <div class="card-content" style="padding:16px;">
            <p style="color:var(--error-color,#db4437);">⚠️ CCU-Migration Integration ist nicht aktiv.</p>
            <p>Im SSH-Terminal ausführen:</p>
            <div class="cmd-box" onclick="navigator.clipboard.writeText('lia ccu setup --restart')">
              <code>lia ccu setup --restart</code>
              <span class="copy-icon">📋</span>
            </div>
          </div>
        </ha-card>
      `;
      this._addStyles();
      return;
    }

    if (!this._state) {
      this.innerHTML = `
        <ha-card header="CCU Migration">
          <div class="card-content" style="padding:16px;">
            <p>Keine Migrationsdaten. Starte mit:</p>
            <div class="cmd-box" onclick="navigator.clipboard.writeText('lia ccu migrate start')">
              <code>lia ccu migrate start</code>
              <span class="copy-icon">📋</span>
            </div>
          </div>
        </ha-card>
      `;
      this._addStyles();
      return;
    }

    const systems = this._state.systems || {};
    const activeId = this._state.active_system || "";
    const sys = systems[activeId] || {};
    const currentState = sys.current_state || "INIT";
    const checkpoint = sys.checkpoint || {};
    const programs = this._getPrograms(sys);

    this.innerHTML = `
      <ha-card>
        <div class="card-header">
          <div class="name">CCU Migration — ${this._esc(sys.system_name) || "?"}</div>
          <div class="subtitle">${this._esc(sys.ccu_host)}</div>
        </div>
        <div class="card-content">
          ${this._renderProgress(currentState, checkpoint)}
          ${this._renderNextStep(currentState, checkpoint)}
          ${programs.length > 0 ? this._renderPrograms(programs, activeId) : ""}
        </div>
      </ha-card>
    `;
    this._addStyles();
    this._attachListeners(activeId);
  }

  // ── Progress ──────────────────────────────────────────────────────────────

  _renderProgress(currentState, checkpoint) {
    const phases = [
      { id: "SCANNING", label: "Scan", icon: "🔍" },
      { id: "REVIEW_SCAN", label: "Scan-Review", icon: "📋" },
      { id: "PLANNING", label: "Plan", icon: "📝" },
      { id: "REVIEW_PLAN", label: "Plan-Review", icon: "✅" },
      { id: "GENERATING", label: "YAML", icon: "⚙️" },
      { id: "DEPLOYING", label: "Deploy", icon: "🚀" },
      { id: "SWITCHING", label: "Umstieg", icon: "🔄" },
      { id: "OBSERVING", label: "Beobachtung", icon: "👀" },
      { id: "CLEANUP", label: "Cleanup", icon: "🧹" },
      { id: "DONE", label: "Fertig", icon: "🎉" },
    ];

    const stateOrder = phases.map((p) => p.id);
    const currentIdx = stateOrder.indexOf(currentState);

    return `
      <div class="progress-section">
        ${phases.map((p, i) => {
          let status = "pending";
          if (i < currentIdx) status = "done";
          else if (i === currentIdx) status = "active";

          let extra = "";
          if (p.id === "SWITCHING" && checkpoint.total) {
            extra = ` (${checkpoint.done || 0}/${checkpoint.total})`;
          }

          return `
            <div class="phase-item ${status}">
              <span class="phase-icon">${status === "done" ? "✅" : status === "active" ? "🔄" : "⬜"}</span>
              <span class="phase-label">${p.label}${extra}</span>
            </div>
          `;
        }).join("")}
      </div>
    `;
  }

  // ── Next Step ─────────────────────────────────────────────────────────────

  _renderNextStep(currentState, checkpoint) {
    let cmd = "lia ccu migrate";
    let hint = "";

    switch (currentState) {
      case "INIT":
        cmd = "lia ccu migrate start";
        hint = "Migration starten";
        break;
      case "REVIEW_SCAN":
        cmd = "lia ccu migrate choice 1";
        hint = "Plan erstellen";
        break;
      case "REVIEW_PLAN":
        cmd = "lia ccu migrate choice 1";
        hint = "Migration starten";
        break;
      case "SWITCHING":
        cmd = "lia ccu migrate choice 1";
        hint = `Programm ${(checkpoint.done || 0) + 1} umschalten`;
        break;
      case "OBSERVING":
        cmd = "lia ccu migrate choice 1";
        hint = "Cleanup starten (wenn stabil)";
        break;
      case "PAUSED":
        cmd = "lia ccu migrate resume";
        hint = "Weitermachen";
        break;
      case "ERROR":
        cmd = "lia ccu migrate choice 1";
        hint = "Nochmal versuchen";
        break;
      case "DONE":
        return `<div class="next-step done">✅ Migration abgeschlossen!</div>`;
    }

    return `
      <div class="next-step">
        <div class="next-label">${hint}</div>
        <div class="cmd-box" data-cmd="${cmd}">
          <code>${cmd}</code>
          <span class="copy-icon">📋</span>
        </div>
        <div class="next-hint">Tippe auf den Befehl zum Kopieren</div>
      </div>
    `;
  }

  // ── Programs ──────────────────────────────────────────────────────────────

  _renderPrograms(programs, systemId) {
    const groups = this._groupByCategory(programs);
    const groupOrder = [
      ["MIGRATE", "Migrierbar"],
      ["ALREADY_IN_HA", "Bereits in HA"],
      ["OBSOLET", "Obsolet"],
      ["REVIEW", "Review nötig"],
      ["STAYS_CCU", "Bleibt auf CCU"],
      ["SKIP", "Deaktiviert"],
    ];

    let html = `<div class="programs-section"><h3>Programme</h3>`;

    for (const [cat, label] of groupOrder) {
      const items = groups[cat] || [];
      if (items.length === 0) continue;

      const doneCount = items.filter((p) => this._isProgramDone(p)).length;
      const selectedCount = items.filter((p) => this._selection.has(String(p.id))).length;
      const expanded = this._expandedGroups.has(cat);
      const canSelect = cat === "MIGRATE" || cat === "REVIEW";

      html += `
        <div class="group" data-group="${cat}">
          <div class="group-header" data-toggle="${cat}">
            <span class="group-arrow">${expanded ? "▼" : "▶"}</span>
            <span class="group-label">${label} (${items.length})</span>
            ${canSelect ? `<span class="group-selected">${selectedCount} ausgewählt</span>` : ""}
            <span class="group-progress">${doneCount}/${items.length}</span>
          </div>
          ${expanded ? this._renderGroupItems(items, canSelect) : ""}
        </div>
      `;
    }

    if (this._selection.size > 0) {
      html += `
        <div class="selection-action">
          <div class="selection-count">${this._selection.size} Programme ausgewählt</div>
          <div class="cmd-box" data-cmd="lia ccu migrate choice 1">
            <code>lia ccu migrate choice 1</code>
            <span class="copy-icon">📋</span>
          </div>
        </div>
      `;
    }

    html += `</div>`;
    return html;
  }

  _renderGroupItems(items, canSelect) {
    return `
      <div class="group-items">
        ${items.map((p) => {
          const id = String(p.id);
          const checked = this._selection.has(id);
          const done = this._isProgramDone(p);
          const risk = p.risk || "";
          const riskIcon = risk === "high" ? "🔴" : risk === "medium" ? "🟡" : "🟢";
          const level = p.level || "";

          const safeId = this._esc(id);
          return `
            <div class="program-item ${done ? "done" : ""}" data-id="${safeId}">
              ${canSelect && !done ? `
                <input type="checkbox" class="program-check" data-id="${safeId}"
                       ${checked ? "checked" : ""}>
              ` : `
                <span class="program-status">${done ? "✅" : "⬜"}</span>
              `}
              <div class="program-info">
                <div class="program-name">${this._esc(p.name) || "?"}</div>
                <div class="program-meta">${level} ${riskIcon}</div>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;
  }

  _groupByCategory(programs) {
    const groups = {};
    for (const p of programs) {
      const cat = p.category || "SKIP";
      if (!groups[cat]) groups[cat] = [];
      groups[cat].push(p);
    }
    return groups;
  }

  _isProgramDone(p) {
    if (!this._state) return false;
    const activeId = this._state.active_system || "";
    const sys = (this._state.systems || {})[activeId] || {};
    const cp = sys.checkpoint || {};
    const done = cp.items_done || [];
    const id = String(p.id);
    // Prüfe ob Programm-ID oder Entity-ID in items_done
    return done.some((d) => String(d).includes(id) || id.includes(String(d)));
  }

  _getPrograms(sys) {
    // Programme aus scan_data laden (über Sensor-Attribut)
    if (!this._hass) return [];
    const entity = this._hass.states[this._sensorEntity];
    if (!entity) return [];
    try {
      return JSON.parse(entity.attributes.programs_json || "[]");
    } catch {
      return [];
    }
  }

  // ── Event Handling ────────────────────────────────────────────────────────

  _attachListeners(systemId) {
    // Tap-to-Copy
    this.querySelectorAll(".cmd-box").forEach((el) => {
      el.addEventListener("click", () => {
        const cmd = el.dataset.cmd || el.querySelector("code")?.textContent;
        if (cmd) {
          navigator.clipboard.writeText(cmd).then(() => {
            el.classList.add("copied");
            setTimeout(() => el.classList.remove("copied"), 1500);
          });
        }
      });
    });

    // Group Toggle
    this.querySelectorAll("[data-toggle]").forEach((el) => {
      el.addEventListener("click", () => {
        const group = el.dataset.toggle;
        if (this._expandedGroups.has(group)) {
          this._expandedGroups.delete(group);
        } else {
          this._expandedGroups.add(group);
        }
        this._render();
      });
    });

    // Checkboxen
    this.querySelectorAll(".program-check").forEach((el) => {
      el.addEventListener("change", () => {
        const id = el.dataset.id;
        if (el.checked) {
          this._selection.add(id);
        } else {
          this._selection.delete(id);
        }
        this._saveSelection(systemId);
        this._render();
      });
    });
  }

  _saveSelection(systemId) {
    if (!this._hass) return;
    this._hass.callService("ccu_migration", "save_selection", {
      system_id: systemId,
      selection: Array.from(this._selection),
    });
  }

  // ── Styles ────────────────────────────────────────────────────────────────

  _addStyles() {
    if (this.querySelector("style")) return;
    const style = document.createElement("style");
    style.textContent = `
      .card-header {
        padding: 16px 16px 0;
      }
      .card-header .name {
        font-size: 1.2em;
        font-weight: 500;
      }
      .card-header .subtitle {
        font-size: 0.85em;
        color: var(--secondary-text-color);
      }
      .card-content {
        padding: 16px;
      }

      /* Progress */
      .progress-section {
        display: flex;
        flex-wrap: wrap;
        gap: 4px 12px;
        margin-bottom: 16px;
      }
      .phase-item {
        display: flex;
        align-items: center;
        gap: 4px;
        font-size: 0.9em;
        padding: 2px 0;
      }
      .phase-item.done { opacity: 0.6; }
      .phase-item.active { font-weight: 600; }
      .phase-item.pending { opacity: 0.4; }

      /* Next Step */
      .next-step {
        background: var(--primary-background-color);
        border-radius: 8px;
        padding: 12px;
        margin-bottom: 16px;
      }
      .next-step.done {
        text-align: center;
        font-size: 1.1em;
        font-weight: 500;
      }
      .next-label {
        font-weight: 500;
        margin-bottom: 8px;
      }
      .next-hint {
        font-size: 0.8em;
        color: var(--secondary-text-color);
        margin-top: 4px;
      }

      /* Command Box (Tap-to-Copy) */
      .cmd-box {
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: var(--code-editor-background-color, #1e1e1e);
        color: var(--primary-text-color);
        border-radius: 6px;
        padding: 10px 14px;
        cursor: pointer;
        user-select: none;
        -webkit-tap-highlight-color: transparent;
        min-height: 48px; /* Touch-friendly — dicke Finger */
      }
      .cmd-box:active {
        opacity: 0.7;
      }
      .cmd-box.copied {
        background: var(--success-color, #4caf50);
        transition: background 0.3s;
      }
      .cmd-box code {
        font-family: monospace;
        font-size: 0.95em;
      }
      .copy-icon {
        font-size: 1.2em;
        margin-left: 8px;
      }

      /* Programs */
      .programs-section h3 {
        margin: 16px 0 8px;
        font-size: 1em;
      }
      .group {
        margin-bottom: 4px;
      }
      .group-header {
        display: flex;
        align-items: center;
        gap: 8px;
        padding: 10px 8px;
        cursor: pointer;
        border-radius: 6px;
        min-height: 48px; /* Touch — dicke Finger */
        user-select: none;
        -webkit-tap-highlight-color: transparent;
      }
      .group-header:hover {
        background: var(--primary-background-color);
      }
      .group-arrow { width: 16px; }
      .group-label { flex: 1; font-weight: 500; }
      .group-selected {
        font-size: 0.8em;
        color: var(--primary-color);
      }
      .group-progress {
        font-size: 0.85em;
        color: var(--secondary-text-color);
      }

      /* Program Items */
      .group-items {
        padding-left: 8px;
      }
      .program-item {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 10px 8px;
        border-bottom: 1px solid var(--divider-color);
        min-height: 48px; /* Touch-friendly, dicke Finger */
      }
      .program-item.done {
        opacity: 0.5;
      }
      .program-check {
        width: 24px;
        height: 24px;
        min-width: 24px;
        cursor: pointer;
      }
      .program-status {
        width: 24px;
        text-align: center;
      }
      .program-info {
        flex: 1;
        min-width: 0;
      }
      .program-name {
        font-size: 0.95em;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .program-meta {
        font-size: 0.8em;
        color: var(--secondary-text-color);
      }

      /* Selection Action */
      .selection-action {
        background: var(--primary-background-color);
        border-radius: 8px;
        padding: 12px;
        margin-top: 12px;
      }
      .selection-count {
        font-weight: 500;
        margin-bottom: 8px;
      }
    `;
    this.prepend(style);
  }

  getCardSize() {
    return 4;
  }

  static getStubConfig() {
    return { entity: "sensor.ccu_migration_status" };
  }
}

if (!customElements.get("lily-ccu-migration-card")) {
  customElements.define("lily-ccu-migration-card", LilyCcuMigrationCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "lily-ccu-migration-card",
  name: "CCU Migration",
  description: "CCU→HA Migration Fortschritt und Programm-Auswahl",
  preview: true,
});
