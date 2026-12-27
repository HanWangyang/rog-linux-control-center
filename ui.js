(() => {
'use strict';
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s));
const native=window.webkit?.messageHandlers?.rog;
// An older desktop session may open a fresh tab from the updated directory.
// Keep its existing tabs and hardware session intact.
if(!window.Firmware||!window.LiveGuide||!window.tr||!window.localized){
 const message=document.createElement('p');
 message.style.cssText='margin:10vh auto;max-width:34em;padding:28px;font-size:18px;line-height:2';
 const notice='控制中心已更新。请保存草稿后关闭控制中心，再从应用菜单重新打开。';
 message.textContent=window.tr?tr(notice,'ROG Linux Control Center has been updated. Save your work, then close and reopen it from the app menu.','ROG コントロールセンターが更新されました。編集中の内容を保存してから閉じ、アプリメニューから開き直してください。'):notice;
 document.body.replaceChildren(message);
 return;
}
let demo=!native, resident=false, device={aura:false,matrix:false,brightness:null}, presets=[], current='aura';
let unlocked=false, opening=false, running={}, lastError='', checking=false, live={active:false};
let dark=false,canDark=false,revision=null,loadedPreset=null,wholePreview=false,partPreview=null;
const cleanDraft={};
const copy=x=>JSON.parse(JSON.stringify(x));
const names=localized(()=>({keyboard:tr('键盘','Keyboard','キーボード'),bar:tr('底部灯带','Light bar','ライトバー'),eye:tr('背盖徽标','Lid logo','天板ロゴ')})), keys=Object.keys(names);
const modes=localized(()=>({
 wave:tr('彩虹波','Rainbow','虹色の波'),
 cycle:tr('色彩循环','Cycle','色の循環'),
 curtain:tr('双翼开合','Wings','ウイング'),
 ripple:tr('涟漪','Ripple','波紋'),
 vortex:tr('旋涡','Vortex','渦巻き'),
 sweep:tr('斜向扫光','Sweep','スイープ'),
 comet:tr('彗星','Comet','彗星'),
 aurora:tr('极光','Aurora','オーロラ'),
 stars:tr('星空','Stars','星空'),
 breathe:tr('呼吸','Breathing','明滅'),
 static:tr('常亮','Solid','常時点灯'),
 off:tr('关闭','Off','消灯'),
 builtin:tr('设备动画','Device effects','本体の演出','裝置動畫'),
 scroll:tr('流动条纹','Stripes','ストライプ'),
 alternate:tr('对向光带','Twin bands','対向ライト'),
 custom:tr('逐点绘制','Draw','ドット編集'),
 turbo:tr('高速彩虹波','Fast rainbow','高速レインボー'),
 text:tr('文字短语','Text','テキスト'),
 icon:tr('像素图标','Icons','アイコン'),
 clock:tr('实时时钟','Clock','時計'),
 live:tr('实时接口','Live input','ライブ入力'),
 scene:tr('分区灯效','Zones','ゾーン別'),
 levels:tr('音量柱','Audio bars','音量バー'),
 playlist:tr('点阵轮播','Playlist','プレイリスト')
}));
const ids={aura:Object.keys(modes).slice(0,12),matrix:['text','icon','clock','scroll','alternate','custom','live','builtin','off']};
const tracks=ids.matrix.filter(mode=>mode!=='off');
const contentModes=tracks.filter(k=>!['live','builtin'].includes(k));
let lastContent='text';
const orders=localized(()=>({loop:tr('顺序循环','Loop','順番に再生'),random:tr('随机播放','Shuffle','シャッフル')}));
let single=null,list=null,editorInitial=null,draftList=null,deviceSlide=null,slideAt=0;
const pages=localized(()=>({aura:tr('RGB 灯光','RGB Lighting','RGB ライティング'),logo:tr('RGB 灯光','RGB Lighting','RGB ライティング'),matrix:tr('AniMe 点阵','AniMe Matrix','AniMe マトリクス')}));
const palettes=localized(()=>({
 rainbow:tr('彩虹','Rainbow','虹'),
 ocean:tr('深海','Ocean','深海'),
 forest:tr('青柠','Lime','ライム'),
 sunset:tr('落日','Sunset','夕焼け'),
 neon:tr('霓虹','Neon','ネオン'),
 mono:tr('单色','Mono','単色')
}));
const dirs=localized(()=>({
 nw:tr('左上','Up left','左上'),
 up:tr('向上','Up','上'),
 ne:tr('右上','Up right','右上'),
 left:tr('向左','Left','左'),
 right:tr('向右','Right','右'),
 sw:tr('左下','Down left','左下'),
 down:tr('向下','Down','下'),
 se:tr('右下','Down right','右下')
}));
const angles={nw:-135,up:-90,ne:-45,left:180,right:0,sw:135,down:90,se:45};
const icons=localized(()=>({
 heart:tr('爱心','Heart','ハート'),
 coffee:tr('咖啡','Coffee','コーヒー'),
 game:tr('游戏','Game','ゲーム'),
 smile:tr('笑脸','Smile','スマイル'),
 bolt:tr('闪电','Bolt','稲妻'),
 music:tr('音符','Music','音符'),
 car:tr('汽车','Car','車'),
 moon:tr('月亮','Moon','月')
}));
const classic=['wave','cycle','comet','breathe','static','off'];
const speeds=localized(()=>['',tr('慢速','Slow','低速'),tr('中速','Medium','中速'),tr('快速','Fast','高速')]), speedRates=[0,10,17,25];
const standard=()=>({mode:'wave',palette:'rainbow',rate:17,color:'#FF3855',direction:'right',x:50,y:50,drift:0});
const initial=()=>({target:'aura',mode:'scene',brightness:3,keyboard:standard(),bar:standard(),eye:standard()});
let schedules={text:MatrixTiming.defaults(),clock:MatrixTiming.defaults()};
const timed=p=>!!p?.timing?.intermittent;
const matrixDefault=()=>({timing:schedules.text,target:'matrix',mode:'text',brightness:2,text:tr('开会中','In meeting','会議中'),motion:'still',sandOrder:'sweep',axis:'strip',invert:false,face:'pixel',size:'large',layout:'diagonal',lines:1,seconds:true,icon:'heart',pixels:Pixels.defaultHex(),rate:0});
const defaultRates={text:0,icon:100,scroll:70,alternate:80};
let aura=initial(), matrix=matrixDefault(),rates={...defaultRates},scale=3,autoText=true;
let snapshot=null,displayedFrame=null;
let zone='all',focus='keyboard',hardware=2,applied=null,appliedHardware=0,appliedMatrix=null,appliedAt=0,liveAt=0;
const z=()=>aura[focus], self=()=>current==='matrix'?matrix:z();
const synced=p=>keys.every(k=>Object.keys(p.keyboard).every(f=>p[k][f]===p.keyboard[f]));
const motion=m=>!['static','off','custom','builtin'].includes(m);
const moving=p=>keys.some(k=>motion(p[k].mode));
const titleFor=p=>p.target==='logo'?tr('独立配色','Custom color','個別の色'):p.mode==='scene'?(synced(p)?modes[p.keyboard.mode]:tr('分区组合','Mixed zones','ゾーンの組み合わせ')):modes[p.mode];
const palette=['#FF3855','#FF9329','#FFE054','#3EE4A0','#00BDF7','#526CFF','#AD79FF','#FFFFFF'];
const useColor=m=>['static','breathe'].includes(m);
const radial=m=>['ripple','vortex','curtain'].includes(m);
const directed=m=>['wave','comet','sweep','aurora'].includes(m);
const eq=(v,b)=>String(v===b);
const rateLabel=p=>(p.rate/100).toFixed(2)+tr(' 次/秒',' Hz',' Hz');
const fmt=v=>String(v).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
let matrixAt=null,previewTracksDevice=false;
const deviceTime=t=>matrixAt===null?t:Math.max(0,(rgbNow()-matrixAt)/1000);
let playing=!matchMedia('(prefers-reduced-motion: reduce)').matches,busy=false,pending={},seq=0,noticeTimer,anim=0,previous=0,elapsed=0;
const deck=mountDeck($('#deck')), lid=mountLid($('#lid'));
// A preview may be hidden, paused, edited or shared across windows. Compare
// monotonic times instead of counting rendered frames. Only drafts can pause
// their own clock. Playing devices keep advancing in the background.
let pausedAt=playing?null:performance.now();
const rgbNow=()=>pausedAt??performance.now();
const draftAt={};
function resetDraft(now=rgbNow()){for(const key of keys)draftAt[key]=now;}
resetDraft();
// Only compare settings used by the effect. Firmware packets omit hidden
// controls such as the last picker colour or centre of a previous ripple.
function matchesZone(key,scene){
 const a=aura[key],b=scene[key],m=b.mode;
 if(a.mode!==m)return false;
 if(m==='off')return true;
 if(!useColor(m)&&a.palette!==b.palette)return false;
 if((useColor(m)||b.palette==='mono')&&a.color.toUpperCase()!==b.color.toUpperCase())return false;
 if(motion(m)&&(a.rate!==b.rate||(key==='keyboard'&&a.drift!==b.drift)))return false;
 if(directed(m)&&a.direction!==b.direction)return false;
 return !radial(m)||(a.x===b.x&&a.y===b.y);
}
function rgbSeconds(key,now){
 return Math.max(0,(now-(applied&&matchesZone(key,applied)?appliedAt:draftAt[key]))/1000);
}
function sceneStart(reply){
 return performance.now()-(Number.isFinite(reply.auraElapsed)?reply.auraElapsed*1000:0);
}
all('[data-icon]').forEach(e=>e.outerHTML=icon(e.dataset.icon));
function asScene(p){
 if(p.mode==='scene')return copy(p);
 const scene=initial();
 scene.brightness=p.brightness||scale;
 for(const k of keys){
   const c=p.target==='logo'?p[k==='eye'?'color':k]:p.color;
   const mode=p.target==='logo'?(c==='#000000'?'off':'static'):p.mode==='turbo'?'wave':p.mode;
   scene[k]={...standard(),mode,color:c,palette:['static','breathe','comet'].includes(mode)?'mono':'rainbow',direction:p.direction||'right',rate:p.rate||speedRates[p.speed||2]};
 }
 return scene;
}
function rememberRGB(config,reply,refreshing=false){
 const scene=config?asScene(config):null;
 // A status refresh already adjusts the running clock in access(). A paused
 // preview must retain its timestamp when switching tabs.
 if(!refreshing||JSON.stringify(scene)!==JSON.stringify(applied))appliedAt=sceneStart(reply);
 applied=scene;
 appliedHardware=config?.target==='aura'&&!['scene','turbo'].includes(config.mode)?config.speed:0;
}
function firmware(){
 if(!synced(aura)||!classic.includes(z().mode))return false;
 const p=z();
 return p.drift===0&&(p.mode!=='comet'||p.direction==='right')&&(p.mode!=='wave'||['left','right','up','down'].includes(p.direction))&&
   (['static','off','breathe'].includes(p.mode)||p.palette===(p.mode==='comet'?'mono':'rainbow'));
}
function matrixSetting(m){
   const p={target:'matrix',mode:m.mode,brightness:m.brightness};
   const fields={text:['text','lines','layout','rate','motion','invert','face','size'],clock:['seconds','layout','face','size'],icon:['icon','rate','motion','invert'],custom:['pixels'],scroll:['rate'],alternate:['rate']};
   for(const k of fields[m.mode]||[])p[k]=m[k];
   if(m.mode==='clock'&&m.timezone&&m.timezone!==Dials.defaultZone)p.timezone=m.timezone;
   // Omit the continuous default for compatibility with pre-timer presets.
   if(schedules[m.mode]&&m.timing&&(timed(m)||m.timing.interval!==10||m.timing.duration!==3))
     p.timing={...m.timing};
   if(hasMotionAxis(m))p.axis=m.axis;
   if(hasSand(m))p.sandOrder=m.sandOrder;
   if(isBand(m.mode))Object.assign(p,look[m.mode]);
   return p;
}
function modeDraft(mode){
 // Resolve the same parameters for an individual preview and for a playlist.
 // Keep the icon artwork and the text layout independent.
 const source=mode==='icon'&&followsText()?'text':mode;
 const result={...matrix,mode,...look[mode],...fx[source],rate:rates[source]??0};
 if(mode in layouts)result.layout=layouts[mode];
 if(schedules[mode])result.timing=schedules[mode];else delete result.timing;
 return result;
}
function slideLabel(p){
 if(p.mode==='text')return p.text.replaceAll('\n',' ')||tr('未填写文字','Empty text','未入力','未填寫文字');
 if(p.mode==='clock')return zoneTitle(p.timezone);
 if(p.mode==='icon')return icons[p.icon];
 return modes[p.mode];
}
// Reuse the native single-item controls with a separate set of scratch
// values. A row never edits the single draft, or a sister slide of its type.
function slideDetail(p){
 if(p.mode==='clock')return p.seconds?'HH:mm:ss':'HH:mm';
 if(isBand(p.mode))return bandDirs(p)[p.direction||'right']+' · '+(p.angle||0)+'°';
 if(p.mode==='custom')return p.pixels.match(/../g).filter(v=>v!=='00').length+' / 810';
 if(['text','icon'].includes(p.mode))return !p.rate?movement.still:movementName({...p,motion:p.motion||(p.mode==='icon'?'arrows':'scroll')});
 return '';
}
function enterList(cfg){
 if(!single){
   rememberLook(matrix);
   const templates=Object.fromEntries(tracks.map(k=>[k,matrixSetting(modeDraft(k))]));
   single={matrix,schedules,look,rates,fx,layouts,autoText,followIcon,lastManualZone,snapshot,templates};
 }
 if(cfg)list=new MatrixQueue(cfg);
 if(!list){
   const item=single.templates[matrix.mode]||single.templates.text;
   list=new MatrixQueue({items:[item],durations:[10],order:'loop',interval:10});
   list.change(0,item);
 }
 editSlide(list.index,list.preview);
}
function leaveList(){
 if(!single)return;
 const level=matrix.brightness;
 ({matrix,schedules,look,rates,fx,layouts,autoText,followIcon,lastManualZone,snapshot}=single);
 single=null;matrix.brightness=level;draftList=null;
}
function editSlide(index,preview=false){
 const brightness=matrix.brightness;
 list.index=index;list.preview=preview;
 const item=list.items[index]||{mode:'off'};
 schedules={text:MatrixTiming.defaults(),clock:MatrixTiming.defaults()};
 fx=defaultsFx();rates={...defaultRates};look=defaultsLook();
 layouts={text:'diagonal',clock:'diagonal'};followIcon=false;
 snapshot=null;matrix=matrixDefault();matrix.brightness=brightness;
 loadItem(item);
 matrix=modeDraft(item.mode);
 editorInitial=matrixSetting(matrix);
 draftList=null;elapsed=0;
}
function syncSlide(){
 if(!single||list.index<0)return;
 const item=matrixSetting(matrix);
 // A group brightness change does not convert a legacy playlist.
 editorInitial.brightness=item.brightness;
 if(sameSetting(item,editorInitial))return;
 editorInitial=item;
 list.change(list.index,item);
 list.update(item);draftList=null;
 showPreviewButton();
}
function listConfig(){return list.config(matrix.brightness);}
function showPreviewButton(){
 const button=$('#queue-preview');
 button.hidden=current!=='matrix'||!single||list.items.length<2;
 if(button.hidden)return;
 button.setAttribute('aria-pressed',String(list.preview));
 const title=list.preview?tr('预览此项','This item','この項目','預覽此項'):tr('预览轮播','Play list','全体を再生','預覽輪播');
 button.title=title;button.setAttribute('aria-label',title);
 if(button.textContent!==title)button.innerHTML=icon(list.preview?'pause':'play')+title;
}
$('#queue-preview').onclick=()=>{
 list.preview=!list.preview;draftList=null;elapsed=0;
 if(!playing&&list.preview)$('#pause').click();
 draw();reFocus('#queue-preview');
};
$('#single-mode').onclick=()=>{
 if(!single)return;
 leaveList();elapsed=0;draw();reFocus('#single-mode');
};
function queueControls(box){
 $('#icon-follow').hidden=true;
 $('#mode-tag').textContent=list.items.length+' / 24';
 $('#control-title').textContent=list.index>=0?String(list.index+1).padStart(2,'0')+' · '+modes[matrix.mode]:modes.playlist;
 list.mount(box,{show,close,fmt,label:slideLabel,detail:slideDetail,tracks,modes,orders,
   source:k=>single.templates[k],
   select:i=>{editSlide(i);draw();},
   refresh:()=>{draftList=null;elapsed=0;draw();},
   retime:()=>{draftList=null;elapsed=0;setFooter();repaint();}
 });
}
function playlistInfo(cfg){
 if(cfg.items.length===1)return tr('单项持续播放','Repeat one','1項目をリピート','單項持續播放');
 const total=cfg.durations?.reduce((a,b)=>a+b,0)??cfg.interval*cfg.items.length;
 return orders[cfg.order]+tr(' · 每轮 '+total+' 秒',' · '+total+' s per round',' · 1周 '+total+' 秒',' · 每輪 '+total+' 秒');
}
function playlistSummary(cfg){
 const labels=cfg.items.slice(0,5).map((p,i)=>Array.from(slideLabel(p)).slice(0,14).join('')+' '+(cfg.durations?.[i]??cfg.interval)+tr(' 秒','s','秒',' 秒'));
 if(cfg.items.length>5)labels.push('… +'+(cfg.items.length-5));
 return labels.join(cfg.order==='loop'?' → ':tr('、',', ','、','、'));
}
function setting(page=current){
 if(page==='matrix')return single?listConfig():matrixSetting(matrix);
 if(hardware&&firmware()){
   const p=z();
   return {target:'aura',mode:p.mode,brightness:aura.brightness,speed:hardware,color:p.color,direction:p.mode==='wave'?p.direction:'right'};
 }
 return copy(aura);
}
const faces=localized(()=>({clean:tr('简洁','Clean','シンプル'),digital:tr('数码管','Digital','デジタル'),bold:tr('粗体','Bold','太字')}));
const sizes=localized(()=>({small:tr('小号','Small','小'),large:tr('大号','Large','大')}));
const movement=localized(()=>({
 still:tr('静止','Still','静止'),
 scroll:tr('横向滚动','Scroll','横スクロール'),
 type:tr('逐字出现','Typewriter','一文字ずつ'),
 rise:tr('向上堆叠','Stack','積み上げ'),
 sand:tr('流沙落下','Falling sand','砂落ち'),
 bounce:tr('碰壁回弹','Bounce','バウンド'),
 pulse:tr('呼吸','Breathing','明滅'),
 arrows:tr('箭头追光','Chase','矢印')
}));
const movementName=p=>p.motion==='type'&&p.mode==='icon'?tr('逐列显现','By column','一列ずつ'):p.motion==='scroll'&&p.layout==='vertical'&&p.mode==='text'?tr('纵向滚动','Vertical scroll','縦スクロール'):movement[p.motion];
const motionAxes=localized(()=>({strip:tr('沿斜带','Strip','帯に沿う'),physical:tr('物理竖直','Vertical','垂直')}));
const hasMotionAxis=p=>['text','icon'].includes(p.mode)&&['rise','sand'].includes(p.motion);
const hasSand=p=>hasMotionAxis(p)&&p.motion==='sand';
const sandChoices=p=>({sweep:tr('从左到右','Left to right','左から右'),rows:p.invert?tr('整行逐层','Full rows','行全体'):p.mode==='text'?tr('各字同步','In sync','文字ごと'):tr('逐行同步','By row','行ごと'),height:tr('背盖高度','Lid height','天板の高さ')});
function explainSand(p){
 const background=p.invert?'亮底':'光点';
 if(p.sandOrder==='height')return tr('从背盖上最低的点开始，同一高度一起落稳，逐层向上。','Dots at the same height settle together, starting at the bottom of the lid.','天板の一番下から、同じ高さの点が一斉に積み上がります。');
 if(p.sandOrder==='rows'&&p.mode==='icon'&&!p.invert)return tr('对应文字的「各字同步」。图标从最低一行开始，同一行的光点一起落稳。','As with In sync for text, dots settle together one row at a time, starting at the bottom.','テキストの「文字ごと」に対応します。最下段から一行ずつ、同じ行の点が一斉に積み上がります。');
 if(p.sandOrder==='rows')return p.mode==='text'&&!p.invert?
   tr('每个字都从自己的最低笔画开始，同步向上堆积。','All characters build up together, each from its lowest stroke.','各文字の一番下の画から、すべての文字が同時に積み上がります。'):
   tr(background+'从展开图的底行开始，整行落稳后再铺上一行。','The inverted background fills one row at a time, starting at the bottom of the flat grid.','展開図の最下段から、明るい背景が一段ずつ積み上がります。');
 return tr(background+'从左下开始分批落稳，逐渐向右铺开。',
   p.invert?'The background fills from the bottom left, spreading to the right in stages.':'Dots settle in clusters from the bottom left, gradually spreading to the right.',
   (p.invert?'明るい背景':'光点')+'が左下から少しずつ右へ広がります。');
}
const defaultsFx=()=>({text:{motion:'still',axis:'strip',sandOrder:'sweep',invert:false},icon:{motion:'bounce',axis:'strip',sandOrder:'sweep',invert:false}});
let fx=defaultsFx(),layouts={text:'diagonal',clock:'diagonal'};
// A fresh icon can pick up a vertical effect. Explicit choices and saved
// icons always take precedence, even when the two effects happen to match.
let followIcon=null;
const followsText=()=>followIcon??['sand','rise'].includes(fx.text.motion);
function updateFollowButton(){
 const b=$('#icon-follow'),linked=followsText(),isIcon=matrix.mode==='icon';
 b.hidden=!!single||current!=='matrix'||!(isIcon||matrix.mode==='text'&&linked);
 b.setAttribute('aria-pressed',String(linked));
 b.querySelector('span').textContent=isIcon?tr('跟随文字动效','Link to text','文字と連動'):tr('图标跟随中','Icons linked','アイコン連動中');
 b.title=linked?tr('取消跟随，恢复图标的独立动效','Unlink to restore the icon’s own motion','連動を解除してアイコン独自の動きに戻す'):tr('让图标跟随文字的动效、方向、落点顺序、反色和速度','Use the text motion, axis, fill order, inversion and speed for icons','テキストの動き、方向、積む順序、反転と速度をアイコンにも適用');
}
$('#icon-follow').onclick=()=>{
 followIcon=!followsText();
 if(matrix.mode==='icon')matrix=modeDraft('icon');
 draftList=null;elapsed=0;draw();
 reFocus($('#icon-follow').hidden?'#motion':'#icon-follow');
};
function editIconEffect(p){
 if(p.mode!=='icon')return;
 if(followsText()){
   // Editing one control keeps the other inherited values without writing
   // back to the text. Explicitly turning the switch off restores the old draft.
   fx.icon={...fx.text};
   rates.icon=rates.text;
 }
 followIcon=false;
 updateFollowButton();
}
const textFaces=localized(()=>({pixel:tr('点阵','Pixel','ドット'),light:tr('细体','Light','細字'),classic:tr('原版','Original','標準')})),textSizes=localized(()=>({small:tr('小','S','小'),medium:tr('中','M','中'),large:tr('大','L','大')}));
const isBand=m=>m==='scroll'||m==='alternate';
const bandDefaults=()=>({direction:'right',angle:0,width:8,gap:0,peak:225,floor:0});
const defaultsLook=()=>({text:{face:'pixel',size:'large'},clock:{face:'clean',size:'large',timezone:Dials.defaultZone},scroll:bandDefaults(),alternate:bandDefaults()});
let look=defaultsLook();
function rememberLook(p){
 if(look[p.mode])for(const key of Object.keys(look[p.mode]))look[p.mode][key]=p[key];
}
const bandDirs=p=>p.angle===90?{left:tr('向上','Up','上'),right:tr('向下','Down','下')}:p.mode==='alternate'?{left:tr('向内汇聚','Inward','内向き'),right:tr('向外展开','Outward','外向き')}:{left:tr('向左','Left','左'),right:tr('向右','Right','右')};
const bandFields=localized(()=>[
 ['angle',tr('倾角','Angle','角度'),0,180,n=>n+'°'],
 ['width',tr('宽度','Width','幅'),1,24,n=>n+tr(' 列',n===1?' col':' cols',' 列')],
 ['gap',tr('间隔','Gap','間隔'),0,48,n=>n?n+tr(' 列',n===1?' col':' cols',' 列'):tr('自动','Auto','自動')],
 ['peak',tr('亮部','High','明部'),1,255,n=>n+' / 255'],
 ['floor',tr('暗部','Low','暗部'),0,254,n=>n+' / 255']
]);
function bandControls(p){
 return ctl(tr('方向','Direction','方向'),choice('travel',bandDirs(p),p.direction))+
   bandFields.map(([key,name,min,max,label])=>slider(key,name,p[key],min,max,1,label)).join('')+
   slider('rate',tr('速度','Speed','速度'),p.rate,25,200,5,v=>rateLabel({rate:v}));
}
function bindBands(p){
 wire('travel',v=>{p.direction=v;rememberLook(p);draw();});
 for(const [key,name,min,max,label] of bandFields){
   bindSlider(key,label,v=>{
     p[key]=v;
     if(key==='angle')all('[data-travel]').forEach(b=>b.textContent=bandDirs(p)[b.dataset.travel]);
     if(p.floor>=p.peak){
       const other=key==='floor'?'peak':'floor',next=key==='floor'?v+1:v-1;
       const field=$('#'+other);field.value=next;field.dispatchEvent(new Event('input'));
     }
     rememberLook(p);
   });
 }
}
// These controls select local illustration frames only. They never enter setting().
const stages=localized(()=>({awake:tr('运行','Active','動作中'),boot:tr('开机','Boot','起動時'),sleep:tr('睡眠','Sleep','スリープ'),shutdown:tr('关机','Power off','終了時')}));
let fwStage='awake',fwIndex=0;
const fwExample=()=>Firmware.stages[fwStage][fwIndex];
function referenceControls(){
 const options=Firmware.stages[fwStage],example=fwExample();
 return ctl(tr('阶段','State','状態'),choice('stage',stages,fwStage))+
   ctl(tr('示意','Demo','見本'),choice('variant',{0:options[0].label+tr(' · 默认',' · Default',' · 既定'),1:options[1].label},fwIndex))+
   '<div class="fw-status"><div class="fw-caption"><b>'+stages[fwStage]+' · '+example.label+'</b><span id="fw-owner"></span></div>'+
   '<p>'+tr('按 asusctl 的动画名称绘制，默认项来自其配置。实机画面无法读回，效果可能不同。',
     'Examples use asusctl animation names and defaults. The actual firmware animation cannot be read back and may differ.',
     'asusctl のアニメーション名と初期設定を参考にした見本です。実機の表示は取得できないため、見本と異なる場合があります。')+'</p>'+
   '<code>'+example.id+'</code></div>';
}
function bindReferences(){
 wire('stage',id=>{fwStage=id;fwIndex=0;elapsed=0;draw();reFocus('[data-stage="'+id+'"]');});
 wire('variant',id=>{fwIndex=+id;elapsed=0;draw();reFocus('[data-variant="'+id+'"]');});
}
function firmwareState(){
 return demo?tr('仅预览 · 未连接设备','Preview only · Disconnected','プレビューのみ · 未接続'):unlocked&&appliedMatrix?.mode==='builtin'?tr('已发送固件接管指令','Firmware control requested','本体に切り替えを要求済み'):tr('尚未应用固件接管','Firmware control not applied','本体への切り替えは未適用');
}
// Only the single-message action reads draft data. The Agent reference uses
// the public catalog even when this dialog was opened from an edited preset.
const guideIcon=(kind)=>{
 const shapes={
   agent:'<path d="M5 16H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/><rect x="7.5" y="7.5" width="14" height="14.5" rx="2.5"/><path d="M11.5 12.5h6m-6 4h4"/>',
   code:'<path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/>',
   done:'<path d="m4 12 5 5L20 6"/>'
 };
 return '<i aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+shapes[kind]+'</svg></i>';
};
const agentLabel=()=>tr('复制全部给 Agent','Copy guide for agent','Agent 用にすべてコピー');
const reference=()=>LiveGuide.agent(device.liveDirectory,resident);
function livePortal(){
 const detail=tr('复制'+(device.liveDirectory?'本机路径、':'')+'接入步骤、全部参数和 7 种示例',
   'Copy '+(device.liveDirectory?'the local path, ':'')+'setup instructions, all parameters and 7 examples',
   (device.liveDirectory?'ローカルパス、':'')+'接続手順、すべてのパラメーターと7種類の例をコピー');
 return '<div class="matrix-actions">'+
   '<button type="button" class="live-link" id="agent-copy" title="'+detail+'">'+
   guideIcon('agent')+guideIcon('done')+'<b aria-live="polite">' + tr('复制给 Agent','Copy for agent','Agent 用にコピー') + '</b></button>'+
   '<button type="button" class="live-link" id="examples" aria-haspopup="dialog" title="'+tr('查看推送格式，单独复制 JSON','View the message format and copy a single JSON example','送信形式を確認し、JSON を個別にコピー')+'">'+
   guideIcon('code')+'<b>' + tr('接口示例','API examples','API の例') + '</b></button></div>'+
   '<span id="live-label"></span>';
}
function copyFallback(text,agent){
 // Failed clipboard permissions must still leave the entire intended payload
 // selected, including when the caller is inside a modal focus trap.
 const inside=modal.open;
 if(!inside)show(tr('复制接口说明','Copy API guide','API ガイドをコピー'),'<div class="manual-copy"></div>');
 const box=inside?$('#guide-manual'):$('.manual-copy');
 if(!box)return;
 box.hidden=false;
 const help=tr('未能自动复制，请按 Ctrl+C 复制已选中的'+(agent?'完整接口说明':'这条 JSON')+'。',
   'Press Ctrl+C to copy the selected '+(agent?'API guide.':'JSON.'),
   'Ctrl+C で選択した'+(agent?' API ガイド':' JSON')+'をコピーしてください。');
 box.innerHTML='<label for="copy-text">'+help+'</label><textarea id="copy-text" readonly spellcheck="false"></textarea>';
 const area=$('#copy-text');
 area.value=text;area.focus();area.select();area.scrollIntoView({block:'nearest'});
}
const copiedTimers=new WeakMap();
async function copyGuide(button,text,agent){
 const label=button.querySelector('b')||button;
 button.dataset.label??=label.textContent;
 const manual=$('#guide-manual');
 if(manual)manual.hidden=true;
 let done=false;
 try{
   if(navigator.clipboard?.writeText){
     await navigator.clipboard.writeText(text);
     done=true;
   }
 }catch{}
 if(!button.isConnected)return;
 if(!done){
   const temp=document.createElement('textarea');
   temp.readOnly=true;temp.value=text;temp.className='copy-source';
   (modal.open?modal:document.body).append(temp);
   try{
     temp.focus({preventScroll:true});temp.select();
     done=document.execCommand?.('copy')===true;
   }catch{}
   finally{temp.remove();button.focus({preventScroll:true});}
 }
 if(!done){copyFallback(text,agent);return;}
 clearTimeout(copiedTimers.get(button));
 button.classList.add('copied');
 label.textContent=agent?tr('已复制','Copied','コピー済み'):tr('已复制 JSON','JSON copied','JSON をコピーしました');
 copiedTimers.set(button,setTimeout(()=>{
   label.textContent=button.dataset.label;button.classList.remove('copied');
 },2400));
}
function apiGuide(draft=null){
 const {keys:types,catalog,shared}=LiveGuide;
 const choices=types.map(k=>'<button type="button" data-guide="'+k+'" aria-controls="guide-panel">'+
   modeIcon(k==='levels'?'live':k)+'<span>'+catalog[k].title+'</span></button>').join('');
 const html='<div class="guide"><div id="guide-mode" role="group" aria-label="'+tr('推送内容','Message type','送信内容')+'">'+choices+'</div>'+
   '<div id="guide-panel"><div class="guide-caption"><code id="guide-id"></code><span id="guide-summary"></span></div>'+
   '<textarea id="guide-json" aria-label="'+tr('单条推送 JSON','JSON message','送信する JSON')+'" spellcheck="false" readonly></textarea>'+
   '<details id="guide-more"><summary>'+tr('参数说明与调用方法','Parameters and usage','パラメーターと使い方')+'</summary><p id="guide-doc"></p><p>'+shared+'</p>'+
   '<p>'+tr('在程序目录运行 <code>python3 live.py check</code>，粘贴这条 JSON 并回车即可校验。启用实时接口后，用 <code>python3 live.py send</code> 发送同一条 JSON。',
     'Run <code>python3 live.py check</code> in the app directory. Paste this JSON and press Enter to validate it. Enable Live input, then use <code>python3 live.py send</code> to send the same JSON.',
     'アプリのディレクトリで <code>python3 live.py check</code> を実行し、この JSON を貼り付けて Enter キーを押すと検証できます。「ライブ入力」を有効にし、<code>python3 live.py send</code> で同じ JSON を送信してください。')+'</p></details></div>'+
   '<div id="guide-manual" class="manual-copy" hidden></div></div>';
 show(draft?tr('导出当前设置','Export settings','設定を書き出す','匯出目前設定'):tr('接口示例','Live examples','送信例','介面範例'),html,[
   [tr('复制 JSON','Copy JSON','JSON をコピー'),e=>copyGuide(e.currentTarget,$('#guide-json').value,false)],
   [agentLabel(),e=>copyGuide(e.currentTarget,reference(),true),true]
 ],'guide');
 const jsonButton=$('#dialog-actions .secondary'),allButton=$('#dialog-actions .primary');
 allButton.id='guide-agent';
 jsonButton.id='guide-single';
 for(const b of [jsonButton,allButton])b.setAttribute('aria-live','polite');
 allButton.title=tr('复制接入步骤、所有参数和七种示例，不含草稿','Copy setup instructions, all parameters and 7 examples. Drafts are excluded.','接続手順、全パラメーターと7種類の例をコピーします。下書きは含みません。');
 jsonButton.title=tr('只复制上面这一条消息','Copy only the message above','上のメッセージだけをコピー');
 const info=document.createElement('small');
 info.className='guide-hint';info.textContent=tr('完整说明含 7 种示例，不含草稿','7 examples included. No drafts.','7種類の例を含みます。下書きは含みません。');
 actions.prepend(info);
 function select(k){
   const item=catalog[k],local=draft?.mode===k;
   for(const b of all('#guide-mode button'))b.setAttribute('aria-pressed',eq(b.dataset.guide,k));
   $('#guide-id').textContent=k;
   $('#guide-summary').textContent=local?tr('当前设置 · ','Current settings · ','現在の設定 · ')+item.title:item.summary;
   $('#guide-doc').textContent=item.doc;
   const area=$('#guide-json');
   area.value=JSON.stringify(local?draft:item.sample,null,1).replace(/\n */g," ");area.scrollTop=0;
   $('#guide-manual').hidden=true;
   clearTimeout(copiedTimers.get(jsonButton));
   jsonButton.classList.remove('copied');jsonButton.textContent=tr('复制 JSON','Copy JSON','JSON をコピー');
 }
 for(const b of all('#guide-mode button'))b.onclick=()=>select(b.dataset.guide);
 select(draft?.mode||'text');
}

