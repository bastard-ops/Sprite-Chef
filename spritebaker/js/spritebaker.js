/*
 * spritebaker.js - draw baked direction sheets with the plain Canvas 2D API.
 * No dependencies. Works with sprites.js written by `spritebaker export-web`.
 *
 *   const sheets = await SpriteBaker.load();            // reads window.SPRITE_SHEETS
 *   const tank = new SpriteBaker.Unit(sheets, { hull: "tank_hull", turret: "tank_turret", x: 200, y: 150 });
 *   tank.heading = Math.atan2(vy, vx);                   // radians, 0 = right, clockwise (canvas y-down)
 *   tank.turretHeading = Math.atan2(ty - tank.y, tx - tank.x);
 *   tank.update(dt); tank.draw(ctx);
 *   sheets.tank_wreck_burnt.draw(ctx, x, y, angle);      // any sheet on its own
 *
 * Runtime effects (hit marks, mud, used-up reactive armour, gun recoil) are done
 * on the CPU from the baked model-position sheet, once per change of frame or
 * effect state, and cached, so drawing stays a single drawImage per layer.
 * They need the position sheet (export with include_pos) and readable pixels:
 * embedded data URIs, or PNG files served over http (file:// PNGs taint the canvas).
 */
(function (global) {
  "use strict";
  const TAU = Math.PI * 2;

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("could not load " + src.slice(0, 80)));
      img.src = src;
    });
  }

  function pixels(img) {
    try {
      const c = document.createElement("canvas");
      c.width = img.width; c.height = img.height;
      const g = c.getContext("2d", { willReadFrequently: true });
      g.drawImage(img, 0, 0);
      return g.getImageData(0, 0, img.width, img.height);
    } catch (e) {
      console.warn("spritebaker: pixels unreadable (serve over http or embed sheets); effects off", e);
      return null;
    }
  }

  // small 3D value noise for ragged mud lines and scorch edges
  function hash3(x, y, z) {
    let h = (x * 374761393 + y * 668265263 + z * 2147483647) | 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  }
  function vnoise(x, y, z) {
    const ix = Math.floor(x), iy = Math.floor(y), iz = Math.floor(z);
    let fx = x - ix, fy = y - iy, fz = z - iz;
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
    const l = (a, b, t) => a + (b - a) * t;
    const c = (dx, dy, dz) => hash3(ix + dx, iy + dy, iz + dz);
    return l(l(l(c(0, 0, 0), c(1, 0, 0), fx), l(c(0, 1, 0), c(1, 1, 0), fx), fy),
             l(l(c(0, 0, 1), c(1, 0, 1), fx), l(c(0, 1, 1), c(1, 1, 1), fx), fy), fz);
  }
  const smooth = (e0, e1, x) => { const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t); };

  class Sheet {
    constructor(def, image, pos) {
      Object.assign(this, def);
      this.image = image;
      this.posImage = pos || null;
      this.w = def.frame_size[0];
      this.h = def.frame_size[1];
      this.ax = def.anchor_px[0];
      this.ay = def.anchor_px[1];
      this.anchorZ = (def.anchor_model || [0, 0, 0])[2];
      this._pos = undefined;   // ImageData, read lazily
      this._col = undefined;
    }

    /** Nearest of the N frames for a heading in radians (0 = right, clockwise). */
    frameIndex(angle) {
      const n = this.directions;
      return ((Math.round(angle / (TAU / n)) % n) + n) % n;
    }

    frameRect(i) {
      return [(i % this.columns) * this.w, Math.floor(i / this.columns) * this.h, this.w, this.h];
    }

    /** Draw frame i with its anchor (the model's ground point) at x, y. */
    drawFrame(ctx, i, x, y, scale = 1) {
      const [sx, sy, w, h] = this.frameRect(i);
      ctx.drawImage(this.image, sx, sy, w, h, x - this.ax * scale, y - this.ay * scale, w * scale, h * scale);
    }

    draw(ctx, x, y, angle, scale = 1) {
      this.drawFrame(ctx, this.frameIndex(angle), x, y, scale);
    }

    /** Pixel offset [dx, dy] of a named mount point (e.g. "turret") in frame i. */
    mount(name, i) {
      const m = this.mounts && this.mounts[name];
      return m ? m[i] : [0, 0];
    }

    posData() {
      if (this._pos === undefined) this._pos = this.posImage ? pixels(this.posImage) : null;
      return this._pos;
    }

    colorData() {
      if (this._col === undefined) this._col = pixels(this.image);
      return this._col;
    }

    partId(name) { return this.parts.indexOf(name); }

    /** Model-space point under a pixel offset (lx, ly) from the anchor in frame i, or null. */
    modelPointAt(i, lx, ly) {
      const P = this.posData();
      if (!P) return null;
      const x = Math.floor(lx + this.ax), y = Math.floor(ly + this.ay);
      if (x < 0 || y < 0 || x >= this.w || y >= this.h) return null;
      const [sx, sy] = this.frameRect(i);
      const k = ((sy + y) * P.width + sx + x) * 4;
      if (P.data[k + 3] === 0) return null;
      const lo = this.pos_bounds[0], hi = this.pos_bounds[1];
      return [0, 1, 2].map((c) => lo[c] + (hi[c] - lo[c]) * P.data[k + c] / 255);
    }

    /**
     * Frame i with runtime effects applied, as a cached canvas.
     * fx = { damage: [[x,y,z,radius],...], spent: Set<partName>, mud: metres,
     *        recoil: [dx, dy] pixels, gun: partName, version: number }
     */
    effectFrame(i, fx) {
      const key = fx.id + "|" + i + "|" + fx.version + "|" + (fx.recoil ? fx.recoil.map(Math.round).join(",") : "");
      this._cache = this._cache || new Map();
      const hit = this._cache.get(key);
      if (hit) return hit;
      const P = this.posData(), C = this.colorData();
      if (!P || !C) return null;
      const [sx, sy, w, h] = this.frameRect(i);
      const out = new ImageData(w, h);
      const o = out.data, pd = P.data, cd = C.data, W = P.width;
      const lo = this.pos_bounds[0], hi = this.pos_bounds[1];
      const spent = new Set([...(fx.spent || [])].map((n) => this.partId(n)).filter((n) => n >= 0));
      const gun = fx.gun ? this.partId(fx.gun) : -1;
      const rx = fx.recoil ? Math.round(fx.recoil[0]) : 0, ry = fx.recoil ? Math.round(fx.recoil[1]) : 0;
      const damage = fx.damage || [];
      const mud = fx.mud || 0;
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          let k = ((sy + y) * W + sx + x) * 4;
          let part = pd[k + 3] - 1;
          const ok = (y * w + x) * 4;
          if (gun >= 0 && (rx || ry)) {
            const qx = x + rx, qy = y + ry;
            const qk = qx >= 0 && qy >= 0 && qx < w && qy < h ? ((sy + qy) * W + sx + qx) * 4 : -1;
            if (qk >= 0 && pd[qk + 3] - 1 === gun) { k = qk; part = gun; }
            else if (part === gun) { o[ok + 3] = 0; continue; }
          }
          let r = cd[k], g = cd[k + 1], b = cd[k + 2];
          const a = cd[k + 3];
          if (part >= 0) {
            const mx = lo[0] + (hi[0] - lo[0]) * pd[k] / 255;
            const my = lo[1] + (hi[1] - lo[1]) * pd[k + 1] / 255;
            const mz = lo[2] + (hi[2] - lo[2]) * pd[k + 2] / 255;
            if (spent.has(part)) { r = r * 0.3 * 0.5 + 20; g = g * 0.3 * 0.5 + 18; b = b * 0.3 * 0.5 + 15; }
            if (mud > 0) {
              const m = smooth(mud, mud * 0.4, mz + this.anchorZ + (vnoise(mx * 6, my * 6, mz * 6) - 0.5) * 0.25) * 0.9;
              r += (82 - r) * m; g += (66 - g) * m; b += (46 - b) * m;
            }
            for (const d of damage) {
              const dist = Math.hypot(mx - d[0], my - d[1], mz - d[2]) / d[3] + (vnoise(mx * 9, my * 9, mz * 9) - 0.5) * 0.5;
              const s = (1 - smooth(0.2, 1.0, dist)) * 0.9;
              r += (10 - r) * s; g += (9 - g) * s; b += (8 - b) * s;
              // grey ash / bare-metal ring so marks read on dark, shadowed faces too
              const rim = (1 - smooth(0.0, 0.2, Math.abs(dist - 0.45))) * 0.75;
              r += (128 - r) * rim; g += (118 - g) * rim; b += (104 - b) * rim;
            }
          }
          o[ok] = r; o[ok + 1] = g; o[ok + 2] = b; o[ok + 3] = a;
        }
      }
      const c = document.createElement("canvas");
      c.width = w; c.height = h;
      c.getContext("2d").putImageData(out, 0, 0);
      if (this._cache.size > 64) this._cache.clear();
      this._cache.set(key, c);
      return c;
    }

    /** Draw frame i with effects (falls back to the plain frame when no effects or pixels). */
    drawFrameFx(ctx, i, x, y, fx, scale = 1) {
      const busy = fx && ((fx.damage && fx.damage.length) || (fx.spent && fx.spent.size) || fx.mud || (fx.recoil && (Math.round(fx.recoil[0]) || Math.round(fx.recoil[1]))));
      const c = busy ? this.effectFrame(i, fx) : null;
      if (!c) return this.drawFrame(ctx, i, x, y, scale);
      ctx.drawImage(c, x - this.ax * scale, y - this.ay * scale, this.w * scale, this.h * scale);
    }
  }

  let effectsIds = 0;
  class Effects {
    constructor() { this.id = ++effectsIds; this.damage = []; this.spent = new Set(); this.mud = 0; this.recoil = null; this.gun = "gun"; this.version = 0; }
    addDamage(p, radius = 0.35) { this.damage.push([p[0], p[1], p[2], radius]); if (this.damage.length > 16) this.damage.shift(); this.version++; }
    setPartSpent(name, spent = true) { spent ? this.spent.add(name) : this.spent.delete(name); this.version++; }
    setMud(h) { this.mud = h; this.version++; }
  }

  /** A hull plus an optional turret that aims on its own. */
  class Unit {
    constructor(sheets, opts) {
      this.hull = sheets[opts.hull];
      this.turret = opts.turret ? sheets[opts.turret] : null;
      if (!this.hull) throw new Error("unknown sheet " + opts.hull);
      this.x = opts.x || 0; this.y = opts.y || 0;
      this.heading = opts.heading || 0;
      this.turretHeading = opts.turretHeading != null ? opts.turretHeading : this.heading;
      this.scale = opts.scale || 1;
      this.recoilPixels = opts.recoilPixels || 6;
      this.hullFx = new Effects();
      this.turretFx = new Effects();
      this._recoil = 0;
    }

    fire() { this._recoil = 1; }

    update(dt) {
      if (this._recoil > 0) this._recoil = Math.max(0, this._recoil - dt * 4);
      if (this.turret) {
        const i = this.turret.frameIndex(this.turretHeading);
        const m = this.turret.mount("muzzle", i);
        const len = Math.hypot(m[0], m[1]) || 1;
        const k = this.recoilPixels * this._recoil / len;
        this.turretFx.recoil = this._recoil > 0 ? [m[0] * k, m[1] * k] : null;
      }
    }

    turretPos() {
      const m = this.hull.mount("turret", this.hull.frameIndex(this.heading));
      return [this.x + Math.round(m[0]) * this.scale, this.y + Math.round(m[1]) * this.scale];
    }

    draw(ctx) {
      this.hull.drawFrameFx(ctx, this.hull.frameIndex(this.heading), this.x, this.y, this.hullFx, this.scale);
      if (this.turret) {
        const [tx, ty] = this.turretPos();
        this.turret.drawFrameFx(ctx, this.turret.frameIndex(this.turretHeading), tx, ty, this.turretFx, this.scale);
      }
    }

    /** Put a hit mark where (px, py) lands on the unit. Returns true on a hit. */
    hit(px, py, radius = 0.35) {
      const layers = [];
      if (this.turret) layers.push([this.turret, this.turretFx, this.turretHeading, ...this.turretPos()]);
      layers.push([this.hull, this.hullFx, this.heading, this.x, this.y]);
      for (const [sheet, fx, angle, ox, oy] of layers) {
        const p = sheet.modelPointAt(sheet.frameIndex(angle), (px - ox) / this.scale, (py - oy) / this.scale);
        if (p) { fx.addDamage(p, radius); return true; }
      }
      return false;
    }
  }

  /** Load sheets from window.SPRITE_SHEETS (or the given object). Returns {name: Sheet}. */
  async function load(defs = global.SPRITE_SHEETS, names = null) {
    const out = {};
    await Promise.all(Object.entries(defs).filter(([n]) => !names || names.includes(n)).map(async ([n, d]) => {
      const [img, pos] = await Promise.all([loadImage(d.image), d.pos ? loadImage(d.pos) : null]);
      out[n] = new Sheet(d, img, pos);
    }));
    return out;
  }

  global.SpriteBaker = { load, Sheet, Unit, Effects, loadImage };
})(typeof window !== "undefined" ? window : globalThis);
