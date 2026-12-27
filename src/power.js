'use strict';
// Shared controls for daily text/clock and both temporary lid profiles.
window.MatrixTiming=(()=>{
 const seconds=n=>n+tr(' 秒',' s',' 秒');
 const defaults=(intermittent=false)=>({intermittent,interval:10,duration:3});
 const durationLabel=t=>{
   const on=seconds(t.duration),off=seconds(t.interval-t.duration);
   return tr('亮 '+on+' · 灭 '+off,on+' on · '+off+' off','点灯 '+on+' · 消灯 '+off,'亮 '+on+' · 滅 '+off);
 };
 const phase=(t,elapsed)=>{
   const time=t?.intermittent?elapsed%t.interval:elapsed;
   return {time,lit:!t?.intermittent||time<t.duration};
 };
 function countdown(t,{time,lit}){
   return lit?tr('亮灯中','On','点灯中')+' · '+seconds(Math.ceil(t.duration-time)):
              tr('下次亮灯','Next in','次の点灯まで')+' · '+seconds(Math.ceil(t.interval-time));
 }
 function interval(t,v){
   t.interval=Number(v);
   t.duration=Math.min(t.interval-1,t.duration);
 }
 function duration(t,input){
   t.duration=Number(input.value);
   const label=durationLabel(t);
   input.setAttribute('aria-valuetext',label);
   input.nextElementSibling.value=label;
 }
 function rows(t,id,row,choice){
   let html=row(tr('显示方式','Display','表示方法','顯示方式'),choice('cadence',{
      always:tr('持续显示','Continuous','常時表示','持續顯示'),pulse:tr('间歇显示','Intermittent','間欠表示','間歇顯示')
   },t.intermittent?'pulse':'always'));
   if(!t.intermittent)return html;
   html+=row(tr('显示周期','Cycle','周期'),choice('interval',Object.fromEntries([10,30,60].map(v=>[v,seconds(v)])),t.interval));
   const title=tr('每次亮灯','Show for','点灯時間');
   return html+row(title,'<div class="p-slider"><input id="'+id+'" type="range" min="1" max="'+(t.interval-1)+'" step="1" value="'+t.duration+'" aria-label="'+title+'" aria-valuetext="'+durationLabel(t)+'"><output for="'+id+'">'+durationLabel(t)+'</output></div>');
 }
 return {seconds,defaults,durationLabel,phase,countdown,interval,duration,rows};
})();

