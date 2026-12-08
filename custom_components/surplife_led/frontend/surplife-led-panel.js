const DOMAIN = "surplife_led";
const OFF = "#000000";
const CURRENT_COLOR = "current";
const DEFAULT_SPEED = 50;
const HISTORY_LIMIT = 50;
const SWATCHES = [
  ["#ff0000", "Rot"],
  ["#ff8000", "Orange"],
  ["#ffff00", "Gelb"],
  ["#00ff00", "Grün"],
  ["#00ffff", "Cyan"],
  ["#0000ff", "Blau"],
  ["#8000ff", "Lila"],
  ["#ff00ff", "Magenta"],
  ["#ffffff", "Weiß"],
  [OFF, "Aus"],
  [CURRENT_COLOR, "Aktuelle Farbe"],
];
const ERRORS = {
  duplicate_name: "Es gibt schon eine Animation mit diesem Namen.",
  invalid_name: "Bitte gib einen Namen mit 1 bis 50 Zeichen ein („off“ ist reserviert).",
  too_many_keyframes: "Die Animation hat mehr Keyframes, als die Kette speichern kann.",
  no_keyframes: "Die Animation braucht mindestens einen Keyframe.",
  wrong_segment_count: "Die Keyframes passen nicht zur Segmentanzahl der Kette.",
  invalid_color: "Ein Keyframe enthält eine ungültige Farbe.",
  not_found: "Nicht gefunden. Bitte lade die Seite neu.",
  not_loaded:
    "Die Kette ist gerade nicht mit Home Assistant verbunden (aus, außer Reichweite oder mit der App verbunden).",
  unauthorized: "Nur Administratoren dürfen Animationen bearbeiten.",
};

