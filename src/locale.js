/* Only interface strings pass through this module. Presets, drawings, text
   and IPC payloads retain their original values. */
(() => {
'use strict';
const languages=['zh-CN','en','ja','zh-TW'];
let index=Math.max(0,languages.indexOf(window.rogInitialLanguage));
// zh-TW uses a separate table for existing labels. Newly written templates
// can pass an explicit fourth string instead of matching a dynamic message.
const tr=window.tr=(zh,en,ja,tw)=>index===1?en:index===2?ja:
 index===3?(tw??window.rogTaiwan?.(zh)??zh):zh;
// Cache one table per language, retaining the reference held by event handlers.
window.localized=make=>{
 const cache=[];
 const get=()=>cache[index]??=make();
 return new Proxy(Array.isArray(get())?[]:{},{
   get:(_,key)=>Reflect.get(get(),key),
   has:(_,key)=>Reflect.has(get(),key),
   ownKeys:()=>Reflect.ownKeys(get()),
   getOwnPropertyDescriptor:(_,key)=>{
     const d=Reflect.getOwnPropertyDescriptor(get(),key);
     if(!d)return;
     if(Array.isArray(get())&&key==='length')return {...d,writable:true};
     return {...d,configurable:true};
   }
 });
};
const labels=[
 ['#theme-title','界面外观','Appearance','外観','介面外觀'],
 ['[data-appearance-choice=system] span','跟随系统','System','システム','跟隨系統'],
 ['[data-appearance-choice=light] span','浅色','Light','ライト','淺色'],
 ['[data-appearance-choice=dark] span','深色','Dark','ダーク','深色'],
 ['#language-toggle b','语言','Language','言語','語言'],
 ['#settings-device','设备详情','Device details','デバイス情報','裝置資訊'],
 ['#settings-access','管理授权','Manage access','権限管理','管理授權'],
 ['#settings-icon span','应用图标','App icon','アプリアイコン','應用程式圖示'],
 ['h1','控制中心','Linux Control Center','コントロールセンター'],
 ['nav [data-page=aura]','RGB 灯光','RGB Lighting','RGB ライティング'],
 ['nav [data-page=matrix]','AniMe 点阵','AniMe Matrix','AniMe マトリクス'],
 ['nav [data-page=power]','电源与合盖','Power & Lid','電源とカバー'],
 ['#settings-backup span','备份与恢复','Backup & restore','バックアップと復元','備份與還原'],
 ['#startup span','启动设置','Startup','起動設定'],
 ['#library .caption','我的预设','Presets','プリセット'],
 ['#matrix-replay span','重播','Replay','再生'],
 ['#draw-hint','逐点绘制','Edit pixels','ドット編集'],
 ['#eye-caption','徽标','Logo','ロゴ'],
 ['#bar-caption','灯带','Bar','ライトバー'],
 ['#goto-eye .lid-action','调节徽标','Edit logo','ロゴを調整'],
 ['#goto-bar .lid-action','调节灯带','Edit bar','ライトバーを調整'],
 ['#playlist-mode','轮播','Playlist','プレイリスト'],
 ['#reset','恢复默认','Reset','初期化'],
 ['#recheck','重新检测','Rescan','再検出'],
 ['#undo-apply','撤销应用','Undo apply','適用を戻す','復原套用'],
 ['#use-scroll','改用滚动','Use scroll','スクロールに変更'],
 ['#save','保存预设','Save preset','プリセットを保存']
];
const tags=[
 ['#settings','设置','Settings','設定','設定'],
 ['#matrix-tabs','播放方式','Playback','再生方法','播放方式'],
 ['#matrix-replay','重播预览','Replay preview','プレビューを再生','重播預覽'],
 ['nav','灯光区域','Lighting zones','ライトのエリア'],
 ['#stage','灯效预览','Lighting preview','ライトのプレビュー'],
 ['#editor','灯光设置','Lighting settings','ライトの設定'],
 ['#deck','枪神 18 俯视图，键盘下方是掌托和触控板。机身四边的灯带和散光均可选中。','SCAR 18 keyboard and touchpad. Select the keyboard or the light bar around the chassis.','SCAR 18 のキーボードとタッチパッド。キーボードまたは本体外周のライトバーを選べます。'],
 ['#lid','背盖预览，左下为点阵，右上为徽标，下沿为底部灯带','Lid preview. Matrix on the left, logo on the right, light bar below.','天板プレビュー。左下にマトリクス、右上にロゴ、下端にライトバー。'],
 ['#map','逐点绘制','Edit pixels','ドット編集'],
 ['#startup','启动设置','Startup','起動設定'],
 ['#library','我的预设','Presets','プリセット'],
 ['#language','语言','Language','言語'],
 ['#close','关闭','Close','閉じる']
];
// Keep the select as the source of truth for the native preference handler.
const picker=document.querySelector('#language');
const toggle=document.querySelector('#language-toggle');
const menu=document.querySelector('#language-menu');
const choices=Array.from(picker.options,option=>{
 const item=document.createElement('button');
 item.type='button';
 item.tabIndex=-1;
 item.setAttribute('role','menuitemradio');
 item.lang=option.lang;
 item.dataset.language=option.value;
 item.textContent=option.text;
 item.onclick=()=>{
   closeMenu(true);
   if(picker.disabled||option.selected)return;
   picker.value=option.value;
   picker.dispatchEvent(new Event('change',{bubbles:true}));
 };
 menu.append(item);
 return item;
});
// Keep related preferences together without leaving the editor.
const preferences=document.querySelector('#settings-panel');
const gear=document.querySelector('#settings');
const container=document.querySelector('#options');
const setPanel=(show,restore=false)=>{
 preferences.hidden=!show;
 gear.setAttribute('aria-expanded',String(show));
 if(show)toggle.focus({preventScroll:true});
 else{
   closeMenu();
   if(restore)gear.focus({preventScroll:true});
 }
};
gear.onclick=()=>setPanel(preferences.hidden);
gear.onkeydown=e=>{
 if(e.key==='ArrowDown'){e.preventDefault();setPanel(true);}
};
container.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!preferences.hidden){e.preventDefault();setPanel(false,true);}
});
preferences.addEventListener('click',e=>{
 if(e.target.closest('#startup,#settings-icon,#settings-backup,#settings-device,#settings-access'))setPanel(false);
 else if(e.target.closest('[data-language]'))setPanel(false,true);
});
function openMenu(at=picker.selectedIndex){
 if(picker.disabled)return;
 menu.hidden=false;
 toggle.setAttribute('aria-expanded','true');
 choices[at].focus({preventScroll:true});
}
function closeMenu(restore=false){
 if(menu.hidden)return;
 menu.hidden=true;
 toggle.setAttribute('aria-expanded','false');
 if(restore)toggle.focus({preventScroll:true});
}
toggle.onclick=()=>menu.hidden?openMenu():closeMenu(true);
toggle.onkeydown=e=>{
 if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
 e.preventDefault();
 openMenu(e.key==='ArrowDown'?0:choices.length-1);
};
menu.onkeydown=e=>{
 // Let the browser continue Tab navigation from the trigger in either direction.
 if(e.key==='Tab'){closeMenu(true);return;}
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeMenu(true);return;}
 const at=choices.indexOf(e.target),n=choices.length;
 const next={ArrowDown:(at+1)%n,ArrowUp:(at+n-1)%n,Home:0,End:n-1}[e.key];
 if(next===undefined)return;
 e.preventDefault();
 choices[next].focus({preventScroll:true});
};
function dismissOutside(e){
 if(!preferences.hidden&&!container.contains(e.target))setPanel(false);
 else if(!menu.hidden&&!toggle.parentElement.contains(e.target))closeMenu();
}
document.addEventListener('pointerdown',dismissOutside,true);
document.addEventListener('click',dismissOutside,true);
document.addEventListener('focusin',dismissOutside,true);
window.addEventListener('blur',()=>setPanel(false));
let restoreFocus=false;
new MutationObserver(()=>{
 if(picker.disabled){
   closeMenu(true);
   restoreFocus=document.activeElement===toggle;
 }
 toggle.disabled=picker.disabled;
 if(!picker.disabled&&restoreFocus&&document.activeElement===document.body)toggle.focus({preventScroll:true});
}).observe(picker,{attributes:true,attributeFilter:['disabled']});
function setLanguage(value){
 if(!languages.includes(value))return false;
 index=languages.indexOf(value);
 document.documentElement.lang=value;
 document.title=tr('ROG 控制中心','ROG Linux Control Center','ROG コントロールセンター');
 document.querySelector('#playlist-mode').title=tr('选择多项内容，按顺序或随机播放','Play selected slides in order or at random','選んだ項目を順番またはランダムに再生');
 document.querySelector('h1').title=document.title+' 1.24.3';
 picker.value=value;
 for(const [selector,...options] of labels){
   const e=document.querySelector(selector);
   const text=[...e.childNodes].find(n=>n.nodeType===3&&n.textContent.trim());
   if(text)text.nodeValue=tr(...options);
 }
 for(const [selector,...options] of tags){
   const e=document.querySelector(selector);
   const label=tr(...options);
   e.setAttribute('aria-label',label);
   if(e.matches('button,select'))e.title=label;
 }
 const active=picker.options[picker.selectedIndex];
 toggle.querySelector('span').textContent=active.dataset.short||active.text;
 toggle.title=picker.title;
 toggle.setAttribute('aria-label',picker.title+' · '+active.text);
 menu.setAttribute('aria-label',picker.title);
 choices.forEach(item=>item.setAttribute('aria-checked',String(item.dataset.language===value)));
 return true;
}
window.RogLocale={set:setLanguage,current:()=>languages[index]};
setLanguage(languages[index]);

