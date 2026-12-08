// Pull every model out of the Frontier Aegis page as a list of primitives, per palette.
//   node tools/extract_models.js game.html models/fa_models.json
// The page's own model functions run against a stand-in THREE that records each geometry's
// constructor arguments instead of building meshes.
const fs = require('fs');
const [src, out] = process.argv.slice(2);
const html = fs.readFileSync(src, 'utf8');
const cut = (a, b) => { const i = html.indexOf(a), j = html.indexOf(b, i); if (i < 0 || j < 0) throw new Error('marker ' + a + ' / ' + b); return html.slice(i, j); };

class Geo { constructor(type, args) { this.type = type; this.args = args; this.ops = []; }
  rotateX(a) { this.ops.push(['rx', a]); return this } rotateY(a) { this.ops.push(['ry', a]); return this }
  rotateZ(a) { this.ops.push(['rz', a]); return this } translate(x, y, z) { this.ops.push(['t', x, y, z]); return this }
  scale(x, y, z) { this.ops.push(['s', x, y, z]); return this } dispose() {} }
const G = n => class extends Geo { constructor(...a) { super(n, a) } };
const THREE = { BoxGeometry: G('box'), CylinderGeometry: G('cyl'), SphereGeometry: G('sph'), ConeGeometry: G('cone'),
  OctahedronGeometry: G('oct'), DodecahedronGeometry: G('dod'), TorusGeometry: G('torus'), IcosahedronGeometry: G('ico'),
  TetrahedronGeometry: G('tet'), RingGeometry: G('ring'), PlaneGeometry: G('plane'), CircleGeometry: G('circle'),
  LatheGeometry: G('lathe'), CapsuleGeometry: G('capsule') };

const PLAYER = eval('(' + cut('const PLAYER=', ';\n').slice('const PLAYER='.length) + ')');
const FAC = eval('(' + cut('const FAC=', ';\n').slice('const FAC='.length) + ')');
// helpers + models; merge() is only used by platePts for a bounding box, which we skip
let code = cut('const B=(w,h,d)=>', 'function merge(parts)') + cut('// ================= MODELS', 'const MC={}');
const extra = cut('function dcM(p,arm)', 'const RINGG');
code = code + extra.replace(/const RINGG[\s\S]*/, '');
const fn = new Function('THREE', 'PLAYER', 'Math', `${code}; return {MD, ASKIN: () => ASKIN, setSkin: v => { ASKIN = v }};`);
const { MD, setSkin } = fn(THREE, PLAYER, Math);

const hex = c => '#' + (c >>> 0).toString(16).padStart(6, '0');
function dumpParts(parts) {
  return (parts || []).map(q => ({ g: q.g.type, a: q.g.args, ops: q.g.ops, c: hex(q.c), p: q.p || [0, 0, 0], r: q.r || [0, 0, 0], s: q.s || [1, 1, 1], o: q.o }));
}
const PAL = { alliance: PLAYER };
for (const k in FAC) PAL[k] = FAC[k];
const res = { palettes: {}, models: {} };
for (const k in PAL) res.palettes[k] = Object.fromEntries(['W', 'C', 'D', 'M', 'V', 'A'].map(r => [r, hex(PAL[k][r])]));
for (const name of Object.keys(MD)) {
  res.models[name] = {};
  for (const pk in PAL) {
    for (const skin of [0, 1]) {
      setSkin(skin);
      let d; try { d = MD[name](PAL[pk]) } catch (e) { console.error('skip', name, pk, e.message); continue }
      setSkin(0);
      const m = { b: dumpParts(d.b), h: dumpParts(d.h), hp: d.hp || null, sc: d.sc || 1, fx: dumpParts(d.fx) };
      res.models[name][pk + (skin ? '~b' : '')] = m;
    }
  }
}
fs.writeFileSync(out, JSON.stringify(res));
console.log(Object.keys(res.models).length, 'models');