const STYLE = `
  :host {
    display: block;
    height: 100%;
    overflow: auto;
    background: var(--primary-background-color, #fafafa);
    color: var(--primary-text-color, #212121);
    font-family: var(--ha-font-family-body, Roboto, "Noto Sans", sans-serif);
    font-size: 14px;
    --cell-border: rgba(127, 127, 127, 0.45);
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .toolbar {
    position: sticky; top: 0; z-index: 2;
    display: flex; align-items: center; gap: 12px;
    min-height: 56px; padding: 0 16px;
    background: var(--app-header-background-color, var(--primary-color, #03a9f4));
    color: var(--app-header-text-color, #fff);
  }
  .toolbar .title { flex: 1; min-width: 0; font-size: 20px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .menu { display: none; border: none; background: none; color: inherit; font-size: 24px; padding: 4px 8px; }
  .toolbar button.menu:hover:not(:disabled) { background: rgba(255, 255, 255, 0.2); }
  :host([narrow]) .menu { display: block; }
  .layout { display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 16px; padding: 16px; }
  @media (max-width: 870px) { .layout { grid-template-columns: minmax(0, 1fr); } }
  .card {
    background: var(--card-background-color, #fff);
    border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0, 0, 0, 0.2));
    padding: 16px;
  }
  button, select, input { font: inherit; color: var(--primary-text-color, #212121); }
  button {
    cursor: pointer; border-radius: 8px; padding: 6px 12px;
    border: 1px solid var(--divider-color, #ccc);
    background: var(--card-background-color, #fff);
  }
  button:hover:not(:disabled) { background: var(--secondary-background-color, #eee); }
  button:disabled { opacity: 0.45; cursor: default; }
  button.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: transparent; }
  button.primary:hover:not(:disabled) { filter: brightness(1.1); background: var(--primary-color, #03a9f4); }
  button.danger { color: var(--error-color, #db4437); }
  button.active { border-color: var(--primary-color, #03a9f4); box-shadow: inset 0 0 0 1px var(--primary-color, #03a9f4); }
  select, input[type="text"] {
    border: 1px solid var(--divider-color, #ccc); border-radius: 8px; padding: 6px 8px;
    background: var(--card-background-color, #fff);
  }
  .toolbar select { max-width: 45vw; }
  h2 { font-size: 16px; font-weight: 500; margin: 0 0 12px; }
  .list ul { list-style: none; margin: 12px 0 0; padding: 0; }
  .list li { padding: 8px 10px; border-radius: 8px; cursor: pointer; overflow-wrap: anywhere; }
  .list li:hover { background: var(--secondary-background-color, #eee); }
  .list li.selected { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .list .hint, .empty, .info { color: var(--secondary-text-color, #727272); }
  .new { width: 100%; }
  .row { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; margin-bottom: 14px; }
  .row label { display: flex; align-items: center; gap: 8px; }
  #name { width: min(320px, 60vw); }
  #speed { width: clamp(100px, 30vw, 180px); }
  .dirty { color: var(--warning-color, #ffa600); font-size: 13px; }
  .swatches { display: flex; flex-wrap: wrap; gap: 6px; }
  .swatch { width: 26px; height: 26px; padding: 0; border-radius: 50%; border: 2px solid var(--cell-border); }
  .swatch.current-color {
    width: auto; padding: 0 8px; border-radius: 13px;
    background: repeating-linear-gradient(135deg, var(--primary-color, #03a9f4) 0 4px, var(--card-background-color, #fff) 4px 8px);
    font-size: 11px;
  }
  .swatch.selected { border-color: var(--primary-text-color, #212121); box-shadow: 0 0 0 2px var(--card-background-color, #fff) inset; }
  #color { width: 44px; height: 32px; padding: 0; border: none; background: none; cursor: pointer; }
  .tools { display: flex; gap: 6px; }
  .grid-wrap { overflow-x: auto; padding-bottom: 6px; }
  .frame, .ruler {
    display: grid; align-items: center; gap: 8px; margin-bottom: 6px;
    grid-template-columns: 30px minmax(calc(var(--segments) * 10px), 1fr);
  }
  .cells { display: grid; grid-template-columns: repeat(var(--segments), minmax(0, 1fr)); gap: 2px; touch-action: pan-y pinch-zoom; user-select: none; }
  .cell { height: 28px; border-radius: 3px; border: 1px solid var(--cell-border); cursor: crosshair; }
  .cell.current-color {
    background: repeating-linear-gradient(135deg, var(--primary-color, #03a9f4) 0 6px, var(--card-background-color, #fff) 6px 12px);
  }
  .ruler .cells { overflow: hidden; }
  .ruler .cells span { font-size: 10px; text-align: center; color: var(--secondary-text-color, #727272); white-space: nowrap; }
  .frame-number {
    text-align: center; border-radius: 6px; padding: 4px 0; cursor: pointer;
    color: var(--secondary-text-color, #727272); font-variant-numeric: tabular-nums;
  }
  .frame.selected .frame-number { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .frame-tools { gap: 6px 8px; }
  .frame-tools button { padding: 4px 10px; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
  .status { min-height: 1.4em; margin-top: 12px; }
  .status.error { color: var(--error-color, #db4437); }
  .status.success { color: var(--success-color, #43a047); }
  :host([busy]) .cells { cursor: progress; }
  @media (max-width: 600px) {
    .toolbar { gap: 8px; padding: 0 8px; }
    .toolbar .title { font-size: 17px; }
    .layout { padding: 8px; gap: 8px; }
    .card { padding: 12px; }
    .frame, .ruler { gap: 4px; grid-template-columns: 22px minmax(calc(var(--segments) * 5px), 1fr); }
    .cells { gap: 1px; }
  }
`;

