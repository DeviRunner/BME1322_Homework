"use strict";

// Atlas IDs always refer to the accompanying TemplateFlow image, never to
// the index of a row in an FSL XML or a label in another atlas.
globalThis.Anatomy = (() => {
  const planeNames = { axial: "轴位", coronal: "冠状位", sagittal: "矢状位" };
  const planeAxes = { axial: 2, coronal: 1, sagittal: 0 };
  const sideNames = { left: "左侧", right: "右侧", both: "双侧", none: "" };
  const sources = {
    sub: "Harvard–Oxford · 皮层下",
    ctx: "Harvard–Oxford · 皮层",
    cerebellum: "Diedrichsen · 小脑",
    reference: "中线参考",
  };
  const regions = [];

  function add(key, name, english, plane, source, ids, aliases = []) {
    const paired = Array.isArray(ids.left) || source === "ctx";
    regions.push({ key, name, english, plane, source, ids, paired, aliases: [name, english, ...aliases] });
  }

  function sub(key, name, english, left, right, plane, aliases) {
    add(key, name, english, plane, "sub", { left: [left], right: [right] }, aliases);
  }

  sub("thalamus", "丘脑", "Thalamus", 4, 15, "axial", ["丘腦", "背侧丘脑", "thalamic"]);
  sub("amygdala", "杏仁核", "Amygdala", 10, 20, "coronal", ["杏仁体", "杏仁複合體", "amygdalae"]);
  add("brainstem", "脑干", "Brainstem", "sagittal", "sub", { all: [8] }, ["脑幹", "腦幹", "brain stem"]);
  sub("ventricle", "侧脑室", "Lateral ventricle", 3, 14, "axial", ["侧脑室腔", "側腦室", "lateral ventricles"]);
  sub("hippocampus", "海马", "Hippocampus", 9, 19, "coronal", ["海马体", "海馬", "hippocampi"]);
  sub("caudate", "尾状核", "Caudate", 5, 16, "axial", ["尾狀核", "caudate nucleus"]);
  sub("putamen", "壳核", "Putamen", 6, 17, "axial", ["壳状核", "殼核", "豆状核壳"]);
  sub("pallidum", "苍白球", "Globus pallidus", 7, 18, "axial", ["苍白核", "pallidum"]);
  sub("accumbens", "伏隔核", "Nucleus accumbens", 11, 21, "coronal", ["伏核", "accumbens"]);
  sub("whiteMatter", "大脑白质", "Cerebral white matter", 1, 12, "axial", ["白质", "脑白质", "white matter"]);
  sub("cortex", "大脑皮层", "Cerebral cortex", 2, 13, "axial", ["大脑皮质", "脑皮质", "脑皮层"]);

  // HOCPA includes both hemispheres. A side request clips the selected
  // mask at MNI x = 0 without inventing separate atlas IDs.
  function cortex(key, name, english, ids, aliases = [], plane = "axial") {
    add(key, name, english, plane, "ctx", { all: ids }, aliases);
  }

  cortex("insula", "岛叶", "Insular cortex", [2], ["脑岛", "岛皮层", "岛皮质", "insula"]);
  cortex("precentral", "中央前回", "Precentral gyrus", [7]);
  cortex("postcentral", "中央后回", "Postcentral gyrus", [17]);
  cortex("frontalPole", "额极", "Frontal pole", [1], ["额叶极"]);
  cortex("superiorFrontal", "额上回", "Superior frontal gyrus", [3]);
  cortex("middleFrontal", "额中回", "Middle frontal gyrus", [4]);
  cortex("inferiorFrontal", "额下回", "Inferior frontal gyrus", [5, 6]);
  cortex("temporalPole", "颞极", "Temporal pole", [8], ["颞叶极"], "coronal");
  cortex("superiorTemporal", "颞上回", "Superior temporal gyrus", [9, 10], [], "coronal");
  cortex("middleTemporal", "颞中回", "Middle temporal gyrus", [11, 12, 13], [], "coronal");
  cortex("inferiorTemporal", "颞下回", "Inferior temporal gyrus", [14, 15, 16], [], "coronal");
  cortex("parahippocampal", "海马旁回", "Parahippocampal gyrus", [34, 35], ["海马旁皮质", "海马旁区"], "coronal");
  cortex("superiorParietal", "顶上小叶", "Superior parietal lobule", [18]);
  cortex("supramarginal", "缘上回", "Supramarginal gyrus", [19, 20]);
  cortex("angular", "角回", "Angular gyrus", [21]);
  cortex("lateralOccipital", "外侧枕叶皮层", "Lateral occipital cortex", [22, 23], ["枕外侧皮层", "外侧枕叶皮质"]);
  cortex("intracalcarine", "距状沟内皮层", "Intracalcarine cortex", [24], ["距状沟内皮质"]);
  cortex("medialFrontal", "内侧额叶皮层", "Frontal medial cortex", [25], ["额内侧皮层"]);
  cortex("supplementaryMotor", "辅助运动区", "Supplementary motor cortex", [26], ["补充运动区", "辅助运动皮层", "SMA"]);
  cortex("subcallosal", "胼胝体下皮层", "Subcallosal cortex", [27], ["胼胝体下皮质"], "sagittal");
  cortex("paracingulate", "扣带旁回", "Paracingulate gyrus", [28], [], "sagittal");
  cortex("anteriorCingulate", "前扣带回", "Anterior cingulate gyrus", [29], ["前扣带皮层", "扣带回前部"], "sagittal");
  cortex("posteriorCingulate", "后扣带回", "Posterior cingulate gyrus", [30], ["后扣带皮层", "扣带回后部"], "sagittal");
  cortex("cingulate", "扣带回", "Cingulate gyrus", [29, 30], ["扣带皮层"], "sagittal");
  cortex("precuneus", "楔前叶", "Precuneus", [31], ["楔前部", "precuneous cortex"], "sagittal");
  cortex("cuneus", "楔叶", "Cuneus", [32], ["cuneal cortex"], "sagittal");
  cortex("orbitofrontal", "眶额皮层", "Frontal orbital cortex", [33], ["眶额皮质", "眶额叶", "orbitofrontal cortex"]);
  cortex("lingual", "舌回", "Lingual gyrus", [36], [], "coronal");
  cortex("fusiform", "梭状回", "Fusiform gyrus", [37, 38, 39, 40], ["梭形回", "fusiform cortex"], "coronal");
  cortex("frontalOperculum", "额盖皮层", "Frontal operculum cortex", [41], ["额盖"]);
  cortex("centralOperculum", "中央盖皮层", "Central opercular cortex", [42], ["中央盖"]);
  cortex("parietalOperculum", "顶盖皮层", "Parietal operculum cortex", [43], ["顶叶岛盖"]);
  cortex("planumPolare", "颞极平面", "Planum polare", [44], ["极平面"]);
  cortex("heschl", "颞横回", "Heschl's gyrus", [45], ["赫氏回", "赫施尔回", "heschl gyrus"]);
  cortex("planumTemporale", "颞平面", "Planum temporale", [46]);
  cortex("supracalcarine", "距状沟上皮层", "Supracalcarine cortex", [47], ["距状沟上皮质"]);
  cortex("occipitalPole", "枕极", "Occipital pole", [48], ["枕叶极"]);

  const vermis = [6, 9, 12, 15, 18, 21, 24, 27];
  add("cerebellum", "小脑", "Cerebellum", "sagittal", "cerebellum", {
    left: [1, 3, 5, 8, 11, 14, 17, 20, 23, 26, 29, 31, 33],
    right: [2, 4, 7, 10, 13, 16, 19, 22, 25, 28, 30, 32, 34],
    all: Array.from({ length: 34 }, (_, idx) => idx + 1),
  }, ["小脑半球", "小腦"]);
  add("vermis", "小脑蚓部", "Cerebellar vermis", "sagittal", "cerebellum", { all: vermis }, ["小脑蚓", "蚓部", "vermis"]);
  add("dentate", "小脑齿状核", "Dentate nucleus", "axial", "cerebellum", { left: [29], right: [30] }, ["齿状核"]);

  // These are protocol-based reference planes only. There is no ROI mask.
  add("sss", "上矢状窦", "Superior sagittal sinus", "sagittal", "reference", {}, ["上矢狀竇", "上矢状静脉窦", "SSS"]);
  add("callosum", "胼胝体", "Corpus callosum", "sagittal", "reference", {}, ["胼胝體"]);

  const byKey = new Map(regions.map(region => [region.key, region]));
  function idsFor(region, side) {
    if (region.source === "reference") return [];
    if (region.ids[side]) return region.ids[side];
    if (region.ids.all) return region.ids.all;
    return [...region.ids.left, ...region.ids.right];
  }

  function describe(plan) {
    const region = byKey.get(plan.key);
    if (!region) return plan.midline ? "正中矢状位" : plan.origin ? "模板原点" : "全脑视图";
    if (region.key === "ventricle" && plan.side === "both") return "双侧脑室";
    if (region.key === "ventricle" && plan.side !== "none") return sideNames[plan.side][0] + region.name;
    return (sideNames[plan.side] || "") + region.name;
  }

  return { regions, byKey, sources, planeNames, planeAxes, sideNames, idsFor, describe };
})();
