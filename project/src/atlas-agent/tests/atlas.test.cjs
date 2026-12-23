"use strict";

// Run with node --test tests/atlas.test.cjs (Node 18+). No npm dependencies.
const test = require("node:test");
const assert = require("node:assert/strict");
require("../anatomy.js");
require("../intent.js");
require("../agent.js");
require("../volume.js");
require("../atlas-data.js");

const { describe, planeAxes, regions, sideNames } = Anatomy;

test("side clarification and edits preserve the target and view", () => {
  const agent = new AtlasAgent();
  const first = agent.process("我想看看海马");
  assert.equal(first.kind, "preview");
  assert.equal(first.plan.side, "both");
  for (const option of first.options) assert.equal(agent.process(option).kind, "locate", option);
  assert.equal(agent.process("左边").plan.side, "left");
  assert.equal(agent.process("改成轴位").plan.plane, "axial");
  assert.equal(agent.process("局部放大").plan.zoom, true);
  const right = agent.process("改成右边，范围还是全脑").plan;
  assert.deepEqual([right.key, right.side, right.plane, right.zoom], ["hippocampus", "right", "axial", false]);
  assert.equal(agent.process("换另一边").plan.side, "left");
  assert.equal(agent.process("重新开始").kind, "reset");
  assert.equal(agent.process("右侧").kind, "ask");
  assert.equal(agent.process("丘脑").plan.side, "right");
});

test("names, negation, conflicting views and out-of-atlas requests", () => {
  const agent = new AtlasAgent();
  assert.equal(agent.process("定位左侧海马旁回").plan.key, "parahippocampal");
  assert.equal(agent.process("不要左侧海马，改成右边").plan.side, "right");
  assert.equal(agent.process("不要看左侧海马").kind, "ask");
  assert.equal(agent.process("换到下丘脑").kind, "review");
  assert.equal(agent.process("想知道海马有没有萎缩").kind, "review");
  const choice = agent.process("左侧海马、右侧杏仁核");
  assert.equal(choice.kind, "ask");
  assert.deepEqual(choice.options, ["左侧海马", "右侧杏仁核"]);
  assert.equal(describe(agent.process("后者").plan), "右侧杏仁核");
  assert.equal(agent.process("请看左侧海马，轴位还是矢状位").kind, "ask");
  const result = agent.process("后者");
  assert.deepEqual([result.plan.key, result.plan.side, result.plan.plane], ["hippocampus", "left", "sagittal"]);
  assert.equal(agent.process("右侧颞叶矢状面").kind, "ask");
  const lobe = agent.process("颞上回").plan;
  assert.deepEqual([lobe.key, lobe.side, lobe.plane], ["superiorTemporal", "right", "sagittal"]);
  assert.equal(agent.process("右侧视神经冠状位").kind, "review");
  assert.equal(agent.process("右侧海马正中矢状位").kind, "ask");
});

test("informal view requests and named reference planes", () => {
  const agent = new AtlasAgent();
  for (const [phrase, plane] of [["从头顶往下看", "axial"], ["从正脸看", "coronal"], ["从侧面看", "sagittal"]]) {
    const plan = agent.process(phrase + "左侧海马").plan;
    assert.deepEqual([plan.plane, plan.side], [plane, "left"], phrase);
  }
  for (const name of ["我想看上矢状窦", "SSS", "corpus callosum"]) {
    const result = agent.process(name);
    assert.equal(result.kind, "reference");
    assert.equal(result.plan.plane, "sagittal");
    assert.deepEqual(Anatomy.idsFor(Anatomy.byKey.get(result.plan.key), "none"), []);
  }
  assert.equal(agent.process("左侧杏仁核的冠状位").plan.plane, "coronal");
  assert.equal(agent.process("换成另一侧").plan.side, "right");
});

test("each selectable label lands inside the requested mask, with consistent RAS axes", async () => {
  const volume = await AtlasVolume.load(ATLAS_DATA);
  const agent = new AtlasAgent();
  for (const region of regions) {
    const sides = region.paired ? ["left", "right", "both"] : ["none"];
    for (const side of sides) {
      const command = sideNames[side] + region.name;
      const plan = agent.process(command).plan;
      assert.equal(plan?.key, region.key, command);
      assert.equal(plan.side, side, command);
      const point = volume.select(plan);
      const mm = volume.world(point);
      const index = volume.index(point);
      if (region.source === "reference") {
        assert.equal(volume.target, null);
        assert.equal(mm[0], 0);
        assert.equal(volume.mask[index], 0);
        continue;
      }
      const target = volume.target;
      assert.ok(target.ids.includes(volume.volumes[region.source][index]), command);
      assert.equal(volume.mask[index], 1, command);
      if (side === "left") assert.ok(mm[0] < 0, command);
      if (side === "right") assert.ok(mm[0] > 0, command);
      for (const [view, axis] of Object.entries(planeAxes)) {
        assert.ok(target.counts[axis][point[axis]] > 0, command);
        for (const zoom of [true, false]) {
          const p = volume.projection(view, point, zoom);
          assert.equal(p.start + p.x * p.dx + p.y * p.dy, index, command);
          assert.deepEqual(volume.pointAt(p, p.x, p.y, point), point);
        }
      }
    }
  }
  for (const [command, expected, label] of [
    ["左侧海马", [-25, -22, -14], 9],
    ["右侧海马", [26, -21, -14], 19],
    ["脑干", [0, -31, -34], 8],
  ]) {
    const plan = agent.process(command).plan;
    const point = volume.select(plan);
    assert.deepEqual(volume.world(point), expected, describe(plan));
    assert.equal(volume.volumes.sub[volume.index(point)], label);
  }
});

test("screen orientation and click inversion at crop boundaries", async () => {
  const volume = await AtlasVolume.load(ATLAS_DATA);
  for (const name of Object.keys(planeAxes)) {
    const p = volume.projection(name, volume.focus);
    const topLeft = volume.pointAt(p, 0, 0, volume.focus);
    const bottomRight = volume.pointAt(p, p.width - 1, p.height - 1, volume.focus);
    assert.equal(topLeft[p.u], name === "sagittal" ? 217 : 0);
    assert.equal(topLeft[p.v], volume.shape[p.v] - 1);
    assert.equal(bottomRight[p.v], 0);
    assert.equal(bottomRight[p.u], name === "sagittal" ? 0 : 181);
    for (const point of [topLeft, bottomRight]) {
      const crop = volume.projection(name, point, true);
      assert.deepEqual(volume.pointAt(crop, crop.x, crop.y, point), point);
      assert.equal(crop.start + crop.dx * crop.x + crop.dy * crop.y, volume.index(point));
    }
  }
});
