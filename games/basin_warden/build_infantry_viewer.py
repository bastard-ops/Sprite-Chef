"""Single-file infantry viewer page: every infantry sheet embedded, played with the game's layout.
python build_infantry_viewer.py SHEETS_DIR OUT_HTML"""
import base64, json, sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
atlas = json.loads((src / "inf_atlas.json").read_text())
for k, v in atlas.items():
    v["uri"] = "data:image/png;base64," + base64.b64encode((src / v["file"]).read_bytes()).decode()
NAMES = {"robot": "Robot infantry", "soldier": "Soldier", "gangster": "Gangster", "rioter": "Rioter", "civilian": "Civilian"}
html = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Basin Warden Infantry</title>
<meta name="claude:search" content="An animated roster of baked infantry sprites for a top-down city combat game: robot infantry, soldiers, gangsters, rioters and civilians, each armed and unarmed. Each card plays walk, idle, act or die animations and turns through sixteen facings; drag a card to rotate it.">
<style>
:root{color-scheme:dark;--bg:#1c1220;--ink:#f3e9e4;--dim:#b9a7b0;--teal:#4fe6ef;--smog:#ff8a4c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
header{padding:20px 24px 8px}h1{margin:0;font-size:28px}p{margin:4px 0;color:var(--dim);max-width:70ch}
.bar{display:flex;flex-wrap:wrap;gap:8px;padding:8px 24px 16px;align-items:center}
button{font:inherit;min-height:40px;padding:6px 14px;background:rgba(255,255,255,.08);color:var(--ink);border:1px solid rgba(255,255,255,.2);cursor:pointer}
button[aria-pressed=true]{border-color:var(--teal);background:rgba(79,230,239,.15)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;padding:0 24px 24px}
.card{background:#2a2030;border:1px solid rgba(255,255,255,.12);padding:10px}
.card canvas{width:100%;aspect-ratio:1;display:block;background:radial-gradient(#4a4050,#2a2230)}
.card b{display:block}.card span{color:var(--dim);font-size:13px}
</style></head><body>
<header><h1>Basin Warden infantry</h1><p>Ten baked infantry sheets in the gritty look: each type armed and unarmed, 16 directions, with idle, walk, act (aim and fire, swing, or flinch) and die. Drag on a card or use the buttons to turn them.</p></header>
<div class="bar"><span>Animation</span><button data-a="walk" aria-pressed="true">Walk</button><button data-a="idle">Idle</button><button data-a="act">Act</button><button data-a="die">Die</button>
<span style="margin-left:12px">Facing</span><button id="spin" aria-pressed="true">Turn slowly</button></div>
<div class="grid" id="grid"></div>
<script>
const ATLAS=__ATLAS__,NAMES=__NAMES__;
let anim='walk',spin=true,ang=0;const cards=[];
for(const [k,a] of Object.entries(ATLAS)){const [_,who,arm]=k.split('_');const d=document.createElement('div');d.className='card';
 d.innerHTML=`<canvas width="256" height="256"></canvas><b>${NAMES[who]}, ${arm}</b><span>${a.weapon?('Weapon: '+a.weapon):'No weapon'}</span>`;
 document.getElementById('grid').appendChild(d);const img=new Image();img.src=a.uri;const c=d.querySelector('canvas');
 const card={a,img,c,g:c.getContext('2d'),off:0};cards.push(card);
 let drag=null;c.addEventListener('pointerdown',e=>{drag=e.clientX;c.setPointerCapture(e.pointerId)});
 c.addEventListener('pointermove',e=>{if(drag!=null){card.off+=(e.clientX-drag)*0.02;drag=e.clientX}});c.addEventListener('pointerup',()=>drag=null)}
document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>{anim=b.dataset.a;document.querySelectorAll('[data-a]').forEach(x=>x.setAttribute('aria-pressed',x===b))});
document.getElementById('spin').onclick=e=>{spin=!spin;e.target.setAttribute('aria-pressed',spin)};
const FPS={idle:2,walk:12,act:4,die:5};let t0=performance.now();
function loop(now){requestAnimationFrame(loop);const t=(now-t0)/1000;if(spin)ang=t*0.5;
 for(const k of cards){const a=k.a,[r0,n]=a.anims[anim];let f=Math.floor(t*FPS[anim]);f=anim==='die'?Math.min(n-1,f%(n+6)):f%n;
  const col=((Math.round((ang+k.off)/(Math.PI*2/16))%16)+16)%16,cs=a.cell,g=k.g;g.clearRect(0,0,256,256);
  if(!k.img.complete)continue;const s=2.4;g.imageSmoothingEnabled=true;
  const w=cs*s;g.drawImage(k.img,col*cs,(r0+f)*cs,cs,cs,128-w/2,220-w*(1-a.ay),w,w)}}
requestAnimationFrame(loop);
</script></body></html>"""
html = html.replace("__ATLAS__", json.dumps(atlas)).replace("__NAMES__", json.dumps(NAMES))
out.write_text(html)
print(out, len(html) // 1024, "KB")
