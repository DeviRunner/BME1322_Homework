"use strict";

// Small, editable seed set for view paraphrases. It is separate from the
// exact anatomy lookup and is not a held-out evaluation set.
globalThis.ViewIntent = (() => {
  const examples = {
    axial: [
      "从头顶往下看", "从脚底往上看", "沿水平方向切开", "自上而下观察", "从下面往上看",
      "俯视整个脑子", "水平着切一层", "像戴帽子那样横着切", "从上方向下看", "把上下分开",
      "平行地面切一片", "横着来一刀", "我想从头顶看进去", "水平切一张", "分成上半和下半",
      "从顶上向下看", "从头顶俯瞰", "要上下分层的图", "看横截面", "从底下仰视",
    ],
    coronal: [
      "我想从正面看", "面对面观察", "从前往后看", "从后脑勺往前看", "就像看正脸那样",
      "从脸的方向看进去", "把前后分开", "从面部向后观察", "从背后看过来", "分成前后两部分",
      "从额头往后看", "正对着脸看", "正面朝向我", "迎面看过去", "从脑后朝前看",
      "像拍证件照那样", "要前后分层的图", "和脸平行切开", "正视这张图", "沿着脸的平面切一张",
    ],
    sagittal: [
      "我想从侧面看", "从左往右看", "从右往左看", "从耳朵方向看", "侧着看脑袋",
      "头的侧面", "想看侧脸那一面", "把左右分开", "从左耳往右耳看", "沿前后方向纵切",
      "分成左右两部分", "从右耳向左耳看", "从侧边看进去", "沿着鼻梁切开", "顺着大脑纵裂切",
      "看侧面轮廓", "想看左右分层的图", "从耳边观察", "跟侧脸平行", "侧视图",
    ],
    unspecified: [
      "看看这个区域", "帮我定位一下", "我想看", "另一边", "左边的", "右边的", "左右两边对比",
      "两侧一起看", "从图谱中找出来", "一张图", "脑部结构", "请帮我标出来", "我要看右侧",
      "切换到左侧", "来一张切片", "调高一点", "往左移一点", "中间那层", "你能做什么", "放大一点",
      "我想看左右两侧", "左边和右边都要", "看一下", "右边那一块", "随便看一看", "想看看这个地方",
    ],
  };

  // Character unigrams and bigrams tolerate Chinese text without a tokenizer.
  function features(text) {
    const counts = new Map();
    for (let i = 0; i < text.length; i++) {
      for (let n = 1; n <= 2 && i + n <= text.length; n++) {
        const term = text.slice(i, i + n);
        counts.set(term, (counts.get(term) || 0) + 1);
      }
    }
    return counts;
  }

  const classes = Object.keys(examples);
  const samples = classes.flatMap((name, label) => examples[name].map(text => ({ label, terms: features(text) })));
  const vocabulary = new Map();
  for (const { terms } of samples) {
    for (const word of terms.keys()) {
      if (!vocabulary.has(word)) vocabulary.set(word, { index: vocabulary.size, count: 0 });
      vocabulary.get(word).count++;
    }
  }

  function vectorize(terms) {
    const vector = [];
    let norm = 0;
    for (const [word, count] of terms) {
      const entry = vocabulary.get(word);
      if (!entry) continue;
      const idf = Math.log((1 + samples.length) / (1 + entry.count)) + 1;
      const value = (1 + Math.log(count)) * idf;
      vector.push([entry.index, value]);
      norm += value * value;
    }
    for (const term of vector) term[1] /= Math.sqrt(norm);
    return vector;
  }

  const weights = classes.map(() => new Float64Array(vocabulary.size));
  const bias = new Float64Array(classes.length);
  function probabilities(vector) {
    const scores = weights.map((row, label) => {
      let dot = bias[label];
      for (const [index, value] of vector) dot += value * row[index];
      return Math.exp(dot);
    });
    const total = scores.reduce((a, b) => a + b, 0);
    return scores.map(score => score / total);
  }

  // One deterministic fit per page load. Training uses only the seed phrases.
  const training = samples.map(({ label, terms }) => ({ label, vector: vectorize(terms) }));
  for (let epoch = 0; epoch < 65; epoch++) {
    const rate = 0.8 / (1 + 0.035 * epoch);
    for (const row of weights) {
      for (let i = 0; i < row.length; i++) row[i] *= 1 - 0.012 * rate;
    }
    for (const { label, vector } of training) {
      const scores = probabilities(vector);
      for (let k = 0; k < classes.length; k++) {
        const delta = rate * ((k === label ? 1 : 0) - scores[k]);
        for (const [index, value] of vector) weights[k][index] += delta * value;
        bias[k] += 0.025 * delta;
      }
    }
  }

  function predict(text) {
    const terms = features(text);
    const vector = vectorize(terms);
    const scores = probabilities(vector);
    const best = Math.max(...scores);
    const label = classes[scores.indexOf(best)];
    const enoughContext = vector.length >= 4 && vector.length >= terms.size * 0.42;
    const plane = enoughContext && best >= 0.65 && label !== "unspecified" ? label : null;
    return { plane, score: best };
  }
  return { predict };
})();
