"use strict";

globalThis.AtlasVolume = (() => {
  const { byKey, idsFor } = Anatomy;
  const dimensions = {
    axial:    { axis: 2, u: 0, v: 1, flipU: false, letters: ["L", "R", "A", "P"], code: "AX" },
    coronal:  { axis: 1, u: 0, v: 2, flipU: false, letters: ["L", "R", "S", "I"], code: "COR" },
    sagittal: { axis: 0, u: 1, v: 2, flipU: true,  letters: ["A", "P", "S", "I"], code: "SAG" },
  };

  async function unpack(encoded, count) {
    const raw = atob(encoded);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const values = new Uint8Array(await new Response(stream).arrayBuffer());
    if (values.length !== count) throw new Error("图谱体素数量与模板不一致。");
    return values;
  }

  class Volume {
    static async load(data) {
      if (!data) throw new Error("缺少 atlas-data.js。请从完整的项目文件夹打开。");
      if (typeof DecompressionStream === "undefined") throw new Error("请用新版 Edge、Chrome、Safari 或 Firefox 打开图谱。");
      const count = data.shape.reduce((a, b) => a * b);
      const arrays = await Promise.all(Object.entries(data.volumes).map(async ([key, encoded]) =>
        [key, await unpack(encoded, count)]
      ));
      return new Volume(data, Object.fromEntries(arrays));
    }

    constructor(data, volumes) {
      this.shape = data.shape;
      this.origin = data.origin;
      this.space = data.space;
      this.labels = data.labels;
      this.strides = [1, this.shape[0], this.shape[0] * this.shape[1]];
      this.volumes = volumes;
      this.focus = this.voxel([0, 0, 0]);
      this.mask = new Uint8Array(volumes.t1.length);
      this.target = null;
    }

    voxel(mm) {
      return mm.map((v, a) => Math.round(v - this.origin[a]));
    }

    world(voxel) {
      return voxel.map((v, a) => v + this.origin[a]);
    }

    index([x, y, z]) {
      return x + y * this.strides[1] + z * this.strides[2];
    }

    clamp(point) {
      return point.map((value, i) => Math.max(0, Math.min(this.shape[i] - 1, Math.round(value))));
    }

    // Return native pixels with their voxel mapping. The same mapping is used
    // for the slice, the overlay and the inverse transform of a mouse click.
    projection(plane, point, zoom = false) {
      const { u, v, axis, flipU } = dimensions[plane];
      const width = this.shape[u];
      const height = this.shape[v];
      const full = {
        width, height, axis, u, v,
        x: flipU ? width - 1 - point[u] : point[u],
        y: height - 1 - point[v],
        start: point[axis] * this.strides[axis] + (height - 1) * this.strides[v]
          + (flipU ? (width - 1) * this.strides[u] : 0),
        dx: this.strides[u] * (flipU ? -1 : 1),
        dy: -this.strides[v],
      };
      if (!zoom) return full;
      const w = Math.round(width / 2.15);
      const h = Math.round(height / 2.15);
      const left = Math.min(width - w, Math.max(0, Math.round(full.x - w / 2)));
      const top = Math.min(height - h, Math.max(0, Math.round(full.y - h / 2)));
      return { ...full, width: w, height: h, x: full.x - left, y: full.y - top,
        start: full.start + full.dx * left + full.dy * top };
    }

    pointAt(projection, px, py, point) {
      const next = [...point];
      next[projection.u] += Math.sign(projection.dx) * (Math.round(px) - projection.x);
      next[projection.v] -= Math.round(py) - projection.y;
      return this.clamp(next);
    }

    select(plan) {
      const region = byKey.get(plan.key);
      const reference = !region || region.source === "reference";
      if (reference) {
        this.target = null;
        this.mask.fill(0);
        this.focus = this.voxel([0, 0, 0]);
        return [...this.focus];
      }
      const signature = [plan.key, plan.side, !!plan.midline].join("/");
      if (this.target?.signature === signature) return [...this.focus];

      const ids = idsFor(region, plan.side);
      const raw = this.volumes[region.source];
      const select = new Uint8Array(256);
      ids.forEach(id => { select[id] = 1; });
      const separate = plan.side === "both";
      const xZero = -this.origin[0];
      const splitCortex = region.source === "ctx";
      const hemisphere = plan.side === "left" ? -1 : plan.side === "right" ? 1 : 0;
      if (separate && region.ids.right) {
        region.ids.right.forEach(id => { select[id] = 2; });
      }
      const [nx, ny] = this.shape;
      const planeSize = nx * ny;
      const counts = this.shape.map(length => new Uint32Array(length));
      const otherSide = this.shape.map(length => new Uint32Array(length));
      const min = [...this.shape];
      const max = [0, 0, 0];
      const sum = [0, 0, 0];
      let count = 0;
      let firstCount = 0;
      const mask = this.mask;
      mask.fill(0);
      for (let i = 0; i < raw.length; i++) {
        let group = select[raw[i]];
        if (!group) continue;
        const x = i % nx;
        if (splitCortex) {
          if (hemisphere && (x - xZero) * hemisphere <= 0) continue;
          if (separate && x > xZero) group = 2;
        }
        const y = Math.floor(i / nx) % ny;
        const z = Math.floor(i / planeSize);
        mask[i] = group;
        count++;
        counts[0][x]++;
        counts[1][y]++;
        counts[2][z]++;
        min[0] = Math.min(min[0], x);
        min[1] = Math.min(min[1], y);
        min[2] = Math.min(min[2], z);
        max[0] = Math.max(max[0], x);
        max[1] = Math.max(max[1], y);
        max[2] = Math.max(max[2], z);
        if (group === 2) {
          otherSide[1][y]++;
          otherSide[2][z]++;
        } else {
          firstCount++;
          sum[0] += x;
          sum[1] += y;
          sum[2] += z;
        }
      }
      if (!count || !firstCount) throw new Error("选定标签在图谱中没有有效体素。");

      // A centroid can lie in a sulcus or between hemispheres. Choose an
      // actual voxel nearest the centroid. For paired targets use the left
      // mask as the anchor and favour Y/Z slices also intersecting the right.
      const center = sum.map(value => value / firstCount);
      const preferMidline = plan.midline || (["brainstem", "vermis", "cerebellum"].includes(plan.key) && !hemisphere && !separate);
      let best = Infinity;
      let focus;
      for (let z = min[2]; z <= max[2]; z++) {
        for (let y = min[1]; y <= max[1]; y++) {
          let cost = (y - center[1]) ** 2 + (z - center[2]) ** 2;
          if (separate && !otherSide[1][y]) cost += 200000;
          if (separate && !otherSide[2][z]) cost += 200000;
          if (cost > best) continue;
          let index = planeSize * z + nx * y + min[0];
          for (let x = min[0]; x <= max[0]; x++, index++) {
            if (mask[index] !== 1) continue;
            const score = cost + (x - center[0]) ** 2 + (preferMidline ? 200000 * Math.abs(x - xZero) : 0);
            if (score < best) {
              best = score;
              focus = [x, y, z];
            }
          }
        }
      }
      this.target = { signature, ids, region, count, min, max, counts };
      this.focus = focus;
      return [...focus];
    }
  }

  Volume.planes = dimensions;
  return Volume;
})();
