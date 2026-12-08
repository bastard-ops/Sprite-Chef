"""Turn the Frontier Aegis page into the sprite version.

  python web/patch_game.py original.html web/sprites/manifest.json out/index.html

The battlefield draws baked Sprite-Chef sheets instead of the toon meshes wherever a sheet
exists; anything without a sheet (and the codex, interiors and build ghosts) keeps its mesh.
Sheets are named <model> for the Alliance and <model>_<faction> for enemies, with any
"~" model flags written as "_". A turret sheet is <model>_turret[_<faction>].
The page loads them from sprites/<name>.webp next to index.html.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SPRITE_JS = r"""
// ================= BAKED SPRITES (Sprite-Chef) =================
const SPRM=__MANIFEST__,SPRA=SPRM._alias||{};delete SPRM._alias;
const SPRT={},SPRG={},SPRL=[];const SPQ=new THREE.Quaternion(),SPV=new THREE.Vector3(),SPS=new THREE.Vector3();
function sprTex(n){if(SPRT[n])return SPRT[n];const t=new THREE.TextureLoader().load('sprites/'+n+'.webp',()=>{t.ok=1});t.minFilter=THREE.LinearMipmapLinearFilter;t.anisotropy=4;return SPRT[n]=t}
function sprGeo(n,i){const k=n+'#'+i;if(SPRG[k])return SPRG[k];const m=SPRM[n],W=m.cols*m.w,H=Math.ceil(m.n/m.cols)*m.h,r=Math.floor(i/m.cols),c=i%m.cols;
 const g=new THREE.PlaneGeometry(m.w*m.mpp,m.h*m.mpp);g.translate((m.w/2-m.ax)*m.mpp,-(m.h/2-m.ay)*m.mpp,0);const uv=g.attributes.uv,u0=c*m.w/W,u1=(c+1)*m.w/W,v1=1-r*m.h/H,v0=1-(r+1)*m.h/H;
 uv.setXY(0,u0,v1);uv.setXY(1,u1,v1);uv.setXY(2,u0,v0);uv.setXY(3,u1,v0);g.__keep=true;return SPRG[k]=g}
const SPRMAT={};function sprMat(n){return SPRMAT[n]||(SPRMAT[n]=new THREE.MeshBasicMaterial({map:sprTex(n),transparent:true,depthWrite:false,depthTest:false,fog:true}))}
function sprMesh(n){const m=new THREE.Mesh(sprGeo(n,0),sprMat(n));m.userData.sheet=n;m.userData.fr=0;m.frustumCulled=false;SPRL.push(m);return m}
function sprName(base,team,fac){const b=base.replace(/~/g,'_');const n=team===0?b:b+'_'+fac;return SPRM[n]?n:(SPRA[b]||null)}
function instS(name,team,fac,hero){const n=hero?null:sprName(name,team,fac);if(!n)return inst(name,team,fac,hero);
 const g=new THREE.Group();g.add(sprMesh(n));let head=null;const [nm,...fl]=name.split('~');const tn=sprName(nm+'_turret'+(fl.length?'~'+fl.join('~'):''),team,fac)||sprName(nm+'_turret',team,fac);
 if(tn){head=new THREE.Group();const mt=SPRM[n].mounts.turret||[0,0,0];head.position.set(mt[0],mt[1],mt[2]);head.add(sprMesh(tn));g.add(head)}
 else if(getModel(name,team,fac,hero).h){head=new THREE.Group();g.add(head)}
 g.userData.spr=1;return{g,head,spr:1}}
function sprTick(scene,cam){scene.updateMatrixWorld();const cq=cam.quaternion;let j=0;
 for(let i=0;i<SPRL.length;i++){const m=SPRL[i];let r=m,vis=true;while(r.parent){if(!r.visible)vis=false;r=r.parent}if(r!==scene)continue;SPRL[j++]=m;if(!vis)continue;
  const p=m.parent,e=p.matrixWorld.elements,M=SPRM[m.userData.sheet],a=Math.atan2(e[10],e[8]);let f=Math.round(a/(Math.PI*2/M.n));f=((f%M.n)+M.n)%M.n;
  if(f!==m.userData.fr){m.userData.fr=f;m.geometry=sprGeo(m.userData.sheet,f)}
  p.matrixWorld.decompose(SPV,SPQ,SPS);m.quaternion.copy(SPQ.invert()).multiply(cq);m.visible=!!m.material.map.ok}
 SPRL.length=j}
for(const n in SPRM)sprTex(n);
"""


def sub(s: str, old: str, new: str, count: int = 1) -> str:
    n = s.count(old)
    if n != count:
        raise SystemExit(f"expected {count} match(es), found {n}: {old[:80]!r}")
    return s.replace(old, new)


def patch(src: str, manifest: dict) -> str:
    s = src
    # 1. sprite code right after inst()
    anchor = "function dcM(p,arm){"
    s = sub(s, anchor, SPRITE_JS.replace("__MANIFEST__", json.dumps(manifest, separators=(",", ":"))) + anchor)
    # 2. battlefield units and buildings use sprites when a sheet exists
    s = sub(s, "const ii=inst(name,u.team,u.fac,false),mm=ii.g;", "const ii=instS(name,u.team,u.fac,false),mm=ii.g;")
    s = sub(s, "m=inst(name,u.team,u.fac,!!u.hero||u.type==='ecmd');u.mem=null}",
            "m=instS(name,u.team,u.fac,!!u.hero||u.type==='ecmd');u.mem=null}")
    # no blob shadow under a sprite: the shadow is baked in (squads keep their marker disc)
    s = sub(s, "sh.scale.setScalar(R0*1.3);sh.position.y=.06;u.g.add(sh);",
            "sh.scale.setScalar(R0*1.3);sh.position.y=.06;if(!(m.spr&&!sqv&&!u.t.air))u.g.add(sh);")
    s = sub(s, "function mkBldMesh(b){if(b.g)S.scene.remove(b.g);const m=inst(b.type,b.team,b.fac);if(b.t.bs){",
            "function mkBldMesh(b){if(b.g)S.scene.remove(b.g);const m=instS(b.type,b.team,b.fac);if(b.t.bs&&!m.spr){")
    # 3. face the camera and pick the direction frame every frame
    s = sub(s, "}else renderer.render(S.scene,cam);", "}else{sprTick(S.scene,cam);renderer.render(S.scene,cam)}")
    s = sub(s, "<title>Frontier Aegis</title>",
            "<title>Frontier Aegis</title>\n<meta name=\"claude:search\" content=\"A science-fiction real-time strategy "
            "game about defending a frontier colony. Build a base, train squads and vehicles, and fight off invading "
            "factions on a 3D battlefield. Units and buildings are drawn from detailed pre-rendered sprites with baked "
            "lighting and shadows, in white, orange and cyan colonist colours.\">")
    return s


def main(src, manifest, out):
    html = Path(src).read_text()
    man = json.loads(Path(manifest).read_text())
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(patch(html, man))
    print(f"wrote {out} with {len(man)} sheets")


if __name__ == "__main__":
    main(*sys.argv[1:])