// Do not translate arbitrary data coming from the controller. Only look at
// its diagnostic fields. The native protocol uses Chinese messages.
const notices=[
 ['请先应用一次完整 RGB 灯效','Apply all three RGB zones once before using a partial preset.','最初に RGB の全3エリアに一度適用してください。','請先套用一次完整 RGB 燈效，再切換部分燈區。'],
 ['请检查预设中的 RGB 灯区','Check the selected RGB zones.','RGB の選択を確認してください。','請檢查預設的 RGB 燈區。'],
 ['请检查预设中的点阵灯效','Check the matrix effect.','マトリクスの設定を確認してください。','請檢查預設的點陣燈效。'],
 ['请选择预设图标','Choose a preset icon.','プリセットのアイコンを選択してください。','請選擇預設圖示。'],
 ['切换失败，已保持熄灯','Could not switch. Lights remain off.','切り替えに失敗しました。消灯を維持します。','切換失敗，仍維持熄燈。'],
 ['部分灯区未能熄灭','Some lights could not be turned off. Check the device.','一部のライトを消灯できませんでした。接続を確認してください。','部分燈區無法熄滅，請檢查裝置。'],
 ['RGB动画已停止','The RGB animation stopped. The preset was not fully applied.','RGB のアニメーションが停止し、すべての設定を適用できませんでした。','RGB 動畫已停止，整機燈效未完整套用。'],
 ['点阵动画已停止','The matrix animation stopped. The preset was not fully applied.','マトリクスのアニメーションが停止し、すべての設定を適用できませんでした。','點陣動畫已停止，整機燈效未完整套用。'],
 ['整机预设不能包含实时接口','Whole-device presets cannot use live input.','本体全体のプリセットにライブ入力は含められません。','整機預設不能包含即時介面。'],
 ['含实时接口的预设不能固定到托盘','Live input cannot be pinned to the tray.','ライブ入力を含む設定はトレイに固定できません。','含即時介面的預設不能釘選到系統匣。'],
 ['预设已不存在','Preset not found. Please choose another.','プリセットがありません。選び直してください。','預設已不存在，請重新選擇。'],
 ['请在桌面应用中','Use the desktop app for whole-device presets and temporary lights off.','一括適用と一時消灯はデスクトップアプリをご利用ください。','請在桌面應用程式中使用整機預設和暫時熄燈。'],
 ['请先应用日常灯效','Apply daily lighting before turning the lights off.','一時消灯の前に通常のライトを適用してください。','請先套用日常燈效，再暫時熄燈。'],
 ['请先恢复灯光','Restore lighting first.','先に点灯を再開してください。','請先恢復燈光。'],
 ['RGB 控制器未就绪','RGB controller unavailable. No changes made.','RGB コントローラーが使えません。変更はありません。','RGB 控制器尚未就緒，燈效未變更。'],
 ['点阵控制器未就绪','Matrix controller unavailable. No changes made.','マトリクスが使えません。変更はありません。','點陣控制器尚未就緒，燈效未變更。'],
 ['点阵应用失败，RGB 未更改','Matrix failed. RGB unchanged.','マトリクスを適用できません。RGB は変更されていません。','點陣套用失敗，RGB 未變更。'],
 ['RGB 应用失败，已恢复点阵。灯效恢复未完成','RGB failed and could not be restored. Matrix restored.','RGB の適用と復元に失敗しました。マトリクスは復元済みです。','RGB 套用與還原失敗，已還原點陣。'],
 ['RGB 应用失败，已恢复点阵','RGB failed. Matrix restored.','RGB を適用できません。マトリクスは復元済みです。','RGB 套用失敗，已還原點陣。'],
 ['RGB 应用失败，点阵已更改','RGB failed. Matrix changed.','RGB を適用できません。マトリクスは変更済みです。','RGB 套用失敗，點陣已變更。'],
 ['RGB 应用失败，灯效恢复未完成','RGB failed. Lights could not be fully restored.','RGB の適用に失敗し、一部のライトを復元できません。','RGB 套用失敗，部分燈效未還原。'],
 ['RGB 应用失败','RGB failed. Matrix unchanged.','RGB を適用できません。マトリクスは変更されていません。','RGB 套用失敗，點陣未變更。'],
 ['点阵应用失败，已恢复 RGB。灯效恢复未完成','Matrix failed and could not be restored. RGB restored.','マトリクスの適用と復元に失敗しました。RGB は復元済みです。','點陣套用與還原失敗，已還原 RGB。'],
 ['点阵应用失败，已恢复 RGB','Matrix failed. RGB restored.','マトリクスを適用できません。RGB は復元済みです。','點陣套用失敗，已還原 RGB。'],
 ['点阵应用失败，RGB 已更改','Matrix failed. RGB changed.','マトリクスを適用できません。RGB は変更済みです。','點陣套用失敗，RGB 已變更。'],
 ['点阵应用失败','Matrix failed. Lights could not be fully restored.','マトリクスの適用に失敗し、一部のライトを復元できません。','點陣套用失敗，部分燈效未還原。'],
 ['临时熄灯失败','Could not turn lights off. Lighting restored.','一時消灯できません。ライトは復元済みです。','暫時熄燈失敗，已還原燈效。'],
 ['灯控连接已中断','Lighting connection lost. Reconnect to continue.','接続が切れました。もう一度接続してください。','燈控連線已中斷，請重新連線。'],
 ['上次合盖未能阻止空闲挂起','Idle protection failed on the last lid close. Check desktop power services.','前回カバーを閉じたときに自動スリープを防止できませんでした。電源サービスを確認してください。','上次闔蓋未能防止閒置睡眠，請檢查桌面電源服務。'],
 ['未能阻止空闲挂起','Idle sleep may interrupt tasks with the lid closed.','アイドル時のスリープを防げず、閉じたときに処理が中断する可能性があります。','無法防止閒置時睡眠，闔蓋工作可能中斷。'],
 ['电量低，已恢复系统空闲策略','Low battery. System idle policy restored.','バッテリー残量が少ないため、システムのアイドル設定に戻しました。','電量低，已恢復系統閒置原則。'],
 ['合盖动作不受影响，部分灯效暂不可用','Lid actions still work. Some lights are unavailable.','カバーの動作に影響はありません。一部の照明は利用できません。','闔蓋動作不受影響，部分燈效暫時無法使用。'],
 ['灯效恢复未完成','Some lights could not be restored. Check the device.','一部の照明を復元できません。デバイスを確認してください。','燈效尚未復原，請檢查裝置。'],
 ['系统未确认睡眠','Sleep not confirmed. Check the power state.','スリープを確認できません。電源状態を確認してください。','未確認系統睡眠，請檢查電源狀態。'],
 ['系统暂不允许挂起','Sleep is unavailable.','現在スリープできません。','系統暫不允許暫停。'],
 ['自动锁屏不可用','Auto-lock is unavailable. The system handles the lid.','自動ロックが使えないため、閉じたときの動作はシステムに従います。','自動鎖定無法使用，闔蓋由系統處理。'],
 ['未确认锁屏','Lock not confirmed. Lid control released. Check the lock and sleep state.','ロックを確認できず制御を解除しました。ロック状態とスリープを確認してください。','未確認鎖定，已停止接管闔蓋。請檢查鎖定和睡眠狀態。'],
 ['电源设置读取失败','Could not read power settings. Following the system.','電源設定を読み込めないためシステムに従います。','無法讀取電源設定，將依系統設定處理。'],
 ['电源控制暂不可用','Lid control unavailable. Following the system.','カバーの制御ができないためシステムに従います。','目前無法控制上蓋，將依系統設定處理。'],
 ['请先解锁设备并应用对应灯效','Connect the device and apply the relevant lighting first.','先に接続して対応するライトを適用してください。','請先解鎖裝置並套用對應的燈效。'],
 ['实时推送期间','Live input keeps control of the matrix.','ライブ入力中はマトリクスを維持します。','即時介面使用中，會保留原有點陣。'],
 ['开盖恢复后','Try again after reopening the lid.','カバーを開いてからやり直してください。','請在開啟上蓋並還原燈效後再試一次。'],
 ['取消认证','Authentication cancelled. You can still preview effects.','認証をキャンセルしました。プレビューは引き続き利用できます。','已取消驗證，仍可預覽燈效。'],
 ['超时','The controller timed out. Try connecting again.','応答がありません。もう一度接続してください。','控制器回應逾時，請重新連線。'],
 ['同名预设','A preset with this name already exists.','同じ名前のプリセットがあります。','已有相同名稱的預設。'],
 ['已保存 48','You can save up to 48 presets.','プリセットの上限は48件です。','最多可儲存 48 個預設。'],
 ['24 个字符','Use a name with 1 to 24 characters.','名前は1〜24文字で入力してください。','名稱須包含 1 到 24 個字元。'],
 ['预设文件','Could not read the preset file. The original was kept.','プリセットを読み込めません。元のファイルは保持されています。','無法讀取預設檔，已保留原始檔案。'],
 ['同名登录入口','An existing login entry was left unchanged.','同名の自動起動項目があるため変更していません。','已有同名的登入啟動項目，已保留原設定。'],
 ['灯效已发送','Effect applied. Could not save it for next time.','適用しましたが、次回起動用に保存できませんでした。','已套用燈效，但無法儲存供下次啟動時使用。'],
 ['灯控授权未生效','Automatic access is unavailable. Check the local desktop session.','自動接続できません。ログイン中のデスクトップを確認してください。','無法自動連線，請確認目前已登入本機桌面。'],
 ['未启动','The lighting service did not start. Reopen the app.','サービスを起動できません。アプリを開き直してください。','燈控服務未啟動，請重新開啟程式。'],
 ['启动设置损坏','Restore data is damaged. Disable restore and clear its history.','復元データが破損しています。復元をオフにして履歴を削除してください。','啟動設定已損壞。請停用燈效還原並清除還原紀錄。'],
 ['启动','Check your startup settings.','起動設定を確認してください。','請檢查啟動設定。'],
 ['恢复失败','Could not restore all effects. Check the controllers.','一部のライトを復元できません。デバイスを確認してください。','部分燈效未能還原，請檢查控制器。'],
 ['背光接口','The keyboard brightness control is unavailable.','キーボードの明るさを変更できません。','目前無法調整鍵盤背光亮度。'],
 ['实时接口','Live input is unavailable. Check the running lighting session.','ライブ入力が利用できません。接続状態を確認してください。','無法使用即時介面，請檢查燈控程式的連線狀態。'],
 ['轮播','Check the selected slides and playback interval.','プレイリストの項目と再生間隔を確認してください。','請檢查輪播項目與時間間隔。'],
 ['名称','Choose a different name.','別の名前を入力してください。','請改用其他名稱。'],
 ['保存','Could not save the settings.','設定を保存できません。','無法儲存設定。'],
 ['参数','Check the selected settings.','設定内容を確認してください。','請檢查所選的設定。'],
 ['认证','Connect to the device to continue.','デバイスに接続してください。','請先完成裝置驗證。'],
 ['连接','Connection lost. Reopen the app to reconnect.','接続が切れました。アプリを開き直してください。','連線已中斷，請重新開啟程式。']
];
function diagnostic(msg){
 // Older installed helpers can still send the former product name.
 if(!index)return typeof msg==='string'?msg.replaceAll('灯光中心','控制中心'):msg;
 if(typeof msg!=='string'||!/[\u3400-\u9fff]/.test(msg))return msg;
 const entry=notices.find(row=>msg.includes(row[0]));
 return entry?entry[index]:tr(msg,'Check the device connection and try again.','接続を確認してもう一度お試しください。','請檢查裝置連線後再試一次。');
}
window.translateReply=r=>{
 if(!r||(!r.warning&&!r.error&&!r.errors))return r;
 const out={...r};
 for(const field of ['warning','error'])if(out[field])out[field]=diagnostic(out[field]);
 if(out.errors)out.errors=Object.fromEntries(Object.entries(out.errors).map(([k,v])=>[k,diagnostic(v)]));
 return out;
};
})();