const TEMPLATE = `
  <div class="toolbar">
    <button class="menu" id="menu" title="Menü">☰</button>
    <div class="title">Surplife LED · Keyframe-Editor</div>
    <select id="device" title="Kette"></select>
  </div>
  <div class="layout">
    <div class="card list">
      <h2>Animationen</h2>
      <button class="primary new" id="new">+ Neue Animation</button>
      <ul id="animations"></ul>
      <div class="hint" id="list-hint"></div>
    </div>
    <div class="card">
      <div class="empty" id="empty">Wähle links eine Animation oder lege eine neue an.</div>
      <div id="editor" hidden>
        <div class="row">
          <label>Name <input type="text" id="name" maxlength="50"></label>
          <label>Geschwindigkeit <input type="range" id="speed" min="1" max="100"> <span id="speed-value"></span></label>
          <span class="dirty" id="dirty" hidden>● Ungespeichert</span>
        </div>
        <div class="row">
          <label>Farbe <input type="color" id="color"></label>
          <div class="swatches" id="swatches"></div>
          <div class="tools">
            <button data-tool="brush" title="Segmente anklicken oder darüber ziehen">Pinsel</button>
            <button data-tool="fill" title="Klick färbt den ganzen Keyframe">Füllen</button>
            <button data-tool="pick" title="Klick übernimmt die Farbe eines Segments">Pipette</button>
          </div>
          <button id="undo" title="Rückgängig">↶ Rückgängig</button>
        </div>
        <div class="info" id="info"></div>
        <div class="row frame-tools" id="frame-tools">
          <span id="selected-frame"></span>
          <button data-action="left" title="Alle Segmente um eins nach links schieben">◀ Schieben</button>
          <button data-action="right" title="Alle Segmente um eins nach rechts schieben">Schieben ▶</button>
          <button data-action="up" title="Keyframe eine Position nach vorne">▲ Nach vorne</button>
          <button data-action="down" title="Keyframe eine Position nach hinten">▼ Nach hinten</button>
          <button data-action="copy" title="Kopie direkt dahinter einfügen">⧉ Duplizieren</button>
          <button data-action="remove" title="Keyframe löschen">✕ Löschen</button>
        </div>
        <div class="grid-wrap"><div class="grid" id="grid"></div></div>
        <button id="add-frame">+ Keyframe</button>
        <div class="actions">
          <button id="preview" title="Spielt den aktuellen Stand ab, ohne zu speichern">▶ Vorschau an Kette</button>
          <button class="primary" id="save">Speichern</button>
          <button id="play" title="Speichert und startet die Animation als Effekt des Lichts">Als Effekt abspielen</button>
          <button class="danger" id="delete">Löschen</button>
        </div>
      </div>
      <div class="status" id="status" aria-live="polite"></div>
    </div>
  </div>
`;

class SurplifeLedPanel extends HTMLElement {
  constructor() {
    super();
    this._hass = undefined;
    this._devices = [];
    this._entryId = undefined;
    this._animations = [];
    this._editor = undefined;
    this._saved = "";
    this._color = SWATCHES[0][0];
    this._tool = "brush";
    this._history = [];
    this._selected = 0;
    this._painting = false;
    this._statusTimer = undefined;

    this.attachShadow({ mode: "open" }).innerHTML = `<style>${STYLE}</style>${TEMPLATE}`;
    this._$("new").disabled = true;
    this._onPointerUp = this._onPointerUp.bind(this);
    this._bindEvents();
    this._renderSwatches();
    this._setTool("brush");
  }

  set hass(hass) {
    const first = this._hass === undefined;
    this._hass = hass;
    if (first) {
      this._loadDevices();
    }
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this.toggleAttribute("narrow", Boolean(narrow));
  }

  connectedCallback() {
    window.addEventListener("pointerup", this._onPointerUp);
    window.addEventListener("pointercancel", this._onPointerUp);
  }

  disconnectedCallback() {
    window.removeEventListener("pointerup", this._onPointerUp);
    window.removeEventListener("pointercancel", this._onPointerUp);
  }

  _$(id) {
    return this.shadowRoot.getElementById(id);
  }

  get _device() {
    return this._devices.find((device) => device.entry_id === this._entryId);
  }