function loadItem(p){
 if(schedules[p.mode])schedules[p.mode]=p.timing?{...p.timing}:MatrixTiming.defaults();
 const defaults=defaultsLook();
 if(defaults[p.mode])look[p.mode]=defaults[p.mode];
 if(p.mode==='clock')lastManualZone=p.timezone&&p.timezone!=='local'?p.timezone:Dials.defaultZone;
 if(p.mode==='builtin'){fwStage='awake';fwIndex=0;}
 if(p.mode==='text'&&!p.face)look.text.face='classic';
 const item={...matrixDefault(),...look[p.mode],...p};
 rememberLook(item);
 if(p.mode==='text')autoText=false;
 if(p.mode in layouts)layouts[p.mode]=p.layout;
 if(p.mode in rates)item.rate=rates[p.mode]=p.rate??40;
 if(p.mode in fx){
   const fallback=p.mode==='icon'?'arrows':p.rate?'scroll':'still';
   item.motion=p.motion||fallback;
   if(item.motion==='still')item.rate=rates[p.mode]=0;
   fx[p.mode]={motion:item.motion,axis:item.axis,sandOrder:item.sandOrder,invert:item.invert};
 }
 // These fields are unique to one editor. Keep the others when combining presets.
 for(const key of ['text','lines','seconds','icon','pixels'])if(key in p)matrix[key]=p[key];
}
function loadPanel(p){
 leaveList();snapshot=null;
 if(p.mode==='off'&&contentModes.includes(matrix.mode))lastContent=matrix.mode;
 matrix.brightness=p.brightness;
 if(p.mode==='playlist')enterList(p);
 else{
   loadItem(p);
   if(p.mode==='icon')followIcon=false;
   matrix=modeDraft(p.mode);
 }
 draftList=null;
}
function effectsRow(p){
 const options=Object.keys(movement).filter(k=>k!=='arrows'||p.mode==='icon').map(k=>
   '<option value="'+k+'" '+(p.motion===k?'selected':'')+'>'+movementName({...p,motion:k})+'</option>').join('');
 const axis=hasMotionAxis(p)?'<div id="motion-axis" role="group" aria-label="'+tr('动效方向','Motion axis','移動方向')+'" title="'+tr('选择光点沿斜带或按背盖竖直移动','Move dots along the diagonal strip or vertically on the lid','斜めの帯に沿って移動するか、天板の上下方向に移動するかを選択')+'">'+choice('axis',motionAxes,p.axis)+'</div>':'';
 return ctl(tr('动效','Motion','動き'),'<div class="fx-row'+(axis?' with-axis':'')+'"><div class="motion-choice"><select id="motion" aria-label="'+tr('动效','Motion','動き')+'">'+options+'</select></div>'+axis+'<button id="invert" aria-pressed="'+p.invert+'" title="'+tr('交换点阵的亮暗区域','Swap light and dark pixels','点灯と消灯を入れ替え')+'"><i></i>'+tr('反色','Invert','反転')+'</button></div>')+
   (hasSand(p)?ctl(tr('落点顺序','Fill order','積む順序'),choice('pour',sandChoices(p),p.sandOrder)):'');
}
function setEffect(p,motion){
 editIconEffect(p);
 if(p.mode==='text')autoText=false;
 p.motion=motion;
 p.rate=rates[p.mode]=motion==='still'?0:p.rate||100;
 fx[p.mode]={motion,axis:p.axis,sandOrder:p.sandOrder,invert:p.invert};
 elapsed=0;draw();reFocus('#motion');
}
// Store zone IDs, never today's UTC offset. Two cities with the same current
// offset can follow different daylight-saving rules later in the year.
const zoneCities={
 'Asia/Shanghai':['北京时间','Beijing time','北京時間','Beijing 上海 Shanghai'],
 'Asia/Tokyo':['东京','Tokyo','東京'], 'Asia/Hong_Kong':['香港','Hong Kong','香港'],
 'Asia/Taipei':['台北','Taipei','台北'], 'Asia/Singapore':['新加坡','Singapore','シンガポール'],
 'Asia/Seoul':['首尔','Seoul','ソウル'], 'America/Puerto_Rico':['波多黎各','Puerto Rico','プエルトリコ','San Juan 圣胡安'],
 'America/New_York':['纽约','New York','ニューヨーク'], 'America/Los_Angeles':['洛杉矶','Los Angeles','ロサンゼルス'],
 'America/Chicago':['芝加哥','Chicago','シカゴ'], 'America/Denver':['丹佛','Denver','デンバー'],
 'America/Toronto':['多伦多','Toronto','トロント'], 'America/Vancouver':['温哥华','Vancouver','バンクーバー'],
 'America/Sao_Paulo':['圣保罗','São Paulo','サンパウロ'], 'Europe/London':['伦敦','London','ロンドン'],
 'Europe/Paris':['巴黎','Paris','パリ'], 'Europe/Berlin':['柏林','Berlin','ベルリン'],
 'Europe/Madrid':['马德里','Madrid','マドリード'], 'Europe/Rome':['罗马','Rome','ローマ'],
 'Europe/Moscow':['莫斯科','Moscow','モスクワ'], 'Asia/Dubai':['迪拜','Dubai','ドバイ'],
 'Asia/Kolkata':['加尔各答','Kolkata','コルカタ','Asia/Calcutta 印度 India'],
 'Asia/Kathmandu':['加德满都','Kathmandu','カトマンズ','Asia/Katmandu 尼泊尔 Nepal'],
 'Asia/Bangkok':['曼谷','Bangkok','バンコク'], 'Asia/Kuala_Lumpur':['吉隆坡','Kuala Lumpur','クアラルンプール'],
 'Australia/Sydney':['悉尼','Sydney','シドニー'], 'Pacific/Auckland':['奥克兰','Auckland','オークランド'],
 'UTC':['协调世界时','Universal time','協定世界時','GMT']
};
let localZoneName='';
const systemZone=()=>localZoneName||new Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
function zoneTitle(zone=Dials.defaultZone){
 if(zone==='local')return zoneTitle(systemZone());
 return zoneCities[zone]?tr(...zoneCities[zone].slice(0,3)):zone.split('/').pop().replaceAll('_',' ');
}
let lastManualZone=Dials.defaultZone,zoneMinute=-1;
function refreshZone(){
 const id=matrix.timezone||Dials.defaultZone;
 $('#zone-choose span').textContent=zoneTitle(id);
 $('#zone-choose').title=id==='local'?systemZone():id;
 $('#zone-offset').textContent=Dials.offset(id);
 zoneMinute=Math.floor(Date.now()/60000);
}
function setClockZone(id,focus){
 if(matrix.mode!=='clock')return;
 if(id!=='local')lastManualZone=id;
 matrix.timezone=id;
 rememberLook(matrix);
 draftList=null;draw();reFocus(focus);
}
$('#local-zone').onclick=()=>setClockZone(matrix.timezone==='local'?lastManualZone:'local','#local-zone');
function openTimeZones(selected=matrix.timezone||Dials.defaultZone,choose=id=>setClockZone(id,'#zone-choose')){
 const local=systemZone();
 const title=tr('选择时区','Select time zone','タイムゾーンを選択');
 const search=tr('搜索城市或时区','Search city or time zone','都市やタイムゾーンを検索');
 const zones=Intl.supportedValuesOf?.('timeZone')||[];
 const alias={'Asia/Calcutta':'Asia/Kolkata','Asia/Katmandu':'Asia/Kathmandu'};
 const choices=new Set(['local',selected,Dials.defaultZone,local,'UTC',...Object.keys(zoneCities),...zones.map(z=>alias[z]||z)]);
 const label=id=>id==='local'?tr('跟随电脑时区','System time zone','PCの時間帯'):zoneTitle(id);
 const norm=s=>s.toLowerCase().replace(/[ _/]/g,'');
 const rows=[...choices].map(id=>({id,title:label(id),key:norm([id,label(id),...(zoneCities[id]||[])].join(' '))}));
 const clear=tr('清空搜索','Clear search','検索をクリア','清除搜尋');
 show(title,'<div class="zone-search">'+icon('search')+'<input id="zone-filter" type="text" autocomplete="off" spellcheck="false" aria-label="'+search+'" placeholder="'+search+'">'+
   '<button type="button" class="icon-btn" id="zone-clear" aria-label="'+clear+'" title="'+clear+'" hidden>'+icon('x')+'</button></div>'+
   '<div id="zone-options" role="group" aria-label="'+title+'"></div>',[],'zones');
 const field=$('#zone-filter'),box=$('#zone-options');
 function renderZones(){
   $('#zone-clear').hidden=!field.value;
   const query=norm(field.value.trim());
   const filtered=rows.filter(row=>row.key.includes(query));
   box.innerHTML=filtered.map(({id,title})=>'<button type="button" data-tz="'+fmt(id)+'" aria-pressed="'+(selected===id)+'"><span>'+fmt(title)+'</span><small>'+fmt(id==='local'?local:id)+'</small>'+icon('check')+'</button>').join('')||
     '<p class="meta">'+tr('未找到时区，请尝试英文城市名。','No match. Try a city name in English.','見つかりません。英語の都市名でお試しください。')+'</p>';
   box.scrollTop=0;
 }
 field.oninput=renderZones;
 $('#zone-clear').onclick=()=>{field.value='';renderZones();field.focus();};
 box.onclick=e=>{
   const button=e.target.closest('[data-tz]');
   if(button){close();choose(button.dataset.tz);}
 };
 field.onkeydown=e=>{
   if(e.isComposing)return;
   if(e.key==='ArrowDown'){e.preventDefault();box.querySelector('button')?.focus();}
   // An empty Enter should not silently replace a fixed city by "System".
   else if(e.key==='Enter'&&field.value.trim())box.querySelector('button')?.click();
   else if(e.key==='Escape'&&field.value){e.preventDefault();$('#zone-clear').click();}
 };
 box.onkeydown=e=>{
   if(!['ArrowUp','ArrowDown'].includes(e.key))return;
   e.preventDefault();
   (e.key==='ArrowDown'?e.target.nextElementSibling:e.target.previousElementSibling||field)?.focus();
 };
 renderZones();field.focus();
}
function clockControls(p,timing){
 const target=tr('选择时区','Select time zone','タイムゾーンを選択');
 return '<div class="clock-zone"><button id="zone-choose" aria-haspopup="dialog" aria-label="'+target+'">'+icon('globe')+'<span></span>'+icon('down')+'</button><small id="zone-offset"></small><time id="clock-now">'+Dials.time(p.timezone)+'</time></div>'+timing+
    ctl(tr('格式','Format','形式'),choice('seconds',{no:tr('时 · 分','HH · MM','時 · 分'),yes:tr('时 · 分 · 秒','HH · MM · SS','時 · 分 · 秒')},p.seconds?'yes':'no'))+
    ctl(tr('排版','Layout','配置'),choice('layout',{diagonal:tr('斜排','Diagonal','斜め'),horizontal:tr('横排','Horizontal','横')},p.layout))+
    ctl(tr('字体','Font','フォント'),choice('face',faces,p.face))+ctl(tr('字号','Size','サイズ'),choice('size',sizes,p.size));
}

