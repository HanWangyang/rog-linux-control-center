// A playlist contains snapshots, not references to the single-mode editors.
// A legacy list stays byte-for-byte compatible until a slide is edited.
(() => {
'use strict';
const $=s=>document.querySelector(s);
const maxItems=24, seconds=()=>tr('秒','s','秒','秒');
const valid=n=>Number.isInteger(n)&&n>=2&&n<=3600;
const onlySlide=({timing,...item})=>item;
const cap=()=>tr('最多 24 项','Up to 24 items','最大24項目','最多 24 項');
const add=()=>tr('添加内容','Add item','項目を追加','新增內容');
const uniform=()=>tr('统一时长','Set all times','一括設定','統一時長');
const range=()=>tr('输入 2 至 3600 之间的整数秒数','Enter 2–3600 whole seconds','2～3600秒の整数','輸入 2 至 3600 之間的整數秒數');
const ordinal=n=>tr('第 '+n+' 项','Item '+n,n+' 番目','第 '+n+' 項');
const svg=path=>'<i aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg></i>';
const symbols={
 loop:'M3 11V9a3 3 0 0 1 3-3h14l-3-3m0 6 3-3M21 13v2a3 3 0 0 1-3 3H4l3 3m0-6-3 3',
 random:'M3 6h2c5 0 8 12 13 12h3l-3-3m0 6 3-3M3 18h2q2 0 5-4m4-4q2-4 4-4h3l-3-3m0 6 3-3',
 duplicate:'M8 11q0-2 2-2h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2zM15 5V4q0-2-2-2H5Q3 2 3 4v9q0 2 2 2',
 grip:'M9 6h.1m5.9 0h.1M9 12h.1m5.9 0h.1M9 18h.1m5.9 0h.1'
};
const editTime=(n,attr,label)=>'<label class="q-time" title="'+range()+'"><input '+attr+' aria-label="'+label+'" type="number" required min="2" max="3600" step="1" value="'+(n??'')+'"><span>'+seconds()+'</span></label>';
class MatrixQueue {
 constructor(cfg){
   this.items=cfg.items.map(i=>({...i}));
   this.order=cfg.order;
   this.interval=cfg.interval;
   this.durations=cfg.durations?.slice()??cfg.items.map(()=>cfg.interval);
   this.legacy=!cfg.durations;
   this.linked=cfg.syncIcon===true;
   this.index=0;
   this.preview=this.items.length>1;
 }
 convert(){
   if(!this.legacy)return;
   this.items=this.items.map(onlySlide);
   this.legacy=false;
   this.linked=false;
 }
 config(brightness){
   const config={target:'matrix',mode:'playlist',brightness,order:this.order,interval:this.interval,
      items:this.items.map(item=>({...item,brightness}))};
   if(!this.legacy)config.durations=this.durations.slice();
   if(this.linked)config.syncIcon=true;
   return config;
 }
 problem(textInvalid){
   if(!this.items.length)return tr('添加一项内容即可开始。','Add an item to get started.','項目を追加してください。','請新增一項內容。');
   const i=this.durations.findIndex(n=>!valid(n));
   if(i!==-1)return ordinal(i+1)+' · '+range();
   const j=this.items.findIndex(p=>p.mode==='text'&&textInvalid(p.text));
   return j<0?'':ordinal(j+1)+' · '+tr('请输入 1 至 60 个字符，最多换行一次。','Enter 1–60 characters on up to two lines.','2行以内、1～60文字で入力してください。','請輸入 1 至 60 個字元，最多換行一次。');
 }
 change(index,item){
   this.convert();
   this.items[index]=onlySlide(item);
   this.preview=false;
 }
 // Keep the time paired with its content on every structural change.
 splice(index,count,...rows){
   this.convert();
   this.items.splice(index,count,...rows.map(r=>onlySlide(r.item)));
   this.durations.splice(index,count,...rows.map(r=>r.time));
 }
 move(from,to){
   if(to<0||to>=this.items.length||to===from)return false;
   const row={item:this.items[from],time:this.durations[from]};
   this.splice(from,1);
   this.splice(to,0,row);
   return true;
 }
 mount(box,ctx){
   this.ctx=ctx;
   const {show,close,fmt,label,detail,tracks,modes,orders,select,refresh,source}=ctx;
   const n=this.items.length,full=n>=maxItems;
   const scroll=$('#queue-rows')?.scrollTop||0;
   const action=(key,i,title,icon,disabled=false)=>'<button class="q-'+key+'" data-'+key+'="'+i+'" title="'+title+'" aria-label="'+title+' · '+ordinal(i+1)+'" '+(disabled?'disabled':'')+'>'+icon+'</button>';
   const grip=tr('拖动排序，或按 ↑ ↓ 移动','Drag or press ↑ ↓ to move','ドラッグまたは ↑ ↓ で移動','拖曳排序，或按 ↑ ↓ 移動');
   box.className='queue';
   box.innerHTML='<div id="queue-tools"><div class="choice">'+Object.entries(orders).map(([k,v])=>
       '<button data-order="'+k+'" aria-pressed="'+(k===this.order)+'">'+svg(symbols[k])+v+'</button>').join('')+'</div>'+
       '<button id="queue-uniform" class="quiet" '+(!n?'disabled':'')+'>'+icon('speed')+uniform()+'</button>'+
       '<button id="queue-add" title="'+(full?cap():add())+'" '+(full?'disabled':'')+'>'+icon('add')+add()+'</button></div>'+
     '<div id="queue-rows" role="list" aria-label="'+modes.playlist+'">'+this.items.map((p,i)=>
       '<div role="listitem" class="queue-row" data-index="'+i+'" data-track="'+p.mode+'">'+
       action('move',i,grip,svg(symbols.grip),n===1)+
       '<button class="queue-select" data-edit="'+i+'" aria-pressed="'+(this.index===i)+'">'+
         '<span class="q-number">'+String(i+1).padStart(2,'0')+'</span>'+modeIcon(p.mode)+
         '<strong dir="auto">'+fmt(label(p))+'</strong><small>'+fmt(detail(p))+'</small></button>'+
       editTime(this.durations[i],'data-duration="'+i+'"',ordinal(i+1)+' · '+seconds())+
       action('duplicate',i,full?cap():tr('复制一项','Duplicate','複製','複製一項'),svg(symbols.duplicate),full)+
       action('remove',i,tr('移除','Remove','削除','移除'),icon('delete'))+'</div>').join('')+
       (!n?'<button id="queue-empty">'+icon('add')+add()+'</button>':'')+'</div>';
   const rows=$('#queue-rows');
   rows.scrollTop=scroll;
   const activate=(i,focus='edit')=>{
     select(i);
     const node=$('[data-'+focus+'="'+i+'"]');
     node?.focus({preventScroll:true});
     node?.closest('.queue-row')?.scrollIntoView({block:'nearest'});
   };
   for(const button of box.querySelectorAll('[data-order]'))button.onclick=()=>{
     this.order=button.dataset.order;
     this.preview=n>1;
     refresh();
     $('[data-order="'+this.order+'"]').focus({preventScroll:true});
   };
   $('#queue-uniform').onclick=()=>{
     const presets=[5,10,30,60];
     const current=this.durations.every(t=>t===this.durations[0])?this.durations[0]:null;
     show(uniform(),'<div class="q-uniform">'+presets.map(t=>'<button data-seconds-preset="'+t+'">'+t+' '+seconds()+'</button>').join('')+
       '</div><div class="q-each"><label for="interval">'+tr('每项时长','Time per item','項目ごとの長さ','每項時長')+'</label>'+
       editTime(current,'id="interval" aria-describedby="uniform-range"',uniform())+'</div>'+
       '<p id="uniform-range" class="meta" aria-live="polite"></p>',[
        [tr('取消','Cancel','キャンセル','取消'),close],
        [tr('设为全部','Set for all','すべてに適用','全部套用'),()=>{
          const t=$('#interval').valueAsNumber;
          if(!valid(t))return;
          this.convert();this.interval=t;this.durations.fill(t);
          close();refresh();
        },true]],'uniform');
     const input=$('#interval');
     input.oninput=()=>{
       const v=input.valueAsNumber;
       $('#dialog-actions .primary').disabled=!valid(v);
       const tip=$('#uniform-range');
       tip.classList.toggle('invalid',!valid(v)&&!!input.value);
       tip.textContent=!valid(v)?range():n===1?
         tr('新添加的内容也会使用这个时长。','New items will use this duration.','追加する項目にもこの長さを使います。','新加入的內容也會使用這個時長。'):
         tr('共 '+n+' 项 · 每轮 '+(n*v)+' 秒',n+' items · '+(n*v)+' s per cycle',n+' 項目 · 1 周 '+(n*v)+' 秒','共 '+n+' 項 · 每輪 '+(n*v)+' 秒');
       for(const b of document.querySelectorAll('[data-seconds-preset]'))b.setAttribute('aria-pressed',String(+b.dataset.secondsPreset===v));
     };
     for(const b of document.querySelectorAll('[data-seconds-preset]'))b.onclick=()=>{input.value=b.dataset.secondsPreset;input.oninput();};
     input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('#dialog-actions .primary').click();}};
     input.oninput();input.focus();input.select();
   };
   $('#queue-add').onclick=()=>{
     if(full)return;
     show(add(),'<div class="q-palette">'+tracks.map(k=>'<button data-add="'+k+'">'+modeIcon(k)+modes[k]+'</button>').join('')+'</div>',[],'queue-add');
     for(const b of document.querySelectorAll('[data-add]'))b.onclick=()=>{
       close();
       const item=source(b.dataset.add);
       this.splice(n,0,{item,time:this.interval});
       activate(n);
       if(item.mode==='text')$('#words')?.select();
     };
   };
   if(!n)$('#queue-empty').onclick=()=>$('#queue-add').click();
   rows.onclick=e=>{
     const btn=e.target.closest('button'),row=btn?.closest('.queue-row');
     if(!row)return;
     const i=+row.dataset.index;
     if(btn.hasAttribute('data-edit'))activate(i);
     if(btn.hasAttribute('data-duplicate')&&!full){
       this.splice(i+1,0,{item:this.items[i],time:this.durations[i]});
       activate(i+1);
     }
     if(btn.hasAttribute('data-remove')){
       this.splice(i,1);
       const next=this.index-(i<this.index?1:0);
       activate(Math.min(n-2,next));
       if(n===1)$('#queue-add').focus();
     }
   };
   for(const input of rows.querySelectorAll('[data-duration]'))input.oninput=()=>{
     this.convert();
     const t=input.valueAsNumber;
     this.durations[+input.dataset.duration]=Number.isFinite(t)?t:null;
     ctx.retime();
   };
   rows.onkeydown=e=>{
     if(!['ArrowUp','ArrowDown'].includes(e.key)||!e.target.matches('[data-move]'))return;
     e.preventDefault();
     const i=+e.target.dataset.move,j=i+(e.key==='ArrowUp'?-1:1);
     if(this.move(i,j))activate(j,'move');
   };
   // Pointer capture also works in WebKitGTK without starting a system drag.
   rows.onpointerdown=e=>{
     const grip=e.target.closest('[data-move]');
     if(e.button!==0||!grip||grip.disabled)return;
     const from=+grip.dataset.move,sourceRow=grip.closest('.queue-row');
     let to=from;
     grip.setPointerCapture(e.pointerId);
     const clear=()=>rows.querySelectorAll('.q-above,.q-below,.q-drag').forEach(el=>el.classList.remove('q-above','q-below','q-drag'));
     grip.onpointermove=ev=>{
       const rect=rows.getBoundingClientRect();
       if(ev.clientY<rect.top+18)rows.scrollTop-=12;
       if(ev.clientY>rect.bottom-18)rows.scrollTop+=12;
       const candidates=Array.from(rows.children);
       to=candidates.findIndex(r=>ev.clientY<r.getBoundingClientRect().bottom);
       if(to<0)to=n-1;
       clear();sourceRow.classList.add('q-drag');
       if(to!==from)candidates[to].classList.add(to<from?'q-above':'q-below');
     };
     grip.onlostpointercapture=()=>{clear();grip.onpointermove=grip.onpointerup=null;};
     grip.onpointerup=()=>{if(this.move(from,to))activate(to,'move');};
   };
 }
 update(item){
   const row=$('.queue-row[data-index="'+this.index+'"]');
   if(!row||!item)return;
   row.querySelector('strong').textContent=this.ctx.label(item);
   row.querySelector('small').textContent=this.ctx.detail(item);
 }
}
window.MatrixQueue=MatrixQueue;
})();