  _bindEvents() {
    this._$("menu").addEventListener("click", () =>
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }))
    );
    this._$("device").addEventListener("change", (event) => this._selectDevice(event.target.value));
    this._$("new").addEventListener("click", () => this._newAnimation());
    this._$("animations").addEventListener("click", (event) => {
      const item = event.target.closest("li[data-id]");
      if (item) {
        this._openAnimation(item.dataset.id);
      }
    });
    this._$("name").addEventListener("input", (event) => {
      this._editor.name = event.target.value;
      this._renderDirty();
    });
    this._$("speed").addEventListener("input", (event) => {
      this._editor.speed = Number(event.target.value);
      this._$("speed-value").textContent = event.target.value;
      this._renderDirty();
    });
    this._$("color").addEventListener("input", (event) => this._setColor(event.target.value));
    this._$("swatches").addEventListener("click", (event) => {
      const swatch = event.target.closest("[data-color]");
      if (swatch) {
        this._setColor(swatch.dataset.color);
      }
    });
    this.shadowRoot.querySelectorAll("[data-tool]").forEach((button) =>
      button.addEventListener("click", () => this._setTool(button.dataset.tool))
    );
    this._$("undo").addEventListener("click", () => this._undo());
    const grid = this._$("grid");
    grid.addEventListener("pointerdown", (event) => this._onPointerDown(event));
    grid.addEventListener("pointermove", (event) => this._onPointerMove(event));
    grid.addEventListener("click", (event) => {
      const number = event.target.closest(".frame-number[data-frame]");
      if (number) {
        this._selectFrame(Number(number.dataset.frame));
      }
    });
    this._$("frame-tools").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-action]");
      if (button) {
        this._frameAction(button.dataset.action);
      }
    });
    this._$("add-frame").addEventListener("click", () => this._addFrame());
    this._$("preview").addEventListener("click", () => this._preview());
    this._$("save").addEventListener("click", () => this._save());
    this._$("play").addEventListener("click", () => this._play());
    this._$("delete").addEventListener("click", () => this._delete());
  }

  async _loadDevices() {
    try {
      const { devices } = await this._hass.callWS({ type: `${DOMAIN}/devices` });
      this._devices = devices;
    } catch (err) {
      this._setStatus(this._errorText(err), "error");
      return;
    }
    const select = this._$("device");
    select.replaceChildren(
      ...this._devices.map((device) => {
        const option = document.createElement("option");
        option.value = device.entry_id;
        option.textContent = device.loaded ? device.title : `${device.title} (nicht verbunden)`;
        return option;
      })
    );
    select.hidden = this._devices.length === 0;
    this._$("new").disabled = this._devices.length === 0;
    if (this._devices.length === 0) {
      this._$("list-hint").textContent =
        "Noch keine Kette eingerichtet. Füge sie unter Einstellungen → Geräte & Dienste hinzu.";
      return;
    }
    await this._selectDevice(this._devices[0].entry_id, true);
  }

  async _selectDevice(entryId, initial = false) {
    if (!initial && !this._confirmDiscard()) {
      this._$("device").value = this._entryId;
      return;
    }
    this._entryId = entryId;
    this._$("device").value = entryId;
    this._closeEditor();
    try {
      const { animations } = await this._hass.callWS({
        type: `${DOMAIN}/animations`,
        entry_id: entryId,
      });
      this._animations = animations;
    } catch (err) {
      this._animations = [];
      this._setStatus(this._errorText(err), "error");
    }
    this._renderList();
  }

  _renderList() {
    const list = this._$("animations");
    list.replaceChildren(
      ...this._animations.map((animation) => {
        const item = document.createElement("li");
        item.dataset.id = animation.id;
        item.textContent = animation.name;
        item.classList.toggle("selected", animation.id === this._editor?.id);
        return item;
      })
    );
    if (this._devices.length > 0) {
      this._$("list-hint").textContent =
        this._animations.length === 0 ? "Noch keine Animationen gespeichert." : "";
    }
  }

  _serialize(editor) {
    return JSON.stringify([editor.name.trim(), editor.speed, editor.keyframes]);
  }

  get _dirty() {
    return this._editor !== undefined && this._serialize(this._editor) !== this._saved;
  }

  _confirmDiscard() {
    return !this._dirty || confirm("Ungespeicherte Änderungen verwerfen?");
  }

  _uniqueName(base) {
    const names = new Set(this._animations.map((animation) => animation.name.toLowerCase()));
    let name = base;
    for (let number = 2; names.has(name.toLowerCase()); number += 1) {
      name = `${base} ${number}`;
    }
    return name;
  }

  _newAnimation() {
    if (!this._device || !this._confirmDiscard()) {
      return;
    }
    this._editor = {
      id: undefined,
      name: this._uniqueName("Neue Animation"),
      speed: DEFAULT_SPEED,
      keyframes: [Array(this._device.segment_count).fill(OFF)],
    };
    this._saved = "";
    this._openEditor();
  }

  _openAnimation(id) {
    const animation = this._animations.find((item) => item.id === id);
    if (!animation || id === this._editor?.id || !this._confirmDiscard()) {
      return;
    }
    const count = this._device.segment_count;
    this._editor = {
      id: animation.id,
      name: animation.name,
      speed: animation.speed,
      keyframes: animation.keyframes.map((colors) =>
        [...colors.slice(0, count), ...Array(Math.max(0, count - colors.length)).fill(OFF)]
      ),
    };
    this._saved = this._serialize(animation);
    this._openEditor();
    if (animation.keyframes.some((colors) => colors.length !== count)) {
      this._setStatus(
        `Die Animation wurde an ${count} Segmente angepasst. Speichere sie, um das zu übernehmen.`,
        "info"
      );
    }
  }

  _openEditor() {
    this._history = [];
    this._selected = 0;
    this._$("empty").hidden = true;
    this._$("editor").hidden = false;
    this._$("name").value = this._editor.name;
    this._$("speed").value = String(this._editor.speed);
    this._$("speed-value").textContent = String(this._editor.speed);
    this._renderGrid();
    this._renderList();
    this._setStatus("");
  }

  _closeEditor() {
    this._editor = undefined;
    this._saved = "";
    this._$("editor").hidden = true;
    this._$("empty").hidden = false;
  }

  _renderSwatches() {
    this._$("swatches").replaceChildren(
      ...SWATCHES.map(([color, label]) => {
        const swatch = document.createElement("button");
        swatch.className = "swatch";
        swatch.dataset.color = color;
        swatch.title =
          color === CURRENT_COLOR ? "Aktuelle Farbe (Farbe des Lichts beim Start)" : label;
        if (color === CURRENT_COLOR) {
          swatch.classList.add("current-color");
          swatch.textContent = label;
        } else {
          swatch.style.background = color;
        }
        return swatch;
      })
    );
    this._setColor(this._color);
  }

  _setColor(color) {
    this._color = color.toLowerCase();
    if (this._color !== CURRENT_COLOR) {
      this._$("color").value = this._color;
    }
    this.shadowRoot.querySelectorAll(".swatch").forEach((swatch) =>
      swatch.classList.toggle("selected", swatch.dataset.color === this._color)
    );
  }

  _setCellColor(cell, color) {
    cell.classList.toggle("current-color", color === CURRENT_COLOR);
    cell.style.background = color === CURRENT_COLOR ? "" : color;
  }

  _setTool(tool) {
    this._tool = tool;
    this.shadowRoot.querySelectorAll("[data-tool]").forEach((button) =>
      button.classList.toggle("active", button.dataset.tool === tool)
    );
  }

  _renderGrid() {
    const count = this._device.segment_count;
    const grid = this._$("grid");
    grid.style.setProperty("--segments", String(count));

    const ruler = document.createElement("div");
    ruler.className = "ruler";
    const marks = Array.from({ length: count }, (_, index) => {
      const mark = document.createElement("span");
      const number = index + 1;
      mark.textContent = number === 1 || number % 5 === 0 ? String(number) : "";
      return mark;
    });
    ruler.append(this._label(""), this._cells(marks));

    const frames = this._editor.keyframes.map((colors, frameIndex) => {
      const frame = document.createElement("div");
      frame.className = "frame";
      frame.classList.toggle("selected", frameIndex === this._selected);
      frame.dataset.frame = String(frameIndex);
      const cells = colors.map((color, segment) => {
        const cell = document.createElement("div");
        cell.className = "cell";
        cell.dataset.frame = String(frameIndex);
        cell.dataset.segment = String(segment);
        this._setCellColor(cell, color);
        cell.title =
          `Keyframe ${frameIndex + 1}, Segment ${segment + 1}` +
          (color === CURRENT_COLOR ? ": Aktuelle Farbe" : "");
        return cell;
      });
      frame.append(this._label(String(frameIndex + 1), frameIndex), this._cells(cells));
      return frame;
    });
    grid.replaceChildren(ruler, ...frames);
    this._renderInfo();
    this._renderDirty();
  }

  _label(text, frameIndex) {
    const label = document.createElement("span");
    label.className = "frame-number";
    label.textContent = text;
    if (frameIndex !== undefined) {
      label.dataset.frame = String(frameIndex);
      label.title = `Keyframe ${frameIndex + 1} auswählen`;
    }
    return label;
  }

  _cells(children) {
    const cells = document.createElement("div");
    cells.className = "cells";
    cells.append(...children);
    return cells;
  }

  _selectFrame(index) {
    this._selected = index;
    this.shadowRoot.querySelectorAll(".frame").forEach((frame) =>
      frame.classList.toggle("selected", Number(frame.dataset.frame) === index)
    );
    this._renderInfo();
  }

  _renderInfo() {
    const { segment_count: segments, max_keyframes: limit } = this._device;
    const count = this._editor.keyframes.length;
    const full = count >= limit;
    this._$("info").textContent =
      `Keyframes: ${count} / ${limit} · ${segments} Segmente` +
      (full ? " · Speicher der Kette voll" : "");
    this._$("add-frame").disabled = full;
    this._$("undo").disabled = this._history.length === 0;
    this._$("selected-frame").textContent = `Keyframe ${this._selected + 1}:`;
    const disabled = {
      up: this._selected === 0,
      down: this._selected === count - 1,
      copy: full,
      remove: count === 1,
    };
    this._$("frame-tools").querySelectorAll("button[data-action]").forEach((button) => {
      button.disabled = Boolean(disabled[button.dataset.action]);
    });
  }

  _renderDirty() {
    const dirty = this._dirty;
    this._$("dirty").hidden = !dirty;
    this._$("save").disabled = !dirty;
    this._$("delete").textContent = this._editor?.id ? "Löschen" : "Verwerfen";
  }

  _pushHistory() {
    this._history.push(JSON.stringify(this._editor.keyframes));
    if (this._history.length > HISTORY_LIMIT) {
      this._history.shift();
    }
    this._$("undo").disabled = false;
  }

  _undo() {
    const previous = this._history.pop();
    if (previous !== undefined) {
      this._editor.keyframes = JSON.parse(previous);
      this._selected = Math.min(this._selected, this._editor.keyframes.length - 1);
      this._renderGrid();
    }
  }

  _onPointerDown(event) {
    const cell = event.target.closest(".cell");
    if (!cell || !this._editor || event.button > 0) {
      return;
    }
    event.preventDefault();
    const frame = Number(cell.dataset.frame);
    if (frame !== this._selected) {
      this._selectFrame(frame);
    }
    if (this._tool === "pick") {
      this._setColor(this._editor.keyframes[frame][Number(cell.dataset.segment)]);
      this._setTool("brush");
      return;
    }
    this._pushHistory();
    if (this._tool === "fill") {
      this._editor.keyframes[frame].fill(this._color);
      this._renderGrid();
      return;
    }
    this._painting = true;
    this._paint(cell);
  }

  _onPointerMove(event) {
    if (!this._painting) {
      return;
    }
    const target = this.shadowRoot.elementFromPoint(event.clientX, event.clientY);
    if (target?.classList.contains("cell")) {
      this._paint(target);
    }
  }

  _onPointerUp() {
    if (this._painting) {
      this._painting = false;
      this._renderDirty();
    }
  }

  _paint(cell) {
    const colors = this._editor.keyframes[Number(cell.dataset.frame)];
    const segment = Number(cell.dataset.segment);
    if (colors[segment] !== this._color) {
      colors[segment] = this._color;
      this._setCellColor(cell, this._color);
    }
  }

  _frameAction(action) {
    const frames = this._editor.keyframes;
    const index = this._selected;
    this._pushHistory();
    if (action === "left") {
      frames[index].push(frames[index].shift());
    } else if (action === "right") {
      frames[index].unshift(frames[index].pop());
    } else if (action === "up" && index > 0) {
      [frames[index - 1], frames[index]] = [frames[index], frames[index - 1]];
      this._selected = index - 1;
    } else if (action === "down" && index < frames.length - 1) {
      [frames[index + 1], frames[index]] = [frames[index], frames[index + 1]];
      this._selected = index + 1;
    } else if (action === "copy" && frames.length < this._device.max_keyframes) {
      frames.splice(index + 1, 0, [...frames[index]]);
      this._selected = index + 1;
    } else if (action === "remove" && frames.length > 1) {
      frames.splice(index, 1);
      this._selected = Math.min(index, frames.length - 1);
    } else {
      this._history.pop();
      return;
    }
    this._renderGrid();
  }

  _addFrame() {
    const frames = this._editor.keyframes;
    if (frames.length >= this._device.max_keyframes) {
      return;
    }
    this._pushHistory();
    frames.push([...frames[frames.length - 1]]);
    this._selected = frames.length - 1;
    this._renderGrid();
  }

  async _run(text, action) {
    this.toggleAttribute("busy", true);
    const buttons = ["preview", "save", "play", "delete", "new"].map((id) => this._$(id));
    const disabled = buttons.map((button) => button.disabled);
    buttons.forEach((button) => (button.disabled = true));
    this._setStatus(text, "info");
    try {
      return await action();
    } catch (err) {
      this._setStatus(this._errorText(err), "error");
      return undefined;
    } finally {
      this.toggleAttribute("busy", false);
      buttons.forEach((button, index) => (button.disabled = disabled[index]));
      if (this._editor) {
        this._renderDirty();
      }
    }
  }

  async _preview() {
    const ok = await this._run("Sende die Vorschau an die Kette …", () =>
      this._hass.callWS({
        type: `${DOMAIN}/preview`,
        entry_id: this._entryId,
        speed: this._editor.speed,
        keyframes: this._editor.keyframes,
      }).then(() => true)
    );
    if (ok) {
      this._setStatus("Die Vorschau läuft auf der Kette (nicht gespeichert).", "success");
    }
  }

  async _saveEditor() {
    const editor = this._editor;
    const { animation } = await this._hass.callWS({
      type: `${DOMAIN}/save_animation`,
      entry_id: this._entryId,
      animation_id: editor.id ?? null,
      name: editor.name,
      speed: editor.speed,
      keyframes: editor.keyframes,
    });
    const index = this._animations.findIndex((item) => item.id === animation.id);
    if (index >= 0) {
      this._animations[index] = animation;
    } else {
      this._animations.push(animation);
    }
    editor.id = animation.id;
    editor.name = animation.name;
    this._$("name").value = animation.name;
    this._saved = this._serialize(animation);
    this._renderList();
    return animation;
  }

  async _save() {
    const animation = await this._run("Speichere …", () => this._saveEditor());
    if (animation) {
      this._setStatus(`„${animation.name}“ gespeichert. Sie steht jetzt als Effekt des Lichts bereit.`, "success");
    }
  }

  async _play() {
    const animation = await this._run("Starte die Animation auf der Kette …", async () => {
      const saved = this._dirty || !this._editor.id ? await this._saveEditor() : this._editor;
      const { devices } = await this._hass.callWS({ type: `${DOMAIN}/devices` });
      this._devices = devices;
      const entityId = this._device?.entity_id;
      // Home Assistant silently skips unavailable entities, so check first.
      if (!entityId || !this._device.loaded || this._hass.states?.[entityId]?.state === "unavailable") {
        throw { code: "not_loaded" };
      }
      await this._hass.callService("light", "turn_on", { entity_id: entityId, effect: saved.name });
      return { name: saved.name, entityId };
    });
    if (animation) {
      this._setStatus(`„${animation.name}“ läuft als Effekt von ${animation.entityId}.`, "success");
    }
  }

  async _delete() {
    const editor = this._editor;
    if (!editor.id) {
      if (this._confirmDiscard()) {
        this._closeEditor();
        this._renderList();
      }
      return;
    }
    if (!confirm(`„${editor.name}“ wirklich löschen?`)) {
      return;
    }
    const deleted = await this._run("Lösche …", () =>
      this._hass.callWS({
        type: `${DOMAIN}/delete_animation`,
        entry_id: this._entryId,
        animation_id: editor.id,
      }).then(() => true)
    );
    if (deleted) {
      this._animations = this._animations.filter((item) => item.id !== editor.id);
      this._closeEditor();
      this._renderList();
      this._setStatus(`„${editor.name}“ gelöscht.`, "success");
    }
  }

  _errorText(err) {
    if (err?.code === "too_many_keyframes" && this._device) {
      return `Die Kette speichert höchstens ${this._device.max_keyframes} Keyframes mit ${this._device.segment_count} Segmenten.`;
    }
    return ERRORS[err?.code] ?? err?.message ?? String(err);
  }

  _setStatus(text, kind = "info") {
    const status = this._$("status");
    status.textContent = text;
    status.className = `status ${kind}`;
    clearTimeout(this._statusTimer);
    if (kind === "success") {
      this._statusTimer = setTimeout(() => (status.textContent = ""), 8000);
    }
  }
}

if (!customElements.get("surplife-led-panel")) {
  customElements.define("surplife-led-panel", SurplifeLedPanel);
}