// Tags suggest a name, an icon and a tray shortcut. They never change the lighting.
const scenesForNames={
 home:['日常','Daily','普段','日常'], code:['编程','Coding','開発','寫程式'],
 work:['工作','Work','仕事','工作'], meeting:['会议','Meeting','会議','會議'],
 book:['阅读','Reading','読書','閱讀'], game:['游戏','Gaming','ゲーム','遊戲'],
 video:['影音','Media','音楽','影音'], focus:['专注','Focus','集中','專注'],
 moon:['夜间','Night','夜間','夜間'], coffee:['休息','Break','休憩','休息']
};
const symbols=Object.keys(scenesForNames);
const tagFor=name=>symbols.find(key=>scenesForNames[key].some(v=>v.toLowerCase()===name.trim().toLowerCase()));
const presetSymbol=row=>symbols.includes(row?.icon)?row.icon:tagFor(row?.name||'')||'home';
const tagName=key=>tr(...scenesForNames[key]);
function colorStrip(cfg){
 const colors=z=>{
   if(z.mode==='off')return ['#474952'];
   if(useColor(z.mode)||z.palette==='mono')return [z.color];
   return Scenes.palettes[z.palette]||[z.color];
 };
 const p=cfg.aura||cfg;
 const asSceneForBar=p.target==='parts'?p.zones:p.target==='matrix'?null:asScene(p);
 const stops=p.target==='matrix'?[p.mode==='off'?['#474952']:['#596171','#f8fbff','#8a94a6']]:
   keys.filter(k=>asSceneForBar[k]).map(k=>colors(asSceneForBar[k]));
 function fade(list){
   const palette=list.filter(c=>/^#[0-9a-f]{6}$/i.test(c));
   return palette.length>1?'linear-gradient(90deg,'+palette.join(',')+')':palette[0]||'#474952';
 }
 return '<span class="preset-colors" aria-hidden="true">'+stops.map(list=>'<i style="background:'+fade(list)+'"></i>').join('')+'</span>';
}
// Presets loaded from disk and effects recovered at login can have different
// property order. Compare the values, including the order of playlist items.
function sameSetting(a,b){
 if(a===b)return true;
 if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
 const fields=Object.keys(a);
 return fields.length===Object.keys(b).length&&fields.every(k=>Object.hasOwn(b,k)&&sameSetting(a[k],b[k]));
}
let dailyEffects={}, preferredPreset=null;
function activeRecord(){
 if(!unlocked||lastError)return;
 const matches=row=>{
   const cfg=row.config;
   const match=k=>(k!=='matrix'||!live.active||!!deviceSlide)&&sameSetting(cfg[k]||cfg,dailyEffects[k]);
   if(cfg.target==='parts'){
     if(!dailyEffects.aura||cfg.matrix&&!match('matrix'))return false;
     const base=asScene(dailyEffects.aura);
     return Object.keys(cfg.zones).every(k=>sameSetting(cfg.zones[k],base[k]));
   }
   return cfg.target==='combo'?match('aura')&&match('matrix'):match(cfg.target);
 };
 const found=presets.filter(matches);
 return found.find(p=>p.id===preferredPreset)||found.find(p=>p.config.target==='combo')||found[0];
}
function showCurrent(){
 const now=$('#playing-now'),row=activeRecord();
 const streams=Object.values(running).map(id=>id==='playlist'&&deviceSlide?tr('轮播 · ','Playlist · ','プレイリスト · ')+modes[deviceSlide.mode]:modes[id]).filter(Boolean);
 const detail=streams.length?tr('播放中 · ','Playing · ','再生中 · ')+streams.join(' + '):'';
 const label=dark?tr('已临时熄灯','Lights paused','一時消灯中','已暫時熄燈'):row?.name||detail;
 const dirty=!!row&&['aura','matrix'].some(page=>cleanDraft[page]!==undefined&&
   (page==='aura'&&$('#hex.invalid')||JSON.stringify(setting(page))!==cleanDraft[page]));
 const symbol=dark?'dark':row?presetSymbol(row):'';
 now.hidden=!label;
 now.classList.toggle('dirty',dirty);
 now.classList.toggle('named',!!symbol);
 now.title=[label,dirty?pendingText():'',row?detail:''].filter(Boolean).join(' · ');
 if(now.dataset.label!==label||now.dataset.symbol!==symbol){
   now.dataset.label=label;now.dataset.symbol=symbol;
   now.innerHTML=(symbol?icon(symbol):'')+'<span>'+fmt(label)+'</span>';
 }
}
const scopeLabel=target=>target==='combo'?tr('RGB + 点阵','RGB + Matrix','RGB + マトリクス','RGB + 點陣'):
 target==='aura'?tr('仅 RGB','RGB only','RGB のみ','僅 RGB'):tr('仅点阵','Matrix only','マトリクスのみ','僅點陣');
const containsLive=p=>p.mode==='live'||p.mode==='levels'||!!p.items?.some(containsLive);
const combo=()=>({target:'combo',aura:setting('aura'),matrix:setting('matrix')});
const joinIssue=()=>inputIssue('matrix')||(containsLive(setting('matrix'))?
 tr('实时接口只能单独应用。','Live input must be applied separately.','ライブ入力は単独で適用してください。','即時介面只能單獨套用。'):'');
const both=()=>wholePreview&&!joinIssue()&&!native?.browser;
function loadConfig(p){
 wholePreview=p.target==='combo';
 partPreview=p.target==='parts'?partsOf(p):null;
 if(partPreview){
   if(p.matrix){previewTracksDevice=false;loadPanel(p.matrix);}
   const now=rgbNow();
   for(const k of keys)if(p.zones[k]){
     aura[k]=copy(p.zones[k]);draftAt[k]=now;
   }
   hardware=0;
   zone=focus=partPreview[0];
   selectPage(p.matrix?current:'aura');
   return;
 }
 if(wholePreview||p.target==='matrix')previewTracksDevice=false;
 if(wholePreview){loadPanel(p.matrix);p=p.aura;}
 if(p.target==='matrix'){
   loadPanel(p);
   selectPage('matrix');
 }else{
   aura=asScene(p);resetDraft();
   hardware=p.target==='aura'&&!['scene','turbo'].includes(p.mode)?p.speed:0;
   zone=synced(aura)?'all':'keyboard';focus='keyboard';selectPage(wholePreview?current:'aura');
 }
}
function changeZone(patch){
 const prev=z(), updated={...prev,...patch};
 const now=rgbNow();
 // Keep the phase of the edited effect. A speed change in one zone
 // must never fast-forward the other two, or the matrix preview.
 const seconds=updated.mode===prev.mode?rgbSeconds(focus,now)*prev.rate/updated.rate:0;
 for(const k of keys)if(k===zone||zone==='all'){
   draftAt[k]=now-seconds*1000;
   aura[k]={...updated};
 }
 if(!firmware())hardware=0;
}
const available=()=>device[current==='matrix'?'matrix':'aura'];
let authError='',statusError='',rechecking=false;
function deviceProblem(){
 if(demo)return '';
 if(statusError)return statusError;
 if(!available())return current==='aura'?tr('未检测到 RGB 灯光控制器。','RGB controller not detected.','RGB コントローラーが見つかりません。'):tr('未检测到 AniMe 点阵控制器。','AniMe Matrix controller not detected.','AniMe マトリクスのコントローラーが見つかりません。');
 if(current==='aura'){
   if(![0,1,2,3].includes(device.brightness))return tr('读不到键盘背光亮度，暂时无法应用 RGB 灯效。','Cannot apply RGB lighting until the keyboard brightness is available.','キーボードの明るさを取得できないため、RGB ライティングを適用できません。');
   if(unlocked&&device.brightnessWritable===false)return tr('本次未取得背光写入权限。请保存预设后重开控制中心。','No permission to adjust the backlight. Save a preset and reopen the app.','バックライトの変更権限がありません。プリセットを保存してアプリを開き直してください。');
 }
 return '';
}
const canApply=()=>!deviceProblem();
const textInvalid=s=>!s.trim()||s.split('\n').length>2||Array.from(s).length>60||/[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]/u.test(s);
function inputIssue(page=current){
 if($('#hex.invalid'))return tr('请输入六位十六进制颜色，例如 #00BDF7。','Enter a six-digit hex color, such as #00BDF7.','#00BDF7 のように、色を6桁の16進数で入力してください。');
 if(page!=='matrix')return '';
 if(single)return list.problem(textInvalid);
 return matrix.mode==='text'&&textInvalid(matrix.text)?tr('请输入 1 至 60 个字符，最多换行一次。','Enter 1–60 characters with up to one line break.','1～60文字で入力してください。改行は1回までです。'):'';
}
const invalid=()=>!!inputIssue();
const reFocus=selector=>$(selector)?.focus({preventScroll:true});
const hint=(s,error=false)=>{
 clearTimeout(noticeTimer);
 const n=$('#notice');
 n.textContent=s;
 n.classList.toggle('error',error); n.hidden=false;
 noticeTimer=setTimeout(()=>n.hidden=true, error?5400:3000);
};
window.rogNotice=hint;
window.rogResult=(id,result)=>{if(pending[id]){pending[id](result);delete pending[id];}};
const api=(op,data={})=>{
 if(native&&!((['list','save','remove','pin'].includes(op))&&demo)){
   return new Promise(resolve=>{
     const id=++seq;
     const fileAction=op.startsWith('backup_')||op==='icon_pick'||op==='icon_reset';
     const timer=setTimeout(()=>{delete pending[id];resolve({ok:false,error:tr('控制中心响应超时，请重试。','The app timed out. Try again.','応答がありません。もう一度お試しください。')});},fileAction?2147483647:['unlock','connect','remember','forget'].includes(op)?170000:['apply','apply_combo','apply_parts','toggle_dark'].includes(op)?24000:10000);
     pending[id]=r=>{clearTimeout(timer);resolve(translateReply(r));};
     native.postMessage(JSON.stringify({id,op,...data}));
   });
 }
 const rec=copy(presets);
 if(op==='save'){
   if(rec.some(x=>x.id!==data.key&&x.name.toLowerCase()===data.name.toLowerCase()))return Promise.resolve({ok:false,error:tr('此名称已存在，请换一个名称。','That name is taken. Choose another.','同じ名前がすでにあります。別の名前を入力してください。')});
   const item={id:data.key||String(++seq),name:data.name,icon:data.icon,config:copy(data.config),pinned:!!data.pinned};
   if(data.key)rec[rec.findIndex(x=>x.id===data.key)]=item;
   else rec.unshift(item);
 }
 return Promise.resolve({ok:true,device,preview:true,presets:op==='remove'?rec.filter(x=>x.id!==data.key):rec});
};
function access(r){
 if(typeof r.dark==='boolean')dark=r.dark;
 if(typeof r.canDark==='boolean')canDark=r.canDark;
 if(typeof r.resident==='boolean')resident=r.resident;
 if(r.running){
   clearTimeout(pollTimer);pollTimer=0;
   deviceSlide=r.running.matrix==='playlist'?r.playlist:null;
   if(deviceSlide)slideAt=performance.now()-deviceSlide.elapsed*1000;
 }
 if(Number.isFinite(r.matrixElapsed))matrixAt=performance.now()-r.matrixElapsed*1000;
 else if('matrixElapsed' in r)matrixAt=null;
 if(Number.isFinite(r.auraElapsed)&&playing){
   const observed=sceneStart(r);
   if(Math.abs(observed-appliedAt)>45)appliedAt=observed;
 }
 if(r.live){
   if(r.live.updates!==live.updates||r.live.active!==live.active)liveAt=performance.now();
   live=r.live;
   if(live.active&&live.frame&&!deviceSlide)appliedMatrix=live.frame;
   busText();
 }
 if(r.device){device=r.device;statusError='';}
 if(typeof r.unlocked==='boolean')unlocked=r.unlocked;
 if(unlocked)authError='';
 else if(r.unlocked===false&&r.error)authError=r.error;
 if(r.running)running=r.running;
 if(r.errors){
   const msg=Object.values(r.errors)[0]||'';
   if(msg&&msg!==lastError)hint(msg,true);
   lastError=msg;
 }
 if(r.activeEffects)dailyEffects=r.activeEffects;
 if('preferredPreset' in r)preferredPreset=r.preferredPreset;
 if(!unlocked)dailyEffects={};
 const el=$('#unlock');
 el.hidden=demo;
 $('#settings-access').hidden=demo||!device.remembered;
 const desktop=!!native&&!native.browser&&resident&&!demo;
 $('#settings-icon').hidden=!desktop;
 $('#settings-backup').hidden=!desktop;
 el.disabled=(unlocked&&!device.remembered)||opening||busy;
 el.classList.toggle('previewing',!device.autoAccess&&!unlocked&&!opening);
 el.classList.toggle('ready',unlocked);
 const stateLabel=el.querySelector('span');
 if(opening)stateLabel.textContent=device.autoAccess?tr('连接中…','Connecting…','接続中…'):tr('正在认证…','Authorizing…','認証中…');
 else if(unlocked)stateLabel.textContent=device.autoAccess?tr('免密已连接','Connected','接続済み'):tr('本次已解锁','Unlocked','解除済み');
 else if(device.remembered)stateLabel.textContent=tr('管理授权','Manage access','権限管理','管理授權');
 else stateLabel.textContent=device.autoAccess?tr('连接设备','Connect','接続'):tr('预览中','Preview','プレビュー');
 const release=resident?tr('从托盘退出控制中心后释放设备','Quit from the tray to disconnect.','トレイから終了すると接続が解除されます。'):
   tr('关闭最后一个控制页后释放设备','Close the last control window to disconnect.','すべての操作画面を閉じると接続が解除されます。');
 el.title=device.remembered?tr('管理本账户的灯控授权','Manage lighting access','ライト制御の権限を管理'):device.autoAccess?tr('当前账户可免密连接，'+release,'Password-free access is enabled for this account. '+release,'このアカウントではパスワードなしで接続できます。'+release):unlocked?release:tr('预览和保存预设无需授权','Preview and save presets without authorizing','プレビューとプリセット保存に認証は不要です');
 showCurrent();
 schedulePoll();
}
async function unlock(){
 if(demo||opening||busy||unlocked)return;
 opening=true;access({});setFooter();
 const r=await api('unlock');
 opening=false;
 if(!r.ok)authError=r.error||tr('设备未解锁。','Device locked.','デバイスはロックされています。');
 access(r);setFooter();
 if(!r.ok)hint(authError,true);
 else showRestored(r);
}
$('#unlock').onclick=()=>{
 if(device.remembered)return manageGrant();
 if(device.autoAccess)return unlock();
 deviceInfo();
};
// A tray action changes the baseline, not the user's work in progress.
// Only reload a page if it still matches the last clean editor snapshot.
function markClean(page){cleanDraft[page]=JSON.stringify(setting(page));}
function followTray(r){
 const effects=r.activeEffects;
 const clean=page=>cleanDraft[page]===JSON.stringify(setting(page));
 const rgbClean=clean('aura')&&!$('#hex.invalid'),matrixClean=clean('matrix');
 const keepPair=(wholePreview||partPreview)&&(!rgbClean||!matrixClean);
 const followRGB=!keepPair&&rgbClean,followMatrix=!keepPair&&matrixClean;
 rememberRGB(effects.aura,r,true);
 appliedMatrix=live.active&&!deviceSlide?live.frame:effects.matrix?copy(effects.matrix):null;
 if(applied&&followRGB){
   aura=copy(applied);hardware=appliedHardware;resetDraft(appliedAt);
   if(zone==='all'&&!synced(aura))zone=focus='keyboard';
   markClean('aura');
 }
 if(effects.matrix&&followMatrix){
   loadPanel(effects.matrix);previewTracksDevice=true;markClean('matrix');
 }
 if(followRGB&&followMatrix){loadedPreset=null;wholePreview=false;partPreview=null;}
 if(powerVisible())powerPage.update();
 else if((current==='aura'?followRGB:followMatrix))draw();
}
async function refresh(){
 const r=await api('status');
 if(r.ok){
   demo=!!r.preview;access(r);
   // Keep the baseline from the tray separate from unsent editor changes.
   if(window.rogReady&&r.activeEffects&&revision!==null&&r.revision!==undefined&&revision!==r.revision){
     followTray(r);
   }else if(window.rogReady&&r.activeEffects){
     const effects=r.activeEffects;
     rememberRGB(effects.aura,r,true);
     if(effects.matrix&&(!live.active||deviceSlide))appliedMatrix=copy(effects.matrix);
     repaint();setPlay();
   }
   if(Number.isInteger(r.revision))revision=r.revision;
 }
 else{statusError=r.error||tr('获取设备状态失败。','Could not read device status.','デバイスの状態を取得できません。');hint(statusError,true);}
 updateDeviceLabel();
 return r;
}
function hostNotice(){
 if(!device.hostIssue)return '';
 return device.hostIssue==='unknown'
   ?tr('无法确认机型，仅开放预览。','Model unverified. Preview only.','機種を確認できないためプレビューのみ利用できます。','無法確認機型，僅開放預覽。')
   :tr('当前机型暂未适配，仅开放预览。','This model is not supported. Preview only.','未対応の機種です。プレビューのみ利用できます。','目前機型尚未支援，僅開放預覽。');
}
function updateDeviceLabel(){
 $('#device strong').textContent=device.hostIssue?tr('预览机型 · G835LW','Demo · G835LW','プレビュー機種 · G835LW','預覽機型 · G835LW'):'ROG Strix SCAR 18';
 $('#model').textContent=demo?tr('仅预览','Preview only','プレビューのみ'):'G835LW';
 $('#light').className=demo?'':device.aura&&device.matrix?'ok':device.aura||device.matrix?'partial':'';
 $('#device').title=hostNotice()||(demo?tr('仅预览 · 查看详情','Preview only · Device details','プレビューのみ · デバイスの詳細'):tr('查看设备详情','Device details','デバイスの詳細'));
}
function setCount(){const e=$('.count');e.hidden=!presets.length;e.textContent=presets.length;}
const pendingText=()=>tr('待应用','Pending','未適用','待套用');
const brightnessChanged=()=>!!applied&&applied.brightness!==aura.brightness;
function rgbChanges(){
 if(!applied)return [];
 const changes=keys.filter(k=>!matchesZone(k,applied));
 if(brightnessChanged())changes.push('brightness');
 if(!changes.length&&moving(aura)&&!!(hardware&&firmware())!==!!appliedHardware)changes.push('playback');
 return changes;
}
function changeText(changes){
 return changes.map(k=>names[k]||(k==='brightness'?tr('整体亮度','Brightness','全体の明るさ','整體亮度'):
   tr('播放方式','Playback','再生方法','播放方式'))).join(tr('、',', ','、','、'));
}
function markDraft(changes){
 const undo=$('#revert-rgb');
 undo.hidden=!changes.length;
 if(changes.length){
   undo.textContent=tr('撤销更改','Discard edits','変更を取り消す','捨棄變更');
   undo.disabled=busy||opening||rechecking;
 }
 $('#brightness').toggleAttribute('data-pending',changes.includes('brightness'));
 if(current!=='aura'||!$('#zones .zone'))return;
 for(const k of keys){
   const button=$('#zones [data-zone='+k+']'),changed=changes.includes(k);
   button.toggleAttribute('data-pending',changed);
   button.setAttribute('aria-label',names[k]+' · '+modes[aura[k].mode]+(changed?' · '+pendingText():''));
 }
}
$('#revert-rgb').onclick=()=>{
 if(current!=='aura'||!applied||busy||opening||rechecking)return;
 aura=copy(applied);hardware=appliedHardware;resetDraft(appliedAt);
 draw();reFocus('[data-zone='+zone+']');
};
function explain(changes=[]){
 if(current==='aura'){
   if(!demo&&device.legacyStrip&&aura.bar.mode==='stars')return tr('当前灯控为 0.8 版，星空按原节奏播放。升级灯控后，八段灯光会错开亮起。','Controller 0.8 uses the original star timing. Update it to stagger the eight segments.','コントローラー 0.8 では星空が従来の周期で点灯します。更新すると8区画が順に光ります。');
   if(zone==='all'&&!synced(aura))return tr('三个区域当前不同。调整模式或参数后，将统一为所选效果。','The zones have different effects. Changing any setting will sync all three.','エリアごとに異なる効果が設定されています。モードや設定を変更すると3エリアが同期します。');
   if(!applied&&!demo)return tr('当前灯效未知。应用将覆盖三个 RGB 区域。','Current lighting unknown. Applying replaces all three RGB zones.','現在の設定は不明です。適用時に全3エリアを上書きします。','目前燈效未知。套用會覆寫三個 RGB 區域。');
   if(changes.length)return pendingText()+' · '+changeText(changes);
   const area=zone==='all'?tr('全部灯区','All zones','全エリア','全部燈區'):names[zone];
   return area+' · '+modes[z().mode]+(hardware&&firmware()?tr(' · 设备播放',' · On device',' · 本体再生',' · 裝置播放'):'');
 }
 if(single){
   if(list.items.some(p=>p.mode==='live'))return tr('仅在轮到实时接口时接收消息，登录恢复会跳过该项。','Live input is active only during its slot and is skipped at login.','ライブ入力は再生中のみ有効で、ログイン時はスキップします。','僅在輪到即時介面時接收訊息，登入還原會略過該項。');
   if(list.legacy&&list.items.some(timed))return tr('沿用旧间歇设置。编辑内容或时长后，按每行秒数连续播放。','Existing pauses are kept until you edit a slide or duration.','内容や秒数を編集するまで従来の間欠表示を維持します。','沿用舊間歇設定。編輯內容或時長後，依每列秒數連續播放。');
   if(list.items.length===1)return tr('单项持续显示，添加内容后自动轮换。','Add another item to start rotating.','項目を追加すると自動で切り替わります。','單項持續顯示，新增內容後自動輪換。');
   return playlistInfo(list.config(matrix.brightness))+(list.order==='random'?tr(' · 每轮不重复',' · No repeats',' · 重複なし',' · 每輪不重複'):'');
 }
 switch(matrix.mode){
 case 'text':
   if(invalid())return tr('请输入 1 至 60 个字符，最多换行一次。','Enter 1–60 characters with up to one line break.','1～60文字で入力してください。改行は1回までです。');
   if(tooDense())return tr('文字已缩小，建议滚动显示。','Text scaled down. Try scrolling.','文字が小さくなりました。スクロールをお試しください。','文字已縮小，建議捲動顯示。');
   if(autoText&&matrix.rate)return tr('长句已自动滚动','Long text scrolls automatically','長い文を自動スクロール','長句已自動捲動');
   // fall through
 case 'icon':case 'clock':{
   const fxLabel=matrix.mode==='clock'?zoneTitle(matrix.timezone):!matrix.rate?movement.still:movementName(matrix);
   return modes[matrix.mode]+' · '+fxLabel+(timed(matrix)?tr(' · 间歇显示',' · Intermittent',' · 間欠表示',' · 間歇顯示'):'');
 }
 case 'live':
   return tr('应用后允许当前用户的本机程序更新点阵。切换并应用其他点阵模式或'+(resident?'从托盘退出控制中心':'关闭所有控制页')+'可停用。',
     'Allow local apps on your account to update the matrix. To stop, apply another matrix mode or '+(resident?'quit from the tray.':'close all control pages.'),
     'このPCのアプリから表示を更新。別のモードを適用するか、'+(resident?'トレイから終了する':'操作画面をすべて閉じる')+'と停止します。');
 case 'custom':
   return snapshot?tr('「用上一帧」会载入'+snapshot.title+'的画面，完成绘制后才会替换草稿。',
     'Last frame loads the '+snapshot.title+' image. Your draft changes only when you finish drawing.',
     '「前のフレーム」で'+snapshot.title+'の画像を読み込みます。描画を完了すると下書きが更新されます。'):
     tr('先预览文字、图标、时钟或光带，再切回这里就能用上一帧绘制。',
        'Preview text, an icon, a clock or a light pattern, then return here to draw on the last frame.',
        'テキスト、アイコン、時計、光のパターンをプレビューしてから戻ると、最後のフレームに描き込めます。');
 case 'builtin':return tr('切换示意只影响预览。应用时仅交还控制权，不改写固件动画。','Examples are for preview only. Apply returns control to the firmware and keeps its animations intact.','見本はプレビュー専用です。適用すると本体の既存アニメーションに戻ります。');
 case 'alternate':return tr('两侧镜像。间隔越小，光带越密。暗部控制间隔内的亮度。','The two sides mirror each other. Smaller gaps pack the bands closer. Adjust the dim level to light the gaps.','左右対称に光ります。間隔を狭くすると光の帯が増えます。暗部で隙間の明るさを調整できます。');
 case 'scroll':return tr('0° 为竖条，90° 为横条。缩小间隔可同时显示更多条纹。','Stripes are vertical at 0° and horizontal at 90°. Narrow the gap to show more stripes.','0°で縦縞、90°で横縞になります。間隔を狭くすると縞が増えます。');
 case 'off':return tr('只关闭白色点阵，不影响彩色徽标、键盘和底部灯带。','Only the white matrix turns off. The logo, keyboard and light bar keep their current effects.','白色マトリクスだけを消灯します。天板ロゴ、キーボード、ライトバーの効果は保たれます。');
 default:return tr('点阵独立控制。','The matrix is controlled separately. ','マトリクスは個別に制御します。')+(resident?tr('关闭窗口后继续播放。','Playback continues when you close the window.','ウィンドウを閉じても再生は続きます。'):tr('持续播放时请保持窗口打开，最小化也能运行。','Keep the window open for playback. You can minimize it.','再生中はウィンドウを開いたままにしてください。最小化は可能です。'));
 }
}
const tooDense=()=>current==='matrix'&&matrix.mode==='text'&&
 !(matrix.rate&&matrix.motion==='scroll')&&!invalid()&&Signage.dense(matrix);
$('#use-scroll').onclick=()=>{if(tooDense())setEffect(matrix,'scroll');};
function leaveScope(){
 partPreview=null;wholePreview=false;loadedPreset=null;
}
$('#leave-scope').onclick=()=>{leaveScope();setFooter();setPlay();repaint();};
// Only ordinary, reversible, single-target changes have a one-click path.
// Keep the scope review for combinations and the permission boundary for
// live input, initial writes and effects that hand control to the firmware.
let undoApply=null;
function reversible(cfg){
 if(cfg?.target==='aura')return cfg.mode==='scene';
 if(cfg?.target!=='matrix')return false;
 const ordinary=item=>contentModes.includes(item.mode)||item.mode==='off';
 return cfg.mode==='playlist'?cfg.items.length>0&&cfg.items.every(ordinary):ordinary(cfg);
}
function directApply(){
 return resident&&unlocked&&!demo&&!dark&&!wholePreview&&!partPreview&&!lastError&&
   Number.isInteger(revision)&&reversible(dailyEffects[current])&&reversible(setting())&&
   !(current==='matrix'&&rgbChanges().length);
}
function canUndo(){
 return undoApply&&current===undoApply.target&&revision===undoApply.revision&&
  directApply()&&cleanDraft[current]===JSON.stringify(setting())&&sameSetting(undoApply.sent,dailyEffects[current]);
}
$('#undo-apply').onclick=async()=>{
 if(busy||opening||rechecking||!canUndo())return;
 const entry=undoApply;
 $('#shell').inert=true;
 waitingForAccess(true);
 try{
   // A tray action while the window was hidden invalidates this undo.
   const check=await api('status');
   if(!check.ok||check.dark||!check.unlocked||check.revision!==entry.revision||
      !sameSetting(entry.sent,check.activeEffects?.[entry.target])){
     undoApply=null;pendingTray=true;
     hint(check.error||tr('灯效已变更，未执行撤销。','Lights changed. Undo skipped.','ライトが変更されたため戻せません。','燈效已變更，未執行復原。'),true);
     return;
   }
   const r=await api('apply',{config:entry.previous});
   undoApply=null;access(r);
   if(!r.ok){pendingTray=true;hint(r.error,true);return;}
   revision=r.revision;
   if(current==='matrix'){
     appliedMatrix=copy(entry.previous);previewTracksDevice=true;loadPanel(entry.previous);
   }else{
     rememberRGB(entry.previous,r);aura=copy(applied);hardware=appliedHardware;resetDraft(appliedAt);
     if(zone==='all'&&!synced(aura))zone=focus='keyboard';
   }
   loadedPreset=null;
   elapsed=0;markClean(current);draw();
   hint(r.warning||tr('已恢复上一个灯效','Previous effect restored','前のライトに戻しました','已還原上一個燈效'),!!r.warning);
 }finally{
   $('#shell').inert=false;waitingForAccess(false);reFocus('#apply');
   if(pendingTray)refocus();
 }
};
function setFooter(){
 syncSlide();
 if(current==='matrix'&&(partPreview||wholePreview)&&containsLive(setting('matrix')))leaveScope();
 const exit=$('#leave-scope');
 exit.hidden=!(partPreview||wholePreview);
 exit.textContent=tr('退出预设范围','Exit preset scope','範囲を解除','退出預設範圍');
 showCurrent();
 const btn=$('#apply'),note=$('#explain'),recheck=$('#recheck');
 const changes=current==='aura'?rgbChanges():[];
 markDraft(changes);
 if(undoApply&&revision!==undoApply.revision)undoApply=null;
 $('#undo-apply').hidden=busy||opening||rechecking||!canUndo();
 const fault=deviceProblem();
 const badInput=inputIssue();
 const partIssue=partPreview?.includes('matrix')&&partPreview.length>1&&joinIssue();
 const waiting=opening||busy||rechecking;
 const reason=opening?(device.autoAccess?tr('正在连接本机灯控助手…','Connecting to the local lighting helper…','ライト制御ヘルパーに接続中…'):tr('请在 Ubuntu 系统弹窗中完成认证。','Authenticate in the Ubuntu dialog.','Ubuntu のダイアログで認証してください。')):busy?tr('正在发送灯效，请稍候。','Sending lighting effects…','ライティング効果を送信中…'):rechecking?tr('正在重新检测灯光设备…','Checking lighting devices…','ライティングデバイスを再検出中…'):fault||badInput||partIssue;
 const locked=!demo&&!unlocked&&!waiting;
 const whole=both();
 const text=reason||(dark?tr('应用后将直接切换到新灯效。','Applying turns on the new lighting.','適用すると新しいライトに切り替わります。','套用後會直接切換到新燈效。'):
   partPreview?partNames(partPreview):whole?presetDescription(combo()):locked&&authError?authError:explain(changes));
 if(note.textContent!==text)note.textContent=text;
 note.parentElement.classList.toggle('warning',!waiting&&!!(reason||locked&&authError));
 $('#use-scroll').hidden=!!reason||!tooDense();
 recheck.hidden=!fault&&!rechecking;
 recheck.disabled=waiting;
 $('#save').disabled=!!badInput;
 const toggle=$('#dark');
 toggle.hidden=demo||!resident||!!native?.browser;
 toggle.disabled=waiting||!canDark;
 toggle.dataset.dark=String(dark);
 const title=dark?tr('恢复灯光','Restore lights','点灯を再開','恢復燈光'):tr('临时熄灯','Lights off','一時消灯','暫時熄燈');
 toggle.title=canDark?title:title+' · '+tr('请先应用日常灯效','Apply daily lighting first','先に通常のライトを適用してください','請先套用日常燈效');
 toggle.setAttribute('aria-label',title);
 if(toggle.textContent!==title)toggle.innerHTML=icon(dark?'lightsOn':'dark')+'<span>'+title+'</span>';
 btn.disabled=!!reason;
 const n=changes.length;
 const applyLabel=partPreview?tr('应用所选灯区','Apply selection','選択を適用','套用所選燈區'):whole?tr('应用 RGB + 点阵','Apply RGB + Matrix','RGB + マトリクスを適用','套用 RGB + 點陣'):n?tr('应用 '+n+' 处更改','Apply '+n+(n===1?' change':' changes'),n+'件の変更を適用','套用 '+n+' 項變更'):current==='matrix'&&single?tr('应用轮播','Apply playlist','リストを適用','套用輪播'):tr('应用灯效','Apply','適用');
 const label=opening?(device.autoAccess?tr('连接中…','Connecting…','接続中…'):tr('正在认证…','Authenticating…','認証中…')):busy?tr('正在应用…','Applying…','適用中…'):rechecking?tr('正在检测…','Checking…','確認中…'):reason?tr('无法应用','Unavailable','適用不可'):demo?tr('仅预览','Preview only','プレビューのみ'):applyLabel;
 const symbol=waiting?'reset':reason?'info':demo?'play':!unlocked?'shield':'check';
 if(btn.dataset.applyIcon!==symbol){
   btn.querySelector('i').outerHTML=icon(symbol);
   btn.dataset.applyIcon=symbol;
 }
 if($('#apply span').textContent!==label)$('#apply span').textContent=label;
 btn.title=hostNotice()||reason||(demo?tr('桌面入口可控制实物','Open the desktop app to control the lights','デスクトップアプリで本体のライトを操作できます'):locked&&!device.autoAccess?tr('确认后再由 Ubuntu 请求认证','Ubuntu will ask for authentication after confirmation','確認後、Ubuntu の認証画面が開きます'):directApply()?tr('应用后可撤销','Apply with undo','適用後に戻せます','套用後可復原'):tr('点击后确认要应用的灯效','Review effects before applying','適用する効果を確認'));
}
$('#recheck').onclick=async()=>{
 if(rechecking||busy||opening)return;
 rechecking=true;setFooter();
 await refresh();
 rechecking=false;setFooter();
 const fault=deviceProblem();
 hint(fault?tr('仍无法应用。','Still unavailable. ','まだ適用できません。')+fault:unlocked?tr('已重新检测，可应用灯效。','Device ready. You can apply effects now.','デバイスを再検出しました。効果を適用できます。'):tr('设备已识别，应用时再授权。','Device found. Authorize when applying.','デバイスを検出しました。適用時に認証します。'),!!fault);
};
const lidMotion=()=>motion(aura.eye.mode)||motion(aura.bar.mode);
function dynamic(){
 if(current==='aura'){
   const source=wholePreview||partPreview?.includes('matrix')?matrix:appliedMatrix;
   return moving(aura)||!!(source&&(timed(source)||['playlist','clock','live'].includes(source.mode)||source.rate>0));
 }
 return lidMotion()||!!(single&&list.preview)||timed(matrix)||['playlist','clock','live','scroll','alternate','builtin'].includes(matrix.mode)||(['icon','text'].includes(matrix.mode)&&matrix.rate>0);
}
function setPlay(){
 const e=$('#pause'),d=dynamic(),label=playing?tr('暂停预览','Pause preview','プレビューを一時停止'):tr('继续预览','Resume preview','プレビューを再開');
 e.hidden=!d;e.title=label;e.setAttribute('aria-label',label);e.innerHTML=icon(playing?'pause':'play');
 $('#preview-label').textContent=d?(playing?(current==='matrix'&&matrix.mode==='builtin'?tr('固件动画示意','Firmware demo','ファームウェア見本'):tr('动态预览','Live preview','動作プレビュー')):tr('预览已暂停','Preview paused','一時停止中')):tr('灯效预览','Preview','プレビュー');
}
let powerPage=null,savedPowerView=null;
const powerVisible=()=>!$('#power-panel').hidden;
function selectPage(page){
 if(page==='power'){
   if(powerVisible())return;
   leavePreview();
   if(!powerPage)powerPage=PowerPage({api,fmt,hint,show,close,issue,icon,deck,lid,frameFor,modes,names,schedulePoll,
     maskIcon,typography:{textFaces,textSizes,faces,sizes,movement,movementName,motionAxes,sandChoices},
     matrixDraft:mode=>single?{...single.matrix,...single.look[mode],...single.fx[mode],...single.templates[mode]}:modeDraft(mode),matrixPlaylist:()=>list?.items||[],slideLabel,textInvalid,textLibrary,openTimeZones,zoneTitle,syncClock,
     state:()=>({demo,resident,unlocked,device,hostNotice:hostNotice(),live,aura,appliedMatrix,visible:visible(),playing}),
     working:value=>{busy=value;$('#dark').disabled=busy||!canDark;},pause:()=>{playing=!playing;},
     matrixSample:t=>{const item=appliedMatrix;
       const slide=playerFrame(item);
       return item?renderItem(slide?.item||item,slide?.time??t,!slide?.predicted):null;}});
   $('#power-panel').hidden=false;
   $('#shell').dataset.page='power';
   $('#stage').hidden=$('#editor').hidden=$('#shell>footer').hidden=true;
   all('nav [data-page]').forEach(b=>b.setAttribute('aria-selected',eq(b.dataset.page,'power')));
   powerPage.enter(savedPowerView);savedPowerView=null;repaint();return;
 }
 if(powerVisible()){
   powerPage.exit();
   $('#power-panel').hidden=true;
   $('#stage').hidden=$('#editor').hidden=$('#shell>footer').hidden=false;
 }
 if(partPreview&&!(page==='matrix'?partPreview.includes('matrix'):partPreview.some(k=>keys.includes(k))))leaveScope();
 current=page;elapsed=0;draw();refresh().then(setFooter);
}
all('nav [data-page]').forEach(b=>b.onclick=()=>selectPage(b.dataset.page));
const note=s=>'<div class="detail">'+icon('info')+'<span>'+s+'</span></div>';
const ctl=(label,body)=>'<div class="control"><span class="label">'+label+'</span>'+body+'</div>';
const choice=(key,labels,value)=>'<div class="choice">'+Object.entries(labels).map(([k,v])=>'<button data-'+key+'="'+k+'" aria-pressed="'+eq(String(value),k)+'">'+v+'</button>').join('')+'</div>';
const wire=(key,fn)=>all('[data-'+key+']').forEach(b=>b.onclick=()=>fn(b.dataset[key]));
function selectZone(id){
 if(partPreview&&(id==='all'||!partPreview.includes(id)))leaveScope();
 if(id!=='all')focus=id;
 zone=id;
 if(current!=='aura')selectPage('aura');else draw();
}
function pick(part){
 leavePreview();
 if(part!=='matrix')selectZone(part);
 else if(current==='aura')selectPage('matrix');
 else if(matrix.mode==='custom')Pixels.open();
}
// Use the SVG transform for both hit tests and the image. This accounts for
// letterboxing, display scaling and transparent corners.
const stage=$('#visual'),tip=$('#zone-tip');
let pointed=null;
function markZone(part){
 if(pointed!==part){
   pointed=part;
   deck.highlight(part);
   lid.highlight(part);
 }
 for(const b of all('#zones [data-zone]'))b.classList.toggle('pointed',part===b.dataset.zone);
 for(const b of all('[data-lid-link]'))b.classList.toggle('pointed',part===b.dataset.lidLink);
 $('nav [data-page=matrix]').classList.toggle('pointed',part==='matrix'&&current==='aura');
 $('#map').classList.toggle('pointed',part==='matrix'&&current==='matrix');
}
function leavePreview(){
 tip.hidden=true;
 markZone(null);
 stage.classList.remove('can-pick');
}
function zoneAt(view,event){
 const transform=view.svg.getScreenCTM();
 if(!transform)return null;
 const point=new DOMPoint(event.clientX,event.clientY).matrixTransform(transform.inverse());
 const part=view.hit(point.x,point.y);
 if(part==='matrix'&&current==='matrix'&&matrix.mode!=='custom')return null;
 return part;
}
function tipColor(){
 if(tip.hidden||!pointed)return;
 const sample=pointed==='matrix'?null:$(current==='aura'?'#spot-'+pointed:'#'+pointed+'-caption i');
 tip.querySelector('i').style.background=sample?.style.background||'#eff3ff';
}
function pointZone(view,event){
 if(event.pointerType==='touch')return;
 const part=zoneAt(view,event);
 if(!part){leavePreview();return;}
 markZone(part);
 stage.classList.add('can-pick');
 const panel=part==='matrix';
 tip.querySelector('b').textContent=panel?pages.matrix:names[part];
 tip.querySelector('span').textContent=panel?(current==='aura'?tr('调节点阵','Edit matrix','マトリクスを調整'):modes.custom):modes[aura[part].mode];
 tip.hidden=false;
 tipColor();
 const bounds=stage.getBoundingClientRect();
 const x=event.clientX-bounds.left,y=event.clientY-bounds.top;
 const w=tip.offsetWidth,h=tip.offsetHeight;
 let left=x+w+21>bounds.width?x-w-15:x+15;
 let top=y<h+20?y+18:y-h-12;
 // Keep the label off the emblem, the LED pattern and the narrow strip.
 if(view===lid){
   const region=$('#lid-hover-'+part).getBoundingClientRect();
   const above=region.top-bounds.top-h-9;
   left=region.left-bounds.left+(region.width-w)/2;
   top=above>=0?above:region.bottom-bounds.top+9;
   if(part==='bar')left+=region.width*.25;
 }
 const clamp=(v,limit)=>Math.round(Math.max(1,Math.min(limit-1,v)));
 tip.style.transform='translate('+clamp(left,bounds.width-w)+'px,'+clamp(top,bounds.height-h)+'px)';
}
for(const [area,view] of [[$('#deck'),deck],[$('#lid'),lid]]){
 for(const name of ['pointerenter','pointermove'])area.addEventListener(name,e=>pointZone(view,e));
 for(const name of ['pointerleave','pointercancel'])area.addEventListener(name,leavePreview);
 area.addEventListener('click',e=>{
   const part=zoneAt(view,e);
   if(part)pick(part);
 });
}
function linkZone(button,part){
 const highlight=()=>{tip.hidden=true;markZone(part);};
 button.onpointerenter=button.onfocus=highlight;
 button.onpointerleave=button.onblur=leavePreview;
}
for(const button of all('[data-lid-link]')){
 const part=button.dataset.lidLink;
 linkZone(button,part);
 button.onclick=()=>pick(part);
}
for(const name of ['resize','blur','scroll'])window.addEventListener(name,leavePreview);
function strip(){
 const rgb=current==='aura',p=rgb?aura:matrix;
 $('#zones').innerHTML=rgb?'<button class="zone" data-zone="all" aria-pressed="'+eq(zone,'all')+'">'+icon('direction')+tr('全部灯区','All zones','全エリア','全部燈區')+'</button>'+keys.map(k=>'<button class="zone" data-zone="'+k+'" aria-pressed="'+eq(zone,k)+'"><i class="spot" id="spot-'+k+'"></i>'+names[k]+'<small>'+modes[aura[k].mode]+'</small></button>').join(''):'<span class="matrix-label">'+icon('matrix')+'AniMe Vision <small>810 LED</small></span>';
 wire('zone',selectZone);
 if(rgb)for(const b of all('#zones [data-zone]')){
   const id=b.dataset.zone;
   linkZone(b,id==='all'?null:id);
   if(id==='bar')b.title=tr('环绕机身四周的 360° 底部灯带','360° light bar around the base','本体の底面を360°囲むライトバー');
 }
 const levels=[1,2,3].map(v=>{
   const caption=tr('亮度 '+v+' 档','Brightness level '+v,'明るさレベル '+v);
   return '<button data-level="'+v+'" aria-pressed="'+eq(p.brightness,v)+'" title="'+caption+'" aria-label="'+caption+'" class="'+(p.brightness>=v?'filled':'')+'"></button>';
 });
 $('#brightness').innerHTML='<span>'+icon('sun')+(rgb?tr('整体亮度','Brightness','全体の明るさ'):tr('点阵亮度','Matrix brightness','マトリクス輝度'))+
   '</span><div class="steps" role="group" aria-label="'+tr('亮度','Brightness','明るさ')+'">'+levels.join('')+'</div><output>'+p.brightness+'/3</output>';
 if(!rgb&&!single){
   const off=matrix.mode==='off';
   const label=off?tr('恢复点阵','Restore','表示する','還原點陣'):tr('关闭点阵','Turn off','消灯','關閉點陣');
   $('#brightness').insertAdjacentHTML('beforeend','<button id="matrix-off" data-mode="off" aria-pressed="'+off+'">'+icon('power')+label+'</button>');
   $('#matrix-off').onclick=()=>{
     if(!off)lastContent=matrix.mode;
     chooseMode(off?lastContent:'off');
     reFocus('#matrix-off');
   };
   for(const b of all('#brightness [data-level]'))b.disabled=off;
 }
 wire('level',id=>{p.brightness=+id;if(single){draftList=null;editorInitial.brightness=+id;}strip();setFooter();repaint();reFocus('[data-level="'+id+'"]');});
}
function chooseMode(id){
 if(current==='matrix'){
   if(id==='playlist'){
     if(!single)enterList();
     draw();reFocus('#playlist-mode');return;
   }
   if(id==='custom'&&matrix.mode!==id){
     snapshot=null;
     if(displayedFrame&&['text','icon','clock','scroll','alternate'].includes(matrix.mode)&&!invalid()){
       const hex=toHex(displayedFrame);
       const sourceMode=matrix.mode;
       snapshot={get title(){return modes[sourceMode];},hex};
     }
   }
   rememberLook(matrix);
   if(id==='icon'&&followIcon===null&&followsText())followIcon=true;
   matrix=modeDraft(id);
   draftList=null;
   if(id==='text')fitText();
 }else{
   const patch={mode:id};
   if(['comet','breathe','static'].includes(id))patch.palette='mono';
   else if(id!=='off'&&z().palette==='mono')patch.palette='rainbow';
   if(z().mode!==id){
     if(id==='curtain')Object.assign(patch,{x:50,y:40,rate:65,drift:78,palette:'neon'});
     else if(id==='sweep')Object.assign(patch,{direction:'se',rate:72,drift:24,palette:'forest'});
     else if(id==='ripple')Object.assign(patch,{x:10,y:12,rate:65,drift:0,palette:'ocean'});
     else if(id==='vortex')Object.assign(patch,{x:50,y:50,rate:70,drift:0,palette:'sunset'});
     else if(id==='aurora')Object.assign(patch,{rate:35,drift:0,palette:'forest'});
     else if(id==='stars')Object.assign(patch,{rate:55,drift:0,palette:'ocean'});
     else Object.assign(patch,{drift:0,rate:id==='breathe'?30:65});
   }
   changeZone(patch);
   hardware=zone==='all'&&firmware()?2:0;
   if(hardware)changeZone({rate:speedRates[hardware]});
 }
 elapsed=0;draw();reFocus('[data-mode="'+id+'"]');
}
function modesUI(){
 const rgb=current==='aura';
 const queue=!rgb&&!!single;
 $('#editor').classList.toggle('queue-on',queue);
 $('#mode-title').hidden=!rgb;
 const entry=$('#single-mode');
 entry.setAttribute('aria-pressed',String(!queue));
 entry.innerHTML=icon('single')+tr('单项','Single','単体','單項');
 $('#reset').hidden=queue||(!rgb&&['off','live'].includes(matrix.mode));
 showPreviewButton();
 updateFollowButton();
 $('#mode-title').textContent=rgb?tr('灯效模式','Effects','ライティング効果'):tr('点阵内容','Matrix content','表示内容');
 $('#control-title').textContent=rgb?(zone==='all'?tr('全部灯区','All zones','全エリア','全部燈區'):names[zone]+tr('设置',' settings','設定')):modes[matrix.mode];
 const tag=$('#mode-tag'),box=$('#modes');
 tag.replaceChildren();
 if(rgb){
   tag.innerHTML='<button id="recipes" class="quiet">'+icon('bookmark')+tr('精选搭配','Collections','おすすめ')+'</button>';
   $('#recipes').onclick=recipeDialog;
 }else{
   $('#playlist-mode').setAttribute('aria-pressed',String(queue));
   $('#playlist-mode').onclick=()=>{if(!single)chooseMode('playlist');};
   if(queue)return queueControls(box);
 }
 const effect=id=>'<button class="effect" data-mode="'+id+'" aria-pressed="'+eq(id,self().mode)+'">'+modeIcon(id)+'<span>'+modes[id]+'</span></button>';
 box.className=rgb?'scene-grid':'sign-grid';
 box.innerHTML=(rgb?ids.aura:contentModes).map(effect).join('');
 if(!rgb){
   const exportable=contentModes.includes(matrix.mode);
   const label=tr('导出设置','Export','書き出す','匯出設定');
   box.insertAdjacentHTML('beforeend','<div class="matrix-tools">'+effect('live')+effect('builtin')+
     '<button id="export-style" class="quiet"'+(exportable?'':' disabled')+'>'+icon('export')+label+'</button></div>');
   const button=$('#export-style');
   button.title=exportable?tr('查看并复制本页设置','View and copy these settings','この設定を表示してコピー'):
     tr('选择文字、图标、时钟、光带或绘图后导出','Select a design to export','コンテンツを選ぶと書き出せます','選擇內容後匯出');
   button.onclick=()=>{if(invalid()){hint(tr('请先输入有效的文字。','Enter valid text first.','有効なテキストを入力してください。'),true);return;}apiGuide(setting());};
 }
 all('#modes [data-mode]').forEach(b=>b.onclick=()=>chooseMode(b.dataset.mode));
}
function slider(id,label,v,min,max,step,fmtValue,fn){
 return ctl(label,'<div class="rate-wrap"><input type="range" min="'+min+'" max="'+max+'" step="'+step+'" value="'+v+'" aria-label="'+label+'" id="'+id+'"><output for="'+id+'">'+fmtValue(v)+'</output></div>');
}
function bindSlider(id,display,fn){
 const e=$('#'+id);if(!e)return;
 function sync(){
   e.style.setProperty('--ratio',100*(e.value-e.min)/(e.max-e.min)+'%');
   e.setAttribute('aria-valuetext',display(+e.value));$('output[for='+id+']').textContent=display(+e.value);
 }
 sync();e.oninput=()=>{sync();fn(+e.value);setFooter();repaint();};
}
function gradient(palette,color){
 const stops=Scenes.palettes[palette]||[];
 return stops.length?'linear-gradient(105deg,'+stops.join(',')+')':color;
}
function rgbControls(box){
 const p=z(),m=p.mode;
 if(m==='off'){
   box.innerHTML=note(zone==='all'?tr('关闭三个 RGB 区域，保留独立的白色点阵。','Turn off all three RGB zones and leave the white matrix unchanged.','RGBの3エリアだけを消灯し、白色マトリクスの表示を維持します。'):tr('仅熄灭'+names[zone]+'。其他区域按当前预览继续显示。','Turn off '+names[zone]+' only. Other zones keep their previewed effects.',names[zone]+'のみ消灯します。他のエリアはプレビューどおりに光ります。'));
   return;
 }
 const mono=useColor(m),speedsOK=zone==='all'&&firmware(), motionOn=motion(m);
 let html='';
 if(!mono)html+=ctl(tr('配色','Palette','配色'),'<div class="pals">'+Object.entries(palettes).map(([k,name])=>'<button data-pal="'+k+'" title="'+name+'" aria-pressed="'+eq(p.palette,k)+'"><i style="background:'+gradient(k,p.color)+'"></i>'+name+'</button>').join('')+'</div>');
 if(mono||p.palette==='mono')html+=ctl(tr('颜色','Color','色'),'<div class="color-row"><div class="swatches">'+palette.map(c=>'<button class="swatch" style="--c:'+c+'" data-color="'+c+'" title="'+c+'" aria-pressed="'+eq(c,p.color)+'"></button>').join('')+'</div><input type="color" id="picker" aria-label="'+tr('选择颜色','Pick a color','色を選択')+'" value="'+p.color+'"><input type="text" id="hex" aria-label="'+tr('六位色值','Six-digit hex color','6桁のカラーコード')+'" maxlength="7" value="'+p.color+'" spellcheck="false"></div>');
 if(motionOn){
   if(speedsOK)html+=ctl(tr('速度','Speed','速度'),choice('speed',{1:speeds[1],2:speeds[2],3:speeds[3],custom:tr('自定义','Custom','カスタム')},hardware||'custom'));
   if(!hardware||!speedsOK)html+=slider('rate',speedsOK?tr('速率','Rate','速さ'):tr('速度','Speed','速度'),p.rate,10,200,1,v=>rateLabel({rate:v}));
   if(directed(m)){
     html+=ctl(tr('方向','Direction','方向'),'<div class="choice direction">'+['left','nw','up','ne','right','se','down','sw'].map(d=>'<button data-dir="'+d+'" aria-label="'+dirs[d]+'" title="'+dirs[d]+'" aria-pressed="'+eq(d,p.direction)+'">'+icon('arrow',angles[d])+'</button>').join('')+'</div>');
   }
   if(radial(m)){
     html+=ctl(tr('中心','Center','中心'),'<div class="origin">'+['x','y'].map(a=>'<span>'+a.toUpperCase()+'</span><input type="range" id="center-'+a+'" min="0" max="100" step="1" value="'+p[a]+'" aria-label="'+tr('中心 ','Center ','中心 ')+a+'"><output for="center-'+a+'">'+p[a]+'%</output>').join('')+'</div>');
   }
   if(['keyboard','all'].includes(zone))html+=slider('drift',tr('上下差速','Speed bias','上下速度差'),p.drift,-100,100,1,driftName);
 }
 box.innerHTML=html;
 function driftName(v){return v===0?tr('均速','Even','均一'):(v>0?tr('下快 ','Bottom +','下側 +'):tr('上快 ','Top +','上側 +'))+Math.abs(v)+'%';}
 wire('pal',k=>{changeZone({palette:k});draw();reFocus('[data-pal="'+k+'"]');});
 wire('dir',d=>{changeZone({direction:d});draw();reFocus('[data-dir='+d+']');});
 wire('speed',k=>{
   hardware=k==='custom'?0:+k;
   changeZone({rate:hardware?speedRates[hardware]:115});
   draw();reFocus('[data-speed="'+k+'"]');
 });
 wire('color',c=>{changeZone({color:c});draw();reFocus('[data-color="'+c+'"]');});
 bindSlider('rate',v=>rateLabel({rate:v}),v=>changeZone({rate:v}));
 for(const axis of ['x','y'])bindSlider('center-'+axis,v=>v+'%',v=>changeZone({[axis]:v}));
 bindSlider('drift',driftName,v=>changeZone({drift:v}));
 all('#controls input[type=range]').forEach(el=>el.onchange=()=>{if(el.id==='drift'){draw();reFocus('#drift');}else{strip();setFooter();}});
 const hex=$('#hex');
 if(hex){
   const preview=(c)=>{
     changeZone({color:c});
     all('.swatch').forEach(b=>b.setAttribute('aria-pressed',eq(b.dataset.color,c)));
     if($('[data-pal=mono] i'))$('[data-pal=mono] i').style.background=c;
     hex.classList.remove('invalid');setFooter();repaint();
   };
   $('#picker').oninput=e=>{hex.value=e.target.value.toUpperCase();preview(hex.value);};
   hex.oninput=()=>{
     const c=hex.value.trim().toUpperCase().replace(/^([^#])/,'#$1');
     if(!/^#[A-F0-9]{6}$/.test(c)){hex.classList.add('invalid');setFooter();return;}
     $('#picker').value=c;preview(c);
   };
   hex.onblur=()=>{hex.value=z().color;hex.classList.remove('invalid');setFooter();};
   hex.onkeydown=e=>{if(['Enter','Escape'].includes(e.key))hex.blur();};
 }
}
function recipeMatches(scene){
 return keys.every(key=>matchesZone(key,scene));
}
function recipeDialog(){
 const labels=[names.keyboard,tr('灯带','Bar','バー'),tr('徽标','Logo','ロゴ')];
 const legend=labels.map(label=>'<span><i></i>'+label+'</span>').join('');
 show(tr('精选搭配','Collections','おすすめ'),'<div class="recipe-caption">'+tr('点选预览','Select to preview','選んでプレビュー')+
   '<div class="recipe-key">'+legend+'</div></div><div class="recipe-list"></div>');
 for(const {title,desc,keyboard,bar,eye} of recipes){
   const scene={...initial(),brightness:aura.brightness,keyboard:{...standard(),...keyboard},
     bar:{...standard(),...bar},eye:{...standard(),mode:'static',palette:'mono',color:eye}};
   const b=document.createElement('button');
   const colors=keys.map(key=>{
     const p=scene[key];
     return '<i style="background:'+gradient(p.palette,p.color)+'"></i>';
   }).join('');
   b.title=keys.map(key=>{
     const p=scene[key];
     return [names[key],modes[p.mode],p.palette==='mono'?p.color:palettes[p.palette]].join(' · ');
   }).join('\n');
   b.dataset.recipe=keyboard.mode;
   const match=recipeMatches(scene);
   b.setAttribute('aria-current',String(match));
   b.innerHTML='<span class="recipe-title">'+modeIcon(keyboard.mode)+'<b>'+fmt(title)+'</b>'+(match?icon('check'):'')+'</span>'+
     '<small>'+fmt(desc)+'</small><span class="recipe-colors" aria-hidden="true">'+colors+'</span>';
   b.onclick=()=>{
     // Show the effect used by the card icon. Editing it must not overwrite
     // the independent light bar and logo settings.
     if(partPreview)leaveScope();
     aura=scene;hardware=0;focus=zone='keyboard';resetDraft();
     close();draw();reFocus('#recipes');
     hint(tr('正在预览「'+title+'」','Previewing “'+title+'”','「'+title+'」をプレビュー中'));
   };
   $('.recipe-list').append(b);
 }
}
// The narrow diagonal panel can fit fewer upright glyphs than diagonal ones.
function fitText(){
 if(!autoText||matrix.mode!=='text')return;
 const text=matrix.text.trim(), capacity=matrix.layout==='diagonal'?(matrix.lines===1?4:6):matrix.layout==='vertical'?1:1.9;
 const size=word=>Array.from(word).reduce((n,c)=>n+(matrix.layout==='vertical'||c.codePointAt(0)>127?1:.6),0);
 const length=text.includes('\n')?Math.max(...text.split('\n').map(size)):size(text)/matrix.lines;
 matrix.rate=rates.text=length>capacity?80:0;
 matrix.motion=fx.text.motion=matrix.rate?'scroll':'still';
 if($('#motion'))$('#motion').value=matrix.motion;
}
function insertText(val){
 matrix.text=val;matrix.lines=val.includes('\n')?2:1;matrix.layout=layouts.text='diagonal';
 fitText();
 elapsed=0;draw();
}
function textLibrary(currentText=matrix.text,choose=insertText){
 const sections=[
   ['status',tr('常用短语','Status','ステータス','常用短語')],
   ['faces',tr('颜文字','Kaomoji','顔文字','顏文字')],
   ['zh',tr('中文短语','Chinese','中国語','中文短語')]
 ].filter(([key])=>signs.some(([, ,section='status'])=>section===key));
 show(tr('短语与颜文字','Phrases & kaomoji','フレーズと顔文字'),
   sections.map(([key,label])=>'<section class="phrase-group"><h3>'+label+'</h3><div class="phrases" data-phrases="'+key+'"></div></section>').join(''),[],'phrases');
 for(const [name,value,section='status'] of signs){
   const b=document.createElement('button');b.setAttribute('aria-current',eq(value,currentText));b.title=name;b.textContent=value.replace('\n',' / ');
   b.onclick=()=>{close();choose(value);};$('[data-phrases='+section+']').append(b);
 }
}
function maskIcon(id){
 const data=Signage.render({mode:'icon',icon:id,motion:'still',rate:0,brightness:3,target:'matrix'},0);
 return '<svg class="glyph" viewBox="0 0 24 15" fill="currentColor">'+animeGrid.map(({u,v,index})=>data[index]>50?'<rect x="'+(u-22)+'" y="'+(14-v)+'" width=".86" height=".86"/>':'').join('')+'</svg>';
}
function busText(){
 const h=$('#live-label');
 if(h)h.classList.toggle('connected',!!live.active);
 if(!h)return;
 if(!live.active){
   h.textContent=tr('应用后开启 · 初始显示北京时间','Apply to start · Beijing time appears first','適用すると開始 · 初期表示は北京時間');
   return;
 }
 const label=modes[live.latest]||tr('北京时间','Beijing time','北京時間');
 const count=live.updates,sec=live.expiresIn;
 h.textContent=tr('已连接 · '+label+' · '+count+' 次','Connected · '+label+' · '+count+(count===1?' update':' updates'),'接続済み · '+label+' · '+count+' 回')+
   (sec!=null?tr(' · '+sec+' 秒后恢复',' · Resets in '+sec+' s',' · '+sec+' 秒後に戻ります'):'');
}
const validInterval=seconds=>Number.isInteger(seconds)&&seconds>=2&&seconds<=3600;
function bindTiming(box,p){
 function reset(){
   previewTracksDevice=false;draftList=null;elapsed=0;
 }
 for(const el of box.querySelectorAll('[data-cadence],[data-interval]')){
   el.onclick=()=>{
     const {cadence,interval}=el.dataset;
     if(cadence)p.timing.intermittent=cadence==='pulse';
     else MatrixTiming.interval(p.timing,interval);
     reset();draw();
     reFocus('#controls '+(cadence?'[data-cadence='+cadence+']':'[data-interval="'+interval+'"]'));
   };
 }
 const duration=box.querySelector('#matrix-duration');
 if(duration)duration.oninput=()=>{
   MatrixTiming.duration(p.timing,duration);reset();repaint();
 };
}
$('#matrix-replay').onclick=()=>{
 if(current!=='matrix'||!timed(matrix))return;
 previewTracksDevice=false;elapsed=0;
 if(!playing)$('#pause').click();else repaint();
};
function matrixControls(box){
 const p=matrix,m=p.mode,align={diagonal:tr('斜排','Diagonal','斜め'),horizontal:tr('横排','Across','横'),vertical:tr('竖排','Down','縦')};
 if(single&&list.index<0){box.innerHTML='';return;}
 let content='';
 const timing=!single&&schedules[m]?MatrixTiming.rows(p.timing,'matrix-duration',ctl,choice):'';
 const speedText=v=>v===0?tr('静止','Still','静止'):(v/100).toFixed(2)+tr(' 倍','×',' 倍');
 if(m==='text'){
   content='<div class="words"><textarea id="words" aria-label="'+tr('点阵文字','Matrix text','表示テキスト')+'" maxlength="120" rows="2" placeholder="'+tr('输入文字或颜文字，回车分两行','Type text or kaomoji. Press Enter for a new line.','文字や顔文字を入力。Enterで改行')+'"></textarea><span id="chars"></span></div>';
   content+='<div class="quick">'+[0,1,2,15].map(i=>'<button data-sample="'+i+'"><span>'+fmt(signs[i][1])+'</span></button>').join('')+'<button id="more-text">'+tr('更多…','More…','一覧…')+'</button></div>';
   content+=timing;
   content+=ctl(tr('排版','Layout','配置'),'<div class="layout-row">'+choice('layout',align,p.layout)+choice('lines',p.layout==='vertical'?{1:tr('一列','1 col','1列'),2:tr('两列','2 cols','2列')}:{1:tr('一行','1 line','1行'),2:tr('两行','2 lines','2行')},p.lines)+'</div>');
   content+=ctl(tr('字体','Font','フォント'),'<div class="type-row">'+choice('face',textFaces,p.face)+'<span>'+tr('字号','Size','サイズ')+'</span>'+choice('size',textSizes,p.size)+'</div>');
 }else if(m==='clock'){
   content=clockControls(p,timing);
 }else if(m==='icon'){
   content='<div class="symbol-grid">'+Object.entries(icons).map(([id,title])=>'<button data-symbol="'+id+'" aria-pressed="'+eq(p.icon,id)+'">'+maskIcon(id)+title+'</button>').join('')+'</div>';
 }else if(m==='custom')content='<div id="drawing-tools" class="matrix-actions"></div>';
 else if(m==='live'){
   content=livePortal();
 }else if(m==='builtin'){
   content=referenceControls();
 }else if(m==='off')content=note(tr('关闭点阵后，徽标和底部灯带仍按 RGB 灯光页的设置显示。','Turning off the matrix keeps the lid logo and light bar at their RGB settings.','マトリクスを消灯しても、天板ロゴとライトバーにはRGBの設定が残ります。'));
 else content=bandControls(p);
 if(m==='text'||m==='icon')content+=effectsRow(p)+slider('rate',tr('速度','Speed','速度'),p.rate,0,200,5,speedText);
 box.innerHTML=content;
 if(timing)bindTiming(box,p);
 if(m==='clock'){refreshZone();$('#zone-choose').onclick=()=>openTimeZones();}
 if(m==='builtin')bindReferences();
 if(m==='text'||m==='icon'){
   $('#rate').closest('.control').hidden=p.motion==='still';
   for(const option of all('[data-pour]'))option.title=explainSand({...p,sandOrder:option.dataset.pour});
   wire('pour',v=>{
     if(v===p.sandOrder)return;
     editIconEffect(p);
     p.sandOrder=fx[m].sandOrder=v;
     elapsed=0;draw();reFocus('[data-pour='+v+']');
   });
   $('#motion').onchange=e=>setEffect(p,e.target.value);
   wire('axis',axis=>{
     if(axis===p.axis)return;
     editIconEffect(p);
     p.axis=fx[m].axis=axis;
     elapsed=0;draw();reFocus('[data-axis='+axis+']');
   });
   $('#invert').onclick=()=>{
     editIconEffect(p);
     p.invert=fx[m].invert=!p.invert;
     if(hasSand(p)){elapsed=0;draw();reFocus('#invert');}
     else{$('#invert').setAttribute('aria-pressed',String(p.invert));setFooter();repaint();}
   };
 }
 if(isBand(m))bindBands(p);
 if(m==='custom')Pixels.mount($('#drawing-tools'),p.pixels,hex=>{p.pixels=hex;repaint();},snapshot);
 if(m==='text'){
   const input=$('#words');
   input.value=p.text;
   const count=()=>{
     $('#chars').textContent=Array.from(p.text).length+' / 60';
     input.classList.toggle('invalid',textInvalid(p.text));
     for(const b of all('.quick [data-sample]'))b.setAttribute('aria-current',eq(p.text,signs[b.dataset.sample][1]));
   };
   count();
   input.oninput=()=>{
     p.text=input.value;count();
     if(p.text.includes('\n')&&p.lines!==2){p.lines=2;all('[data-lines]').forEach(b=>b.setAttribute('aria-pressed',eq(b.dataset.lines,'2')));}
     const initialRate=p.rate;
     fitText();
     if(p.rate!==initialRate){
       $('#rate').value=p.rate;
       $('#rate').closest('.control').hidden=p.motion==='still';
       bindSlider('rate',speedText,onRate);
       setPlay();
     }
     elapsed=0;setFooter();repaint();
   };
   wire('sample',v=>insertText(signs[+v][1]));$('#more-text').onclick=()=>textLibrary();
 }
 if(m==='live'){
   busText();
   $('#examples').onclick=()=>apiGuide();
   $('#agent-copy').onclick=e=>copyGuide(e.currentTarget,reference(),true);
 }
 wire('layout',v=>{p.layout=layouts[m]=v;fitText();elapsed=0;draw();});
 wire('lines',v=>{p.lines=+v;if(+v===1)p.text=p.text.replace('\n',' ');fitText();elapsed=0;draw();});
 wire('face',v=>{p.face=v;rememberLook(p);elapsed=0;draw();});
 wire('size',v=>{p.size=v;rememberLook(p);elapsed=0;draw();});
 wire('seconds',v=>{p.seconds=v==='yes';draw();});
 wire('symbol',id=>{followIcon??=followsText();p.icon=id;elapsed=0;draw();});
 function onRate(v){
   if(p.rate!==v)editIconEffect(p);
   if(m==='text')autoText=false;
   if(fx[m]&&v&&p.motion==='still'){
     p.motion=fx[m].motion=m==='icon'?'bounce':'scroll';
     $('#motion').value=p.motion;
   }
   if(timed(p)){elapsed=0;previewTracksDevice=false;}
   else if(p.rate&&v)elapsed*=p.rate/v;
   p.rate=rates[m]=v;setPlay();
 }
 bindSlider('rate',['text','icon'].includes(m)?speedText:v=>rateLabel({rate:v}),onRate);
}
const toHex=data=>Array.from(data,n=>n.toString(16).padStart(2,'0')).join('');
function editMap(){
 if(current!=='matrix'||!displayedFrame)return;
 if(matrix.mode==='custom'&&!(single&&list.preview))return pick('matrix');
 leavePreview();
 const frame=toHex(displayedFrame);
 Pixels.open(frame,hex=>{
   if(single){
     if(list.items.length>=24){hint(tr('最多 24 项','Up to 24 items','最大24項目','最多 24 項'),true);return;}
     list.splice(list.items.length,0,{item:{target:'matrix',mode:'custom',brightness:matrix.brightness,pixels:hex},time:list.interval});
     editSlide(list.items.length-1);draw();return;
   }
   matrix.pixels=hex;
   chooseMode('custom');
 });
}
function draw(){
 syncSlide();
 if(powerVisible()){powerPage.render();return;}
 leavePreview();
 all('nav [data-page]').forEach(b=>b.setAttribute('aria-selected',eq(b.dataset.page,current)));
 const rgb=current==='aura';
 $('#shell').dataset.page=current;
 $('#deck').hidden=!rgb;$('#wide').hidden=rgb;
 const map=$('#map');
 map.classList.add('editable');
 map.onclick=editMap;
 map.onkeydown=ev=>{if(['Enter',' '].includes(ev.key)){ev.preventDefault();map.click();}};
 linkZone(map,'matrix');
 strip();modesUI();
 const local=$('#local-zone');
 local.hidden=rgb||matrix.mode!=='clock';
 if(!local.hidden){
   local.querySelector('span').textContent=tr('跟随电脑时区','System time zone','PCの時間帯');
   local.setAttribute('aria-checked',String(matrix.timezone==='local'));
 }
 const box=$('#controls');box.className=rgb?'rgb-ctrl':'matrix-ctrl';
 if(box.dataset.mode!==self().mode)box.scrollTop=0;
 box.dataset.mode=self().mode;
 if(rgb)rgbControls(box);else matrixControls(box);
 setFooter();setPlay();repaint();
}
$('#reset').onclick=()=>{
 if(current==='matrix'&&single)return;
 else if(current==='matrix'&&matrix.mode==='clock'){
   schedules.clock=MatrixTiming.defaults();look.clock=defaultsLook().clock;lastManualZone=Dials.defaultZone;layouts.clock='diagonal';
   matrix=modeDraft('clock');matrix.seconds=matrixDefault().seconds;draftList=null;
 }
 else if(current==='matrix'){snapshot=null;fwStage='awake';fwIndex=0;look=defaultsLook();schedules.text=MatrixTiming.defaults();matrix=matrixDefault();rates={...defaultRates};fx=defaultsFx();layouts={text:'diagonal',clock:'diagonal'};autoText=true;draftList=null;followIcon=null;}
 else if(zone==='all'){aura=initial();aura.brightness=scale;hardware=2;resetDraft();}
 else{changeZone(standard());hardware=0;}
 elapsed=0;draw();hint(tr('已重置预览，尚未写入设备。','Preview reset. The device is unchanged.','プレビューをリセットしました。デバイスには未適用です。'));
};
$('#pause').onclick=()=>{
 const now=performance.now();
 if(playing)pausedAt=now;
 else{
   for(const key of keys)draftAt[key]+=now-pausedAt;
   pausedAt=null;
 }
 playing=!playing;setPlay();repaint();
};
// Preview uses its own shuffled bag. Once applied, the actual player supplies
// both the current and following index, including across a random round boundary.
function drawBag(config,last=-1){
 const indices=config.items.map((_,i)=>i);
 if(config.order==='random'){
   for(let i=indices.length-1;i>0;i--){
     const j=Math.floor(Math.random()*(i+1));
     [indices[i],indices[j]]=[indices[j],indices[i]];
   }
   if(indices.length>1&&indices[0]===last){
     const j=1+Math.floor(Math.random()*(indices.length-1));
     [indices[0],indices[j]]=[indices[j],indices[0]];
   }
 }
 return indices;
}
function sameItem(a,b){
 return b&&Object.keys(a).every(k=>k==='timing'?
    ['intermittent','interval','duration'].every(key=>a.timing[key]===b.timing?.[key]):a[k]===b[k])&&!!a.timing===!!b.timing;
}
const slideSeconds=(cfg,i)=>cfg.durations?.[i]??cfg.interval;
function playerFrame(config){
 if(!deviceSlide||config?.mode!=='playlist')return null;
 const {index,next,mode}=deviceSlide;
 if(config.items[index]?.mode!==mode||!config.items[next])return null;
 const time=Math.max(0,(rgbNow()-slideAt)/1000);
 const limit=slideSeconds(config,index);
 if(index!==next&&time>=limit)return {item:config.items[next],time:time-limit,index:next,predicted:true};
 return {item:config.items[index],time,index,deviceTime:deviceTime(time)};
}
function playlistFrame(){
 if(!draftList){
   const config=listConfig();
   draftList={config,bag:drawBag(config),start:elapsed};
 }
 const state=draftList,{config,bag}=state;
 if(state.applied!==appliedMatrix){
   state.applied=appliedMatrix;
   state.linked=sameSetting(config,appliedMatrix);
 }
 if(state.linked&&deviceSlide){
   // Hold the preview during Pause. Resuming jumps to the live playhead.
   if(playing||!state.cached)state.cached=playerFrame(config);
   if(state.cached)return state.cached;
 }
 if(!bag.length)return {item:{mode:'off',brightness:config.brightness},time:0,index:-1};
 if(elapsed<state.start)state.start=elapsed;
 if(config.items.length>1){
   while(validInterval(slideSeconds(config,bag[0]))&&elapsed-state.start>=slideSeconds(config,bag[0])){
     const last=bag.shift();
     if(!bag.length)bag.push(...drawBag(config,last));
     state.start+=slideSeconds(config,last);
   }
 }
 return {item:config.items[bag[0]],time:elapsed-state.start,index:bag[0]};
}
const clockChecks=new Map();
function syncClock(timezone=Dials.defaultZone){
 if(!native)return;
 const minute=Math.floor(Date.now()/60000);
 if(clockChecks.get(timezone)===minute)return;
 if(clockChecks.size>=20)clockChecks.delete(clockChecks.keys().next().value);
 clockChecks.set(timezone,minute);
 api('clock_offset',{timezone,minute}).then(reply=>{
   if(!reply.ok||!Number.isInteger(reply.minutes)||clockChecks.get(timezone)!==minute)return;
   Dials.calibrate(timezone,minute,reply.minutes);
   if(timezone==='local'&&reply.name)localZoneName=reply.name;
   if(!visible())return;
   if($('#clock-now')&&matrix.timezone===timezone)refreshZone();
   if(playing&&!modal.open)renderFrame();
 });
}
const blankFrame=new Uint8Array(810);
let cachedSign=null;
function renderItem(item,time,fromDevice=false){
 if(item.mode==='live'){
   const connected=live.active&&live.frame;
   time=connected?Math.max(0,(rgbNow()-liveAt)/1000):0;
   item=connected?live.frame:{target:'matrix',mode:'clock',seconds:true,layout:'diagonal',brightness:item.brightness};
 }
 if(item.mode==='clock')syncClock(item.timezone);
 const moment=MatrixTiming.phase(item.timing,timed(item)&&fromDevice?deviceTime(time):time);
 return {p:item,moment,data:moment.lit?frameFor(item,moment.time):blankFrame};
}
function frameFor(p,t){
 if(p.mode==='builtin'&&current==='matrix')return Firmware.render(fwExample().id,t);
 if(p.mode==='custom'){
   if(cachedSign?.pixels!==p.pixels)cachedSign={pixels:p.pixels,data:Uint8Array.from(p.pixels.match(/../g),s=>parseInt(s,16))};
   return cachedSign.data;
 }
 if(['text','clock','levels','icon'].includes(p.mode)){
   if(p.mode==='text'&&textInvalid(p.text))return blankFrame;
   if(p.mode==='clock'||p.mode!=='levels'&&(p.motion==='still'||p.rate===0)){
     // Clock calibration can arrive mid-second. Include the displayed time,
     // not just the current second, and keep this cache to one frame.
     const key=JSON.stringify(p)+(p.mode==='clock'?Dials.time(p.timezone):'');
     if(cachedSign?.key!==key)cachedSign={key,data:Signage.render(p,t)};
     return cachedSign.data;
   }
   return Signage.render(p,t);
 }
 if(!['alternate','scroll'].includes(p.mode))return blankFrame;
 return Bands.render(p,t,animeGrid);
}
// The RGB strip can move for hundreds of frames while the sign stays put.
// Keep just the last expanded image, including layout and brightness.
const mapPixels=new Uint8Array(810);
let mapLevel=-1,mapFlat,mapWidth,mapHeight;
function expandedMap(p,data,slide){
 const flat=(hasSand(p)&&p.sandOrder==='height')||(hasMotionAxis(p)&&p.axis==='physical')||(['text','clock'].includes(p.mode)&&p.layout!=='diagonal');
 let mapTitle=flat?tr('按背盖方向显示','Lid orientation','天板と同じ向き'):tr('点阵展开','Matrix view','マトリクス展開図');
 if(p.mode==='builtin')mapTitle=stages[fwStage]+tr('示意 · ',' demo · ','見本 · ')+fwExample().label;
 if(isBand(p.mode)){
   const period=+Bands.period(p,animeGrid).toFixed(1);
   mapTitle+=tr(' · 每 '+period+' 列一条',' · Every '+period+' columns',' · '+period+' 列ごと');
 }
 if(slide){
   const {item,index,time}=slide;
   const now=item.mode==='builtin'?tr('固件动画示意','Firmware demo','ファームウェア見本'):item.mode==='live'?(live.active?tr('实时接口','Live input','ライブ入力'):tr('接口待机 · 北京时间','Standby · Beijing time','入力待機中 · 北京時間')):modes[item.mode];
   const limit=list.durations[index];
   const seconds=Math.max(1,Math.ceil(limit-time));
   const countdown=list.items.length>1&&validInterval(limit)?
     tr(' · '+seconds+' 秒后切换',' · Next in '+seconds+' s',' · '+seconds+' 秒後に切り替え'):'';
   mapTitle=(index+1)+' / '+list.items.length+' · '+now+countdown;
 }
 if(single){
   const row=slide?$('.queue-row[data-index="'+slide.index+'"]'):null;
   const marked=$('.queue-row[aria-current]');
   if(row!==marked){
     marked?.removeAttribute('aria-current');
     row?.setAttribute('aria-current','true');
   }
 }
 if($('#map-title').textContent!==mapTitle)$('#map-title').textContent=mapTitle;
 const owner=$('#fw-owner');
 if(owner){
   const label=firmwareState();
   if(owner.textContent!==label)owner.textContent=label;
 }
 const count=$('#point-count');
 if(count.hidden!==(p.mode!=='custom'))count.hidden=p.mode!=='custom';
 if(!count.hidden||timed(p)){
   const label=data.reduce((n,v)=>n+Number(!!v),0)+' / 810';
   if(count.textContent!==label)count.textContent=label;
 }
 const map=$('#map');
 if(map.width===mapWidth&&map.height===mapHeight&&mapLevel===p.brightness&&mapFlat===flat&&mapPixels.every((v,i)=>v===data[i]))return;
 Pixels.plot(map,data,[0,.57,.8,1][p.brightness],flat);
 mapWidth=map.width;mapHeight=map.height;
 mapLevel=p.brightness;mapFlat=flat;mapPixels.set(data);
}
function caption(part,colors){
 const el=$('#'+part+'-caption'),swatch=el.querySelector('i'),mode=aura[part].mode;
 const set=(selector,value)=>{
   const node=el.querySelector(selector);
   if(node.textContent!==value)node.textContent=value;
 };
 set('span',modes[mode]);
 set('code',mode==='static'?colors[0]:'');
 const changed=!!applied&&(brightnessChanged()||!matchesZone(part,applied));
 el.toggleAttribute('data-pending',changed);
 set('small',changed?pendingText():applied?tr('本次已应用','Applied','適用済み'):tr('预览','Preview','プレビュー'));
 swatch.style.background=colors.length===1?colors[0]:'linear-gradient(90deg,'+colors.join(',')+')';
 swatch.style.color=colors[0];
}
function renderFrame(){
 if(powerVisible())return;
 const stamp=$('#clock-now');
 if(stamp){
   const now=Dials.time(matrix.timezone);
   if(stamp.textContent!==now)stamp.textContent=now;
   if(zoneMinute!==Math.floor(Date.now()/60000))refreshZone();
 }
 if(current==='aura'){
   const showBoth=(wholePreview||partPreview?.includes('matrix'))&&matrix.mode!=='live';
   const source=showBoth?matrix:appliedMatrix;
   const slide=showBoth?(single&&list.preview?playlistFrame():null):playerFrame(source);
   const m=slide?.item??(source?.mode==='playlist'?null:source),now=rgbNow();
   const rendered=m&&renderItem(m,slide?.time??elapsed,!slide?.predicted);
   const times={keyboard:rgbSeconds('keyboard',now),bar:rgbSeconds('bar',now),eye:rgbSeconds('eye',now)};
   const eye=Scenes.draw(deck,aura,elapsed,(badge,strip,gain)=>{
     lid(m?'matrix':'aura',rendered?.p||matrix,elapsed,badge,rendered?.data,strip,gain);
     $('#spot-bar').style.background=strip[3];
   },times,!demo&&device.legacyStrip);
   $('#spot-keyboard').style.background=Scenes.color(aura.keyboard,.55,.6,times.keyboard);
   $('#spot-eye').style.background=eye;
   tipColor();
   return;
 }
 const slide=single&&list.preview&&list.items.length?playlistFrame():null;
 const coupled=!single&&previewTracksDevice&&timed(matrix)&&sameItem(matrixSetting(matrix),appliedMatrix);
 const selected=single&&!list.legacy&&timed(matrix)?{...matrix,timing:undefined}:matrix;
 const {p,data,moment}=renderItem(slide?.item||selected,slide?.deviceTime??slide?.time??elapsed,coupled);
 const timer=$('#matrix-timer');
 if(timer.hidden!==(!!single||!timed(matrix)))timer.hidden=!!single||!timed(matrix);
 if(!timer.hidden){
   const counter=$('#matrix-countdown'),content=MatrixTiming.countdown(matrix.timing,moment);
   if(counter.textContent!==content)counter.textContent=content;
 }
 displayedFrame=data;
 // Both views share the same RGB preview, including each zone's animation phase.
 const now=rgbNow(),times={eye:rgbSeconds('eye',now),bar:rgbSeconds('bar',now)};
 const {badge,strip,gain}=Scenes.lid(aura,elapsed,times,!demo&&device.legacyStrip);
 lid('matrix',p,elapsed,badge,data,strip,gain);
 expandedMap(p,data,slide);
 caption('eye',[badge]);
 caption('bar',strip);
 tipColor();
}
// The compositor may minimize the native window before WebKit changes
// document.visibilityState. Neither signal should affect device playback.
let presented=true,pollTimer=0,refocusing=false;
const visible=()=>presented&&!document.hidden;
// Wake for the next useful frame, not every refresh of a 240 Hz display.
// Use the monotonic clock for effects, wall time only for the clock tick.
let frameTimer=0,deadline=0;
function step(){
 anim=frameTimer=0;
 if(!playing||!visible()||powerVisible()||!dynamic()||$('dialog[open]'))return;
 const now=performance.now();
 elapsed+=(now-previous)/1000;
 previous=now;
 renderFrame();
 scheduleFrame();
}
function scheduleFrame(){
 const rgb=current==='aura'?moving(aura):lidMotion();
 const item=current==='aura'?((wholePreview||partPreview?.includes('matrix'))&&matrix.mode!=='live'?matrix:appliedMatrix):matrix;
 if(!rgb&&item?.mode==='clock'&&!timed(item)&&!(single&&list.preview)){
   deadline=performance.now()+1001-Date.now()%1000;
 }else{
   const interval=rgb?1000/22:timed(item)&&!item.rate&&!(single&&list.preview)?250:38;
   deadline=deadline?Math.max(deadline+interval,previous+interval/2):previous+interval;
 }
 frameTimer=setTimeout(()=>{
   frameTimer=0;
   if(visible()&&playing&&!powerVisible()&&!$('dialog[open]'))anim=requestAnimationFrame(step);
 },Math.max(1,Math.ceil(deadline-performance.now())));
}
function repaint(){
 syncSlide();
 cancelAnimationFrame(anim);anim=0;
 clearTimeout(frameTimer);frameTimer=0;
 schedulePoll();
 if(powerVisible()){powerPage.paint();return;}
 if(!visible())return;
 renderFrame();previous=performance.now();deadline=0;
 if(playing&&dynamic()&&!$('dialog[open]'))anim=requestAnimationFrame(step);
}
async function refocus(){
 if(!visible()||!window.rogReady||refocusing||opening||busy||$('dialog[open]'))return;
 refocusing=true;pendingTray=false;
 try{await refresh();setFooter();if(powerVisible())powerPage.update();}finally{refocusing=false;if(pendingTray)refocus();}
}
function updateVisibility(){
 repaint();
 if(visible())refocus();
 else{clearTimeout(noticeTimer);$('#notice').hidden=true;}
}
window.rogVisibility=shown=>{
 if(presented===shown)return;
 presented=shown;
 updateVisibility();
};
document.addEventListener('visibilitychange',updateVisibility);
window.addEventListener('focus',refocus);
let pendingTray=false;
window.rogLightsChanged=()=>{
 pendingTray=true;
 if(!visible()||!window.rogReady||refocusing||opening||busy||$('dialog[open]'))return;
 refocus();
};
document.addEventListener('close',()=>{if(!$('dialog[open]')){repaint();if(pendingTray)refocus();}},true);
const modal=$('#dialog'), content=$('#dialog-body'), actions=$('#dialog-actions');
const close=()=>{if(!busy)modal.close();};
const issue=msg=>{$('#dialog-error').textContent=msg;$('#dialog-error').hidden=false;};
let dialogOrigin=null;
modal.addEventListener('close',()=>{
 if(modal.open)return;
 $('#device').setAttribute('aria-expanded','false');
 // Menu items are hidden once the dialog opens. Return to the gear, not
 // to an invisible button. Respect a newly focused editor on commit.
 if(dialogOrigin?.isConnected&&(document.activeElement===document.body||modal.contains(document.activeElement))){
   dialogOrigin.focus({preventScroll:true});
 }
 dialogOrigin=null;
});
function show(title,html,buttons=[],panel=''){
 if(!modal.open){
   const active=document.activeElement;
   dialogOrigin=$('#settings-panel').contains(active)?$('#settings'):active;
 }
 modal.dataset.panel=panel;
 if(panel!=='device'){
   modal.style.removeProperty('left');modal.style.removeProperty('top');
   $('#device').setAttribute('aria-expanded','false');
 }
 $('#notice').hidden=true;
 $('#dialog-title').textContent=title;
 $('#dialog-error').hidden=true;
 content.innerHTML=html;
 actions.replaceChildren();
 for(const [label,handler,primary] of buttons){
   const e=document.createElement('button');e.textContent=label;e.className=primary?'primary':'secondary';
   e.onclick=handler;actions.append(e);
 }
 if(!modal.open)modal.showModal();
 content.scrollTop=0;
 // Replacing an existing sheet (e.g. a delete prompt) can detach the
 // focused control. Never autoselect a destructive or write action.
 if(!modal.contains(document.activeElement)&&!$('#close').disabled)$('#close').focus({preventScroll:true});
}
$('#close').onclick=close;
modal.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
modal.addEventListener('click',e=>{
 if(e.target!==modal)return;
 const r=modal.getBoundingClientRect();
 if(e.clientY<r.top||e.clientY>r.bottom||e.clientX<r.left||e.clientX>r.right)close();
});
const startupTitle=()=>tr('启动设置','Startup','起動設定');
function placeDevice(){
 if(!modal.open||modal.dataset.panel!=='device')return;
 const fromSettings=deviceAnchor===$('#settings');
 const anchor=deviceAnchor.getBoundingClientRect();
 const left=fromSettings?anchor.right-modal.offsetWidth+4:anchor.left-8;
 modal.style.left=Math.max(12,Math.min(left,innerWidth-modal.offsetWidth-12))+'px';
 modal.style.top=Math.max(10,Math.min(anchor.bottom+8,innerHeight-modal.offsetHeight-10))+'px';
}
let deviceAnchor=$('#device'),deviceVisit=0;
function deviceInfo(){
 const line=(glyph,name,id,found)=>'<div class="device-line">'+icon(glyph)+'<div><b>'+name+'</b><code>'+id+
   '</code></div><span class="link-state" data-linked="'+!!found+'">'+(found?tr('已识别','Detected','検出済み'):demo?tr('仅预览','Preview only','プレビューのみ'):tr('未识别','Not detected','未検出'))+'</span></div>';
 const level=device.brightness;
 const accessLabel=demo?tr('仅预览','Preview only','プレビューのみ'):unlocked?
   (device.autoAccess?tr('免密已连接','Auto-connected','自動接続済み'):tr('本次已解锁','Unlocked','ロック解除済み')):
   tr('未连接','Disconnected','未接続');
 const meters=level==null?tr('未知','Unknown','不明'):'<span class="meter">'+[1,2,3].map(n=>'<i class="'+(n<=level?'lit':'')+'"></i>').join('')+'</span>'+level+' / 3';
 const openSettings='<button id="to-startup" class="quiet">'+icon('power')+startupTitle()+icon('next')+'</button>';
 show(tr('设备详情','Device','デバイス情報'),
   '<div class="model-summary"><div><strong>'+(device.hostIssue?tr('预览机型','Preview model','プレビュー機種','預覽機型'):'ROG Strix SCAR 18')+'</strong><small>G835LW</small></div><span class="link-state" data-linked="'+unlocked+'">'+accessLabel+'</span></div>'+
   (device.hostIssue?'<p class="host-note">'+hostNotice()+'</p>':'')+
   '<div class="device-lines">'+line('keyboard',tr('Aura 灯光控制器','Aura RGB','Aura ライティング'),'0b05:19b6',device.aura)+
   line('matrix',tr('AniMe Vision 点阵','AniMe Vision','AniMe Vision'),'0b05:193b',device.matrix)+
   '<div class="device-line">'+icon('sun')+'<b>'+tr('键盘亮度','Keyboard brightness','キーボードの明るさ')+'</b><span class="device-level" title="'+tr('系统记录的亮度','Last reported by the system','システムが記録した明るさ')+'">'+meters+'</span></div></div>'+
   (demo?'':'<div class="device-foot">'+(device.remembered?'<button class="quiet" id="grant-settings">'+icon('shield')+tr('管理授权','Manage access','権限管理')+'</button>':'')+openSettings+'</div>'),
   [[tr('重新检测','Rescan','再検出'),async()=>{
      const refreshButton=actions.querySelector('.secondary'),visit=++deviceVisit;
      refreshButton.disabled=true;
      const reply=await refresh();
      if(visit!==deviceVisit||!modal.open||modal.dataset.panel!=='device')return;
      deviceInfo();setFooter();
      if(!reply.ok)issue(reply.error);
      actions.querySelector('.secondary').focus({preventScroll:true});
    }]],'device');
 actions.firstChild.insertAdjacentHTML('afterbegin',icon('reset'));
 const version=document.createElement('div');
 version.className='device-version';
 version.innerHTML='<small></small><button id="show-licenses" class="quiet">'+
   tr('GPLv3 · 无担保','GPLv3 · No warranty','GPLv3 · 無保証','GPLv3 · 不提供擔保')+icon('next')+'</button>';
 version.querySelector('small').textContent=$('h1').title+' · '+tr('社区项目','Community project','コミュニティ版','社群專案');
 version.querySelector('button').onclick=showLicenses;
 actions.prepend(version);
 if(!demo)$('#to-startup').onclick=startupDialog;
 if($('#grant-settings'))$('#grant-settings').onclick=manageGrant;
 $('#device').setAttribute('aria-expanded',String(deviceAnchor===$('#device')));
 placeDevice();
}
async function showLicenses(){
 ++deviceVisit;
 const docs=[
   ['gpl','GPLv3','LICENSE'],
   ['notices',tr('版权与来源','Credits','著作権と出典','著作權與來源'),'COPYRIGHT.md · THIRD_PARTY.md'],
   ['mpl','MPL 2.0','MPL-2.0.txt'],
   ['ofl','OFL 1.1','PIXEL-FONTS-OFL.txt']
 ];
 const title=tr('软件许可','Licenses','ライセンス','軟體授權');
 const back=()=>{deviceInfo();$('#show-licenses').focus({preventScroll:true});};
 show(title,
   '<p>'+tr('本项目由社区独立开发，未经华硕背书。主程序仅适用 GPL 第 3 版，不提供担保。第三方素材沿用各自许可。',
     'Independent community project, unaffiliated with and not endorsed by ASUS. GPL version 3 only, without warranty. Third-party assets keep their own licenses.',
     'ASUS とは提携関係のない非公式のコミュニティプロジェクトです。GPL 第3版のみ適用、無保証。第三者の素材には各ライセンスが適用されます。',
     '本專案由社群獨立開發，未獲華碩背書。主程式僅適用 GPL 第 3 版，不提供擔保。第三方素材沿用各自授權。')+'</p>'+
   '<div class="choice" role="group" aria-label="'+title+'">'+docs.map(([key,label])=>
     '<button data-license="'+key+'" aria-pressed="'+(key==='gpl')+'">'+label+'</button>').join('')+
   '</div><pre id="license-text" tabindex="0" role="region"></pre>',
   [[tr('返回设备详情','Back to device','デバイス情報に戻る','返回裝置資訊'),back]],'licenses');
 const text=$('#license-text'), buttons=all('[data-license]');
 let files=null,selected=docs[0];
 function render(){
   const [key,label,filename]=selected;
   const file=files?.ok&&typeof files[key]==='string'&&files[key].trim()?files[key]:null;
   text.setAttribute('aria-label',label);
   text.setAttribute('aria-busy',String(!!native&&!files));
   // Show bundled documents verbatim. No HTML, Markdown or external links.
   text.textContent=file||(native&&!files?tr('正在读取…','Loading…','読み込み中…','讀取中…'):
     tr('请查阅源码包中的文件','See the file in the source archive','ソース内のファイルをご確認ください','請查閱原始碼中的檔案')+'\n'+filename);
   text.scrollTop=0;
 }
 buttons.forEach((button,i)=>button.onclick=()=>{
   selected=docs[i];
   for(const b of buttons)b.setAttribute('aria-pressed',String(b===button));
   render();
 });
 render();
 if(native){
   files=await api('licenses');
   if(text.isConnected&&modal.open)render();
 }
}
$('#device').setAttribute('aria-haspopup','dialog');
$('#device').setAttribute('aria-expanded','false');
window.addEventListener('resize',placeDevice);
window.addEventListener('scroll',placeDevice,{passive:true});
async function openDevice(anchor){
 if(modal.open)return;
 deviceAnchor=anchor;
 const visit=++deviceVisit;
 deviceInfo();
 const r=await refresh();
 if(visit!==deviceVisit||!modal.open||modal.dataset.panel!=='device')return;
 setFooter();
 if(r.ok){
   const active=modal.contains(document.activeElement)&&document.activeElement.id;
   deviceInfo();
   if(active)document.getElementById(active)?.focus({preventScroll:true});
 }else issue(r.error);
}
$('#device').onclick=()=>openDevice($('#device'));
const partKeys=[...keys,'matrix'];
const partName=k=>k==='matrix'?tr('点阵','Matrix','マトリクス','點陣'):names[k];
const partNames=selected=>selected.map(partName).join(' + ');
function partsOf(p){
 if(p.target==='matrix')return ['matrix'];
 if(p.target==='parts')return partKeys.filter(k=>k==='matrix'?!!p.matrix:!!p.zones[k]);
 return p.target==='combo'?partKeys:keys;
}
// Only complete RGB presets own the shared brightness and hardware mode.
// A partial preset never stores the other lights, even while editing them.
function selectedEffect(pair,selected){
 const rgb=keys.filter(k=>selected.includes(k)), panel=selected.includes('matrix');
 if(!rgb.length)return panel?pair.matrix:null;
 if(rgb.length===keys.length)return panel?pair:pair.aura;
 const scene=asScene(pair.aura);
 const result={target:'parts',zones:Object.fromEntries(rgb.map(k=>[k,scene[k]]))};
 if(panel)result.matrix=pair.matrix;
 return result;
}
const presetDescription=p=>p.target==='parts'?partNames(partsOf(p)):p.target==='combo'?
 scopeLabel('combo')+' · '+titleFor(p.aura)+' + '+titleFor(p.matrix):
 (p.target==='logo'?names.eye:scopeLabel(p.target))+' · '+titleFor(p);
const pinLabel=()=>tr('固定到托盘','Pin to tray','トレイに固定','釘選到系統匣');
const pinCount=()=>presets.filter(x=>x.pinned).length;
function scopeChoice(caption){
 const tiles=partKeys.map(key=>{
   const glyph=icon(key);
   return '<button type="button" data-part="'+key+'" aria-pressed="false">'+glyph+'<span>'+partName(key)+'</span>'+icon('check')+'</button>';
 }).join('');
 return '<div class="preset-scope" role="group" aria-label="'+caption+'">'+
   '<div class="scope-label">'+caption+'<small id="scope-info" role="status"></small></div>'+
   '<div class="scope-zones">'+tiles+'</div></div>';
}
// Save accepts any subset. Apply can narrow the set but never silently add
// an excluded area. With live input, the matrix must remain a single preset.
function bindScope(initial,{allowed=partKeys,separate=false,classic=false}={},changed){
 const buttons=all('#dialog .scope-zones button');
 const picked=new Set(initial);
 const paint=()=>{
   for(const btn of buttons){
     const key=btn.dataset.part;
     btn.disabled=!allowed.includes(key);
     btn.setAttribute('aria-pressed',String(picked.has(key)));
   }
   const empty=!picked.size;
   $('#scope-info').textContent=empty?tr('至少选一项','Select at least one','1つ以上選択','至少選一項'):picked.size+' / 4';
   $('#scope-info').classList.toggle('empty-scope',empty);
   changed(partKeys.filter(k=>picked.has(k)));
 };
 for(const btn of buttons)btn.onclick=()=>{
   const key=btn.dataset.part;
   if(btn.disabled||busy)return;
   if(classic){
     picked.clear();
     for(const k of key==='matrix'?['matrix']:keys)picked.add(k);
   }else if(picked.has(key))picked.delete(key);
   else{
     if(separate){
       if(key==='matrix')picked.clear();
       else picked.delete('matrix');
     }
     picked.add(key);
   }
   paint();
 };
 paint();
}
$('#save').onclick=()=>{
 const pair=combo(), matrixIssue=inputIssue('matrix');
 const classic=!!native?.browser;
 const exclusive=containsLive(pair.matrix);
 const limit=classic?tr('分区预设请使用桌面应用。','Use the desktop app for individual zones.','部分保存にはデスクトップアプリをご利用ください。','分區預設請使用桌面應用程式。'):
   matrixIssue||(exclusive?tr('实时接口需单独保存。','Save live input separately.','ライブ入力は単独で保存します。','即時介面需單獨儲存。'):'');
 const currentRecord=presets.find(r=>r.id===loadedPreset)||activeRecord();
 const source=currentRecord&&[current,'combo','parts'].includes(currentRecord.config.target)&&
   !(currentRecord.pinned&&containsLive(pair[current]))?currentRecord:null;
 const original=source?partsOf(source.config):null;
 const needsMatrix=original?.includes('matrix');
 const incompatible=(classic&&source?.config.target!==current)||needsMatrix&&(matrixIssue||exclusive&&original.length>1);
 const defaults=limit?(current==='matrix'?['matrix']:keys):partKeys;
 const initial=original&&!incompatible?original:defaults;
 let selection=initial;
 let saving=false,asNew=false,symbol=presetSymbol(source),manual=false;
 let tagPicked=false,pinOverride;
 const selectedConfig=()=>selectedEffect(pair,selection);
 const updatable=()=>!asNew&&source&&!incompatible;
 const record=()=>updatable()&&field.value.trim()===source.name?source:null;
 const save=async()=>{
   if(saving||!selection.length)return;
   const name=field.value.trim(),previous=record();
   if(!name){issue(tr('请为预设起一个名字。','Enter a preset name.','プリセット名を入力してください。'));field.focus();return;}
   saving=true;submit.disabled=true;
   const config=selectedConfig();
   const r=await api('save',{name,icon:symbol,config,pinned:pin.checked,key:previous?.id});
   saving=false;submit.disabled=false;
   if(!r.ok){issue(r.error);return;}
   presets=r.presets;setCount();
   loadedPreset=presets.find(item=>item.name===name)?.id;
   if(!asNew&&previous&&preferredPreset===previous.id)preferredPreset=loadedPreset;
   wholePreview=config.target==='combo';
   partPreview=config.target==='parts'?partsOf(config):null;
   if(partPreview&&current==='matrix'&&!config.matrix)leaveScope();
   if(partPreview&&current==='aura'&&!partPreview.includes(zone))zone=focus=partPreview[0];
   close();draw();
   hint(demo?tr('已暂存至本次预览。','Saved for this preview.','このプレビューに保存しました。'):tr('已保存到我的预设。','Preset saved.','プリセットを保存しました。'));
 };
 const other=tr('另存为','Save as','別名で保存','另存新檔');
 const pick=tr('选择图标','Choose icon','アイコンを選択','選擇圖示');
 const nameLabel=tr('预设名称','Preset name','プリセット名','預設名稱');
 show(tr('保存预设','Save preset','プリセットを保存'),
   '<div class="name-line"><button id="preset-icon" aria-controls="preset-symbols" aria-expanded="false" title="'+pick+'"></button>'+
   '<input type="text" maxlength="24" id="preset-name" aria-label="'+nameLabel+'" autocomplete="off" placeholder="'+tr('输入名称或选择下方标签','Enter a name or choose a tag','名前を入力するかタグを選択','輸入名稱或選擇下方標籤')+'"></div>'+
   '<div id="preset-symbols" hidden></div><div class="preset-tags">'+symbols.map(s=>'<button data-tag="'+s+'">'+tagName(s)+'</button>').join('')+'</div>'+
   scopeChoice(tr('保存灯区','Save zones','保存するエリア','儲存燈區'))+
   '<div id="scope-hint" class="meta" hidden></div>'+
   '<label class="pin-toggle"><input type="checkbox" id="pin-save">'+pinLabel()+'</label>',
   [[tr('取消','Cancel','キャンセル'),close],[tr('保存','Save','保存'),save,true]],'save');
 const field=$('#preset-name'),pin=$('#pin-save'),submit=$('#dialog-actions .primary');
 const alt=document.createElement('button');
 alt.id='save-as';alt.className='quiet';alt.textContent=other;
 actions.prepend(alt);
 const glyph=$('#preset-icon'),options=$('#preset-symbols');
 const chips=$('#dialog-body .preset-tags'),tags=all('#dialog-body [data-tag]');
 const hideIcons=()=>{options.hidden=true;chips.hidden=false;options.replaceChildren();glyph.setAttribute('aria-expanded','false');};
 const sync=()=>{
   $('#dialog-error').hidden=true;
   const previous=record();
   alt.hidden=!previous;
   submit.textContent=previous?tr('更新预设','Update preset','上書き保存','更新預設'):tr('保存','Save','保存');
   glyph.innerHTML=icon(symbol)+icon('down');
   glyph.setAttribute('aria-label',pick+' · '+tagName(symbol));
   for(const chip of tags)chip.setAttribute('aria-pressed',String(chip.textContent===field.value.trim()));
   submit.disabled=saving||!selection.length;
   const hasLive=selection.length>0&&containsLive(selectedConfig());
   pin.parentElement.hidden=pin.disabled=demo||!resident||hasLive;
   // Explicit choices win. Preserve prior pins on edits and never infer a
   // new shortcut just because the user typed a name that matches a tag.
   pin.checked=pin.disabled?!!previous?.pinned&&!hasLive:(pinOverride??previous?.pinned??tagPicked);
   const reason=$('#scope-hint');
   reason.hidden=!limit;
   reason.textContent=limit;
 };
 glyph.onclick=()=>{
   if(!options.hidden){hideIcons();return;}
   glyph.setAttribute('aria-expanded','true');
   options.hidden=false;chips.hidden=true;
   options.innerHTML=symbols.map(k=>'<button data-symbol="'+k+'" aria-pressed="'+(symbol===k)+'" title="'+tagName(k)+'" aria-label="'+tagName(k)+'">'+icon(k)+'</button>').join('');
   for(const button of options.children)button.onclick=()=>{
     symbol=button.dataset.symbol;manual=true;hideIcons();sync();glyph.focus();
   };
   options.querySelector('[aria-pressed=true]').focus();
 };
 options.onkeydown=e=>{
   if(e.key==='Escape'){e.preventDefault();hideIcons();glyph.focus();}
 };
 options.onfocusout=e=>{
   if(e.relatedTarget&&e.relatedTarget!==glyph&&!options.contains(e.relatedTarget))hideIcons();
 };
 for(const button of tags)button.onclick=()=>{
   symbol=button.dataset.tag;manual=false;tagPicked=true;field.value=tagName(symbol);
   hideIcons();sync();field.focus();field.select();
 };
 field.value=updatable()?source.name:'';
 alt.onclick=()=>{
   asNew=true;tagPicked=false;pinOverride=undefined;
   hideIcons();field.value='';sync();field.focus();
 };
 bindScope(initial,{allowed:matrixIssue?keys:partKeys,separate:exclusive,classic},next=>{
   selection=next;
   sync();
 });
 pin.onchange=()=>{pinOverride=pin.checked;sync();};
 field.oninput=()=>{
   const tag=tagFor(field.value);
   tagPicked=false;
   if(tag&&!manual)symbol=tag;
   sync();
 };
 field.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)save();};
 field.focus();field.select();
};
function library({query='',offset=0,focusId}={}){
 const title=tr('我的预设','Presets','プリセット');
 if(!presets.length){
   const add=tr('保存预设','Save preset','プリセットを保存');
   show(title,'<div class="empty">'+icon('bookmark')+'<b>'+tr('还没有预设','No presets yet','プリセットはありません')+'</b>'+
     (powerVisible()||$('#save').disabled?'<span class="meta">'+tr('调好灯效后，点击“保存预设”即可在这里找到它。','Use Save preset to keep an effect here.','ライトを調整してから「プリセットを保存」を選択してください。')+'</span>':
       '<button id="first-preset" class="secondary">'+icon('add')+add+'</button>')+'</div>',[],'library');
   const first=$('#first-preset');
   if(first)first.onclick=()=>$('#save').click();
   return;
 }
 const pinning=resident&&!demo;
 const caption=tr('选择预设以预览','Select to preview','選んでプレビュー','選擇預設以預覽');
 const counter=pinning?'<span>'+icon('pin')+tr('托盘','Tray','トレイ','系統匣')+' <output>'+pinCount()+'</output></span>':'';
 const label=tr('搜索预设','Search presets','プリセットを検索','搜尋預設');
 const find=presets.length>6||query?'<label class="preset-find">'+icon('search')+'<input id="preset-search" type="search" autocomplete="off" aria-label="'+label+'" placeholder="'+label+'"></label>':'';
 const selected=activeRecord();
 show(title,'<div class="preset-tools">'+find+'<div class="row meta">'+caption+counter+'</div></div>'+
   '<div id="preset-list"></div><p id="preset-none" role="status" hidden>'+tr('没有匹配的预设','No matching presets','該当するプリセットはありません','沒有符合的預設')+'</p>',[],'library');
 const list=$('#preset-list'),search=$('#preset-search');
 let restore;
 for(const record of presets){
   const p=record.config;
   const el=document.createElement('div');el.className='preset';
   const pin=pinning&&!containsLive(p)&&p.target!=='logo'?'<button class="icon-btn pin">'+icon('pin')+'</button>':'';
   const remove=tr('删除预设','Delete preset','プリセットを削除');
   const current=selected?.id===record.id&&!dark;
   const mark=current?'<span class="preset-active">'+icon('check')+tr('当前','Current','使用中','目前')+'</span>':'';
   el.classList.toggle('in-use',current);
   el.innerHTML='<button class="load"><span class="preset-glyph">'+icon(presetSymbol(record))+colorStrip(p)+'</span>'+
     '<span class="preset-info"><span class="preset-title"><strong>'+fmt(record.name)+'</strong>'+mark+'</span><small>'+fmt(presetDescription(p))+'</small></span></button>'+
     pin+'<button class="icon-btn remove" title="'+remove+'" aria-label="'+fmt(remove+' · '+record.name)+'">'+icon('delete')+'</button>';
   const load=el.querySelector('.load');
   load.title=caption+' · '+record.name;
   load.onclick=()=>{
     if(native?.browser&&p.target==='parts'){
       issue(tr('请在桌面应用中打开分区预设。','Open partial presets in the desktop app.','部分保存した設定はデスクトップアプリで開いてください。','請在桌面應用程式開啟分區預設。'));
       return;
     }
     loadedPreset=record.id;loadConfig(p);close();
     hint(tr("已载入预览，尚未应用。","Preview loaded. Select Apply to use it.","プレビューに読み込みました。まだ適用されていません。"));
   };
   const toggle=el.querySelector('.pin');
   if(toggle){
     const paint=pinned=>{
       toggle.title=pinned?tr('从托盘取消固定','Unpin from tray','トレイから解除','從系統匣取消釘選'):pinLabel();
       toggle.setAttribute('aria-label',toggle.title+' · '+record.name);
       toggle.setAttribute('aria-pressed',String(pinned));
     };
     paint(!!record.pinned);
     toggle.onclick=async()=>{
       if(toggle.getAttribute('aria-busy')==='true')return;
       toggle.setAttribute('aria-busy','true');
       const r=await api('pin',{key:record.id,pinned:toggle.getAttribute('aria-pressed')!=='true'});
       toggle.removeAttribute('aria-busy');
       if(r.ok)presets=r.presets;
       if(!toggle.isConnected)return;
       if(!r.ok){issue(r.error);return;}
       $('#dialog-error').hidden=true;
       paint(!!presets.find(row=>row.id===record.id)?.pinned);
       $('.preset-tools output').textContent=pinCount();
     };
   }
   const trash=el.querySelector('.remove');
   if(focusId===record.id)restore=trash;
   trash.onclick=()=>{
     const resume={query:search?.value,offset:content.scrollTop,focusId:record.id};
     show(tr("删除预设","Delete preset","プリセットを削除"),'<p></p><p class="meta">'+tr('设备上的灯光不会改变。','The device lighting will stay as it is.','デバイスのライトは変わりません。')+'</p>',[[tr("取消","Cancel","キャンセル"),()=>library(resume)],[tr("删除","Delete","削除"),async()=>{
       const confirm=actions.querySelector('.primary');
       confirm.disabled=true;
       const r=await api('remove',{key:record.id});
       confirm.disabled=false;
       if(!r.ok){if(confirm.isConnected)issue(r.error);return;}
       presets=r.presets;setCount();showCurrent();
       if(confirm.isConnected)library(resume);
     },true]]);
     content.querySelector('p').textContent=tr('确定删除「'+record.name+'」？','Delete “'+record.name+'”?','「'+record.name+'」を削除しますか？','確定刪除「'+record.name+'」？');
     actions.querySelector('.secondary').focus();
   };
   list.append(el);
 }
 if(search){
   // Keep a long library steady while typing and pinning. Searching never
   // selects a preset or sends a command to the device.
   const rows=Array.from(list.children);
   const matches=rows.map((el,i)=>[presets[i].name,presetDescription(presets[i].config),partNames(partsOf(presets[i].config))].join(' ').toLowerCase());
   search.value=query;
   search.oninput=()=>{
     const needle=search.value.trim().toLowerCase();
     rows.forEach((el,i)=>el.hidden=!matches[i].includes(needle));
     $('#preset-none').hidden=rows.some(el=>!el.hidden);
     content.scrollTop=0;
   };
   search.onkeydown=e=>{
     if(e.isComposing)return;
     if(e.key==='Escape'&&search.value){e.preventDefault();search.value='';search.oninput();}
     if(e.key==='Enter')list.querySelector('.preset:not([hidden]) .load')?.click();
   };
   search.oninput();
   if(!restore)search.focus({preventScroll:true});
 }
 content.scrollTop=offset;
 restore?.focus({preventScroll:true});
}
$('#library').onclick=async()=>{
 if(!demo&&native?.browser){
   const r=await api('list');
   if(r.ok){presets=r.presets;setCount();}
   else{hint(r.error,true);return;}
 }
 library();
};
$('#device').addEventListener('keydown',ev=>{if(ev.key==='ArrowDown'){ev.preventDefault();$('#device').click();}});
function summary(p){
 if(p.target==='combo'||(p.target==='parts'&&p.matrix)){
   const m=p.matrix;
   const label=m.mode==='clock'?tr('时区','Time zone','タイムゾーン'):tr('内容','Content','内容','內容');
   const detail=m.mode==='playlist'?playlistSummary(m):m.mode==='text'?m.text:m.mode==='icon'?icons[m.icon]:m.mode==='clock'?zoneTitle(m.timezone):'';
   return summary(p.aura||{target:'parts',zones:p.zones})+'<div class="dialogbox"><div><span>'+pages.matrix+'</span><strong>'+fmt(modes[m.mode])+' · '+m.brightness+' / 3</strong></div>'+(detail?'<div><span>'+label+'</span><strong>'+fmt(detail)+'</strong></div>':'')+'</div>';
 }
 const info=[],changes=p.target==='matrix'?[]:rgbChanges();
 if(p.target==='aura'||p.target==='parts'){
   const scene=p.zones||asScene(p);
   for(const k of keys){
     if(!scene[k])continue;
     const z=scene[k],color=z.mode==='off'?'':useColor(z.mode)||z.palette==='mono'?z.color:palettes[z.palette];
     const palette=z.mode==='wave'&&z.palette==='rainbow'?'':color;
     info.push([names[k],[modes[z.mode],palette,directed(z.mode)?dirs[z.direction]:''].filter(Boolean).join(' · '),k]);
   }
   if(p.target==='aura'&&synced(scene)&&info.every(row=>row[1]===info[0][1])){
     info.splice(0,info.length,['RGB · '+tr('全部灯区','All zones','全エリア','全部燈區'),info[0][1],changes.find(k=>keys.includes(k))]);
   }
   if(p.target==='aura'&&moving(scene))info.push([tr("播放方式","Playback","再生方法"),p.mode==='scene'?(resident?tr("后台持续播放","Background","バックグラウンド"):tr("窗口内持续播放","While the window is open","ウィンドウを開いている間")):tr("设备自带 · ","Firmware · ","ファームウェア · ")+speeds[p.speed]]);
 }else{
   info.push([tr("点阵模式","Matrix mode","表示モード"),modes[p.mode]]);
   if(p.mode==='playlist'){
     info.push([tr("播放方式","Playback","再生方法"),playlistInfo(p)]);
     info.push([tr("内容","Slides","再生項目"),playlistSummary(p)]);
     if(p.syncIcon)info.push([tr("像素图标","Icons","アイコン"),tr("跟随文字动效","Match text animation","テキストの動きに合わせる")]);
     if(p.items.some(item=>item.mode==='live'))info.push([tr("实时接口","Live input","ライブ入力"),tr("仅在对应时段接受本机当前账户的点阵消息","Only receives local updates during this slide","この項目の再生中のみローカル入力を受信")]);
     if(p.items.some(item=>item.mode==='builtin'))info.push([tr("交给固件","Firmware","ファームウェア"),tr("此项播放设备自带动画，预览仅为示意","Plays a built-in effect. Preview is illustrative.","内蔵アニメを再生します。プレビューはイメージです。")]);
   }
   if(timed(p))info.push([tr('间歇显示','Intermittent','間欠表示','間歇顯示'),MatrixTiming.durationLabel(p.timing)]);
   if(p.mode==='text')info.push([tr("文字" ,"Text","テキスト"),p.text],[tr("字体与字号","Font and size","フォントとサイズ"),textFaces[p.face]+' · '+textSizes[p.size]+tr("号","","")]);
   if(isBand(p.mode))info.push([tr("方向","Direction","方向"),bandDirs(p)[p.direction]],[tr("倾角与宽度","Angle and width","角度と幅"),p.angle+'° · '+p.width+tr(" 列"," columns"," 列")],[tr("间隔","Spacing","間隔"),p.gap?p.gap+tr(" 列"," columns"," 列"):tr("自动","Auto","自動")],[tr("暗部到亮部","Brightness range","明るさの範囲"),p.floor+' – '+p.peak],[tr("速度","Speed","速度"),rateLabel(p)]);
   if(p.mode==='icon')info.push([tr("图标","Icon","アイコン"),icons[p.icon]]);
   if(p.mode==='custom')info.push([tr("点亮灯珠","Lit LEDs","点灯数"),p.pixels.match(/../g).filter(c=>c!=='00').length+' / 810']);
   if(p.mode==='builtin')info.push([tr("应用内容","Action","適用内容"),tr("恢复设备控制，保留原有固件主题","Return control to the current firmware theme","現在の内蔵テーマに戻す")]);
   if(p.mode==='live')info.push([tr("可接收","Receives","入力"),tr("本机当前账户的点阵消息，包括亮度 1–3 档","Local updates, including brightness (1–3)","ローカル入力と明るさ（1〜3）")]);
   if(p.mode==='clock'){
     info.push([tr('时区','Time zone','タイムゾーン'),(p.timezone==='local'?tr('电脑 · ','System · ','PC · '):'')+zoneTitle(p.timezone)+' · '+Dials.offset(p.timezone)]);
     info.push([tr('格式','Format','形式'),p.seconds?tr("时分秒","HH:mm:ss","時分秒"):tr("时分","HH:mm","時分")]);
     info.push([tr("数字样式","Numerals","数字の書体"),faces[p.face]+' · '+sizes[p.size]]);
   }
   if(p.mode==='text'||p.mode==='icon'){
     info.push([tr("动效","Animation","アニメーション"),(p.rate?movementName(p):tr("静止","Still","静止"))+(p.invert?tr(" · 反色"," · Inverted"," · 反転"):'')]);
     if(p.rate&&hasMotionAxis(p))info.push([tr("动效方向","Motion axis","動きの方向"),motionAxes[p.axis]]);
     if(p.rate&&hasSand(p))info.push([tr("落点顺序","Fill order","順序"),sandChoices(p)[p.sandOrder]]);
   }
 }
 if(p.brightness)info.push([tr("亮度","Brightness","明るさ"),p.brightness+' / 3','brightness']);
 return '<div class="dialogbox">'+info.map(([a,b,k])=>'<div'+(k&&changes.includes(k)?' data-pending':'')+'><span>'+fmt(a)+'</span><strong dir="auto">'+fmt(b)+'</strong></div>').join('')+'</div>';
}
function confirmRGB(){
 const changes=rgbChanges();
 const scope=tr('三个 RGB 区域一起写入，点阵不变。','All three RGB zones will be written together. The matrix stays unchanged.','RGB の全3エリアをまとめて適用します。マトリクスは変更しません。','三個 RGB 區域一起寫入，點陣不變。');
 if(!applied)return tr('设备无法读回当前灯效。应用会覆盖键盘、底部灯带和背盖徽标，点阵不变。','The device cannot report its current effects. Applying replaces the keyboard, light bar and lid logo. The matrix stays unchanged.','現在のライト設定を読み取れません。キーボード、ライトバー、天板ロゴを上書きします。マトリクスは変更しません。','裝置無法讀取目前燈效。套用會覆寫鍵盤、底部燈條和上蓋標誌，點陣不變。');
 return (changes.length?pendingText()+' · '+changeText(changes)+'\n':'')+scope;
}
function authSummary(){
 if(unlocked||device.autoAccess)return '';
 const note=tr('请在 Ubuntu 系统窗口授权。控制中心不保存密码。','Authorize in the Ubuntu dialog. This app never stores your password.','Ubuntu の認証画面で許可してください。パスワードは保存しません。','請在 Ubuntu 系統視窗授權。控制中心不會儲存密碼。');
 return '<div class="permission-note"><div>'+icon('shield')+'<span>'+note+'</span></div>'+
   (device.canRemember?'<label><input id="remember-access" type="checkbox" checked aria-describedby="grant-scope">'+tr('为当前账户记住灯控授权','Remember lighting access for this account','このアカウントでライト制御の許可を記憶')+'</label>':'')+
   '<small id="grant-scope"></small></div>';
}
function updateScope(){
 const note=$('#grant-scope');
 if(!note)return;
 note.textContent=$('#remember-access')?.checked?
   tr('重启后仍有效。本机活跃桌面下，同一账户的程序也可控灯。可在设置中撤销。','Remains active after restart. Other apps in your active local account can control the lights. Revoke in Settings.','再起動後も有効です。使用中のローカルアカウントのアプリも操作できます。設定で取り消せます。','重新啟動後仍有效。本機使用中的同一帳號下，其他程式也能控制燈光。可在設定中撤銷。'):
   resident?tr('本次授权持续到从托盘退出控制中心。','Access lasts until you quit from the tray.','トレイから終了するまで有効です。'):
   tr('本次授权持续到关闭最后一个控制窗口。','Access ends when the last control window closes.','すべての操作画面を閉じるまで有効です。');
}
function waitingForAccess(active){
 busy=active;
 $('#close').disabled=active;
 access({});setFooter();
}
function waitMessage(auth){
 show(auth?tr('等待系统认证','Waiting for Ubuntu','認証待ち'):tr('正在应用','Applying','適用中'),
   '<div class="waiting"><span class="spinner"></span><span>'+
   (auth?tr('请在 Ubuntu 的认证窗口中确认。','Confirm in the Ubuntu authentication dialog.','Ubuntu の認証画面で確認してください。'):tr('正在发送到灯光控制器…','Sending to device…','デバイスに送信中…'))+'</span></div>');
}
function manageGrant(){
 if(busy||opening||!device.remembered)return;
 show(tr('灯控授权','Lighting access','ライト制御の許可'),'<p>'+tr('此账户已记住灯控授权。撤销后将断开本次设备连接，停止软件动画。预设会保留，下次应用时需要重新认证。','Revoking access ends this device session and stops software effects. Presets are kept. Ubuntu will ask again when you next apply.','取り消すと接続とソフトウェアの動作が終了します。プリセットは残り、次回の適用時に認証が必要です。')+'</p>',
 [[tr('取消','Cancel','キャンセル'),close],[tr('撤销授权','Revoke access','許可を取り消す'),async()=>{
    if(busy)return;
    waitingForAccess(true);waitMessage(true);
    const r=await api('forget');
    waitingForAccess(false);access(r);close();setFooter();
    if(r.ok){applied=null;appliedMatrix=null;draw();}
    hint(r.ok?tr('已撤销灯控授权。','Lighting access revoked.','ライト制御の許可を取り消しました。'):r.error,!r.ok);
 },true]]);
}
$('#dark').onclick=async()=>{
 if(busy||opening||rechecking||!canDark)return;
 busy=true;access({});setFooter();
 const r=await api('toggle_dark');
 busy=false;access(r);setFooter();repaint();
 if(!r.ok||r.warning)hint(r.error||r.warning,true);
 if(Number.isInteger(r.revision))revision=r.revision;
 if(pendingTray||!r.ok)refocus();
};
// Reconcile with the actual merged result, not the snapshot that was on
// screen when the user opened the dialog. Retain unrelated pending edits.
function acceptParts(p,reply){
 const before=cleanDraft.aura?asScene(JSON.parse(cleanDraft.aura)):applied;
 const after=reply.activeEffects?.aura;
 if(!after){pendingTray=true;return;}
 rememberRGB(after,reply);hardware=0;
 for(const k of keys){
   if(p.zones[k]||!before||sameSetting(aura[k],before[k])){
     aura[k]=copy(applied[k]);draftAt[k]=appliedAt;
   }
 }
 if(!before||aura.brightness===before.brightness)aura.brightness=applied.brightness;
 if(zone==='all'&&!synced(aura))zone=focus=Object.keys(p.zones)[0];
 cleanDraft.aura=JSON.stringify(applied);
}
$('#apply').onclick=()=>{
 if(demo){deviceInfo();return;}
 if(busy||opening||rechecking||invalid()||!canApply())return;
 const editing=loadedPreset||activeRecord()?.id;
 const selected=partPreview||(both()?partKeys:null);
 const pair=selected?copy(combo()):null,needsAuth=!unlocked&&!device.autoAccess;
 let p=selected?selectedEffect(pair,selected):copy(setting());
 const label=needsAuth?tr('授权并应用','Authorize & apply','認証して適用'):tr('确认应用','Confirm','確定');
 const details=()=>{
   // Keep scope and consent visible. Don't repeat editing hints (such as
   // stripe pitch or font choice) in the confirmation sheet.
   const notes=[];
   if(!selected&&p.target==='aura')notes.push(confirmRGB());
   if(p.target==='matrix'&&rgbChanges().length)notes.push(tr('仅应用点阵。RGB 更改仍保留在草稿中。','Applies the matrix only. RGB edits remain in preview.','マトリクスのみ適用します。RGB の変更は下書きのままです。','僅套用點陣。RGB 變更仍保留在草稿中。'));
   if(!selected&&p.target==='matrix'&&(['live','off','builtin'].includes(p.mode)||
      p.mode==='playlist'&&(containsLive(p)||list.legacy&&p.items.some(timed))))notes.push(explain());
   return summary(p)+(notes.length?'<p>'+fmt(notes.join('\n')).replaceAll('\n','<br>')+'</p>':'');
 };
 const quick=directApply();
 const previous=quick?copy(dailyEffects[current]):null;
 const send=async()=>{
   if(busy||opening||!p)return;
   if(p.target==='parts'&&!dailyEffects.aura&&!applied){
     show(tr('尚未设置 RGB','Set up RGB first','RGB を設定してください','尚未設定 RGB'),
       '<p>'+tr('为了保留未选灯区，请先应用一次完整 RGB 灯效。','Apply all three RGB zones once so the app can preserve the other lights.','他のライトを維持するには、先に RGB 全体を一度適用してください。','為了保留未選燈區，請先套用一次完整 RGB 燈效。')+'</p>',
       [[tr('取消','Cancel','キャンセル'),close],[pages.aura,()=>{partPreview=null;wholePreview=false;close();selectPage('aura');},true]]);
     return;
   }
   const remember=!!$('#remember-access')?.checked;
   waitingForAccess(true);
   let warning='';
   if(!unlocked){
     opening=true;setFooter();waitMessage(needsAuth);
     const connection=await api(remember?'remember':'connect');
     opening=false;access(connection);
     const fault=deviceProblem();
     if(!connection.ok||!unlocked||fault){
       waitingForAccess(false);close();
       hint(fault||connection.error||tr('设备未连接。','Not connected.','未接続です。'),true);
       return;
     }
     warning=connection.warning;
   }
   if(!quick)waitMessage(false);
   const r=await api(p.target==='parts'?'apply_parts':p.target==='combo'?'apply_combo':'apply',{config:p});
   waitingForAccess(false);access(r);
   if(r.ok){
     undoApply=quick&&Number.isInteger(r.revision)&&r.activeEffects?.[current]&&!sameSetting(previous,p)?
       {target:current,revision:r.revision,sent:r.activeEffects[current],previous}:null;
     if(p.target==='parts')acceptParts(p,r);
     else if(p.target!=='matrix'){rememberRGB(p.aura||p,r);resetDraft(appliedAt);markClean('aura');}
     if(p.target==='matrix'||p.matrix){
       appliedMatrix=p.mode==='live'?live.frame:p.matrix||p;
       elapsed=0;previewTracksDevice=true;draftList=null;if(single)list.preview=list.items.length>1;markClean('matrix');
     }
     if(Number.isInteger(r.revision))revision=r.revision;
     if(editing)loadedPreset=preferredPreset=editing;
     wholePreview=false;partPreview=null;
     close();draw();
     if(r.warning||warning)hint(r.warning||warning,true);
     else if(p.target==='parts')hint(partNames(partsOf(p))+' · '+tr('已应用','Applied','適用済み','已套用'));
     else hint(p.target==='combo'?tr('已应用 RGB + 点阵。','RGB + Matrix applied.','RGB + マトリクスを適用しました。','已套用 RGB + 點陣。'):p.mode==='live'?tr("已开启本机接口，等待内容更新。","Live input enabled. Waiting for updates.","ライブ入力を開始しました。更新を待っています。"):titleFor(p)+tr(" · 已发送到设备。"," · Applied"," · 適用済み"));
   }else{
     show(tr("未完成应用","Could not apply","適用できませんでした"),'<p id="reason"></p>',[[tr("知道了","OK","閉じる"),close,true]]);
     $('#reason').textContent=r.error;setFooter();pendingTray=true;
   }
 };
 if(quick){
   $('#shell').inert=true;
   send().finally(()=>{
     $('#shell').inert=false;
     if(!modal.open)reFocus('#apply');
     if(pendingTray)refocus();
   });
   return;
 }
 show(tr('确认应用灯效','Apply lighting','ライト設定の適用'),'<div class="review-effects">'+(selected?scopeChoice(tr('应用灯区','Apply to','適用エリア','套用燈區')):'')+'<div id="scope-review">'+details()+'</div></div>'+authSummary(),
 [[tr('取消','Cancel','キャンセル'),close],[label,send,true]],'apply');
 if(selected){
   bindScope(selected,{allowed:selected},next=>{
     p=selectedEffect(pair,next);
     $('#dialog-actions .primary').disabled=!p||!!(p.matrix&&joinIssue());
     $('#scope-review').innerHTML=p?details():'';
   });
 }
 if($('#remember-access'))$('#remember-access').onchange=updateScope;
 updateScope();
};
// Use a one-shot timer only while a stream is visible. There is no heartbeat
// to maintain for a minimized desktop window or a static preview.
const canPoll=()=>(!powerVisible()||((deviceSlide||live.active)&&powerPage?.wantsStream()))&&visible()&&!demo&&unlocked&&!busy&&!opening&&!checking&&
 (Object.keys(running).length||live.active)&&!$('dialog[open]');
function schedulePoll(){
 if(!canPoll()){clearTimeout(pollTimer);pollTimer=0;return;}
 // The tray already tells us which slide comes next. Reconcile just
 // after the transition, plus the usual health check for long slides.
 // Keep the short interval for live inputs and older tray versions.
 const remaining=slideAt+deviceSlide?.interval*1000-performance.now();
 const delay=live.active?600:!deviceSlide?4000:Number.isFinite(remaining)?
   Math.min(4000,Math.max(250,remaining+100)):600;
 if(!pollTimer)pollTimer=setTimeout(pollStreams,delay);
}
async function pollStreams(){
 pollTimer=0;
 if(!canPoll())return;
 checking=true;
 const generation=deviceSlide?.generation;
 const r=await api('stream_status');
 checking=false;
 if(!busy&&visible()){
   access(r);setFooter();
   if(generation!==deviceSlide?.generation||Number.isInteger(r.revision)&&revision!==r.revision)await refresh();
   if(playing&&!anim&&!frameTimer&&(r.live?.active||deviceSlide))repaint();
   if(!r.ok&&r.unlocked===false)hint(r.error,true);
 }
}
function showRestored(r){
 const done=r.restored||{};
 if(done.matrix){
   appliedMatrix=copy(done.matrix);previewTracksDevice=true;
   loadPanel(done.matrix);
 }
 if(done.aura){
   rememberRGB(done.aura,r);aura=copy(applied);resetDraft(appliedAt);
   scale=aura.brightness;
   hardware=appliedHardware;
   zone=synced(aura)?'all':'keyboard';focus='keyboard';
 }
 if(done.aura)markClean('aura');
 if(done.matrix)markClean('matrix');
 if(done.aura||done.matrix){
   elapsed=0;draw();
   hint(tr((r.shared?'已同步当前':'已恢复')+[done.aura?' RGB 灯光':'',done.matrix?'点阵':''].filter(Boolean).join('和')+'。',
           r.shared?'Current effects synced.':'Saved effects restored.',r.shared?'適用中のライトと同期しました。':'保存したライトを復元しました。'));
 }
 if(r.warning)hint(r.warning,true);
}
function startupDialog(){
 if(demo){
   show(startupTitle(),'<p>'+(hostNotice()||tr('请从应用菜单打开控制中心来设置启动方式。','Open ROG Linux Control Center from the app menu to change startup settings.','アプリメニューから開くと起動方法を変更できます。'))+'</p>',[[tr('知道了','OK','閉じる'),close,true]]);
   return;
 }
 if(opening||busy){hint(tr('请在认证或应用完成后再试。','Wait for the current action to finish.','処理が終わってからお試しください。'),true);return;}
 const token=++startupRequest;
 show(startupTitle(),'<p class="meta">'+tr('正在读取设置…','Loading…','読み込み中…')+'</p>',[],'startup');
 api('startup').then(r=>{
   if(!modal.open||modal.dataset.panel!=='startup'||token!==startupRequest)return;
   const initial=r.ok?r.mode:'off';
   let mode=initial;
   const choices=[
     ['login','power',tr('登录时启动托盘','Start tray at login','ログイン時に常駐','登入時啟動系統匣'),['login','tray'].includes(initial)],
     ['recover','reset',tr('恢复上次灯效','Restore last effects','前回のライトを復元','還原上次燈效'),['login','open'].includes(initial)]
   ];
   const rows=choices.map(([key,glyph,title,checked])=>'<label class="startup-option"><input type="checkbox" value="'+key+'" '+(checked?'checked':'')+' aria-describedby="restore-note">'+icon(glyph)+'<span>'+title+'</span><b aria-hidden="true"></b></label>').join('');
   const notes={
     login:tr('登录后在后台恢复灯效。','Restore lighting in the background at login.','ログイン時にバックグラウンドで復元します。','登入後在背景還原燈效。'),
     open:tr('手动打开控制中心时恢复灯效。','Restore lighting when you open the app.','アプリを手動で開くと復元します。','手動開啟控制中心時還原燈效。'),
     tray:tr('登录后管理合盖动作，保留设备当前灯光。','Manage lid actions at login. Leave lighting unchanged.','ログイン時にカバー動作のみ管理します。','登入後管理上蓋動作，保留裝置目前的燈光。'),
     off:tr('手动启动，保留设备当前灯光。','Start manually. Leave lighting unchanged.','手動で起動し、ライトは変更しません。','手動啟動，保留裝置目前的燈光。')
   };
   const effects=r.planned||r.effects||{};
   function item(id){
     const p=effects[id];
     let name;
     if(!p)name=tr('不更改','Leave unchanged','変更しない','不變更');
     else if(p.mode==='scene'){
       const groups=new Map();
       for(const k of keys){
         const effect=p[k].mode;
         if(!groups.has(effect))groups.set(effect,[]);
         groups.get(effect).push(names[k]);
       }
       name=groups.size===1?modes[p.keyboard.mode]:[...groups].map(([effect,areas])=>
         areas.join(tr('与',' + ','・'))+' · '+modes[effect]).join(' / ');
     }
     else if(p.mode==='playlist')name=modes.playlist+' · '+playlistInfo(p);
     else name=modes[p.mode];
     return '<div class="startup-effect">'+icon(id==='aura'?'keyboard':'matrix')+'<span>'+pages[id]+'</span><strong>'+fmt(name)+'</strong>'+
       (p?.brightness?'<small>'+p.brightness+'/3</small>':'')+'</div>';
   }
   const liveTip=tr('实时接口不会自动开启。','Live input stays off at startup.','ライブ入力は自動で開始されません。');
   const warnLive=live.active||[appliedMatrix,dailyEffects.matrix,setting('matrix')].some(m=>m&&containsLive(m));
   const body='<div role="group" aria-label="'+startupTitle()+'" class="startup-list">'+rows+'</div>'+
     '<p id="restore-note" aria-live="polite"></p><div id="restore-summary">'+item('aura')+item('matrix')+
     (warnLive?'<p class="startup-foot">'+liveTip+'</p>':'')+'</div>'+
     '<label id="restore-clear" hidden><input type="checkbox">'+tr('同时清除恢复记录，保留我的预设','Also clear restore history, keeping presets','復元履歴も削除する（プリセットは保持）','同時清除還原紀錄，保留我的預設')+'</label>';
   const save=async()=>{
     const btn=$('#dialog-actions .primary');
     btn.disabled=true;
     const clear=['off','tray'].includes(mode)&&$('#restore-clear input').checked;
     const result=await api('set_startup',{mode,clear});
     if(!modal.open||modal.dataset.panel!=='startup'||token!==startupRequest)return;
     if(!result.ok){btn.disabled=false;issue(result.error||tr('保存失败。','Could not save.','保存できません。'));return;}
     close();hint(tr('启动设置已保存。','Startup settings saved.','起動設定を保存しました。'));
   };
   show(startupTitle(),body,[[tr('取消','Cancel','キャンセル'),close],[tr('保存设置','Save','保存'),save,true]],'startup');
   function update(){
     const login=$('.startup-option [value=login]').checked,restore=$('.startup-option [value=recover]').checked;
     mode=login?(restore?'login':'tray'):(restore?'open':'off');
     const locked=restore&&!unlocked;
     $('#dialog-actions .primary').disabled=locked||(!r.ok&&(restore||!$('#restore-clear input').checked));
     $('#restore-note').textContent=locked?tr('首次应用灯效后可启用恢复。','Apply an effect before enabling restore.','ライトを適用した後に復元を有効にできます。','首次套用燈效後可啟用還原。'):
       restore&&!device.autoAccess?tr('自动恢复需要记住灯控授权。','Automatic restore requires remembered access.','自動復元には権限の記憶が必要です。','自動還原需要記住燈控授權。'):notes[mode];
     $('#restore-summary').hidden=!restore;
     $('#restore-clear').hidden=restore||(r.ok&&!Object.keys(r.effects||{}).length);
     if(restore)$('#restore-clear input').checked=false;
   }
   all('.startup-option input,#restore-clear input').forEach(b=>b.onchange=update);
   update();
   if(!r.ok)issue(r.error||tr('无法读取启动设置。','Could not read settings.','設定を読み込めません。'));
   else if(['login','tray'].includes(mode)&&!r.registered)issue(tr('登录入口缺失，点击保存设置即可重建。','Save again to recreate the missing login entry.','保存するとログイン項目を再作成します。'));
 });
}
setupAppearance(theme=>native&&!native.browser?api('theme',{theme}):Promise.resolve({ok:true}),light=>{
 deck.daylight(light);lid.daylight(light);
 // Repaint a static or paused map without advancing the animation.
 if(mapLevel>=0)Pixels.plot($('#map'),mapPixels,[0,.57,.8,1][mapLevel],mapFlat);
});
let startupRequest=0;
$('#startup').onclick=startupDialog;
$('#settings-device').onclick=()=>openDevice($('#settings'));
$('#settings-access').onclick=manageGrant;
$('#settings-icon').onclick=()=>{
 if(opening||busy||demo||!resident||!native||native.browser)return;
 appIconDialog({api,show,issue,lock:waitingForAccess});
};
$('#settings-backup').onclick=()=>{
 if(opening||busy||demo||!resident)return;
 backupDialog({api,show,close,issue,hint,lock:waitingForAccess,
   canReplace:()=>!powerPage?.hasEdits(),
   restored:async language=>{
     const list=await api('list');
     if(list.ok){presets=list.presets;setCount();}
     loadedPreset=null;preferredPreset=null;
     await changeLanguage(language,false);
     if(powerVisible())await powerPage.update();
     if(!list.ok)hint(list.error,true);
     else hint(tr('设置已恢复。','Settings restored.','設定を復元しました。','設定已還原。'));
   }
 });
};
$('#language').onchange=e=>changeLanguage(e.currentTarget.value,true);
async function changeLanguage(language,persist){
 const picker=$('#language');
 if(language===RogLocale.current())return;
 if(!RogLocale.set(language)){picker.value=RogLocale.current();return;}
 $('#notice').hidden=true;
 leavePreview();
 if(authError)authError=tr('设备未解锁。','Device locked.','デバイスはロックされています。');
 if(statusError)statusError=tr('获取设备状态失败。','Could not read device status.','デバイスの状態を取得できません。');
 const position=elapsed,bag=draftList;
 draw();elapsed=position;draftList=bag;
 access({});updateDeviceLabel();repaint();
 if(persist&&native&&!native.browser&&!demo){
   picker.disabled=true;
   const response=await api('language',{language});
   picker.disabled=false;
   if(!response.ok)hint(tr('本次已切换语言，无法保存偏好。','Language changed for this window only.','このウィンドウでのみ言語を変更しました。'),true);
 }
};
// A parked window owns no settings. Only view choices leave the web process.
// Compare all editors locally, including the single-mode draft behind a queue,
// because the applied config omits hidden fields (e.g. an inactive text style).
let parkBaseline=null;
function editorSnapshot(){
 const m=single||{matrix,schedules,look,rates,fx,layouts,autoText,followIcon,lastManualZone,snapshot};
 return JSON.stringify([aura,hardware,m.matrix,m.schedules,m.look,m.rates,m.fx,m.layouts,
   m.autoText,m.followIcon,m.lastManualZone,m.snapshot,lastContent,fwStage,fwIndex,
   list&&listConfig()]);
}
window.rogParkState=()=>{
 if(!window.rogParkReady||!playing||busy||opening||checking||rechecking||refocusing||
    Object.keys(pending).length||undoApply||loadedPreset||partPreview||wholePreview||
    $('dialog[open],#settings-panel:not([hidden]),#hex.invalid,.q-drag')||
    document.activeElement?.matches('input,textarea,select,[contenteditable]'))return null;
 if(editorSnapshot()!==parkBaseline||single&&!sameSetting(matrixSetting(matrix),editorInitial))return null;
 const power=powerPage?powerPage.parkState():savedPowerView;
 if(powerPage&&!power)return null;
 return {page:powerVisible()?'power':current,zone,focus,power,
         index:single?list.index:-1,standalone:!!list&&!single,preview:!!single&&list.preview};
};
function restoreView(view){
 if(!['matrix','aura','power'].includes(view?.page))return;
 if(keys.includes(view.zone))zone=focus=view.zone;
 else if(view.zone==='all'&&synced(aura)){
   zone='all';
   if(keys.includes(view.focus))focus=view.focus;
 }
 if(single){
   if(view.standalone===true)leaveList();
   else if(Number.isInteger(view.index)&&list.items[view.index]){
     editSlide(view.index,view.preview===true&&list.items.length>1);
   }
 }
 savedPowerView=view.power||null;
 // The startup status already includes the current tray selection.
 if(view.page==='matrix')current='matrix';
 draw();
 if(view.page==='power')selectPage('power');
 if(view.page==='matrix'&&single)
   $('#queue-rows [aria-pressed=true]')?.scrollIntoView({block:'nearest'});
}
(async()=>{
 const restoredView=window.rogParkRestore;
 // First connection can be asynchronous while the controls are editable.
 // Never accept a change made during startup as the pristine snapshot.
 let interacted=false;
 const markInteraction=()=>{interacted=true;};
 const interactions=['click','input','change'];
 for(const event of interactions)document.addEventListener(event,markInteraction,true);
 const initialState=await refresh();
 if(device.brightness>=1&&device.brightness<=3)scale=aura.brightness=device.brightness;
 const s=await api('list');if(s.ok){presets=s.presets;setCount();}else hint(s.error,true);
 draw();
 window.rogReady=true;
 if(initialState.activeEffects){
   showRestored({restored:initialState.activeEffects,auraElapsed:initialState.auraElapsed,shared:true});
   if(live.active&&live.frame&&!deviceSlide){appliedMatrix=live.frame;repaint();}
 }
 if(!restoredView&&!demo&&device.autoAccess&&!unlocked&&(device.aura||device.matrix))await unlock();
 markClean('aura');markClean('matrix');
 showCurrent();
 for(const event of interactions)document.removeEventListener(event,markInteraction,true);
 if(!interacted)parkBaseline=editorSnapshot();
 if(restoredView)restoreView(restoredView);
 else if(window.rogOpenPower)selectPage('power');
 else if(window.rogOpenMatrix){
   // Opening the text editor must not replace a slide in a restored playlist.
   leaveList();selectPage('matrix');chooseMode('text');
 }
 window.rogParkReady=true;
})();
})();
