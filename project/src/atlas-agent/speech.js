"use strict";

// Spoken commands use a small Mandarin recognition graph, loaded only after
// a microphone click. Audio and text stay in this page and its local worker.
globalThis.AtlasSpeech = (() => {
  const parts = [[], []];
  let loading;
  let cachedGrammar;
  let extraPhrases = [];

  // The scanner can provide domain phrases without changing the standalone atlas vocabulary.
  function setExtraPhrases(phrases) {
    extraPhrases = [...phrases];
    cachedGrammar = undefined;
  }

  function append(part, encoded) {
    const raw = atob(encoded);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    parts[part].push(bytes);
  }

  function loadScript(path) {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      // The single-file build stores these offline resources as inert text.
      // Instantiate the recognizer only on a deliberate microphone request.
      const embedded = document.getElementById("offline-" + path.split("/").pop());
      if (embedded) {
        script.textContent = embedded.textContent;
        document.head.append(script);
        script.remove();
        resolve();
        return;
      }
      script.src = path;
      script.onload = () => { script.remove(); resolve(); };
      script.onerror = () => { script.remove(); reject(new Error("缺少本地语音文件。请保留 voice 文件夹。")); };
      document.head.append(script);
    });
  }

  async function unpack() {
    const scripts = ["voice/mandarin-0.js", "voice/mandarin-1.js"];
    if (!window.Vosk) scripts.push("voice/vosk.js");
    const results = await Promise.allSettled(scripts.map(loadScript));
    const failure = results.find(item => item.status === "rejected");
    if (failure) throw failure.reason;
    const blob = new Blob([...parts[0], ...parts[1]], { type: "application/gzip" });
    parts.forEach(part => { part.length = 0; });
    const model = new Vosk.Model(blob, -1);
    return new Promise((resolve, reject) => {
      let settled = false;
      const timeout = setTimeout(onError, 25000);
      function onError() {
        if (settled) return;
        settled = true;
        clearTimeout(timeout);
        model.terminate();
        reject(new Error("离线模型加载失败，请重新打开页面。"));
      }
      model.on("error", onError);
      model.on("load", event => {
        clearTimeout(timeout);
        if (!event.result) { onError(); return; }
        settled = true;
        resolve(model);
      });
    });
  }

  function ready() {
    if (!loading) {
      loading = unpack().catch(error => {
        loading = null;
        parts.forEach(part => { part.length = 0; });
        throw error;
      });
    }
    return loading;
  }

  // This is a pronunciation vocabulary for the small Vosk model. Spaces
  // delimit acoustic tokens. A few rare characters need homophones.
  function buildGrammar() {
    const structures = [
      "海马", "海马体", "丘脑", "杏仁 核", "杏仁 体", "脑干", "侧 脑 室", "尾 状 核", "壳 核", "苍 白 球", "伏 隔 核",
      "大 脑 白 质", "大 脑 皮 层", "岛 叶", "脑 岛", "中 央 前 回", "中 央 后 回", "额 极", "额 上 回", "额 中 回", "额 下 回",
      "孽 极", "孽 上 回", "孽 中 回", "孽 下 回", "海马 旁 回", "顶 上 小 叶", "缘 上 回", "角 回", "外 侧 枕 叶 皮 层",
      "距 状 沟 内 皮 层", "内 侧 额叶 皮 层", "辅 助 运 动 区", "胼 胝 体 下 皮 层", "扣 带 旁 回", "前 扣 带 回", "后 扣 带 回",
      "扣 带 回", "歇 前 叶", "歇 叶", "框 额 皮 层", "舌 回", "缩 状 回", "额 盖 皮 层", "中 央 盖 皮 层", "顶 盖 皮 层",
      "孽 极 平面", "孽 横 回", "孽 平面", "距 状 沟 上 皮 层", "枕 极",
      "小脑", "小脑 引 部", "小脑 引", "小脑 齿 状 核", "齿 状 核", "胼 胝 体", "上 使 状 窦", "上 使 状 豆", "上 使 状 静 脉 窦",
      "垂体", "下 丘脑", "第 三 脑 室", "第 四 脑 室", "肿瘤", "病变", "病灶", "血 栓", "脑 梗", "全 脑", "孽 叶", "额叶", "枕 叶", "顶 叶"
    ];
    const views = ["轴 位", "冠 状 位", "使 状 位", "正中 使 状 位", "正中 使 状 面", "使 状 面", "冠 状 面", "横 断 面", "横 断 位", "轴 向", "水平 面"];
    const directions = ["左侧", "右侧", "双侧", "左边", "右边", "两边", "左", "右", "两 侧"];
    const commands = [
      "全 脑 覆 盖", "目 标 区 覆 盖", "只 覆 盖 目 标 区", "切 片 规划", "图 谱 浏览",
      "沿 目 标 长 轴", "垂 直 目 标 长 轴", "胼 胝 体 前 后 缘", "前 后 连 合 线", "脑干 走 行", "大 脑 纵 裂",
      ...["一","两","二","三","四","五","六","七","八","九","十"].flatMap(n => ["层 厚 "+n+" 毫米","层 厚 改 成 "+n+" 毫米"]),
      "帮 我 定位", "请 帮 我 找", "请 帮 我 看看", "我 想 看", "我 想 看看", "我 想 观察", "我 想 查看", "麻烦 帮 我", "给 我 找",
      "给 我 显示", "请 查看", "请 让 我 看", "我 想要 看", "我 要 看", "给 我 看 一下", "请 给 我 看一下", "帮 我 看 一下", "打开",
      "看看", "显示", "请 显示", "帮 我 显示", "看一下", "我 需要", "请 定位", "我 想 找", "请 打开", "请 看",
      "换 成", "切换 到", "帮 我 切换 到", "换 到", "改 成", "改 为", "改 一下", "请 换 成", "能 不 能 看 一下", "从 正面 看",
      "从 侧面 看", "从 头顶 往下 看", "从 上 往 下 看", "对比 一下", "两边 对比", "放大 一下", "局部 放大", "回到 原点", "回到 目标",
      "换 另一边", "另 一 侧", "换 到 另 一 侧", "换 边", "我 想 看 另 一 边", "不要", "不 是", "只 看", "都 要", "保留 双侧",
      "帮 我 确认", "这里 有没有", "有没有 病变", "请问 这里", "有 什么 异常", "重新 开始", "上 一 层", "下 一 层", "切 片",
      "不 要 左侧", "不 要 右侧", "往 上 移", "往 下 移", "保持 不变", "正面 观察", "给 我 调 到", "再 看 一下", "把 它 换 成",
      "我 需要 的 是", "放大 看看", "请 切换 成", "我 想 看 一下", "显示 两 侧", "另 一 边 的", "都 看", "左右 对比", "按 轴 位",
      "头顶 往下 看", "斜 位", "[unk]",
    ];
    const grammar = new Set([...commands, ...directions, ...structures, ...views, ...extraPhrases]);
    for (const side of directions) {
      grammar.add("看 " + side);
      grammar.add("换 成 " + side);
      grammar.add(side + " 的");
      grammar.add("改 成 " + side);
    }
    for (const structure of structures) {
      grammar.add("看 " + structure);
      grammar.add(structure + " 的");
      for (const side of ["左侧", "右侧", "双侧"]) grammar.add(side + " " + structure);
    }
    for (const view of views) {
      grammar.add("换 成 " + view);
      grammar.add("切换 到 " + view);
      grammar.add("用 " + view + " 看");
      grammar.add("的 " + view);
      grammar.add(view + " 的");
    }
    for (const dir of ["上", "下", "左", "右", "前", "后"]) {
      grammar.add("向 " + dir + " 移 动");
      for (const n of ["一", "两", "二", "三", "四", "五", "六", "七", "八", "九", "十"]) {
        grammar.add(dir + " 移 " + n + " 毫米");
      }
    }
    return JSON.stringify([...grammar]);
  }

  function normalizeTranscript(spoken) {
    return spoken.replace(/\s+/g, "")
      .replace(/([上下])[使矢]状(?:静脉)?[窦豆]/g, "$1矢状窦")
      .replace(/(乙状|横|海绵|静脉|直)豆/g, "$1窦")
      .replace(/使状(?=[位面])/g, "矢状")
      .replace(/孽(?=极|上回|中回|下回|横回|平面|叶)/g, "颞")
      .replace(/小脑引部?/g, "小脑蚓部")
      .replace(/框额皮层/g, "眶额皮层")
      .replace(/缩状回/g, "梭状回")
      .replace(/歇(?=前?叶)/g, "楔");
  }

  async function transcribe(audio) {
    const context = new OfflineAudioContext(1, 16000, 16000);
    const decoded = await context.decodeAudioData(await audio.arrayBuffer());
    const model = await ready();
    cachedGrammar ||= buildGrammar();
    const recognizer = new model.KaldiRecognizer(16000, cachedGrammar);
    recognizer.setWords(true);
    try {
      const result = await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("语音处理超时，请用简短指令重试。")), 15000);
        recognizer.on("error", () => {
          clearTimeout(timeout);
          reject(new Error("语音处理失败，请重试。"));
        });
        recognizer.on("result", message => {
          clearTimeout(timeout);
          resolve(message.result);
        });
        recognizer.acceptWaveformFloat(decoded.getChannelData(0), 16000);
        recognizer.retrieveFinalResult();
      });
      const text = normalizeTranscript(result.text || "");
      const uncertain = (result.result || []).some(word => /^(左|右|双|两)/.test(word.word) && word.conf < 0.55);
      return { text: text.replace(/\[unk\]/g, ""), needsReview: uncertain || text.includes("[unk]") };
    } finally {
      recognizer.remove();
    }
  }

  class Utterance {
    constructor(onState, onDone, onError) {
      this.onState = onState;
      this.onDone = onDone;
      this.onError = onError;
      this.cancelled = false;
      this.blocks = [];
    }

    async start() {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.AudioContext) {
        this.onError("此浏览器无法使用麦克风，请用新版 Edge 或 Chrome。");
        return;
      }
      try {
        this.onState("请求麦克风权限…");
        this.context = new AudioContext();
        const audioReady = this.context.resume();
        this.stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          video: false,
        });
        if (this.cancelled) { this.release(); return; }
        await audioReady;
        if (this.cancelled) { this.release(); return; }
        // Warm up concurrently, so the start of the utterance isn't dropped.
        this.modelReady = ready();
        this.modelReady.catch(() => {});
        const input = this.context.createMediaStreamSource(this.stream);
        const analyser = this.context.createAnalyser();
        analyser.fftSize = 2048;
        input.connect(analyser);
        this.recorder = new MediaRecorder(this.stream);
        this.recorder.ondataavailable = event => {
          if (!this.cancelled && event.data.size) this.blocks.push(event.data);
        };
        this.recorder.onstop = () => this.finish();
        this.recorder.onerror = () => this.fail("录音失败，请检查麦克风。");
        this.recorder.start();
        this.onState("正在聆听，说完后自动发送。再次点击可结束。", "listening");
        const samples = new Float32Array(analyser.fftSize);
        const start = performance.now();
        let lastSound = 0;
        let speechFrames = 0;
        this.monitor = setInterval(() => {
          analyser.getFloatTimeDomainData(samples);
          let energy = 0;
          for (const value of samples) energy += value * value;
          const now = performance.now();
          if (Math.sqrt(energy / samples.length) > 0.009) {
            lastSound = now;
            speechFrames++;
          }
          if (speechFrames >= 3 && now - lastSound > 880) this.stop();
          else if (now - start > 12000) this.stop();
          else if (speechFrames < 3 && now - start > 7000) this.fail("没有听到语音，请再试一次。");
        }, 45);
      } catch (error) {
        const messages = {
          NotAllowedError: "麦克风权限未开启。",
          NotFoundError: "未检测到可用麦克风。",
          NotReadableError: "无法读取麦克风，请检查设备是否被占用。",
        };
        this.fail(messages[error.name] || "无法启动麦克风。");
      }
    }

    stop() {
      if (this.recorder?.state !== "recording") return;
      this.onState("正在本地识别…", "processing");
      this.recorder.stop();
      this.release();
    }

    release() {
      clearInterval(this.monitor);
      this.stream?.getTracks().forEach(track => track.stop());
      if (this.context && this.context.state !== "closed") this.context.close().catch(() => {});
    }

    abort() {
      this.cancelled = true;
      if (this.recorder?.state === "recording") this.recorder.stop();
      this.release();
      this.blocks.length = 0;
    }

    fail(message) {
      if (this.cancelled) return;
      this.abort();
      this.onError(message);
    }

    async finish() {
      if (this.cancelled) return;
      this.release();
      try {
        if (!this.blocks.length) throw new Error("没有录到语音。");
        const audio = new Blob(this.blocks, { type: this.recorder.mimeType });
        this.blocks.length = 0;
        await this.modelReady;
        if (this.cancelled) return;
        const result = await transcribe(audio);
        if (this.cancelled) return;
        if (!result.text) this.fail("没听清脑区或方向，请再说一次。");
        else this.onDone(result);
      } catch (error) {
        this.fail(error instanceof DOMException ? "无法读取这段语音，请再试一次。" : error.message);
      }
    }
  }

  return { append, transcribe, Utterance, setExtraPhrases };
})();
