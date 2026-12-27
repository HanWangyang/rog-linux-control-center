'use strict';

/* Appearance is independent of the hardware blackout and all light profiles. */
window.setupAppearance=(save,changed)=>{
 const root=document.documentElement;
 const buttons=[...document.querySelectorAll('#theme-options button')];
 const media=window.matchMedia('(prefers-color-scheme: dark)');
 let systemDark=window.rogSystemDark??media.matches;
 let mode=window.rogInitialTheme||'dark';
 function render(){
   root.dataset.appearance=mode;
   const theme=mode==='system'?(systemDark?'dark':'light'):mode;
   if(theme!==root.dataset.theme){
     root.dataset.theme=theme;
     changed(theme==='light');
   }
   for(const button of buttons)button.setAttribute('aria-pressed',String(button.dataset.appearanceChoice===mode));
 }
 window.rogThemeChanged=dark=>{systemDark=dark;if(mode==='system')render();};
 if(window.rogSystemDark===undefined)media.addEventListener('change',e=>window.rogThemeChanged(e.matches));
 let pending=false;
 for(const button of buttons)button.onclick=async()=>{
   const next=button.dataset.appearanceChoice;
   if(next===mode||pending)return;
   pending=true;
   try{
     if(!(await save(next)).ok)throw new Error();
     mode=next;
     render();
   }catch{
     window.rogNotice(tr('未能保存外观设置','Could not save appearance','外観を保存できませんでした','無法儲存外觀設定'),true);
   }finally{pending=false;}
 };
 render();
};

/* Personal PNGs change the application identity only, never a light zone. */
(() => {
 const $=selector=>document.querySelector(selector);
 const brand=$('.brand img'),favicon=$('link[rel="icon"]');
 const original=brand.getAttribute('src'),originalTab=favicon.getAttribute('href');
 const png=url=>typeof url==='string'&&url.startsWith('data:image/png;base64,');
 function apply(url){
   window.rogCustomIcon=url;
   brand.src=url||original;
   favicon.href=url||originalTab;
 }
 if(png(window.rogCustomIcon))apply(window.rogCustomIcon);
 window.appIconDialog=({api,show,issue,lock})=>{
   const title=$('#settings-icon span').textContent;
   const name=tr('弯刃','Talon','曲刃','彎刃');
   const label=tr('自定义','Custom','カスタム','自訂');
   const messages={
     invalid:tr('无法读取图片。请选择 PNG、JPG 或 SVG 文件。','Choose a readable PNG, JPG or SVG image.','読み込める PNG、JPG、SVG 画像を選択してください。','無法讀取圖片。請選擇 PNG、JPG 或 SVG 檔案。'),
     conflict:tr('已有同名图标，未覆盖。','An existing icon with the same name was left unchanged.','同名のアイコンがあるため、上書きしませんでした。','已有同名圖示，未覆寫。'),
     storage:tr('无法保存图标，请检查目录权限和可用空间。','Could not save the icon. Check folder permissions and free space.','保存できません。フォルダーの権限と空き容量を確認してください。','無法儲存圖示，請檢查資料夾權限和可用空間。'),
     busy:tr('请等当前操作完成。','Wait for the current action to finish.','処理が終わるまでお待ちください。','請等目前操作完成。')
   };
   show(title,'<div class="app-icons" role="group" aria-labelledby="dialog-title">'+
     '<button id="icon-reset"><img alt=""><span>'+name+'</span><small>'+tr('默认','Default','標準','預設')+'</small></button>'+
     '<button id="icon-pick" aria-haspopup="dialog"><img alt="" hidden>'+icon('picture')+'<span>'+label+'</span><small></small></button></div>',[],'app-icon');
   const reset=$('#icon-reset'),pick=$('#icon-pick'),image=pick.querySelector('img');
   const choices=[[reset,'default','icon_reset'],[pick,'custom','icon_pick']];
   reset.querySelector('img').src=original;
   function update(){
     const selected=png(window.rogCustomIcon)?'custom':'default';
     for(const [button,kind] of choices)button.setAttribute('aria-pressed',String(kind===selected));
     const custom=selected==='custom';
     image.hidden=!custom;
     pick.querySelector('i').hidden=custom;
     if(custom)image.src=window.rogCustomIcon;
     else image.removeAttribute('src');
     pick.querySelector('small').textContent=custom?tr('更换图片','Change image','画像を変更','更換圖片'):'PNG · JPG · SVG';
   }
   async function choose(button,kind,operation){
     if(button.disabled||button!==pick&&button.getAttribute('aria-pressed')==='true')return;
     lock(true);
     for(const [option] of choices)option.disabled=true;
     $('#dialog-error').hidden=true;
     try{
       const result=await api(operation);
       if(!result.ok){issue(messages[result.code]||result.error||messages.storage);return;}
       if(result.cancelled)return;
       if(kind==='default'?result.icon!=='':!png(result.icon)){issue(messages.invalid);return;}
       apply(result.icon);
       update();
     }catch{
       issue(messages.storage);
     }finally{
       lock(false);
       for(const [option] of choices)option.disabled=false;
       button.focus({preventScroll:true});
     }
   }
   for(const [button,kind,operation] of choices)button.onclick=()=>choose(button,kind,operation);
   update();
 };
})();

