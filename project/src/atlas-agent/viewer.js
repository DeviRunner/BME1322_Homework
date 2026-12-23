"use strict";

globalThis.AtlasViewer = (() => {
  const { planeAxes, planeNames, describe, byKey } = Anatomy;
  const { planes } = AtlasVolume;
  const order = ["axial", "coronal", "sagittal"];
  const axisLetters = ["X", "Y", "Z"];
  const ui = '"Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif';
  const mono = 'Consolas, "SFMono-Regular", monospace';
  const bg = "#05080c";
  const teal = "#64ead1";

  function valueText(number) {
    return String(number).replace("-", "−");
  }

  function titleEnglish(plan) {
    const region = byKey.get(plan.key);
    if (!region) return plan.midline ? "Midsagittal view" : plan.origin ? "MNI origin" : "Whole brain";
    const prefix = { left: "Left ", right: "Right ", both: "Bilateral ", none: "" };
    return prefix[plan.side] + region.english;
  }

  function actionButton(label, icon, className) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = className;
    button.title = label;
    button.setAttribute("aria-label", label);
    if (icon) button.append(makeIcon(icon));
    return button;
  }

  function drawHair(ctx, start, end, center, cross, vertical, solid, gap, zoom) {
    ctx.save();
    ctx.strokeStyle = solid ? teal : "rgba(140, 230, 220, .83)";
    ctx.lineWidth = (solid ? 1.45 : 1.05) * zoom;
    if (!solid) ctx.setLineDash([5 * zoom, 4 * zoom]);
    ctx.shadowColor = "#101b21a8";
    ctx.shadowBlur = 2 * zoom;
    ctx.beginPath();
    if (vertical) {
      ctx.moveTo(cross, start);
      ctx.lineTo(cross, center - gap);
      ctx.moveTo(cross, center + gap);
      ctx.lineTo(cross, end);
    } else {
      ctx.moveTo(start, cross);
      ctx.lineTo(center - gap, cross);
      ctx.moveTo(center + gap, cross);
      ctx.lineTo(end, cross);
    }
    ctx.stroke();
    ctx.restore();
  }

  function paintPixels(canvas, volume, projection, showOverlay) {
    const { width, height, start, dx, dy } = projection;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext("2d");
    const image = ctx.createImageData(width, height);
    const data = image.data;
    const values = volume.volumes.t1;
    const mask = volume.mask;
    let j = 0;
    for (let row = 0; row < height; row++) {
      let i = start + row * dy;
      for (let col = 0; col < width; col++, i += dx) {
        const gray = values[i];
        if (showOverlay && mask[i]) {
          const edge = !mask[i + dx] || !mask[i - dx] || !mask[i + dy] || !mask[i - dy];
          data[j++] = edge ? 255 : 195 + gray * .23;
          data[j++] = edge ? 205 : 108 + gray * .29;
          data[j++] = edge ? 106 : 22 + gray * .26;
        } else {
          data[j++] = 5 + gray * .969;
          data[j++] = 8 + gray * .963;
          data[j++] = 12 + gray * .955;
        }
        data[j++] = 255;
      }
    }
    ctx.putImageData(image, 0, 0);
  }

  class Viewer {
    constructor(volume, onViewChange) {
      this.volume = volume;
      this.onViewChange = onViewChange;
      this.grid = document.getElementById("view-grid");
      this.point = [...volume.focus];
      this.primary = "axial";
      this.zoom = false;
      this.overlay = true;
      this.lines = true;
      this.expanded = false;
      this.panels = {};
      this.grid.replaceChildren();
      for (const name of order) this.panels[name] = this.createPanel(name);
      this.observer = new ResizeObserver(() => this.draw());
      Object.values(this.panels).forEach(panel => this.observer.observe(panel.canvas));
      this.bind();
    }

    createPanel(name) {
      const plane = planes[name];
      const root = document.createElement("section");
      root.className = "panel";
      root.dataset.view = name;
      root.setAttribute("aria-label", planeNames[name] + "切片");
      const canvas = document.createElement("canvas");
      canvas.tabIndex = 0;
      const head = document.createElement("div");
      head.className = "panel-head";
      const label = actionButton(planeNames[name] + "作为主图", null, "panel-label");
      const code = document.createElement("small");
      code.textContent = plane.code;
      label.append(planeNames[name], code);
      const position = document.createElement("span");
      position.className = "slice-position";
      const action = actionButton("切换主图", "arrow-up-right", "square panel-action");
      head.append(label, position, action);
      root.append(canvas, head);
      this.grid.append(root);

      const panel = { name, root, canvas, position, label, action, pixels: document.createElement("canvas") };
      label.addEventListener("click", () => this.setPlane(name));
      const promote = () => {
        if (this.primary !== name) this.setPlane(name);
        else {
          this.expanded = !this.expanded;
          this.layout();
        }
      };
      action.addEventListener("click", promote);
      canvas.addEventListener("dblclick", event => {
        event.preventDefault();
        clearTimeout(panel.click);
        promote();
      });
      canvas.addEventListener("wheel", event => {
        if (!event.deltaY || event.ctrlKey) return;
        event.preventDefault();
        this.step(plane.axis, Math.sign(event.deltaY));
      }, { passive: false });

      // Use the transform at the start of a drag. A zoomed viewport can
      // recenter while dragging and must not accumulate movement.
      const relocate = (event, drag) => {
        if (drag.mm) return this.stackClick(drag, event.clientX - drag.left, event.clientY - drag.top);
        const x = (event.clientX - drag.x) / drag.scale - .5;
        const y = (event.clientY - drag.y) / drag.scale - .5;
        if (x < -.5 || y < -.5 || x >= drag.width - .5 || y >= drag.height - .5) return;
        this.move(this.volume.pointAt(drag.projection, x, y, drag.point));
      };
      let drag = null;
      canvas.addEventListener("pointerdown", event => {
        if (event.button !== 0 || !panel.transform) return;
        clearTimeout(panel.click);
        const rect = canvas.getBoundingClientRect();
        const t = panel.transform;
        drag = { ...t, left: rect.left, top: rect.top, x: rect.left + (t.x || 0), y: rect.top + (t.y || 0), point: [...this.point],
          downX: event.clientX, downY: event.clientY, moved: false };
        canvas.setPointerCapture(event.pointerId);
      });
      canvas.addEventListener("pointermove", event => {
        if (!drag || !canvas.hasPointerCapture(event.pointerId)) return;
        if (Math.hypot(event.clientX - drag.downX, event.clientY - drag.downY) > 3) drag.moved = true;
        if (drag.moved) relocate(event, drag);
      });
      canvas.addEventListener("pointerup", event => {
        if (!drag) return;
        const current = drag;
        drag = null;
        if (current.moved) relocate(event, current);
        else panel.click = setTimeout(() => relocate(event, current), 210);
      });
      canvas.addEventListener("pointercancel", () => { drag = null; });
      canvas.addEventListener("keydown", event => {
        if (event.key === "Enter") promote();
      });
      return panel;
    }

    bind() {
      const byId = id => document.getElementById(id);
      byId("plane-select").addEventListener("click", event => {
        if (event.target.dataset.plane) this.setPlane(event.target.dataset.plane);
      });
      byId("slice").addEventListener("input", event => {
        if (this.stack) return this.jump(Number(event.target.value) - 1);
        const point = [...this.point];
        point[planeAxes[this.primary]] = Number(event.target.value) - 1;
        this.move(point);
      });
      byId("prev").addEventListener("click", () => this.step(planeAxes[this.primary], -1));
      byId("next").addEventListener("click", () => this.step(planeAxes[this.primary], 1));
      byId("overlay").addEventListener("click", () => { this.overlay = !this.overlay; this.draw(); });
      byId("lines").addEventListener("click", () => { this.lines = !this.lines; this.draw(); });
      byId("zoom").addEventListener("click", () => this.setZoom(!this.zoom));
      byId("home").addEventListener("click", () => this.home());
      document.addEventListener("keydown", event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing
            || document.querySelector("dialog[open]") || event.target.matches("input,textarea,select,[contenteditable]")) return;
        if (event.key === "Escape" && this.expanded) {
          this.expanded = false;
          this.layout();
        }
        if (event.key.toLowerCase() === "z") this.setZoom(!this.zoom);
        if (event.key === "Home") { event.preventDefault(); this.home(); }
        if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) {
          event.preventDefault();
          const target = event.target.closest("canvas")?.parentElement.dataset.view || this.primary;
          this.step(planeAxes[target], ["ArrowRight", "ArrowUp"].includes(event.key) ? 1 : -1);
        }
      });
    }

    locate(plan) {
      for (const panel of Object.values(this.panels)) clearTimeout(panel.click);
      this.awaiting = false;
      const keepPoint = plan.keepPoint && this.plan?.key === plan.key && this.plan.side === plan.side;
      this.plan = { ...plan };
      const focus = this.volume.select(plan);
      if (!keepPoint) this.point = focus;
      this.primary = plan.plane;
      this.zoom = !!plan.zoom;
      this.expanded = false;
      this.overlay = true;
      this.lines = true;
      this.layout();
    }

    home() {
      this.awaiting = false;
      this.point = [...this.volume.focus];
      this.zoom = !!this.plan.zoom;
      this.lines = true;
      this.overlay = true;
      this.draw();
      this.onViewChange(this.primary, this.zoom);
    }

    setPlane(name) {
      if (!planes[name]) return;
      this.primary = name;
      this.layout();
      this.onViewChange(this.primary, this.zoom);
    }

    setZoom(value) {
      this.zoom = value;
      this.draw();
      this.onViewChange(this.primary, this.zoom);
    }

    move(point) {
      this.awaiting = false;
      this.point = this.volume.clamp(point);
      this.draw();
    }

    step(axis, delta) {
      const point = [...this.point];
      point[axis] += delta;
      this.move(point);
    }

    browse(request) {
      const mm = this.volume.world(this.point);
      if (request.coordinates) {
        for (const [axis, value] of Object.entries(request.coordinates)) mm[axis] = value;
      } else {
        mm[request.axis ?? planeAxes[this.primary]] += request.delta;
      }
      const point = this.volume.voxel(mm);
      if (this.volume.clamp(point).some((value, i) => value !== point[i])) return false;
      const axes = Object.keys(request.coordinates || {});
      if (axes.length === 1) this.setPlane(order.find(name => planeAxes[name] === Number(axes[0])));
      this.move(point);
      return true;
    }

    viewOrder() {
      const others = order.filter(name => name !== this.primary);
      if (this.stack && others[1] === "sagittal") others.reverse();
      return [this.primary, ...others];
    }

    layout() {
      const others = this.viewOrder().slice(1);
      this.grid.classList.toggle("expanded", this.expanded);
      for (const { name, action, root } of Object.values(this.panels)) {
        const active = name === this.primary;
        root.className = "panel " + (active ? "primary" : others[0] === name ? "top" : "bottom");
        action.title = active ? (this.expanded ? "恢复三视图" : "放大主图") : "切换到" + planeNames[name];
        action.setAttribute("aria-label", action.title);
        action.replaceChildren(makeIcon(active ? (this.expanded ? "minimize-2" : "maximize-2") : "arrow-up-right"));
      }
      this.draw();
    }

    draw() {
      if (!this.plan) return;
      const ratio = Math.min(3, window.devicePixelRatio || 1);
      const world = this.volume.world(this.point);
      for (const panel of Object.values(this.panels)) {
        const { canvas, name } = panel;
        const { width, height } = canvas.getBoundingClientRect();
        if (!width || !height) continue;
        const w = Math.round(width * ratio);
        const h = Math.round(height * ratio);
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
        }
        const ctx = canvas.getContext("2d");
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        const a = planeAxes[name];
        panel.position.textContent = axisLetters[a] + " " + valueText(world[a]) + " mm";
        canvas.setAttribute("aria-label", planeNames[name] + "，" + panel.position.textContent);
        panel.transform = this.paint(ctx, panel, width, height, 1);
      }
      this.updateControls(world);
    }

    paint(ctx, panel, width, height, unit) {
      const name = panel.name;
      const main = name === this.primary;
      const p = this.volume.projection(name, this.point, this.zoom);
      const compact = width / unit < 230 || height / unit < 200;
      const narrow = width / unit < 320 || height / unit < 320;
      const top = unit * (compact ? 28 : narrow ? 36 : 45);
      const bottom = unit * (compact ? 11 : narrow ? 19 : 27);
      const side = unit * (compact ? 14 : narrow ? 21 : 28);
      const scale = Math.min((width - 2 * side) / p.width, (height - top - bottom) / p.height);
      if (scale <= 0) return null;
      const w = scale * p.width;
      const h = scale * p.height;
      const left = (width - w) / 2;
      const up = top + (height - top - bottom - h) / 2;
      const cx = left + (p.x + .5) * scale;
      const cy = up + (p.y + .5) * scale;
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, width, height);
      paintPixels(panel.pixels, this.volume, p, this.overlay && !!this.volume.target);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(panel.pixels, left, up, w, h);

      const primaryAxis = planeAxes[this.primary];
      const reference = byKey.get(this.plan.key)?.source === "reference"
        && this.primary === "sagittal" && !this.isMoved();
      const pad = unit * (compact ? 12 : 23);
      if (this.lines) {
        const gap = unit * (narrow ? 4 : 7);
        if (!reference || p.u === 0) {
          drawHair(ctx, top, height - bottom, cy, cx, true, p.u === primaryAxis, reference ? 0 : gap, unit);
        }
        if (!reference || p.v === 0) {
          drawHair(ctx, pad, width - pad, cx, cy, false, p.v === primaryAxis, reference ? 0 : gap, unit);
        }
      }
      ctx.save();
      const fontSize = unit * (compact ? 10 : narrow ? 12 : 14);
      ctx.font = "600 " + fontSize + "px " + mono;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#a5b7c6";
      ctx.shadowColor = "#000";
      ctx.shadowBlur = unit * 3;
      const letters = planes[name].letters;
      const midY = (height + top - bottom) / 2;
      const inset = unit * (compact ? 8 : narrow ? 13 : 19);
      ctx.fillText(letters[0], inset, midY);
      ctx.fillText(letters[1], width - inset, midY);
      ctx.fillText(letters[2], width / 2, top - unit * (compact ? 4 : 8));
      ctx.fillText(letters[3], width / 2, height - bottom * .55);

      if (main && width > 330 * unit && height > 300 * unit) {
        const x = unit * 20;
        const y = height - unit * 21;
        const mm = this.zoom ? 10 : 20;
        const size = mm * scale;
        ctx.lineWidth = 1.2 * unit;
        ctx.strokeStyle = "#9aa9b6";
        ctx.beginPath();
        ctx.moveTo(x, y - 5 * unit);
        ctx.lineTo(x, y);
        ctx.lineTo(x + size, y);
        ctx.lineTo(x + size, y - 5 * unit);
        ctx.stroke();
        ctx.textAlign = "left";
        ctx.font = 11 * unit + "px " + mono;
        ctx.fillText(mm + " mm", x, y - 14 * unit);
      }
      ctx.restore();
      return { x: left, y: up, width: p.width, height: p.height, scale, projection: p };
    }

    isMoved() {
      return this.point.some((v, index) => v !== this.volume.focus[index]);
    }

    updateControls(world) {
      const el = id => document.getElementById(id);
      const axis = planeAxes[this.primary];
      const total = this.volume.shape[axis];
      const idx = this.point[axis];
      const target = this.volume.target;
      el("target-name").textContent = describe(this.plan);
      el("target-english").textContent = titleEnglish(this.plan);
      const flag = el("view-flag");
      let status = "";
      if (this.awaiting) status = "等待选择";
      else if (byKey.get(this.plan.key)?.source === "reference") status = this.isMoved() ? "浏览中 · 无分割" : "仅中线参考";
      else if (this.isMoved()) status = target && !target.counts[axis][idx] ? "本层未见目标" : "手动浏览";
      else if (this.plan.side === "both" && axis === 0) status = "当前显示左侧";
      flag.hidden = !status;
      flag.textContent = status;
      el("overlay").disabled = !target;
      el("overlay").setAttribute("aria-pressed", !!target && this.overlay);
      el("lines").setAttribute("aria-pressed", this.lines);
      const zoom = el("zoom");
      if (zoom.getAttribute("aria-pressed") !== String(this.zoom)) {
        zoom.replaceChildren(makeIcon(this.zoom ? "zoom-out" : "zoom-in"));
        zoom.setAttribute("aria-pressed", this.zoom);
        zoom.title = this.zoom ? "恢复全图 (Z)" : "局部放大 (Z)";
        zoom.setAttribute("aria-label", this.zoom ? "恢复全图" : "局部放大");
      }
      for (const button of document.querySelectorAll("#plane-select button")) {
        button.setAttribute("aria-pressed", button.dataset.plane === this.primary);
      }
      const slider = el("slice");
      slider.max = total;
      slider.value = idx + 1;
      slider.setAttribute("aria-valuetext", planeNames[this.primary] + "第 " + (idx + 1) + " 层，共 " + total + " 层");
      el("prev").disabled = idx === 0;
      el("next").disabled = idx === total - 1;
      const range = el("roi-range");
      range.hidden = !target || !this.overlay;
      if (target) {
        range.style.left = (target.min[axis] / (total - 1) * 100) + "%";
        range.style.width = ((target.max[axis] - target.min[axis]) / (total - 1) * 100) + "%";
      }
      el("slice-count").innerHTML = (idx + 1) + "<span> / " + total + "</span>";
      el("coords").innerHTML = "<span>MNI (mm)</span>" + world.map((value, i) =>
        "<span>" + axisLetters[i] + " <b>" + valueText(value) + "</b></span>"
      ).join("");
    }

    exportPng() {
      const canvas = document.createElement("canvas");
      canvas.width = 1920;
      canvas.height = 1280;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#0e1218";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#f1f5f7";
      ctx.font = "600 40px " + ui;
      ctx.fillText(describe(this.plan), 44, 66);
      ctx.fillStyle = "#aebecd";
      ctx.font = "25px " + ui;
      ctx.fillText(titleEnglish(this.plan) + "   ·   " + this.volume.space + "   ·   1 mm", 45, 109);
      ctx.textAlign = "right";
      ctx.fillStyle = teal;
      ctx.font = "600 32px " + ui;
      ctx.fillText("Atlas MRI", 1876, 66);
      ctx.font = "24px " + mono;
      ctx.fillStyle = "#d0deea";
      const mm = this.stack ? this.stack.layerCenter(this.layer).map(n => Number(n.toFixed(1))) : this.volume.world(this.point);
      ctx.fillText("MNI (mm)    " + mm.map((value, i) => axisLetters[i] + " " + valueText(value)).join("    "), 1876, 109);
      const views = this.viewOrder();
      const frames = [[44, 149, 1116, 1000], [1180, 149, 696, 490], [1180, 659, 696, 490]];
      views.forEach((name, i) => {
        const [x, y, w, h] = frames[i];
        ctx.save();
        ctx.translate(x, y);
        const view = this.paint(ctx, this.panels[name], w, h, 1.8);
        ctx.textAlign = "left";
        ctx.fillStyle = i === 0 ? teal : "#eef3fa";
        ctx.font = "600 26px " + ui;
        ctx.fillText((this.stack && !i ? this.stack.label : planeNames[name]) + "   " + planes[name].code, 28, 48);
        ctx.textAlign = "right";
        ctx.font = "24px " + mono;
        ctx.fillStyle = "#b6c4d0";
        const a = planeAxes[name];
        if (this.stack) ctx.font = "23px " + ui;
        ctx.fillText(this.stack ? this.panelNote(view) : axisLetters[a] + " " + valueText(mm[a]) + " mm", w - 28, 48);
        ctx.restore();
      });
      ctx.textAlign = "left";
      ctx.fillStyle = "#b2c3d0";
      ctx.font = "24px " + ui;
      const region = byKey.get(this.plan.key);
      const source = region ? Anatomy.sources[region.source] : "MNI152";
      let metadata = "标准模板模拟  ·  " + source;
      if (this.stack) metadata = "教学模拟  ·  " + this.caption() + (this.pose ? "  ·  定位图旋转 " + this.pose + "°" : "");
      if (region?.source === "reference") metadata += "（无独立分割）";
      if (this.volume.target && this.overlay) metadata += "  ·  金色为分割区域";
      if (this.lines) metadata += "  ·  青色实线为主切面";
      if (this.stack && this.landmarks) metadata += "  ·  紫色为参考线";
      if (this.zoom) metadata += "  ·  局部放大";
      if (this.isMoved()) metadata += "  ·  手动浏览";
      ctx.fillText(metadata, 44, 1205, 1832);
      ctx.font = "19px " + ui;
      ctx.fillStyle = "#8999a9";
      ctx.fillText("TemplateFlow   /   MNI template © Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological Institute, McGill University", 44, 1250);
      return new Promise((resolve, reject) => {
        canvas.toBlob(blob => {
          if (!blob) { reject(new Error("导出图片失败。")); return; }
          const url = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          const location = mm.map((value, axis) => axisLetters[axis] + value).join("_");
          const tag = this.stack ? this.stack.basis + "-" + this.stack.scope + "-" + (this.layer + 1) + "-" : "";
          link.download = "AtlasMRI-" + describe(this.plan) + "-" + planeNames[this.primary] + "-" + tag + location + ".png";
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 15000);
          resolve();
        }, "image/png");
      });
    }
  }

  return Viewer;
})();