/* The tray owns lid transitions. This view edits a draft and never writes on entry. */
window.PowerPage=function({api,fmt,hint,show,close,issue,icon,deck,lid,frameFor,modes,names,schedulePoll,state,working,pause,matrixSample,typography,maskIcon,matrixDraft,matrixPlaylist,slideLabel,textInvalid,textLibrary,openTimeZones,zoneTitle,syncClock}){
const $=s=>document.querySelector(s),root=$('#power-panel'),clone=o=>JSON.parse(JSON.stringify(o));
const sources=['ac','battery'],zones=['keyboard','bar','eye'];
const effects=['off','static','breathe','wave','cycle','curtain','ripple','vortex','sweep','comet','aurora','stars'];
const symbol=k=>({
 lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
 ac:'<path d="M8 7V3m8 4V3M5 8h14m-2 0v4a5 5 0 0 1-10 0V8m5 9v4"/>',
 battery:'<rect x="2" y="6" width="17" height="12" rx="2"/><path d="M22 10v4M6 10v4m4-4v4"/>',
 moon:'<path d="M21 13a9 9 0 1 1-10-10 8 8 0 0 0 10 10Z"/>',
 bar:'<path d="M3 8v5q0 3 3 3h12q3 0 3-3V8M7 12h10"/>',
 eye:'<path d="M2 12Q12-2 22 12 12 26 2 12Z"/><circle cx="12" cy="12" r="3"/>'
})[k];
const ic=k=>symbol(k)?'<i aria-hidden="true"><svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="none">'+symbol(k)+'</svg></i>':icon(k);
function standard(){
 const zone=(mode,color)=>({mode,color,rate:50,palette:'mono',direction:'right',x:50,y:50,drift:0});
 return {action:'system',rgb:{target:'aura',mode:'scene',brightness:3,keyboard:zone('off','#8844FF'),bar:zone('static','#0066FF'),eye:zone('breathe','#0066FF')},
    sleepMatrix:'keep',matrix:{mode:'zzz',text:'Zzz…',rotate180:true,
    timing:Object.fromEntries(['zzz','text','clock'].map(k=>[k,MatrixTiming.defaults(k==='zzz')])),
    style:{face:'pixel',size:'large',layout:'diagonal',lines:1,motion:'still',axis:'strip',sandOrder:'sweep',invert:false,rate:100},
    clock:{face:'clean',size:'large',seconds:true,layout:'diagonal',timezone:'local'}}};
}
let draft={ac:standard(),battery:standard()},saved=clone(draft),source='ac',status={},loaded=false,serial=0,initialized=false;
let timer=0,poll=0,elapsed=0,previous=0,busy=false,lastSent=null;
// These switches have no readback. Keep the tray's send receipt distinct
// from a local edit, and leave the preview unlit until one of them exists.
let sleepDraft=null,sendFailed=false,restoredSource=null;
// Lighting editor state belongs to a supply, but is never a power action or part of a saved profile.
const keepsRunning=p=>p.action==='awake'||p.action==='auto';
const makeEditor=()=>({run:'self',sleep:'lid',lookOpen:false});
const editors=Object.fromEntries(sources.map(k=>[k,makeEditor()]));
const runView=()=>keepsRunning(draft[source]);
const phase=()=>runView()?'run':'sleep';
const currentView=()=>editors[source][phase()];
function targetView(zone){
 const editor=editors[source],which=phase();
 if(zone==='keyboard')editor[which]='deck';
 else if(editor[which]==='deck')editor[which]=which==='run'?'self':'lid';
}
function replaceProfile(k,p){draft[k]=clone(p);}
const isArt=mode=>mode==='icon'||mode==='custom';
const styled=m=>isArt(m.mode)||['text','clock','zzz'].includes(m.mode);
const timedMode=m=>styled(m)&&m.timing[m.mode].intermittent;
const wantsStream=()=>runView()&&currentView()!=='deck'&&state().playing&&draft[source].matrix.mode==='keep';
const sec=MatrixTiming.seconds;
const sleepMode=p=>p.sleepMatrix==='off'?tr('睡眠时熄灭','Off in sleep','スリープ時に消灯'):tr('沿用设备动画','Device animation','本体のアニメ');
const unavailable=()=>tr('电池合盖时，键盘、灯带和徽标熄灭','On battery, the keyboard, light bar and logo turn off when closed.','バッテリー時は閉じるとキーボード、ライトバー、ロゴが消灯します。','使用電池闔蓋時，鍵盤、燈條和標誌熄滅');
const zonesChanged=()=>!!sleepDraft&&zones.some(k=>sleepDraft[k]!==lastSent?.zones[k]);
function receipt(record){
 if(record===undefined)return false;
 if(record!==null&&(!Number.isFinite(record.time)||!zones.every(k=>typeof record.zones?.[k]==='boolean')))return false;
 if(JSON.stringify(record)===JSON.stringify(lastSent))return false;
 if(!zonesChanged())sleepDraft=record?{...record.zones}:null;
 lastSent=record;
 return true;
}
function zoneStatus(){
 if(sendFailed)return tr('发送未确认 · 设置未知','Send unconfirmed · State unknown','送信未確認・状態不明','傳送未確認 · 設定未知');
 if(!sleepDraft)return tr('无法读取设备设置','Device settings unknown','本体設定は読み取れません','無法讀取裝置設定');
 if(zonesChanged())return lastSent?
   tr('草稿 · 尚未发送','Draft · Not sent','下書き・未送信','草稿 · 尚未傳送'):
   tr('草稿 · 设备设置未知','Draft · Device settings unknown','下書き・本体設定は不明','草稿 · 裝置設定未知');
 const when=new Date(lastSent.time*1000).toLocaleString(document.documentElement.lang,{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
 return tr('上次发送 ','Last sent ','前回の送信 ','上次傳送 ')+when+tr(' · 无法回读',' · No readback','・読取不可',' · 無法讀回');
}
const modified=k=>JSON.stringify(draft[k])!==JSON.stringify(saved[k]);
const powerName=k=>k==='ac'?tr('接通电源','Plugged in','電源接続時'):tr('使用电池','On battery','バッテリー');
const sleepName=()=>tr('合盖睡眠','Sleep on close','閉じてスリープ','闔蓋睡眠');
const runName=()=>tr('合盖继续运行','Keep running','閉じても動作を継続','闔蓋繼續執行');
const handingBack=k=>draft[k].action==='system'&&draft[k].sleepMatrix==='keep'&&
  (saved[k].action!=='system'||saved[k].sleepMatrix!=='keep');
const systemName=k=>handingBack(k)?tr('待交还系统','Pending handoff','システムに戻す予定','待交還系統'):
   tr('系统管理中','Managed by system','システムで管理中','系統管理中');
const actionName=k=>({system:systemName(k),
 awake:tr('旧版 · 已锁屏时运行','Legacy · if locked','旧設定・ロック時のみ','舊版 · 已鎖定時執行'),
 sleep:sleepName(),auto:runName()})[draft[k].action];
const cancel=()=>tr('取消','Cancel','キャンセル');
const saveTitle=()=>tr('保存电源设置','Save power settings','電源設定を保存');
const pendingTitle=(ac,battery)=>ac&&battery?tr('保存两组设置','Save both profiles','両方を保存','儲存兩組設定'):
 ac?tr('保存接电设置','Save AC settings','電源接続時を保存','儲存插電設定'):
 battery?tr('保存电池设置','Save battery settings','バッテリー時を保存','儲存電池設定'):saveTitle();
const warning=()=>tr('合盖自动锁屏，防止空闲挂起。请保持通风。','Locks on close and prevents idle sleep. Keep vents clear.','閉じるとロックし、アイドル時のスリープを防ぎます。通気を確保してください。','闔蓋自動鎖定，防止閒置時睡眠。請保持通風。');
const real=()=>!state().demo&&state().resident;
const ready=()=>real()&&loaded&&state().unlocked;
const lockUnavailable=()=>tr('自动锁屏不可用，合盖由系统处理。','Auto-lock is unavailable. The system handles the lid.','自動ロックが使えないため、閉じたときの動作はシステムに従います。','自動鎖定無法使用，闔蓋由系統處理。');
const noSleep=()=>tr('系统暂不允许挂起。','Sleep is unavailable.','現在スリープできません。','系統暫不允許暫停。');
const sleepTitle=()=>tr('应用睡眠灯区','Apply sleep zones','スリープ設定を適用');
const radio=(key,id,current,title,art='')=>'<button type="button" data-'+key+'="'+id+'" aria-pressed="'+(id===current)+'">'+(art?ic(art):'')+title+'</button>';
const block=(title,body,tool='')=>'<div class="p-block"><div class="row"><h2>'+title+'</h2>'+tool+'</div>'+body+'</div>';
const note=t=>'<p class="p-note">'+t+'</p>';
const group=html=>'<div class="p-pick">'+html+'</div>';
function sourceButton(k){
 const unsaved=tr('未保存','Unsaved','未保存','尚未儲存');
 return radio('source',k,source,'<span class="p-source-name">'+powerName(k)+'<small hidden></small></span>'+
   '<span class="p-source-action">'+actionName(k)+'</span><span class="p-draft" role="img" title="'+unsaved+'" aria-label="'+unsaved+'" hidden></span>',k);
}
const inline=(name,html,cls='')=>'<div class="p-line '+cls+'"><span>'+name+'</span>'+html+'</div>';
const choices=(field,labels,value)=>group(Object.entries(labels).map(([k,v])=>radio(field,k,String(value),v)).join(''));
const importArtTitle=()=>tr('从点阵页带入','Copy from AniMe','AniMe からコピー','從點陣頁帶入');
function artDetail(item){
 if(item.mode==='custom')return item.pixels.match(/../g).filter(v=>v!=='00').length+' / 810';
 return typography.movementName({...item,motion:item.motion||'arrows'});
}
function artName(m){
 const item={mode:m.mode,...m[m.mode]};
 return slideLabel(item)+' · '+artDetail(item);
}
function artworkGlyph(item){
 return item.mode==='icon'?maskIcon(item.icon):modeIcon(item.mode);
}
function copyArt(m,mode,item){
 // Snapshots are separate from each other, the single editor and the playlist.
 // In particular, do not copy the slide duration, brightness or single timer.
 const art={};
 if(mode==='custom')art.pixels=item.pixels;
 else{
   Object.assign(art,{icon:item.icon,rate:item.rate,motion:item.motion||'arrows',invert:!!item.invert});
   if(['rise','sand'].includes(art.motion))art.axis=item.axis||'strip';
   if(art.motion==='sand')art.sandOrder=item.sandOrder||'sweep';
 }
 m[mode]=art;
 if(!m.timing[mode])m.timing[mode]=MatrixTiming.defaults();
}
function formatOptions(m){
 const {lookOpen}=editors[source];
 const clock=m.mode==='clock',p=clock?m.clock:m.style;
 const {textFaces,textSizes,faces,sizes,movement,movementName,motionAxes,sandChoices}=typography;
 const layouts={diagonal:tr('斜排','Diagonal','斜め'),horizontal:tr('横排','Across','横')};
 if(!clock)layouts.vertical=tr('竖排','Down','縦');
 const dir=inline(tr('朝向','Read from','読む方向'),choices('facing',{self:tr('朝向自己','My side','自分側'),other:tr('朝向对面','Opposite','相手側')},m.rotate180?'self':'other'));
 if(isArt(m.mode))return dir;
 const font=inline(tr('字体','Font','フォント'),choices('pfont',clock?faces:textFaces,p.face));
 const size=inline(tr('字号','Size','サイズ'),choices('psize',clock?sizes:textSizes,p.size));
 const layout=inline(tr('排版','Layout','配置'),choices('playout',layouts,p.layout));
 let clockFields='',rest='';
 if(clock){
   const title=p.timezone==='local'?tr('跟随电脑时区','System time zone','PCの時間帯'):zoneTitle(p.timezone);
   clockFields=inline(tr('时区','Time zone','時間帯'),'<button id="p-clock-zone" aria-haspopup="dialog">'+ic('globe')+'<span>'+fmt(title)+'</span><small>'+fmt(Dials.offset(p.timezone))+'</small>'+ic('down')+'</button>')+
     inline(tr('格式','Format','形式'),choices('secs',{no:'HH · MM',yes:'HH · MM · SS'},p.seconds?'yes':'no'));
 }else{
   if(m.mode==='text')rest+=inline(tr('分行','Lines','行数'),choices('plines',p.layout==='vertical'?{1:tr('一列','1 column','1列'),2:tr('两列','2 columns','2列')}:{1:tr('一行','1 line','1行'),2:tr('两行','2 lines','2行')},p.lines));
   const opts=Object.keys(movement).filter(k=>k!=='arrows').map(k=>'<option value="'+k+'" '+(k===p.motion?'selected':'')+'>'+movementName({...p,motion:k,mode:'text'})+'</option>');
   rest+=inline(tr('动效','Motion','動き'),'<div class="p-motion"><select id="p-motion" aria-label="'+tr('动效','Motion','動き')+'">'+opts.join('')+'</select>'+
     '<button id="p-invert" aria-pressed="'+p.invert+'"><i class="half-disc"></i>'+tr('反色','Invert','反転')+'</button></div>');
   if(['sand','rise'].includes(p.motion))rest+=inline(tr('方向','Direction','方向'),choices('paxis',motionAxes,p.axis));
   if(p.motion==='sand')rest+=inline(tr('落点顺序','Fill order','積む順序'),choices('porder',sandChoices({...p,mode:'text'}),p.sandOrder));
   if(p.motion!=='still')rest+=inline(tr('速度','Speed','速度'),'<div class="p-slider"><input type="range" min="1" max="200" value="'+p.rate+'" id="p-rate" aria-label="'+tr('速度','Speed','速度')+'"><output for="p-rate">'+(p.rate/100).toFixed(2)+'×</output></div>');
 }
 const copy=clock?importArtTitle():tr('带入点阵样式','Copy AniMe style','スタイルをコピー','帶入點陣樣式');
 const summary=clock?[faces[p.face],sizes[p.size],layouts[p.layout]]:[textFaces[p.face],textSizes[p.size],movementName({...p,mode:'text'})];
 return dir+clockFields+'<div class="p-subhead"><button id="p-style" aria-expanded="'+lookOpen+'">'+ic('down')+
    (clock?tr('时钟样式','Clock style','時計のスタイル'):tr('字体与动效','Type & motion','文字と動き'))+
    (lookOpen?'':'<small>'+fmt(summary.join(' · '))+'</small>')+'</button>'+
    '<button id="p-import" class="quiet" title="'+tr('从 AniMe 点阵页复制当前编辑的参数','Copy current settings from the AniMe page','AniMe の編集内容をコピー')+'">'+ic('add')+copy+'</button></div>'+
    (lookOpen?'<div class="p-styles">'+font+size+layout+rest+'</div>':'');
}
function keepLabel(){
 const {appliedMatrix:item,live}=state();
 if(item?.mode==='playlist'&&item.items?.length>1){
   const seconds=item.durations?.[0]??item.interval;
   if(item.durations?.some(value=>value!==seconds)){
     return item.order==='random'?
       tr('合盖后继续随机轮播，每项时长和朝向不变。','Shuffle continues with the same durations and orientation.','閉じても各項目の時間と向きを保ってシャッフル再生します。','闔蓋後繼續隨機輪播，每項時長和方向不變。'):
       tr('合盖后继续顺序轮播，每项时长和朝向不变。','The playlist continues in order with the same durations and orientation.','閉じても各項目の時間と向きを保って順番に再生します。','闔蓋後繼續依序輪播，每項時長和方向不變。');
   }
   const gap=sec(seconds);
   return item.order==='random'?
     tr('合盖后继续随机轮播，每 '+gap+' 换一项，朝向不变。','Shuffle continues every '+gap+' in the same orientation.','閉じても同じ向きで '+gap+' ごとにシャッフル再生します。','闔蓋後繼續隨機輪播，每 '+gap+' 換一項，方向不變。'):
     tr('合盖后继续顺序轮播，每 '+gap+' 换一项，朝向不变。','The playlist continues in order every '+gap+' in the same orientation.','閉じても同じ向きで '+gap+' ごとに順番に再生します。','闔蓋後繼續依序輪播，每 '+gap+' 換一項，方向不變。');
 }
 const mode=live.active?'live':item?.mode==='playlist'?item.items[0]?.mode:item?.mode;
 if(mode==='off')return tr('点阵已关闭，合盖后仍保持熄灭。','The matrix is off and will stay off.','現在消灯中です。閉じても点灯しません。','點陣已關閉，闔蓋後維持熄滅。');
 if(mode==='live')return tr('合盖后继续显示实时接口推送的内容。','Live input continues to update the closed lid.','閉じてもライブ入力の更新を表示します。','闔蓋後繼續顯示即時介面傳來的內容。');
 if(mode==='clock')return tr('合盖后时钟继续走，时区和朝向不变。','The clock keeps ticking with the same time zone and orientation.','閉じても同じタイムゾーンと向きで時計を表示します。','闔蓋後時鐘繼續走，時區和方向不變。');
 if(!mode||!modes[mode])return tr('合盖后保留已应用的点阵效果和朝向。例如，轮播会继续换图。','Keeps the applied effect and orientation. A playlist will keep changing slides.','適用済みの効果と向きを維持します。プレイリストはそのまま進みます。','闔蓋後保留已套用的點陣效果和方向。例如，輪播會繼續換圖。');
 const name=modes[mode];
 return tr('合盖后继续显示已应用的「'+name+'」，朝向不变。','Keeps the applied '+name+' effect and its orientation.','適用済みの「'+name+'」を同じ向きで表示し続けます。','闔蓋後繼續顯示已套用的「'+name+'」，方向不變。');
}
function matrixOptions(m){
 const labels={keep:tr('沿用','Keep','継続','沿用'),zzz:'Zzz…',text:tr('文字','Text','文字'),clock:tr('时钟','Clock','時計','時鐘'),
   icon:tr('图标','Icon','アイコン','圖示'),custom:tr('手绘','Drawing','手描き','手繪'),off:modes.off};
 let html='<div class="p-pick p-matrix-types">'+Object.entries(labels).map(([k,v])=>radio('matrix',k,m.mode,v)).join('')+'</div>';
 if(isArt(m.mode))html+='<div class="p-art"><span>'+artworkGlyph({mode:m.mode,...m[m.mode]})+fmt(artName(m))+'</span>'+
   '<button id="p-import" class="quiet">'+ic('add')+importArtTitle()+'</button></div>';
 if(m.mode==='keep')html+='<p id="p-keep-note" class="p-note">'+fmt(keepLabel())+'</p>';
 if(m.mode==='text')html+='<div class="p-words"><textarea id="power-text" rows="2" maxlength="120" aria-label="'+labels.text+'" placeholder="'+tr('最多 60 个字符，回车分两行','Up to 60 characters, two lines','60 文字まで、改行は 1 回')+'">'+fmt(m.text)+'</textarea><button id="p-phrases" aria-haspopup="dialog">'+tr('短语库','Phrases','定型文')+ic('next')+'</button></div>';
 if(styled(m))html+=MatrixTiming.rows(m.timing[m.mode],'p-duration',inline,choices)+formatOptions(m);
 const pick=lidSlides().length?'<button class="quiet" id="p-import-slide" aria-haspopup="dialog">'+ic('add')+slideTitle()+'</button>':'';
 return block(ic('matrix')+'AniMe '+tr('点阵','Matrix','マトリクス'),html,pick);
}
function noRGB(){
 return '<div class="p-fixed">'+ic('keyboard')+'<span>'+unavailable()+'</span></div>';
}
function rgbOptions(rgb){
 const speed=tr('速度','Speed','速度'),color=tr('颜色','Colour','カラー');
 const rows=zones.map(k=>{
   const z=rgb[k],single=z.palette==='mono'||z.mode==='static',off=z.mode==='off';
   const opts=effects.map(id=>'<option value="'+id+'" '+(id===z.mode?'selected':'')+'>'+modes[id]+'</option>').join('');
   return '<div class="p-zone"><span>'+ic(k)+names[k]+'</span><select aria-label="'+names[k]+'" data-mode-key="'+k+'">'+opts+'</select>'+
    '<label class="p-color '+(!single?'p-spectrum':'')+'" style="--tone:'+z.color+'" title="'+color+'"><input type="color" aria-label="'+names[k]+' '+color+'" value="'+z.color+'" data-color-key="'+k+'" '+(off?'disabled':'')+'></label>'+
    '<input type="range" min="10" max="200" step="1" value="'+z.rate+'" aria-label="'+names[k]+' '+speed+'" data-rate-key="'+k+'" '+(off||z.mode==='static'?'disabled':'')+'></div>';
 }).join('');
 return block(ic('keyboard')+'RGB '+tr('灯光','Lighting','ライト'),rows,'<button class="quiet" id="power-copy">'+ic('add')+tr('从 RGB 页带入','Copy RGB draft','RGB 設定をコピー')+'</button>');
}
function sleepOptions(p){
 const matrix=block(ic('matrix')+'AniMe '+tr('点阵','Matrix','マトリクス'),group(
   radio('sleep','keep',p.sleepMatrix,sleepMode({sleepMatrix:'keep'}))+
   radio('sleep','off',p.sleepMatrix,sleepMode({sleepMatrix:'off'}))));
 if(source==='battery')return matrix+noRGB();
 const switches=sleepDraft?'<div class="p-zone-switches">'+zones.map(k=>'<label class="p-switch">'+ic(k)+names[k]+'<input type="checkbox" role="switch" data-sleep-zone="'+k+'" '+(sleepDraft[k]?'checked':'')+'></label>').join('')+'</div>':'';
 const button=sleepDraft?'<button id="sleep-rgb" aria-haspopup="dialog">'+ic('check')+sleepTitle()+'</button>':
    '<button id="p-edit-zones">'+tr('设置灯区','Set zones','点灯エリアを設定','設定燈區')+ic('next')+'</button>';
 const label='<span id="p-zone-status" class="p-note" role="status">'+fmt(zoneStatus())+'</span>';
 const red='<small class="p-detail">'+tr('固定红光','Fixed red','赤色固定','固定紅光')+'</small>';
 const body=switches+'<div class="p-apply-zones">'+(sleepDraft?red:label)+button+'</div>';
 return matrix+block(ic('keyboard')+'RGB '+tr('灯光','Lighting','ライト'),body,sleepDraft?label:red);
}
function actionOptions(p){
 const disabled=real()&&status.autoLock!==true;
 const choices=group(radio('action','sleep',p.action,sleepName(),'moon')+
   '<button type="button" data-action="auto" aria-pressed="'+(p.action==='auto')+'"'+
   (disabled?' disabled title="'+lockUnavailable()+'"':'')+'>'+ic('lock')+runName()+'</button>');
 const system=p.action==='system'&&p.sleepMatrix==='keep';
 const reset=system?'':
    '<button class="quiet" id="p-system">'+ic('reset')+tr('交还系统','Return to system','システムに戻す','交還系統')+'</button>';
 return block(tr('合盖动作','Lid action','カバーを閉じた時','闔蓋動作'),choices,reset);
}
function render(){
 if(root.hidden)return;
 const p=draft[source],run=runView(),s=state();
 const view=currentView();
 if(!$('#power-model')){
   root.innerHTML='<div class="p-layout"><div class="p-stage"><div id="p-caption" class="row"><div class="p-transport"></div></div><div id="power-model"></div><div id="p-views"></div></div><div id="p-options"></div></div><div class="p-footer"><div class="foot-note" role="status"></div><div class="actions"></div></div>';
   $('#p-caption').prepend($('#stage .device-stack'));
   $('#power-model').append($('#deck'),$('#lid'));
 }
 const system=p.action==='system';
 const systemHelp=handingBack(source)?
    tr('保存后由系统管理合盖，不改变已写入的灯区设置。','Save to return lid control to the system. Firmware lighting stays unchanged.','保存後はシステムが動作を管理します。本体に書き込んだ照明設定は変わりません。','儲存後由系統管理闔蓋，已寫入的燈區設定不會變更。'):
    p.sleepMatrix==='off'?
    tr('合盖由系统管理，睡眠时点阵熄灭。','The system handles the lid. The matrix turns off in sleep.','閉じたときの動作はシステムが管理し、スリープ時にマトリクスを消灯します。','闔蓋由系統管理，睡眠時點陣熄滅。'):
    tr('选择合盖动作并保存后，由控制中心管理。','Choose a lid action and save to let the app manage it.','動作を選んで保存すると、アプリが制御します。','選擇闔蓋動作並儲存後，由控制中心管理。');
 $('.p-transport').innerHTML=system?'':'<span>'+ (run?tr('合盖运行预览','Lid preview','動作中の見本','闔蓋執行預覽'):tr('睡眠灯效示意','Sleep preview','スリープ見本','睡眠燈效示意'))+'</span><button class="icon-btn" id="p-pause" title="'+tr('暂停或播放预览','Pause or play preview','再生・一時停止')+'">'+ic(s.playing?'pause':'play')+'</button>';
 $('#power-model').classList.toggle('self-view',view==='self');
 const timed=run&&timedMode(p.matrix)&&view!=='deck';
 $('#p-views').innerHTML=group(radio('view','self',view,tr('我的视角','My view','自分側'),'lid')+
   radio('view','lid',view,tr('对面视角','Opposite','相手側'),'lid')+radio('view','deck',view,names.keyboard,'keyboard'))+
   (timed?'<div class="p-replay"><span id="p-countdown"></span><button id="p-replay" class="quiet">'+ic('reset')+tr('重播','Replay','再生')+'</button></div>':
   '');
 const supply=group(sources.map(sourceButton).join(''));
 const pane=$('#p-options'),scroll=pane.scrollTop;
 pane.innerHTML='<div class="p-settings">'+supply+
  actionOptions(p)+
  (system?note(systemHelp):run?matrixOptions(p.matrix)+(source==='battery'?noRGB():rgbOptions(p.rgb)):sleepOptions(p))+'</div>';
 pane.scrollTop=scroll;
 $('.p-footer .actions').innerHTML='<button id="p-discard" class="secondary"></button><button class="primary" id="p-save" aria-haspopup="dialog">'+ic('check')+'<span></span></button>';
 sync();paint();schedulePoll();
}
const invalid=p=>textInvalid(p.matrix.text);
const need=()=>tr('请先连接并解锁 RGB 控制器。','Connect and unlock the RGB controller first.','RGB コントローラーを接続してロックを解除してください。','請先連接並解鎖 RGB 控制器。');
const blocked=()=>state().hostNotice||tr('请从桌面托盘打开控制中心后保存。','Open the app from the desktop tray to save.','保存にはトレイから開いてください。');
const inactive=()=>tr('电源服务暂不可用，请检查桌面会话。','Power service unavailable. Check the desktop session.','電源サービスを利用できません。セッションを確認してください。');
const badText=()=>tr('请输入 1 至 60 个字符，最多换行一次。','Enter 1–60 characters with up to one line break.','1～60文字で入力してください。改行は1回までです。');
function sync(){
 if(root.hidden)return;
 // Never let placeholder defaults overwrite an unreceived profile.
 $('#p-options').inert=real()&&!initialized;
 const keep=$('#p-keep-note');
 if(keep&&keep.textContent!==keepLabel())keep.textContent=keepLabel();
 const invalidKey=sources.find(k=>invalid(draft[k]));
 const disabled=!real()?blocked():!loaded||!status.available?inactive():'';
 const ac=modified('ac'),battery=modified('battery'),rgbDraft=zonesChanged(),dirty=ac||battery;
 for(const k of sources){
   const supply=root.querySelector('[data-source="'+k+'"]'),live=supply.querySelector('small');
   live.hidden=k!==status.source;
   live.textContent=live.hidden?'':tr('当前电源','Current','現在の電源','目前電源');
   supply.querySelector('.p-draft').hidden=!(k==='ac'?ac:battery);
 }
 $('#p-save span').textContent=pendingTitle(ac,battery);
 $('#p-save').disabled=busy||!!disabled||!!invalidKey||!dirty;
 $('#p-discard').disabled=busy||(!dirty&&!rgbDraft);
 $('#p-discard').hidden=!dirty&&!rgbDraft;
 $('#p-discard').textContent=(ac&&battery||dirty&&rgbDraft)?tr('全部撤销','Discard all','すべて破棄','全部復原'):
   rgbDraft?tr('撤销灯区更改','Discard zone edits','エリア設定を破棄','復原燈區變更'):tr('撤销更改','Discard','変更を破棄');
 if($('#power-text'))$('#power-text').setAttribute('aria-invalid',String(invalid(draft[source])));
 const msg=(invalidKey?powerName(invalidKey)+' · '+badText():disabled)||
   (status.warning&&!dirty?status.warning:'')||
   (rgbDraft&&source==='ac'&&draft[source].action==='sleep'?tr('睡眠灯区需单独应用。','Apply sleep zones separately.','スリープの点灯ゾーンは別に適用します。','睡眠燈區需另行套用。'):'')||
   (draft[source].action==='auto'?warning():draft[source].action==='awake'?
       tr('旧方案仍需先锁屏。选择合盖动作后保存。','Legacy profile requires locking first. Choose an action and save.','旧設定では事前ロックが必要です。動作を選んで保存してください。','舊設定仍需先鎖定。請選擇闔蓋動作並儲存。'):'');
 $('.p-footer .foot-note').innerHTML=msg?icon('info')+'<span>'+fmt(msg)+'</span>':'';
}
let cachedDrawing=null;
function frame(p,t,lit){
 const run=runView(),m=p.matrix,brightness=state().appliedMatrix?.brightness||3;
 if(run&&m.mode==='keep')return matrixSample(t)||{p:{mode:'off',brightness}};
 const dailyOff=state().appliedMatrix?.mode==='off';
 const mode=run?m.mode:(p.action==='system'||p.sleepMatrix==='off'||dailyOff?'off':'firmware');
 if(mode==='off'||!lit)return {p:{mode:'off',brightness}};
 const base={target:'matrix',rotate180:m.rotate180,brightness};
 let item;
 if(mode==='clock'){
   syncClock(m.clock.timezone);
   item={...base,mode,...m.clock};
 }else if(mode==='icon'){
   item={...base,mode,...m.icon};
 }else if(mode==='custom'){
   item={...base,mode,...m.custom};
   if(cachedDrawing?.pixels!==item.pixels||cachedDrawing.rotate180!==item.rotate180){
     const data=frameFor(item,0);
     cachedDrawing={pixels:item.pixels,rotate180:item.rotate180,data:item.rotate180?Signage.turnDrawing(data):data};
   }
   return {p:item,data:cachedDrawing.data};
 }else if(mode==='firmware'){
   item={target:'matrix',mode:'text',layout:'diagonal',brightness,face:'pixel',size:'large',text:'STRIX',motion:'still',lines:1,rate:0};
 }else{
   item={...base,mode:'text',text:mode==='zzz'?'Zzz…':m.text,...m.style};
   if(item.motion==='still')item.rate=0;
   if(mode==='zzz')item.lines=1;
 }
 return {p:item,data:frameFor(item,t)};
}
function paint(){
 clearTimeout(timer);
 const s=state();
 if(root.hidden||!s.visible||$('dialog[open]')){
   clearInterval(poll);poll=previous=0;return;
 }
 if(!poll&&real())poll=setInterval(()=>{
   if(state().visible&&!$('dialog[open]'))update();
 },6000);
 const now=performance.now();
 if(previous&&s.playing)elapsed+=(now-previous)/1000;
 previous=now;
 const view=currentView();
 const p=draft[source],m=p.matrix,run=runView();
 const cfg=run&&source!=='battery'?p.rgb:standard().rgb;
 // Each pulse starts its own animation. RGB and the current playlist use their own clocks.
 const cycle=run&&timedMode(m)?m.timing[m.mode]:null;
 const moment=MatrixTiming.phase(cycle,elapsed);
 if(source==='battery')for(const k of zones)cfg[k].mode='off';
 else if(!run)for(const k of zones){
   cfg[k].mode=p.action==='sleep'&&sleepDraft?.[k]?'comet':'off';cfg[k].color='#FF162A';
 }
 const front=view==='deck',keyboard=$('#deck'),cover=$('#lid');
 if(keyboard.hidden===front)keyboard.hidden=!front;
 if(cover.hidden!==front)cover.hidden=front;
 if(view==='deck')Scenes.draw(deck,cfg,elapsed);
 else{
   const {badge,strip,gain}=Scenes.lid(cfg,elapsed),f=frame(p,moment.time,moment.lit);
   lid('matrix',f.p,elapsed,badge,f.data,strip,gain);
 }
 const counter=$('#p-countdown');
 if(counter&&cycle){
   const text=MatrixTiming.countdown(cycle,moment);
   if(counter.textContent!==text)counter.textContent=text;
 }
 const motion=(view==='deck'?['keyboard','bar']:['eye','bar']).some(k=>!['static','off'].includes(cfg[k].mode));
 const matrixMoving=run&&view!=='deck'&&(m.mode==='keep'||moment.lit&&(
   ['text','zzz'].includes(m.mode)&&m.style.motion!=='still'||m.mode==='icon'&&m.icon.rate>0&&m.icon.motion!=='still'));
 if(!s.playing){previous=0;return;}
 if(motion||matrixMoving)timer=setTimeout(paint,55);
 else{
   const clock=view!=='deck'&&run&&m.mode==='clock'&&moment.lit;
   const tick=clock?1001-Date.now()%1000:Infinity;
   const change=counter&&cycle?1001-1000*(moment.time%1):Infinity;
   const delay=Math.min(tick,change);
   if(Number.isFinite(delay))timer=setTimeout(paint,Math.ceil(delay));
   else previous=0;
 }
}
function error(r){
 return ({invalid:tr('请检查两组设置。','Check both profiles.','両方の設定を確認してください。'),unavailable:inactive(),not_ready:need(),no_lock:lockUnavailable(),no_sleep:noSleep(),
 busy:tr('请在开盖恢复后重试。','Try again after reopening the lid.','カバーを開いてからやり直してください。'),
 storage:tr('无法保存电源设置。','Unable to save power settings.','設定を保存できません。'),
 write:tr('未能确认写入，请检查灯控连接。','Write unconfirmed. Check the lighting connection.','書き込みを確認できません。接続を確認してください。')})[r.code]||r.error||inactive();
}
async function submit(op,data,ok){
 if(busy)return;
 ++serial;
 busy=true;working(true);
 const confirm=$('#dialog-actions .primary');
 confirm.disabled=true;
 let r;
 try{r=await api(op,data);}
 catch(_){r={ok:false,code:op==='sleep_rgb'?'write':'unavailable'};}
 finally{busy=false;working(false);confirm.disabled=false;}
 if(op==='sleep_rgb'&&(!r?.ok||r.preview||zones.some(k=>r.zones?.[k]!==data.zones[k]))){
   sendFailed=true;
   $('#p-zone-status').textContent=zoneStatus();
   issue(error(r?.ok||!r?{code:'write'}:r));
   return;
 }
 if(!r?.ok||r.preview){issue(error(r||{}));return;}
 ok(r);close();render();
}
function matrixSummary(p){
 if(p.action==='system'&&p.sleepMatrix==='keep')return '';
 if(!keepsRunning(p))return sleepMode(p);
 if(isArt(p.matrix.mode))return artName(p.matrix);
 return p.matrix.mode==='zzz'?'Zzz…':p.matrix.mode==='keep'?tr('保持原样','No change','変更なし','保持原樣'):modes[p.matrix.mode];
}
function save(){
 const rows=sources.map(k=>'<div class="p-summary'+(modified(k)?' p-updating':'')+'"><span>'+ic(k)+powerName(k)+'</span><b>'+actionName(k)+'</b>'+
   '<small class="p-change">'+(modified(k)?tr('将更新','Will update','変更あり','將更新'):tr('未更改','Unchanged','変更なし','未變更'))+'</small>'+
   '<small>'+fmt(matrixSummary(draft[k]))+'</small></div>').join('');
 const guide=sources.some(k=>draft[k].action==='auto'&&modified(k))?
    note(tr('合盖自动锁屏，防止空闲挂起。低电量时恢复系统策略。装包前请先睡眠或关机。','Closing the lid locks the screen and prevents idle sleep. System policy resumes on low battery. Sleep or shut down before packing.','閉じるとロックし、アイドル時のスリープを防ぎます。低残量時にはシステム設定に戻ります。収納前にスリープまたは終了してください。','闔蓋自動鎖定，防止閒置時睡眠。低電量時恢復系統原則。收納前請先睡眠或關機。')):'';
 const separate=zonesChanged()?note(tr('睡眠 RGB 草稿不会随电源设置写入。','This does not send the RGB sleep draft.','スリープ時の RGB の下書きは送信されません。','睡眠 RGB 草稿不會隨電源設定寫入。')):'';
 show(pendingTitle(modified('ac'),modified('battery')),rows+guide+separate,[[cancel(),close],[tr('确认保存','Save','保存する'),()=>submit('set_power',{config:clone(draft)},r=>{
   receipt(r.lastSleepRgb);
   status=r;draft=clone(r.config);saved=clone(draft);
   hint(tr('电源设置已保存','Power settings saved','設定を保存しました'));
 }),true]],'power-confirm');
}
function sleepRGB(){
 if(source!=='ac'||draft.ac.action!=='sleep'||!sleepDraft)return;
 const pick={...sleepDraft},allowed=ready()&&state().device.aura;
 const summary=zones.map(k=>'<div class="p-result"><span>'+ic(k)+names[k]+'</span><b>'+(
  pick[k]?tr('红光','Red','赤色'):modes.off)+'</b></div>').join('');
 const caution=tr('将写入整张灯区表，开机、运行和关机时也将允许三处亮灯。重启后可能保留，原设置无法读取或还原。','This writes the entire table, allowing all zones at boot, while running and at shutdown. It may persist across reboots. Original settings cannot be read or restored.','設定表全体を書き込み、起動・動作・終了時も全域の点灯を許可します。再起動後も残る場合があり、元の設定を読み戻せません。','將寫入整張燈區表，開機、執行和關機時也會允許三處亮燈。重新啟動後可能保留，原設定無法讀取或還原。');
 show(sleepTitle(),summary+note(caution),[[cancel(),close],[tr('确认应用','Apply','適用'),()=>{
   if(!allowed)return;
   submit('sleep_rgb',{confirmed:true,zones:pick},r=>{
     receipt({zones:r.zones,time:r.time??Date.now()/1000});
     sendFailed=false;
     hint(tr('已发送睡眠灯区设置','Sleep zone settings sent','スリープ設定を送信しました'));
   });
 },true]],'power-rgb');
 if(!allowed){$('#dialog-actions .primary').disabled=true;issue(real()?need():blocked());}
}
function importLook(m){
 if(isArt(m.mode)){
   copyArt(m,m.mode,matrixDraft(m.mode));
   hint(tr('已复制点阵页的图案','Copied artwork from AniMe','AniMe の図柄をコピーしました','已複製點陣頁的圖案'));
   return;
 }
 const clock=m.mode==='clock',src=matrixDraft(clock?'clock':'text'),dst=clock?m.clock:m.style;
 for(const k of Object.keys(dst)){
   if(src[k]!==undefined)dst[k]=k==='rate'?(src[k]||100):src[k];
 }
 hint(clock?tr('已复制点阵页的时钟设置','Copied clock settings','時計設定をコピーしました'):tr('已复制点阵页的字体、排版和动效','Copied font, layout and motion','フォント、配置、動きをコピーしました'));
}
const slideTitle=()=>tr('从轮播带入','From playlist','リストから選択','從輪播帶入');
function lidSlides(){
 // Keep the original list position, even when several slides share the same type or title.
 return (matrixPlaylist?.()||[]).map((item,index)=>({item,index})).filter(({item})=>
   isArt(item.mode)||item.mode==='clock'||(item.mode==='text'&&!textInvalid(item.text)));
}
function importSlide(){
 const slides=lidSlides();
 if(!slides.length)return;
 const rows=slides.map(({item,index})=>{
   const label=slideLabel(item);
   const style=isArt(item.mode)?artDetail(item):item.mode==='clock'?
     typography.faces[item.face||'clean']+' · '+(item.seconds?'HH · MM · SS':'HH · MM'):
     typography.textFaces[item.face||'classic']+' · '+typography.movementName({...item,motion:item.motion||(item.rate?'scroll':'still')});
   const sketch=item.mode==='custom'?'<canvas width="276" height="64" aria-hidden="true"></canvas>':'';
   return '<button type="button" data-p-slide="'+index+'"><small>'+String(index+1).padStart(2,'0')+
     '</small>'+artworkGlyph(item)+'<span><b dir="auto" title="'+fmt(label)+'">'+fmt(label)+'</b><small>'+fmt(style)+'</small></span>'+sketch+ic('next')+'</button>';
 }).join('');
 show(slideTitle(),'<div class="p-slide-list">'+rows+'</div>',[],'power-slides');
 for(const {item,index} of slides){
   const row=$('[data-p-slide="'+index+'"]');
   if(item.mode==='custom')Pixels.plot(row.querySelector('canvas'),frameFor(item,0));
   row.onclick=()=>{
     // Take a copy. Never bind a saved power profile to a mutable playlist,
     // or bring across a daily timer, rotation, brightness or live input.
     const m=draft[source].matrix,clock=item.mode==='clock';
     if(item.mode!=='text'&&invalid(draft[source]))m.text=saved[source].matrix.text;
     m.mode=item.mode;
     if(isArt(item.mode))copyArt(m,item.mode,item);
     else{
       if(!clock)m.text=item.text;
       const dst=clock?m.clock:m.style;
       const src=clock?{face:'clean',size:'large',timezone:Dials.defaultZone,...item}:
         {face:'classic',size:'large',axis:'strip',sandOrder:'sweep',invert:false,motion:item.rate?'scroll':'still',...item};
       for(const k of Object.keys(dst))dst[k]=k==='rate'?(src[k]||100):src[k];
     }
     targetView('matrix');
     close();restart();
     $('#p-import-slide')?.focus({preventScroll:true});
     hint(tr('已带入轮播内容，保留合盖朝向和显示方式。','Copied the slide. Lid orientation and timing are unchanged.','項目をコピーしました。向きと表示時間は変更しません。','已帶入輪播內容，保留闔蓋方向和顯示方式。'));
   };
 }
}
function restart(){elapsed=previous=0;render();}
root.onclick=e=>{
 const el=e.target.closest('button');
 if(!el||busy||el.disabled||el.closest('.device-stack')||el.closest('[inert]'))return;
 const d=el.dataset,p=draft[source],m=p.matrix,z=m.mode==='clock'?m.clock:m.style,editor=editors[source];
 if(d.source){
   if(source===d.source)return;
   source=d.source;$('#p-options').scrollTop=0;
 }
 else if(d.action){
   if(p.action===d.action)return;
   if(d.action==='sleep'&&invalid(p))m.text=saved[source].matrix.text;
   p.action=d.action;
 }
 else if(d.sleep){p.sleepMatrix=d.sleep;targetView('matrix');}
 else if(d.matrix){
   if(invalid(p))m.text=saved[source].matrix.text;
   m.mode=d.matrix;
   if(isArt(m.mode)&&!m[m.mode])copyArt(m,m.mode,matrixDraft(m.mode));
   targetView('matrix');
 }else if(d.cadence)m.timing[m.mode].intermittent=d.cadence==='pulse';
 else if(d.interval)MatrixTiming.interval(m.timing[m.mode],d.interval);
 else if(d.facing)m.rotate180=d.facing==='self';
 else if(d.pfont)z.face=d.pfont;
 else if(d.psize)z.size=d.psize;
 else if(d.playout)z.layout=d.playout;
 else if(d.plines)z.lines=Number(d.plines);
 else if(d.secs)z.seconds=d.secs==='yes';
 else if(d.paxis)z.axis=d.paxis;
 else if(d.porder)z.sandOrder=d.porder;
 else if(d.view)editor[phase()]=d.view;
 else if(el.id==='p-pause'){pause();previous=0;render();return;}
 else if(el.id==='p-replay'){if(!state().playing)pause();}
 else if(el.id==='p-import')importLook(m);
 else if(el.id==='p-import-slide'){importSlide();return;}
 else if(el.id==='p-style')editor.lookOpen=!editor.lookOpen;
 else if(el.id==='p-invert')z.invert=!z.invert;
 else if(el.id==='p-phrases'){
   textLibrary(m.text,value=>{m.text=value;m.style.lines=value.includes('\n')?2:1;restart();});return;
 }else if(el.id==='p-clock-zone'){
   openTimeZones(m.clock.timezone,value=>{m.clock.timezone=value;restart();});return;
 }else if(el.id==='power-copy')p.rgb=clone(state().aura);
 else if(el.id==='p-system'){
   if(invalid(p))m.text=saved[source].matrix.text;
   p.action='system';p.sleepMatrix='keep';
   if(source==='ac')sleepDraft=lastSent?{...lastSent.zones}:null;
 }
 else if(el.id==='p-edit-zones'&&source==='ac'&&p.action==='sleep'&&!sleepDraft){
   sleepDraft={keyboard:true,bar:true,eye:true};
   const focused=el.matches(':focus-visible');
   restart();
   if(focused)root.querySelector('[data-sleep-zone=keyboard]').focus();
   return;
 }
 else if(el.id==='p-discard'){
   for(const k of sources)replaceProfile(k,saved[k]);
   sleepDraft=lastSent?{...lastSent.zones}:null;
 }
 else if(el.id==='p-save'){save();return;}
 else if(el.id==='sleep-rgb'){sleepRGB();return;}
 else return;
 const focus=el.matches(':focus-visible')?(el.id?'#'+el.id:el.dataset&&Object.keys(d).length?'[data-'+Object.keys(d)[0]+'="'+Object.values(d)[0]+'"]':''):'';
 restart();
 if(focus)root.querySelector(focus)?.focus({preventScroll:true});
};
root.oninput=e=>{
 const el=e.target,d=el.dataset,p=draft[source],m=p.matrix;
 if(el.id==='power-text'){
   const lines=m.text.includes('\n');m.text=el.value;
   if(!lines&&m.text.includes('\n')){
     m.style.lines=2;
     for(const b of root.querySelectorAll('[data-plines]'))b.setAttribute('aria-pressed',String(b.dataset.plines==='2'));
   }
   elapsed=previous=0;
 }else if(el.id==='p-duration'){
   MatrixTiming.duration(m.timing[m.mode],el);elapsed=previous=0;
 }else if(el.id==='p-rate'){
   m.style.rate=+el.value;elapsed=previous=0;
   $('output[for=p-rate]').value=(m.style.rate/100).toFixed(2)+'×';
 }else if(d.rateKey)p.rgb[d.rateKey].rate=+el.value;
 else if(d.colorKey){
   const z=p.rgb[d.colorKey];
   z.color=el.value.toUpperCase();z.palette='mono';
   el.parentElement.classList.remove('p-spectrum');el.parentElement.style.setProperty('--tone',z.color);
 }else return;
 sync();paint();
};
root.onchange=e=>{
 const el=e.target,k=el.dataset.modeKey;
 if(el.dataset.sleepZone){
   sleepDraft[el.dataset.sleepZone]=el.checked;
   const zone=el.dataset.sleepZone,focused=el.matches(':focus-visible');
   targetView(zone);
   restart();
   if(focused)root.querySelector('[data-sleep-zone="'+zone+'"]').focus({preventScroll:true});
   return;
 }
 if(el.id==='p-motion'){draft[source].matrix.style.motion=el.value;restart();$('#p-motion').focus({preventScroll:true});return;}
 if(!k)return;
 targetView(k);
 const z=draft[source].rgb[k];z.mode=el.value;
 z.palette=['static','breathe','comet','off'].includes(z.mode)?'mono':'rainbow';
 restart();$('[data-mode-key="'+k+'"]').focus({preventScroll:true});
};
async function update(){
 if(!real()||busy||root.hidden)return;
 const request=++serial,r=await api('power');
 if(request!==serial||root.hidden)return;
 if(!r.ok||!r.config){loaded=false;sync();hint(error(r),true);return;}
 // The installed files can change while a previous tray still owns the controller.
 if(!sources.every(k=>r.config[k]?.matrix?.timing)){
   if(!status.outdated)hint(tr('请退出旧版托盘，再重新打开控制中心。','Quit the old tray and reopen the app.','旧版のトレイを終了し、アプリを開き直してください。','請結束舊版系統匣程式，再重新開啟控制中心。'),true);
   status.outdated=true;loaded=false;sync();return;
 }
 // A charger event only changes the live marker. Do not replace focused
 // controls, lose a text selection or change the profile being edited.
 const first=!initialized,refresh=receipt(r.lastSleepRgb)||!loaded||r.autoLock!==status.autoLock||
   JSON.stringify(r.config)!==JSON.stringify(saved);
 status=r;loaded=true;
 if(first&&sources.includes(r.source)&&!restoredSource)source=r.source;
 // An edit to one supply must not suppress an update of the other one.
 if(refresh)for(const k of sources){
   if(first||!modified(k))replaceProfile(k,r.config[k]);
   saved[k]=clone(r.config[k]);
 }
 initialized=true;
 if(refresh)render();else sync();
}
function exit(){
 clearTimeout(timer);clearInterval(poll);poll=0;serial++;
 for(const id of ['#deck','#lid']){
   const el=$(id);el.hidden=false;$('#visual').insertBefore(el,$('#wide'));
 }
 $('#stage .stagebar').prepend(root.querySelector('.device-stack'));root.replaceChildren();
}
function parkState(){
 if(busy||sendFailed||zonesChanged()||sources.some(modified)||real()&&!initialized)return null;
 return {source,ac:{...editors.ac},battery:{...editors.battery}};
}
return {render,paint,update,exit,wantsStream,parkState,hasEdits:()=>zonesChanged()||sources.some(modified),enter(view){
  if(sources.includes(view?.source)){
    source=restoredSource=view.source;
    for(const k of sources){
      const e=view[k];
      for(const phase of ['run','sleep'])
        if(['self','lid','deck'].includes(e?.[phase]))editors[k][phase]=e[phase];
      editors[k].lookOpen=e?.lookOpen===true;
    }
  }
  elapsed=previous=0;render();update();
}};
};
