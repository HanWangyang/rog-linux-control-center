/* Offline AniMe Vision editor. No device writes. The commit callback receives
   810 bytes as hex in the controller's 1-based LED order. */
(() => {
'use strict';
const tr=window.tr||((zh)=>zh);
const grid=window.animeGrid;
const encode=a=>Array.from(a,n=>n.toString(16).padStart(2,'0')).join('').toUpperCase();
const decode=s=>Uint8Array.from(s.match(/../g),v=>parseInt(v,16));
const count=a=>a.reduce((n,v)=>n+(v>0),0);
const glyph={
 pen:'M4 16 16 4a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4',
 photo:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM3 17l5-5 4 4 4-5 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0',
 erase:'M3 14l10-11a1.5 1.5 0 0 1 2 0l6 6a1.5 1.5 0 0 1 0 2l-9 10H8l-5-5a1.5 1.5 0 0 1 0-2zM8 9l8 8M10 21h11',
 undo:'M9 5 3 11l6 6M4 11h11a6 6 0 0 1 6 6v2',
 redo:'M15 5l6 6-6 6M20 11H9a6 6 0 0 0-6 6v2',
 arrows:'m4 7 5 5-5 5m6-10 5 5-5 5m6-10 5 5-5 5',
 beat:'M2 12h5l3-8 4 16 3-8h5',
 bars:'M3 10v4m4-8v12m5-16v20m5-14v8m4-6v4',
 fill:'M4 4h16v16H4zM4 17 17 4M4 11l7-7M9 20 20 9m-5 11 5-5',
 focus:'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0',
 zoom:'M11 7v8m-4-4h8m2 6 5 5M3 11a8 8 0 1 0 16 0 8 8 0 0 0-16 0',
 fit:'M2 8h6V2m8 0v6h6m0 8h-6v6m-8 0v-6H2'
};
const pic=k=>glyph[k]?'<i aria-hidden="true"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+glyph[k]+'"/></svg></i>':icon(k);
const pattern=id=>encode(grid.map(({u,v})=>{
 const x=u-.35*(v-7),d=Math.abs(v-7);
 if(id==='arrows'){
   const column=x+d*.9;
   if(d>6)return 0;
   for(let i=0;i<5;i++){
     const a=column-(20+8*i);
     if(a>=0&&a<3)return [74,112,153,203,255][i];
   }
 }else if(id==='beat'){
   const curve=[0,0,0,1,1,0,0,-2,-4,6,3,0,-1,-3,-2,0,0,0];
   const j=Math.floor(x)%curve.length;
   const y=v-7, a=curve[j], b=curve[(j+1)%curve.length];
   if(Math.abs(y-a)<=1||y>=Math.min(a,b)&&y<=Math.max(a,b))return 240;
 }else if(id==='bars'){
   const j=Math.floor(x);
   if(j%4<2&&d<=[1,4,6,3,5,1,3,6,2,4,1][(j>>2)%11])return 255-18*d;
 }else if(id==='fill')return 255;
 return 0;
}));
const defaultHex=()=>pattern('arrows');
// Both projections preserve the same four extremal LEDs in wire order.
// A round stroke on their hull pads every edge equally, including the slope.
const corners=[0,grid.length-1,grid.findIndex(p=>p.y===grid[grid.length-1].y),grid.findIndex(p=>p.v===0)];
const outline=points=>corners.map(i=>points[i].x.toFixed(3)+','+points[i].y.toFixed(3)).join(' ');
// The editor shortcuts and the expanded map share the same 810 positions.
// Batch non-overlapping dots of the same intensity in one paint operation.
// The expanded map, tiny shortcuts and rotated drawings have different scales.
let plots=new WeakMap();
document.addEventListener("visibilitychange",()=>{plots=new WeakMap();});
document.addEventListener("contextrestored",e=>plots.delete(e.target),true);
function plot(canvas,data,lift=1,flat=false){
 const ctx=canvas.getContext('2d'),h=canvas.height,w=canvas.width;
 const expanded=canvas.id==='map';
 const plate=expanded&&document.documentElement.dataset.theme==='light';
 let geometry=plots.get(canvas);
 if(!geometry||geometry.w!==w||geometry.h!==h||geometry.flat!==flat||geometry.lift!==lift||geometry.plate!==plate){
   const step=plate?Math.min(w/71,h/18):Math.min(w/69,h/16);
   const rows=plate?72:69;
   const points=grid.map(({index,x,y,u,v})=>({
     index,x:w/2+(flat?(x-(plate?33.5:26.5))*1.44*h/rows:(u-33.5)*step),
     y:h/2+(flat?(y-33.5)*h/rows:(7-v)*step)
   }));
   const radius=flat?(plate?h/rows*.59:h/116):step*.39;
   geometry={w,h,flat,lift,plate,points,radius,colors:[]};
   // Keep the backing out of the canvas so partial clears never erase it.
   // Thumbnails keep the same coordinates across themes and are drawn only
   // once. Cache their backing even in dark mode, then reveal it with CSS.
   if(plate||!expanded){
     const stroke=flat?3.5*h/rows:step*(expanded?2.7:1.86);
     const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><polygon points="${outline(points)}" fill="#151923" stroke="#151923" stroke-width="${stroke}" stroke-linejoin="round"/></svg>`;
     canvas.style.setProperty('--led-board','url("data:image/svg+xml,'+encodeURIComponent(svg)+'")');
   }else canvas.style.removeProperty('--led-board');
   // The 960 × 280 expanded view has room to clear each dot's whole
   // antialiased footprint without touching a neighbour in either projection.
   // Small editor thumbnails and other resolutions always repaint in full.
   if(w===960&&h===280){
     geometry.bounds=new Uint16Array(4*grid.length);
     geometry.levels=new Uint8Array(256);
     for(const {index,x:cx,y:cy} of points){
       const x=Math.floor(cx-radius),y=Math.floor(cy-radius);
       geometry.bounds.set([x,y,Math.ceil(cx+radius)-x,Math.ceil(cy+radius)-y],index*4);
     }
   }
   plots.set(canvas,geometry);
 }
 const {points,radius,colors,bounds,levels}=geometry,paths=new Map();
 const now=performance.now();
 let prior=geometry.last;
 if(prior){
   // Many tiny clears are more expensive than a fresh canvas for a dense
   // animation. Also refresh after a pause and periodically while playing.
   let changed=0,shades=0;
   levels.fill(0);
   for(let i=0;i<data.length;i++){
     const v=data[i];
     if(!levels[v]){levels[v]=1;shades++;}
     if(v!==prior[i])changed++;
   }
   if(changed>grid.length/2||shades>64||now-geometry.fullAt>2500)prior=null;
 }
 if(!prior){
   ctx.clearRect(0,0,w,h);
   geometry.fullAt=now;
 }
 for(const {index,x:cx,y:cy} of points){
   const level=data[index];
   if(prior){
     if(prior[index]===level)continue;
     const i=index*4;
     ctx.clearRect(bounds[i],bounds[i+1],bounds[i+2],bounds[i+3]);
   }
   let path=paths.get(level);
   if(!path){
     if(!colors[level]){
       const value=level/255*lift;
       colors[level]='rgb('+[36+219*value,42+213*value,56+199*value].join(',')+')';
     }
     path=new Path2D();
     paths.set(level,path);
   }
   path.moveTo(cx+radius,cy);
   path.arc(cx,cy,radius,0,Math.PI*2);
 }
 for(const [level,path] of paths){
   ctx.fillStyle=colors[level];
   ctx.fill(path);
 }
 // Callers may mutate or reuse their frame between calls.
 if(bounds)(geometry.last??=new Uint8Array(grid.length)).set(data);
}
let active=null;
function mount(node,hex,commit,snapshot){
 const valid=typeof hex==='string'&&/^[a-fA-F0-9]{1620}$/.test(hex)?hex:defaultHex();
 active={node,hex:valid,commit};
 function shortcut(id,label,tool,frame,title,action){
   const button=document.createElement('button');
   button.type='button';button.id=id;button.title=title;
   button.setAttribute('aria-haspopup','dialog');
   button.innerHTML=`<canvas width="414" height="96" aria-hidden="true"></canvas>
     <b>${pic(tool)}${label}</b>`;
   plot(button.querySelector('canvas'),decode(frame));
   button.onclick=action;
   node.append(button);
 }
 node.replaceChildren();
 shortcut('edit-pixels',tr('编辑点阵','Edit LEDs','ドット編集'),'pen',valid,tr('继续编辑当前图案','Edit this drawing','現在の絵を編集'),()=>open());
 if(snapshot)shortcut('from-frame',tr('用上一帧','Last frame','前のフレーム'),'photo',snapshot.hex,
   tr('用「'+snapshot.title+'」最后显示的画面绘制','Draw over the last frame of “'+snapshot.title+'”','「'+snapshot.title+'」の最後のフレームを編集'),()=>open(snapshot.hex));
}
function open(snapshot,commitFrame){
 // A captured preview stays private to this dialog until the user chooses Done.
 const session=commitFrame?{hex:snapshot,commit:commitFrame}:active;
 if(!session||(!commitFrame&&!session.node.isConnected)||document.querySelector('dialog[open]'))return;
 const dlg=document.createElement('dialog');
 dlg.id='px-modal';
 dlg.setAttribute('aria-labelledby','px-title');
 const q=s=>dlg.querySelector(s);
 const options=(type,items)=>items.map(([key,txt,ic])=>
   `<button data-${type}="${key}" type="button">${ic?pic(ic):''}${txt}</button>`).join('');
 const cells=grid.map(({index,x,y})=>({index,x:3.5+x*1.438,y:3.5+y}));
 const total=grid.length;
 dlg.innerHTML=`<div class="px-head">
    <h2 id="px-title">${pic('matrix')}${tr('绘制点阵','LED editor','ドットエディター')}</h2>
    <span class="px-meta" id="px-lit"></span>
    <div class="px-history">
     <button title="${tr('撤销','Undo','元に戻す')} (Ctrl Z)" id="px-undo" aria-label="${tr('撤销','Undo','元に戻す')}">${pic('undo')}<span>${tr('撤销','Undo','元に戻す')}</span></button>
     <button title="${tr('重做','Redo','やり直す')} (Ctrl Shift Z)" id="px-redo" aria-label="${tr('重做','Redo','やり直す')}">${pic('redo')}<span>${tr('重做','Redo','やり直す')}</span></button>
     <button id="px-clear">${pic('delete')}${tr('清空','Clear','クリア')}</button>
     <button aria-label="${tr('取消绘制','Cancel drawing','編集を取り消す')}" id="px-x" class="icon-btn">${pic('x')}</button>
    </div>
   </div>
   <div class="px-body">
    <div class="px-tools">
     <div>
      <div class="px-label">${tr('绘制工具','Drawing tools','描画ツール')}</div>
      <div class="choice" role="group" aria-label="${tr('工具','Tools','ツール')}">${options('tool',[['pen',tr('画笔','Brush','ペン'),'pen'],['erase',tr('橡皮','Eraser','消しゴム'),'erase']])}</div>
     </div>
     <div>
      <div class="px-label">${tr('笔刷大小','Brush size','ペンの太さ')}</div>
      <div class="choice" role="group" aria-label="${tr('笔刷大小','Brush size','ペンの太さ')}">${options('radius',[[0,tr('单点','Dot','1 点')],[1,tr('中','M','中')],[2,tr('大','L','大')]])}</div>
     </div>
     <div id="px-tone">
      <div class="px-label"><label for="px-ink">${tr('画笔灰度','Gray level','ペンの階調')}</label><input type="number" min="1" max="255" step="1" id="px-value" aria-label="${tr('画笔灰度值','Brush gray level','ペンの階調値')}" value="255"></div>
      <input id="px-ink" type="range" min="1" max="255" value="255" step="1">
      <div class="px-swatches" role="group" aria-label="${tr('常用灰度','Gray swatches','階調の候補')}">
       ${[32,64,96,128,160,192,224,255].map(v=>`<button title="${tr('灰度 ','Gray ','階調 ')}${v}" data-tone="${v}" aria-label="${tr('灰度 ','Gray ','階調 ')}${v}" style="--tone:rgb(${v},${v},${v})"></button>`).join('')}
      </div>
     </div>
     <div>
      <div class="px-label">${tr('图案模板','Templates','テンプレート')}</div>
      <div class="px-stamps" role="group" aria-label="${tr('使用模板替换画面','Replace drawing with template','テンプレートで上書き')}">
       ${options('stamp',[['arrows',tr('箭头','Arrows','矢印'),'arrows'],['beat',tr('心跳','Pulse','心拍'),'beat'],['bars',tr('音柱','Bars','バー'),'bars'],['fill',tr('全亮','Fill','全点灯'),'fill']])}
      </div>
     </div>
     <div class="px-single">
      <div class="px-label"><label for="px-id">${tr('指定灯珠','LED number','LED 番号')}</label><small>1 – 810</small></div>
      <div class="px-precision"><input type="number" id="px-id" min="1" max="810" value="1" step="1">
       <button id="px-dot" title="${tr('对指定的单个灯珠使用所选工具','Use the tool on this LED','選んだツールをこの LED に適用')}">${pic('focus')}<span>${tr('点亮','Light','点灯')}</span></button>
      </div>
     </div>
    </div>
    <div class="px-work">
     <div id="px-frame">
      <svg id="px-board" tabindex="0" role="application" aria-label="${tr('810 颗灯珠。方向键移动，空格绘制，删除键擦除。','810 LEDs. Use arrow keys to move, Space to draw and Delete to erase.','810 個の LED。矢印キーで移動、スペースで描画、Delete で消去。')}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 103.346 74">
       <polygon id="px-plate" aria-hidden="true" points="${outline(cells)}" fill="currentColor" stroke="currentColor" stroke-width="4.2" stroke-linejoin="round"/>
       ${cells.map(({index,x,y})=>`<circle data-dot="${index+1}" cx="${x.toFixed(3)}" cy="${y}" r=".54"/>`).join('')}
       <circle id="px-cursor" r=".95" fill="none" stroke-width=".24" stroke="#ff536c"/>
      </svg>
     </div>
     <div class="px-status">
      <span id="px-coords" aria-live="polite"></span><span class="px-tip">${tr('按住拖绘 · 右键擦除','Drag to draw · Right-click to erase','ドラッグで描画・右クリックで消去')}</span>
      <button id="px-zoom" aria-pressed="false" title="${tr('放大至两倍','Zoom to 2×','2 倍に拡大')}">${pic('zoom')}${tr('放大','Zoom','拡大')}</button>
     </div>
    </div>
   </div>
   <div class="actions px-foot">
    <span class="px-meta">${tr('完成后回到预览','Return to preview when done','完了後にプレビューへ戻ります','完成後返回預覽')}</span>
    <button id="px-cancel" class="secondary">${tr('取消','Cancel','キャンセル')}</button>
    <button id="px-done" class="primary">${pic('check')}${tr('完成绘制','Done','完了')}</button>
   </div>`;
 document.body.append(dlg);
 const board=q('#px-board'),frame=q('#px-frame'),cursor=q('#px-cursor');
 const lamps=Array.from(board.querySelectorAll('[data-dot]'));
 const select=q('#px-id'), slider=q('#px-ink'), value=q('#px-value');
 // An imported frame is local to this dialog until the user commits it.
 let data=decode(snapshot??session.hex), ink=255, tool='pen', radius=0, selected=0, drag=null;
 const undo=[],redo=[];
 const repaint=(i)=>{
   const val=data[i], gray=Math.round(60+195*Math.pow(val/255,.82));
   lamps[i].setAttribute('fill',val?`rgb(${gray},${gray},${gray})`:'#323744');
 };
 function status(){
   q('#px-lit').textContent=tr('已点亮 ','Lit ','点灯 ')+count(data)+' / '+total;
   q('#px-undo').disabled=!undo.length;
   q('#px-redo').disabled=!redo.length;
   q('#px-clear').disabled=!data.some(Boolean);
 }
 function locate(index,scroll=false){
   selected=index;
   const p=cells[selected];
   if(document.activeElement!==select)select.value=index+1;
   cursor.setAttribute('cx',p.x);
   cursor.setAttribute('cy',p.y);
   q('#px-coords').textContent='LED '+String(index+1).padStart(3,'0')+tr('\u3000灰度 ','   Gray ','\u3000階調 ')+data[index];
   if(scroll&&frame.classList.contains('zoom')){
     const rect=cursor.getBoundingClientRect(),box=frame.getBoundingClientRect();
     if(rect.left<box.left||rect.right>box.right)frame.scrollLeft+=rect.x+rect.width/2-box.x-box.width/2;
     if(rect.top<box.top||rect.bottom>box.bottom)frame.scrollTop+=rect.y+rect.height/2-box.y-box.height/2;
   }
 }
 function render(){
   cells.forEach(p=>repaint(p.index));status();locate(selected);
 }
 function commitStep(before){
   if(!before.some((v,i)=>v!==data[i]))return;
   undo.push(before);if(undo.length>48)undo.shift();
   redo.length=0;status();
 }
 function stamp(id){
   const before=data;data=decode(pattern(id));commitStep(before);render();
 }
 function history(from,to){
   if(!from.length||drag)return;
   to.push(data);data=from.pop();render();
 }
 function pressed(attr,key){
   dlg.querySelectorAll('[data-'+attr+']').forEach(b=>
     b.setAttribute('aria-pressed',String(b.dataset[attr]===String(key))));
 }
 function choose(key){
   tool=key;pressed('tool',key);
   q('#px-dot span').textContent=key==='pen'?tr('点亮','Light','点灯'):tr('擦除','Erase','消灯');
 }
 function brush(size){
   radius=size;pressed('radius',size);
   cursor.setAttribute('r',[.94,2.36,4.11][radius]);
 }
 function shade(v,typing=false){
   ink=v;
   slider.value=v;if(!typing)value.value=v;
   pressed('tone',v);choose('pen');
 }
 function paint(index,gray,single=false){
   const center=cells[index],size=single?0:[0,2.18,3.95][radius];
   const write=i=>{if(data[i]!==gray){data[i]=gray;repaint(i);}};
   if(!size)write(index);
   else for(const p of cells)if((p.x-center.x)**2+(p.y-center.y)**2<=size*size)write(p.index);
   locate(index);
 }
 function exact(erase=false){
   const before=data.slice();
   paint(selected,erase||tool==='erase'?0:ink,true);
   commitStep(before);locate(selected,true);
 }
 function pointer(e){
   const view=board.getScreenCTM().inverse();
   return {x:view.a*e.clientX+view.c*e.clientY+view.e,y:view.b*e.clientX+view.d*e.clientY+view.f};
 }
 function hit({x,y}){
   let id=-1,best=1.39;
   for(const p of cells){
     const d=(x-p.x)**2+(y-p.y)**2;
     if(d<best){id=p.index;best=d;}
   }
   return id;
 }
 function stroke(e){
   const b=pointer(e),a=drag.pos||b;
   const n=Math.max(1,Math.ceil(Math.hypot(a.x-b.x,a.y-b.y)/.78));
   for(let i=1;i<=n;i++){
     const id=hit({x:a.x+(b.x-a.x)*i/n,y:a.y+(b.y-a.y)*i/n});
     if(id!==-1&&id!==drag.last)paint(id,drag.gray);
     drag.last=id;
   }
   drag.pos=b;status();
 }
 function end(e){
   if(!drag||e.pointerId!==drag.id)return;
   if(e.type==='pointerup')stroke(e);
   commitStep(drag.before);drag=null;
 }
 board.onpointerdown=e=>{
   if(drag||![0,2].includes(e.button))return;
   e.preventDefault();board.focus({preventScroll:true});
   board.setPointerCapture(e.pointerId);
   drag={id:e.pointerId,before:data.slice(),gray:e.button===2||tool==='erase'?0:ink};
   stroke(e);
 };
 board.onpointermove=e=>{
   if(drag){if(e.pointerId===drag.id)stroke(e);return;}
   if(document.activeElement===select)return;
   const target=hit(pointer(e));
   if(target>=0&&selected!==target)locate(target);
 };
 board.onpointerup=board.onpointercancel=board.onlostpointercapture=end;
 board.oncontextmenu=e=>e.preventDefault();
 function move(dx,dy){
   const a=cells[selected];let score=Infinity,next=selected;
   for(const b of cells){
     const x=b.x-a.x,y=b.y-a.y;
     if(x*dx+y*dy<=0)continue;
     const value=(x*dx+y*dy)**2+2*(x*dy-y*dx)**2;
     if(value<score){next=b.index;score=value;}
   }
   locate(next,true);
 }
 dlg.onkeydown=e=>{
   if(e.key==='Escape')e.stopPropagation();
   if(e.target.tagName==='INPUT'||drag)return;
   const k=e.key.toLowerCase(),command=e.metaKey||e.ctrlKey;
   const dir={arrowup:[0,-1],arrowdown:[0,1],arrowleft:[-1,0],arrowright:[1,0]}[k];
   if(command&&k==='z'&&!e.shiftKey)history(undo,redo);
   else if(command&&(k==='y'||k==='z'&&e.shiftKey))history(redo,undo);
   else if(command||e.altKey)return;
   else if(k==='e'||k==='b')choose(k==='e'?'erase':'pen');
   else if(e.target!==board)return;
   else if(dir)move(...dir);
   else if(k===' '||k==='enter')exact();
   else if(k==='backspace'||k==='delete')exact(true);
   else if(k==='home'||k==='end')locate(k==='home'?0:total-1,true);
   else return;
   e.preventDefault();
 };
 const wire=(name,fn)=>dlg.querySelectorAll('[data-'+name+']').forEach(b=>b.onclick=()=>fn(b.dataset[name]));
 wire('tool',choose);wire('radius',v=>brush(+v));wire('tone',v=>shade(+v));wire('stamp',stamp);
 value.oninput=()=>{if(value.value&&value.validity.valid)shade(+value.value,true);};
 value.onchange=()=>{value.value=ink;};
 slider.oninput=()=>shade(+slider.value);
 select.oninput=()=>{
   q('#px-dot').disabled=!select.value||!select.validity.valid;
   if(!q('#px-dot').disabled)locate(+select.value-1,true);
 };
 select.onchange=()=>{select.value=selected+1;q('#px-dot').disabled=false;};
 select.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();if(!q('#px-dot').disabled){select.blur();exact();}}};
 q('#px-dot').onclick=()=>exact();
 q('#px-undo').onclick=()=>history(undo,redo);
 q('#px-redo').onclick=()=>history(redo,undo);
 q('#px-clear').onclick=()=>stamp('blank');
 q('#px-zoom').onclick=()=>{
   const zoom=frame.classList.toggle('zoom'),b=q('#px-zoom');
   b.setAttribute('aria-pressed',String(zoom));
   b.innerHTML=zoom?pic('fit')+tr('还原','Fit','全体'):pic('zoom')+tr('放大','Zoom','拡大');
   b.title=zoom?tr('恢复全图','Fit to view','全体を表示'):tr('放大至两倍','Zoom to 2×','2 倍に拡大');
   if(zoom)locate(selected,true);
 };
 q('#px-cancel').onclick=q('#px-x').onclick=()=>dlg.close();
 q('#px-done').onclick=()=>{
   const hex=encode(data);
   dlg.close();
   session.hex=hex;
   if(session.node)plot(session.node.querySelector('#edit-pixels canvas'),data);
   session.commit(hex);
 };
 dlg.onclose=()=>dlg.remove();
 shade(255);brush(0);render();
 dlg.showModal();
 board.focus({preventScroll:true});
}
window.Pixels=Object.freeze({mount,open,defaultHex,pattern,plot});
})();