/* Backups are selected by GTK. Only a fixed summary crosses into the web view. */
window.backupDialog = async function({api,show,close,issue,hint,lock,restored,canReplace}){
 const $=selector=>document.querySelector(selector);
 const title=tr('备份与恢复','Backup & restore','バックアップと復元','備份與還原');
 const cancel=tr('取消','Cancel','キャンセル','取消');
 const actions={
  export:['export',tr('导出备份','Export backup','バックアップを書き出す','匯出備份')],
  import:['import',tr('从文件恢复','Restore from file','ファイルから復元','從檔案還原')],
  undo:['reset',tr('撤回上次恢复','Undo last restore','前回の復元を取り消す','復原上次還原')]
 };
 const messages={
  version:tr('不支持这个备份版本。','Unsupported backup version.','未対応のバックアップ形式です。','不支援此備份版本。'),
  invalid:tr('备份内容无效或过大，未导入。','Invalid or oversized backup. Nothing imported.','ファイルが無効か大きすぎます。','備份內容無效或過大，未匯入。'),
  busy:tr('请等开盖恢复和当前操作完成。','Wait for the lid or other operation to finish.','カバー復帰や処理の完了をお待ちください。','請等開蓋還原和目前操作完成。'),
  changed:tr('设置已变化，请重新选择备份。','Settings changed. Select the backup again.','設定が変わりました。選び直してください。','設定已變更，請重新選取備份。'),
  conflict:tr('本机同名文件已被占用，已停止恢复。','A local file conflicts with the restore.','既存のファイルと競合するため復元を中止しました。','本機檔案衝突，已停止還原。'),
  location:tr('请在应用配置目录外选择本地文件。','Choose a local file outside the settings folder.','設定フォルダー外のローカルファイルを選んでください。','請選取設定目錄以外的本機檔案。'),
  suffix:tr('请使用 .json 扩展名。','Use a .json filename.','拡張子を .json にしてください。','請使用 .json 副檔名。'),
  rollback:tr('写入中断，请检查配置目录中的备份。','Write interrupted. Check the backups in your settings folder.','書き込みが中断されました。設定フォルダーのバックアップを確認してください。','寫入中斷，請檢查設定目錄中的備份。'),
  connection:tr('无法确认恢复结果，请重开控制中心核对。','Reopen the app to check the restore result.','アプリを再度開いて設定を確認してください。','請重新開啟控制中心確認還原結果。')
 };
 const report=r=>issue(messages[r.code]||r.error||tr('请检查文件和本机配置后重试。','Check the file and local settings.','ファイルとローカル設定を確認してください。','請檢查檔案和本機設定後重試。'));
 const modal=$('#dialog');
 let prepared=false;
 modal.addEventListener('close',()=>{if(prepared)api('backup_cancel');},{once:true});
 async function run(op){
   lock(true);
   $('#dialog-error').hidden=true;
   const buttons=Array.from(modal.querySelectorAll('[data-backup],#dialog-actions button'));
   buttons.forEach(el=>el.disabled=true);
   try{return await api('backup_'+op);}
   finally{lock(false);buttons.forEach(el=>el.disabled=false);}
 }
 function menu(hasUndo){
   const text=tr('包含预设、托盘固定项、启动恢复记录、合盖设置与语言。','Includes presets, tray pins, startup history, lid settings and language.','プリセット、ピン留め、起動時の復元履歴、カバー設定、言語を含みます。','包含預設、系統匣釘選項目、啟動還原紀錄、上蓋設定與語言。');
   const note=tr('文件含自定义文字和图案，不含授权。','Contains your text and artwork. Permissions are excluded.','文字と絵柄が含まれます。権限は保存されません。','檔案包含自訂文字和圖案，不含授權。');
   const items=Object.entries(actions).filter(([key])=>key!=='undo'||hasUndo);
   show(title,'<p class="backup-caption">'+text+'</p><div class="backup-list">'+
     items.map(([key,[glyph,label]])=>'<button class="secondary" data-backup="'+key+'">'+icon(glyph)+label+icon('next')+'</button>').join('')+
     '</div><p class="meta">'+note+'</p>',[],'backup');
   for(const button of modal.querySelectorAll('[data-backup]')){
     button.onclick=async()=>{
       const key=button.dataset.backup;
       if(key!=='export'&&!canReplace()){
         issue(tr('请先保存或撤销合盖设置的修改。','Save or discard your lid edits first.','カバー設定の変更を保存または破棄してください。','請先儲存或捨棄上蓋設定的修改。'));return;
       }
       const r=await run(key);
       if(!r.ok){report(r);return;}
       if(r.cancelled)return;
       if(r.saved){close();hint(tr('备份已导出。','Backup exported.','書き出しました。','已匯出備份。'));return;}
       prepared=true;
       confirm(key,r.summary,hasUndo);
     };
   }
 }
 function confirm(key,s,hasUndo){
   const profile={
    auto:tr('合盖继续运行','Keep running','動作を継続','闔蓋繼續執行'),
    awake:tr('先锁屏再合盖','Lock before closing','ロック後に閉じる','先鎖定再闔蓋'),
    sleep:tr('合盖睡眠','Sleep','スリープ','闔蓋睡眠'),
    system:tr('跟随系统','System default','システム設定','依系統設定')
   };
   const mode={
    login:tr('登录时恢复灯效','Restore at login','ログイン時に復元','登入時還原燈效'),
    tray:tr('仅启动托盘','Tray only','常駐のみ','僅啟動系統匣'),
    open:tr('打开时恢复灯效','Restore on launch','起動時に復元','開啟時還原燈效'),
    off:tr('手动启动','Manual','手動起動','手動啟動')
   };
   const rows=[
    [tr('预设','Presets','プリセット','預設'),(s.existing??'—')+' → '+s.count+'  ·  '+tr('固定','Pinned','ピン留め','釘選')+' '+s.pinned],
    [tr('接通电源','Plugged in','電源接続時','接上電源'),profile[s.ac]],
    [tr('使用电池','On battery','バッテリー時','使用電池'),profile[s.battery]],
    [tr('启动','Startup','起動','啟動'),mode[s.mode]],
    [tr('语言','Language','言語','語言'),Array.from($('#language').options).find(o=>o.value===s.language).text]
   ];
   const note=s.existing===null?
     tr('本机设置损坏。将先单独保存原文件，再用备份替换。此次无法一键撤回。','Local settings are damaged. Originals will be kept separately. This restore cannot be undone in the app.','設定が破損しています。元ファイルを別に保存してから復元します。この操作は取り消せません。','本機設定損壞。將先另存原始檔，再以備份取代。此次無法一鍵復原。'):
     tr('替换已保存的设置，保留一份还原副本。当前灯效不变。','Replaces saved settings and keeps an undo copy. Current lighting stays on its existing scene.','設定を置き換え、元の設定を保存します。現在のライトは変わりません。','取代已儲存的設定並保留一份還原副本。目前燈效不變。');
   const back=async()=>{prepared=false;await run('cancel');menu(hasUndo);};
   const apply=async()=>{
     prepared=false;
     const r=await run('commit');
     if(!r.ok){menu(hasUndo);report(r);return;}
     close();
     if(r.unchanged){hint(tr('与当前设置一致。','Settings already match.','現在と同じ設定です。','與目前設定一致。'));return;}
     await restored(r.language);
   };
   show(actions[key][1],'<dl class="backup-summary">'+rows.map(([a,b])=>'<dt>'+a+'</dt><dd>'+b+'</dd>').join('')+
     '</dl><p class="meta">'+note+'</p>',[[cancel,back],[tr('确认恢复','Restore','復元する','確認還原'),apply,true]],'backup');
 }
 show(title,'<p class="meta">'+tr('正在读取设置…','Loading…','読み込み中…','正在讀取設定…')+'</p>',[],'backup');
 const state=await run('status');
 if(state.ok)menu(state.previous);else report(state);
};
