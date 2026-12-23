"use strict";

globalThis.AtlasAgent = (() => {
  const { byKey, regions, planeNames, sideNames, describe } = Anatomy;
  const planes = {
    axial: /横断(?:面|位)?|轴(?:位|向|状面|状位|平面)|水平(?:面|位)|横切(?:面|位)?|横截面|横轴位|axial|transverse|ac[-–]?pc/g,
    coronal: /冠状(?:面|位)?|冠位|冠面|冠狀(?:面|位)?|额状(?:面|位)?|coronal|frontalview/g,
    sagittal: /矢状(?:面|位)?|矢位|矢狀(?:面|位)?|矢状切|矢面|失状位|sagittal|沿着?中线|正中面|从[左右](?:侧面|边|侧|面)(?=看|观察|向内)/g,
  };
  const aliases = regions.flatMap(region =>
    region.aliases.map(alias => ({ key: region.key, term: normalize(alias) }))
  ).sort((a, b) => b.term.length - a.term.length);
  const sideOptions = ["左侧", "右侧", "双侧"];
  const viewOptions = ["轴位", "冠状位", "矢状位"];
  const examples = ["左侧丘脑", "双侧尾状核", "脑干矢状位"];
  const no = /(?:别|请勿|不要|不是|避免|去掉|不想|取消|排除|不用|不看|不需要|别看|非)(?:再|给我|显示|看|要|扫|的|切换到|定位|这个|那个|用|选)*$/;
  const broadTargets = {
    颞叶: ["颞极", "颞上回", "颞中回", "颞下回"],
    额叶: ["额极", "额上回", "额中回", "额下回"],
    枕叶: ["枕极", "外侧枕叶皮层", "楔叶"],
    顶叶: ["顶上小叶", "角回", "缘上回"],
    脑室: ["侧脑室"],
  };
  const unsupported = /下丘脑|底丘脑|丘脑底核|丘脑下核|丘脑枕|海马[头尾]|海马亚区|海马齿状回|齿状回|海马角|杏仁核亚区|[第三四3-4]+脑室|脑室系统|海绵窦|下矢状窦|乙状窦|横窦|脑垂体|垂体|松果体|视交叉|视神经|颅骨|脑膜|脑桥|延髓|中脑|黑质|红核|基底动脉|基底节|颈内动脉|大脑中动脉|海马沟|hypothalamus|subthalamic|pituitary|pons|medulla|midbrain/i;
  const clinical = /诊断|判断.*(?:有没有|是否)|血栓|出血|肿瘤|病变|病灶|脑梗|通畅|狭窄|堵塞|异常|病人|患者|占位|积水|血流|测流|畸形|萎缩|感染|水肿|治疗|(?:^|[^a-z])(?:mrv|mra|dwi|flair)(?:$|[^a-z])/i;

  function normalize(text) {
    return text.normalize("NFKC").toLowerCase().replace(/\s+/g, "").replace(/[。！？!?]/g, "");
  }

  function ask(message, options = []) {
    return { kind: "ask", message, options };
  }

  function review(message, options = examples) {
    return { kind: "review", message, options };
  }

  // Longest first keeps 海马旁回 separate from 海马 and 上矢状窦 from 矢状位.
  function readTargets(input) {
    let rest = input;
    const positions = new Map();
    const excluded = new Set();
    for (const { key, term } of aliases) {
      if (!rest.includes(term)) continue;
      let index = rest.indexOf(term);
      while (index !== -1) {
        const prefix = rest.slice(0, index).replace(/(?:左|右|双)(?:侧|边)?的?$/, "");
        if (no.test(prefix)) excluded.add(key);
        else if (!positions.has(key) || positions.get(key) > index) positions.set(key, index);
        rest = rest.slice(0, index) + "·".repeat(term.length) + rest.slice(index + term.length);
        index = rest.indexOf(term);
      }
    }
    const keys = [...positions.keys()].sort((a, b) => positions.get(a) - positions.get(b));
    return { keys, excluded: [...excluded], rest };
  }

  function targetOptions(text, keys) {
    const choices = new Map();
    let sharedSide = null;
    for (const phrase of text.split(/以及|或者|还是|还有|和|跟|与|及|、|,|或/)) {
      const { keys: mentions, rest } = readTargets(phrase);
      const localSide = readSide(rest);
      for (const key of mentions) {
        if (!keys.includes(key)) continue;
        const region = byKey.get(key);
        const side = region.paired && localSide !== "ambiguous" ? localSide : null;
        if (key === keys[0]) sharedSide = side;
        choices.set(key, side || (region.paired ? sharedSide : null));
      }
    }
    return keys.map(key => describe({ key, side: choices.get(key) || "none" }));
  }

  function readSide(input) {
    const cleaned = input
      .replace(/从[左右](?:侧面|边|侧|面)(?=看|观察|向内)/g, "")
      .replace(/(?:从|由)?(?:左耳?|右耳?)(?:往|向|朝|至|到)(?:右耳?|左耳?)|左右(?:分开|分层|两部分)/g, "")
      .replace(/(?:不看|不要|别看|不是|排除|去掉|别用|不选|不用|不想看|请勿)(?:看|显示|定位)?[左右](?:侧|边|面|半球)?/g, "")
      .replace(/[左右](?:侧|边|面)?的?(?:不要|不看|不用|去掉)/g, "");
    if (/双侧|两侧|左右都|两边|双边|左右两|左右对比|左右各|bilateral|both|全都|都要|都看/.test(cleaned)) return "both";
    const left = /左|left/.test(cleaned);
    const right = /右|right/.test(cleaned);
    if (left && right) {
      if (/还是|或者|要么|或/.test(cleaned)) return "ambiguous";
      if (/改|换|只看|只要|就要|应该是/.test(cleaned)) {
        return cleaned.lastIndexOf("左") > cleaned.lastIndexOf("右") ? "left" : "right";
      }
      return "both";
    }
    if (left || right) return left ? "left" : "right";
    return null;
  }

  function isSideEdit(text) {
    const residual = text
      .replace(/(?:不看|不要|别看|不是|排除|去掉|不用|不选|请勿)(?:看|显示)?[左右](?:侧|边)?/g, "")
      .replace(/请帮我|帮我|给我|请|我想要?|我需要|我要|麻烦|保持|保留|继续|再|仍然|还是|同样|不变|范围|这一?个|该|刚才|脑区|这次|一起|左右对比|对比|只要|只看|仅|也|先|把它|把|它|就/g, "")
      .replace(/选择|显示|定位|切换|改|换|切|到|成|为|选|看|下|要|用|是|一|侧|边|半球|双|两|左|右|都|那|个|的|吧|呢|好|left|right|both|bilateral|,|、/g, "");
    return !residual;
  }

  function readPlane(input) {
    const matches = [];
    let negated = false;
    for (const [plane, pattern] of Object.entries(planes)) {
      for (const match of input.matchAll(pattern)) {
        if (no.test(input.slice(0, match.index))) negated = true;
        else matches.push({ plane, index: match.index });
      }
    }
    matches.sort((a, b) => a.index - b.index);
    const unique = [...new Set(matches.map(item => item.plane))];
    if (unique.length > 1 && !/换成|改为|改成|还是用|只要|只看/.test(input)) {
      return { ambiguous: true, options: unique.map(plane => planeNames[plane]) };
    }
    if (matches.length) return { plane: matches.at(-1).plane, method: "explicit" };
    if (negated) return { ambiguous: true, options: viewOptions };
    const phrase = input.replace(/[·,、]|左侧|右侧|双侧|两侧|两边|帮我|给我|请|我想要|我想/g, "");
    if (/从|方向|平行|分开|分层|分成|正面|正脸|侧面|俯|仰|侧视|正视|横着|水平|纵切|侧脸|竖着|迎面|头顶|证件照/.test(phrase)) {
      const { plane } = ViewIntent.predict(phrase);
      if (plane) return { plane, method: "learned" };
      if (/正面|正脸/.test(phrase)) return { plane: "coronal", method: "explicit" };
      if (/侧面|侧脸/.test(phrase)) return { plane: "sagittal", method: "explicit" };
      if (/横着|水平/.test(phrase)) return { plane: "axial", method: "explicit" };
      if (/竖着|纵切|角度|方向/.test(phrase)) return { ambiguous: true, options: viewOptions };
    }
    return {};
  }

  function browseRequest(text) {
    const coordinates = [...text.matchAll(/([xyz])(?:=|:|为|是)?([+-]?\d+(?:\.\d+)?)(?:毫米|mm)?/g)];
    if (coordinates.length) {
      const values = {};
      for (const [, letter, value] of coordinates) values["xyz".indexOf(letter)] = Math.round(Number(value));
      return { kind: "browse", coordinates: values };
    }
    const shift = text.match(/(?:往|向|朝)?([上下前后左右])(?:平移|移动|移|挪|偏|走|调)(?:动)?([一二两三四五六七八九十]|\d+)?(?:毫米|mm|层|格|张|一点)?$/);
    const step = text.match(/(?:第|切到|再来|往|向|换|看|到|切)?([上下前后])(?:一|\d+)?(?:张|层|片|幅|个切面|个切片)$/);
    if (!shift && !step) return null;
    const unit = shift?.[2] || text.match(/\d+/)?.[0] || "1";
    const distance = /^\d+$/.test(unit) ? Number(unit) : "零一二三四五六七八九十".indexOf(unit.replace("两", "二"));
    if (step) return { kind: "browse", delta: /[上前]/.test(step[1]) ? -distance : distance };
    const direction = "左右后前下上".indexOf(shift[1]);
    return { kind: "browse", axis: Math.floor(direction / 2), delta: (direction % 2 ? 1 : -1) * distance };
  }

  class Agent {
    constructor() {
      this.reset();
    }

    reset() {
      this.current = null;
      this.pending = null;
    }

    process(raw) {
      const text = normalize(raw).slice(0, 240)
        .replace(/([左右双两])(?:侧|边)?脑室/g, "$1侧侧脑室");
      if (!text) return ask("请说出想看的脑区或切面。", examples);
      if (/^(?:重新开始|新对话|重置|清空|清空对话|重新来过)$/.test(text)) {
        this.reset();
        return { kind: "reset" };
      }
      if (/怎么用|你能做什么|支持哪些|哪些脑区|有哪些脑区|使用说明|帮助|^help$/.test(text)) {
        return { kind: "help", message: "可以按名称定位脑区，也可以切换切面、调整位置。请选择一个脑区试试。", options: examples };
      }
      if (/^(?:请|帮我)?(?:回到|返回|复位到|重新定位到|定位到)?(?:目标|目标中心|定位点|目标位置|刚才的位置|原来的位置|初始位置)$|^复位$/.test(text)) {
        this.pending = null;
        return { kind: "home" };
      }
      if (/^(?:回到|返回|定位到|去|看|显示)?(?:模板|mni|坐标)?(?:原点|零点|0,0,0|\(0,0,0\)|000)$/.test(text)) {
        this.pending = null;
        return this.commit({ key: null, side: "none", plane: "axial", origin: true, zoom: false });
      }
      if (clinical.test(text)) {
        this.pending = null;
        return review("这里可以查看标准脑的解剖位置。涉及个体病变、血流或检查判断时，需要由专业人员结合实际影像复核。");
      }
      const missing = text.match(unsupported);
      if (missing) {
        this.pending = null;
        return review("当前图谱没有“" + missing[0] + "”的独立分割，暂时无法精确定位。可以从脑区列表中选择目标。");
      }

      const { keys, rest, excluded } = readTargets(text);
      if (!keys.length && !excluded.length) {
        const movement = browseRequest(text);
        if (movement) return movement;
      }
      const view = readPlane(rest);
      let side = readSide(rest);
      const pending = this.pending;
      const previous = this.current;
      const previousChoices = pending?.views || pending?.options;
      if (previousChoices && /^(?:就|先|请选择|请|选|看|要|用)*(?:第[一二三四]个|前者|后者)(?:吧|就好)?$/.test(text)) {
        const index = text.includes("后者") ? previousChoices.length - 1
          : "一二三四".indexOf(text.match(/[一二三四]/)?.[0] || "一");
        if (previousChoices[index]) return Agent.prototype.process.call(this, previousChoices[index]);
        return ask("请从上一次列出的选项中选择。", previousChoices);
      }
      if (/长轴|短轴|斜切|斜冠|斜矢|斜轴|斜位/.test(rest)) {
        this.pending = { key: keys[0] || previous?.key, side: side || previous?.side, views: viewOptions };
        return ask("当前预览支持三个正交切面。想先用哪个方向观察？", viewOptions);
      }
      const midline = /正中(?:矢状|面|线)|中线|^正中$|midsagittal/.test(rest);
      const whole = /全脑|整个大脑|整个脑|脑全貌|脑部全景|全景|全图|还原大小|取消放大|缩小|看整体/.test(rest);
      const closeUp = /局部|放大|聚焦|拉近|特写/.test(rest) && !whole;
      const flip = /另一(?:边|侧)|对侧|换一边|换个边|换边/.test(rest);
      const follow = /保持|仍然|还是|范围|不变|继续|改成|换成|刚才|只改/.test(rest);
      if (keys.length > 1) {
        const options = targetOptions(text, keys);
        this.pending = { targets: keys, plane: view.plane, options };
        return ask("一次定位一个结构。想先看哪一个？", options);
      }
      if (keys.length === 1 && !side && pending?.options && pending.targets.includes(keys[0])) {
        const choice = pending.options[pending.targets.indexOf(keys[0])];
        side = readSide(readTargets(choice).rest);
      }
      // If a user rejects a region, don't silently continue to display it as
      // a newly accepted target. "不要左海马，改右边" keeps the structure only.
      if (!keys.length && excluded.length && side && /左|右|双/.test(text)) keys.push(excluded[0]);
      if (!keys.length && excluded.length) {
        this.pending = null;
        return ask("请指定替换后的脑区。", examples);
      }
      const specifiedTarget = keys.length > 0;
      if (!specifiedTarget) {
        const broad = Object.keys(broadTargets).find(name => rest.includes(name));
        if (broad) {
          const options = broadTargets[broad];
          const targets = options.map(name => regions.find(item => item.name === name).key);
          this.pending = { targets, side, plane: view.plane, options };
          return ask("当前图谱把“" + broad + "”细分为不同结构。想先看哪个区域？", options);
        }
        if (/动脉|静脉|神经|血管|脑沟|脑区[一二三四五六七八九十\d]|内囊|外囊|皮质|皮层|脊髓|脑叶|脑池|窦|脑回|脑核|脑室|脑脊液|视束|胶质|颅底|脑梁|脑岛|额部|枕部|颅内|眼眶|眼球|颅腔|海绵体/.test(rest)) {
          this.pending = null;
          return review("这个结构没有匹配到分割标签，请从脑区列表中选择。");
        }
      }
      if (!specifiedTarget && pending?.targets && !whole && !midline) {
        if (side) pending.side = side;
        if (view.plane) pending.plane = view.plane;
        return ask("还需要选择一个具体脑区。", pending.options);
      }
      const freshWhole = (whole || (view.plane && /标准|常规/.test(rest)))
        && !specifiedTarget && !side && !follow && !/缩小|还原|取消放大/.test(rest);
      const standaloneMidline = midline && !specifiedTarget && !side;
      let key = keys[0] || pending?.key || previous?.key;
      if (freshWhole || standaloneMidline) key = null;
      const region = byKey.get(key);
      const inherits = !specifiedTarget && key && previous?.key === key && !pending?.key;
      const inheritPending = pending && (!specifiedTarget || pending.key === key
        || pending.targets?.includes(key) || (!pending.key && !pending.targets));
      if (flip) {
        if (!previous || !["left", "right"].includes(previous.side)) {
          return ask("想换到哪一侧？", sideOptions);
        }
        side = previous.side === "left" ? "right" : "left";
      }
      if (!side && !specifiedTarget && /(?:不要|不看|排除|去掉|不是)(?:左|右)/.test(rest) && region?.paired) {
        this.pending = { key, plane: view.plane || previous?.plane };
        return ask("想保留哪一侧？", sideOptions);
      }
      if (!side && (inherits || (specifiedTarget && previous?.key === key && follow))) side = previous.side;
      if (!side && inheritPending && region?.paired) side = pending.side;
      if (view.ambiguous) {
        this.pending = { key, side, zoom: closeUp, views: view.options };
        return ask("要把哪个方向作为主切面？另外两个方向会同步显示。", view.options);
      }
      if (side === "ambiguous") {
        this.pending = { key, plane: view.plane };
        return ask("需要左侧、右侧，还是同时看双侧？", sideOptions);
      }
      if (!specifiedTarget && !view.plane && !midline && !whole && !closeUp && !flip
          && !readSide(rest) && !/^(?:看看|定位|显示)?(?:脑部|大脑|脑子|脑|切片|脑图谱)$/.test(text)) {
        return ask("还没匹配到脑区或切面。可以说“左侧丘脑”，或点开脑区列表选择。", examples);
      }
      if (!specifiedTarget && !view.plane && !midline && !whole && !closeUp && !flip
          && readSide(rest) && !isSideEdit(rest)) {
        return ask("这个脑区暂时无法匹配。请再说一下结构名称，或从列表选择。", examples);
      }
      if (!region && side && side !== "none") {
        this.pending = { side, plane: view.plane };
        return ask("想看" + sideNames[side] + "的哪个脑区？", ["丘脑", "尾状核", "杏仁核"]);
      }
      if (region && !region.paired && side && side !== "none" && side !== "both") {
        this.pending = null;
        return ask(region.name + "没有独立的左右分区。要查看整体吗？", [region.name]);
      }
      if (region?.paired && midline && (key !== "cerebellum" || side === "left" || side === "right")) {
        const target = (sideNames[side] || "") + region.name;
        this.pending = null;
        return ask("正中面固定在 X = 0。想让切面经过" + target + "，还是只看中线？", [target + "矢状位", "正中矢状位"]);
      }
      if (region?.source === "reference" && view.plane && view.plane !== "sagittal" && specifiedTarget) {
        this.pending = null;
        return ask("当前图谱没有" + region.name + "分割，只能提供正中矢状位参考。要打开哪种视图？", [region.name + "中线参考", "全脑" + planeNames[view.plane]]);
      }
      if (region?.source === "reference" && !specifiedTarget && view.plane && view.plane !== "sagittal") key = null;
      const chosen = byKey.get(key);
      const previewBoth = chosen?.paired && !side && key !== "cerebellum";
      if (!chosen?.paired) side = "none";
      else if (!side) side = key === "cerebellum" ? "none" : "both";
      const plane = view.plane || (midline && "sagittal") || (inheritPending && pending.plane)
        || (inherits && previous.plane) || chosen?.plane || previous?.plane || "axial";
      const zoom = !whole && (closeUp || (inheritPending && pending.zoom) || (inherits && previous.zoom) || false);
      const method = view.method || (inherits ? "context" : "preset");
      const plan = {
        key: key || null, side, plane, zoom: !!zoom, method,
        midline: !!(midline || chosen?.source === "reference"),
        keepPoint: !!(inherits && side === previous.side && !midline && !previous.midline),
      };
      return this.commit(plan, previewBoth);
    }

    commit(plan, previewBoth = false) {
      this.current = plan;
      this.pending = null;
      const region = byKey.get(plan.key);
      const label = describe(plan);
      const view = planeNames[plan.plane];
      if (region?.source === "reference") {
        return { kind: "reference", plan, message: "图谱没有" + label + "的独立分割。已打开正中矢状位（X = 0 mm）供观察中线，图中仅标出参考切面。", options: [] };
      }
      if (previewBoth) {
        return { kind: "preview", plan, message: "先在" + view + "显示" + label + "。要单独看哪一侧？", options: ["只看左侧", "只看右侧", "保留双侧"] };
      }
      if (plan.origin) return { kind: "locate", plan, message: "已回到 MNI 模板原点 (0, 0, 0) mm。", options: [] };
      if (!region) {
        const message = plan.midline ? "已打开正中矢状位，参考面位于 X = 0 mm。" : "已切换到全脑" + view + "，另外两个视图同步定位。";
        return { kind: "locate", plan, message, options: [] };
      }
      const extra = plan.side === "both" && plan.plane === "sagittal"
        ? "矢状位一次显示一侧，可用轴位和冠状位对照双侧。"
        : "青色实线标出这张切片在另外两幅图中的位置。";
      return { kind: "locate", plan, message: "已" + (plan.zoom ? "放大" : "定位") + label + "，主切面为" + view + "。" + extra, options: [] };
    }
  }

  return Agent;
})();
