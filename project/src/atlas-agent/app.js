"use strict";

(() => {
  const el = id => document.getElementById(id);
  const { planeNames, regions, byKey, sources, describe } = Anatomy;
  const agent = new PlanningAgent();
  const request = el("request");
  const history = el("history");
  let viewer;
  let showingIntro = true;
  let toastTimer;
  let speech = null;
  let catalogSide = "left";

  function node(tag, className, text) {
    const result = document.createElement(tag);
    if (className) result.className = className;
    if (text != null) result.textContent = text;
    return result;
  }

  function toast(text) {
    clearTimeout(toastTimer);
    el("toast").textContent = text;
    el("toast").hidden = false;
    toastTimer = setTimeout(() => { el("toast").hidden = true; }, 2700);
  }

  function choice(text, command = text) {
    const button = node("button", null, text);
    button.type = "button";
    button.addEventListener("click", () => submit(command));
    return button;
  }

  function setPrompts() {
    const target = agent.current;
    let commands=["双侧丘脑","脑干矢状位","枕极冠状位"];
    if(viewer?.volume.target){
      const other=target.side==="left"?"改成右侧":target.side==="right"?"改成左侧":target.side==="both"?"只看左侧":"双侧丘脑";
      commands=[other,target.mode==="atlas"?"切片规划":target.scope==="whole"?"目标区覆盖":"全脑覆盖",
        target.plane==="coronal"?"换成横断位":"换成冠状位"];
    }
    el("prompts").replaceChildren(...commands.map(value=>choice(value)));
  }

  function evidence(plan) {
    const details = node("details", "evidence");
    details.open = !window.matchMedia("(max-width: 840px), (max-height: 650px)").matches;
    const summary = node("summary");
    summary.append(makeIcon("scan-line"), viewer.stack?"规划依据":"定位依据", makeIcon("chevron-down"));
    const table = node("dl");
    function row(label, value, mono = false) {
      table.append(node("dt", null, label), node("dd", mono ? "mono" : null, value));
    }
    const region = byKey.get(plan.key);
    const target = viewer.volume.target;
    if (target) {
      const abbreviations = { sub: "HOSPA", ctx: "HOCPA", cerebellum: "Diedrichsen" };
      const code = target.ids.length > 4 ? target.ids.length + " 个标签" : "#" + target.ids.join(" / #");
      row("图谱标签", abbreviations[region.source] + "  " + code, target.ids.length <= 4);
      if (region.source === "ctx" && ["left", "right"].includes(plan.side)) {
        row("侧别依据", plan.side === "left" ? "MNI X < 0" : "MNI X > 0");
      }
    }
    const p=viewer.stack;
    if(p){
      if(region?.source==="reference")row("图谱标签","无独立分割，仅供参考");
      row("主切面",p.label+" · "+p.basisName);
      row("视野",p.scopeName+" · "+p.width+" × "+p.height+" mm");
      row("切片组",p.count+" 层 × "+p.thickness+" mm");
      row("推荐预览","第 "+(p.home+1)+" 层");
      if(p.roi&&MRIPlanner.projected(p.basis))row("长轴依据","分割的矢状投影");
    } else if(target){
      const method = { learned: "口语分类", explicit: "指定方向", context: "沿用上轮", preset: "预设方向" };
      row("主切面", planeNames[plan.plane] + " · " + method[plan.method || "preset"]);
      if (viewer.isMoved()) {
        row("定位点", "沿用手动位置");
      } else {
        row("定位点", plan.side === "both" ? "左侧分割内，靠近质心" : "分割内，靠近质心");
      }
      row("MNI 坐标", "(" + viewer.volume.world(viewer.point).join(", ") + ") mm", true);
    } else if (region?.source === "reference") {
      row("图谱标签", "无独立分割");
      row("切面依据", "中线参考 · X = 0 mm");
    } else {
      row("模板空间", viewer.volume.space, true);
      row("主切面", planeNames[plan.plane]);
      row("MNI 坐标", "(" + viewer.volume.world(viewer.point).join(", ") + ") mm", true);
    }
    details.append(summary, table);
    return details;
  }

  function assistant(reply) {
    const entry = node("article", "assistant-msg");
    const heading = node("div", "agent-heading");
    const avatar = node("span", "avatar");
    avatar.append(makeIcon("audio-lines"));
    heading.append(avatar, "定位助手");
    const message = node("p", "reply", reply.message);
    entry.append(heading, message);
    if (reply.intro) {
      const samples=node("div","start-samples");
      for (const [title,sample] of [["定位脑区","看双侧丘脑的横断位"],["调整基线","按胼胝体前后缘定位"],["设置范围","左侧脑室，只覆盖目标区"]]){
        const b=choice(sample);
        b.prepend(node("small",null,title));b.append(makeIcon("arrow-up-right"));samples.append(b);
      }
      entry.append(samples);
    } else if (reply.plan) entry.append(evidence(reply.plan));
    if (reply.options?.length) {
      const row = node("div", "choice-row");
      for (const value of reply.options) row.append(choice(value));
      entry.append(row);
    }
    history.append(entry);
    history.scrollTop = history.scrollHeight;
  }

  function reset() {
    cancelVoice();
    agent.reset();
    showingIntro = true;
    request.value = "";
    inputChanged();
    history.replaceChildren();
    viewer.reset();
    assistant({ intro:true, message: "想看哪个脑区？说出名称和方向，我会在标准脑上规划一组切片，先显示经过目标的一层。" });
    setPrompts();
  }

  function submit(raw) {
    const text = raw.trim().slice(0, 240);
    if (!viewer || !text) return;
    cancelVoice();
    if (showingIntro) {
      history.replaceChildren();
      showingIntro = false;
    }
    const reply = agent.process(text);
    if (reply.kind === "reset") { reset(); return; }
    history.querySelectorAll("details[open]").forEach(detail => { detail.open = false; });
    history.querySelectorAll(".choice-row").forEach(row => row.remove());
    history.append(node("p", "user-msg", text));
    if (reply.plan) {
      const warning=viewer.locate(reply.plan);
      reply.plan=viewer.plan;
      agent.sync(viewer.plan);
      if (viewer.stack) {
        const p=viewer.stack;
        const label=viewer.plan.key?describe(viewer.plan):"全脑";
        const note=p.roi?(p.scope==="whole"?"已保留全脑视野。":"已按分割边界调整视野。"):"";
        if (reply.kind!=="reference" && byKey.get(viewer.plan.key)?.source!=="reference") {
          const orient=MRIPlanner.projected(p.basis)?p.basisName:"按"+p.basisName;
          reply.message=orient+"规划"+p.label+"，"+(p.roi?"为"+label+"优先显示":"当前显示")+"第 "+(viewer.layer+1)+" 层。"+note;
          if(viewer.isMoved())reply.message="已保留浏览位置，当前为"+p.label+"第 "+(viewer.layer+1)+" 层。"+note;
          if(reply.kind==="preview")reply.message+="可以继续指定左侧或右侧。";
          if(p.roi&&viewer.plan.side==="both"&&p.plane==="sagittal")reply.message+="沿滑条金色区间可分别查看两侧。";
        } else reply.message=label+"仅提供正中矢状位参考，没有独立分割。";
        if (warning)reply.message=warning+reply.message;
      } else if (reply.plan.keepPoint && viewer.isMoved()) {
        reply.message = "已保留当前交点，" + (reply.plan.zoom ? "放大显示" : "切换到") + planeNames[reply.plan.plane] + "。";
      } else if (reply.message==="已调整视图。") {
        reply.message="已进入图谱浏览。拖动交点可在三个正交面上检查解剖位置。";
      }
    } else if (reply.kind === "browse") {
      const wasPlanning=!!viewer.stack;
      if (viewer.browse(reply)) {
        reply.message = viewer.stack?"已移到第 "+(viewer.layer+1)+" 层，共 "+viewer.stack.count+" 层。":
          (wasPlanning?"已切换到图谱浏览。":"")+"当前交点为 MNI (" + viewer.volume.world(viewer.point).join(", ") + ") mm。";
      } else {
        reply.message = "指定位置超出可浏览范围，已保留当前切片。";
      }
    } else if (reply.kind === "home") {
      viewer.home();
      reply.message = viewer.stack?"已回到推荐的第 "+(viewer.layer+1)+" 层。":"已回到" + describe(viewer.plan) + "的定位点。";
    } else if (reply.kind === "review" || reply.kind === "ask") {
      const label = describe(viewer.plan);
      reply.message += "视图暂留在" + label + "。";
      viewer.awaiting = true;
      viewer.draw();
    } else if (reply.kind === "help") {
      el("help-dialog").showModal();
    }
    assistant(reply);
    setPrompts();
    request.value = "";
    inputChanged();
  }

  function inputChanged() {
    el("send").disabled = !request.value.trim() || !viewer;
    request.style.height = "";
    if (request.scrollHeight > request.clientHeight) {
      request.style.height = Math.min(request.scrollHeight, 116) + "px";
    }
  }

  function voiceStatus(text = "") {
    el("voice-status").textContent = text;
    el("voice-status").hidden = !text;
  }

  function showMic(listening) {
    const mic = el("mic");
    mic.setAttribute("aria-pressed", String(listening));
    const label = listening ? "停止聆听" : "语音输入";
    mic.setAttribute("aria-label", label);
    mic.replaceChildren(makeIcon(listening ? "square" : "mic"), node("span", null, label));
  }

  function cancelVoice() {
    const active = speech;
    speech = null;
    if (active) active.abort();
    showMic(false);
    voiceStatus();
  }

  function voiceFallback(message) {
    showMic(false);
    const key = /Win/i.test(navigator.platform) ? "也可点输入框，按 Win + H 听写后回车。" : "也可用系统听写或键盘输入。";
    voiceStatus(message + key);
  }

  function startVoice() {
    if (speech) {
      if (speech.recorder?.state === "recording") speech.stop();
      else cancelVoice();
      return;
    }
    const initial = request.value;
    const current = new AtlasSpeech.Utterance(
      (message, phase) => {
        if (speech !== current) return;
        voiceStatus(message);
        showMic(true);
        if (phase !== "listening") {
          el("mic").lastChild.textContent = "取消";
          el("mic").setAttribute("aria-label", "取消语音输入");
        }
      },
      result => {
        if (speech !== current) return;
        speech = null;
        showMic(false);
        request.value = (initial + result.text).slice(0, 240);
        inputChanged();
        if (result.needsReview) {
          voiceStatus("有些字没听清，请确认输入框里的文字后再发送。");
          request.focus();
          return;
        }
        submit(request.value);
      },
      message => {
        if (speech !== current) return;
        speech = null;
        voiceFallback(message);
      }
    );
    speech = current;
    current.start();
  }

  function showCatalog() {
    catalogSide = agent.current?.side;
    if (!["left", "right", "both"].includes(catalogSide)) catalogSide = "left";
    el("search").value = "";
    renderCatalog();
    el("brain-dialog").showModal();
    el("search").focus();
  }

  function renderCatalog() {
    const entry = el("search").value.trim().toLowerCase().replace(/\s/g, "");
    const query = entry.replace(/^(?:左右|双侧|左侧|右侧|左边|右边|左|右|left|right|bilateral|both)/, "");
    const normalized = query === "脑室" ? "侧脑室" : query;
    const items = el("catalog-items");
    items.replaceChildren();
    document.querySelectorAll("#side-select button").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.side === catalogSide));
    });
    for (const [source, name] of Object.entries(sources)) {
      const list = regions.filter(region => region.source === source &&
        region.aliases.some(alias => alias.toLowerCase().replace(/\s/g, "").includes(normalized)));
      if (!list.length) continue;
      const group = node("div", "region-list");
      for (const region of list) {
        const label = describe({ key: region.key, side: region.paired ? catalogSide : "none" });
        const button = node("button", null, region.name);
        button.title = label + " · " + region.english;
        button.setAttribute("aria-label", label);
        button.addEventListener("click", () => {
          el("brain-dialog").close();
          submit("查看" + label);
        });
        group.append(button);
      }
      items.append(node("h3", null, source === "reference" ? "仅中线参考 · 无独立分割" : name), group);
    }
    if (!items.children.length) items.append(node("p", null, "没有匹配的结构。可以尝试“丘脑”或“thalamus”。"));
    items.scrollTop = 0;
  }

  el("guide").addEventListener("click", () => el("help-dialog").showModal());
  document.querySelectorAll("dialog").forEach(dialog => {
    dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", event => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
    });
  });

  async function initialize() {
    const volume = await AtlasVolume.load(globalThis.ATLAS_DATA);
    viewer = new PlanningViewer(volume, (plan,clear) => {
      agent.sync(plan,clear);
      if(clear) {
        history.querySelectorAll(".choice-row").forEach(row=>row.remove());
        history.querySelectorAll("details[open]").forEach(d=>{d.open=false});
      }
      setPrompts();
    },toast);
    el("new").addEventListener("click", reset);
    el("catalog").addEventListener("click", showCatalog);
    el("search").addEventListener("input", () => {
      const term = el("search").value.trim().toLowerCase();
      if (/^(?:左右|双侧|both|bilateral)/.test(term)) catalogSide = "both";
      else if (/^(?:右|right)/.test(term)) catalogSide = "right";
      else if (/^(?:左|left)/.test(term)) catalogSide = "left";
      renderCatalog();
    });
    el("side-select").addEventListener("click", event => {
      if (!event.target.dataset.side) return;
      catalogSide = event.target.dataset.side;
      renderCatalog();
    });
    el("composer").addEventListener("submit", event => {
      event.preventDefault();
      submit(request.value);
    });
    request.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        submit(request.value);
      }
    });
    request.addEventListener("input", () => {
      if (speech) cancelVoice();
      voiceStatus();
      inputChanged();
    });
    el("mic").addEventListener("click", startVoice);
    el("mic").title = "离线识别普通话，结束后自动发送";
    window.addEventListener("pagehide", cancelVoice);
    document.addEventListener("visibilitychange", () => {
      if (document.hidden && speech) cancelVoice();
    });
    el("export").addEventListener("click", async () => {
      el("export").disabled = true;
      try {
        await viewer.exportPng();
        toast("已生成三视图 PNG");
      } catch {
        toast("未能生成图片，请重新导出。");
      } finally {
        el("export").disabled = false;
      }
    });
    for (const id of ["request", "mic", "export"]) el(id).disabled = false;
    reset();
    document.body.classList.add("ready");
  }

  initialize().catch(error => {
    console.error(error);
    const loading = el("loading");
    if (loading) loading.textContent = "图谱加载失败。" + error.message;
    else toast("图谱加载失败，请检查项目文件是否齐全。");
  });
})();
