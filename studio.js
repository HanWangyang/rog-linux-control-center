/* Visual library for the three RGB zones and the single-colour rear panel. */
(()=>{
'use strict';
const svg=(shapes)=>'<span class="art" aria-hidden="true"><svg viewBox="0 0 48 44" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+shapes+'</svg></span>';
const range=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
const gold=['#ffc45e','#ff9370','#ff6e94','#f355bf','#a55fff','#6c7aff'],ice=['#7effe7','#40d9e8','#50adff','#7a85ff','#9b6cff','#bf68eb'];
const drawings={
 playlist:'<path stroke="#ff798e" stroke-width="2.6" d="M7 20v-3a6 6 0 0 1 6-6h25l-5-5m0 10 5-5M41 24v3a6 6 0 0 1-6 6H10l5 5m0-10-5 5"/><path fill="#ffc2cd" stroke="none" d="M20 16v12l10-6z"/>',
 curtain:range(4,i=>'<path stroke="'+gold[i+1]+'" opacity="'+(1-i*.17)+'" d="M'+(22-4.6*i)+' 7l-5 15 5 15M'+(26+4.6*i)+' 7l5 15-5 15"/>'),
 ripple:range(5,i=>'<ellipse cx="24" cy="22" rx="'+(4+i*4)+'" ry="'+(3+i*3.2)+'" stroke="'+ice[i]+'" opacity="'+(1-i*.14)+'"/>'),
 vortex:range(6,i=>'<path stroke="'+gold[i]+'" stroke-width="2.8" transform="rotate('+i*60+' 24 22)" d="M23 17Q26 4 43 21Q31 10 23 17Z"/>'),
 aurora:range(8,i=>'<path stroke="'+ice[i%6]+'" opacity="'+(1-i*.07)+'" d="M'+(4+4.6*i)+' 35q-3-9 4-17t0-12" transform="translate(0 '+(4*Math.cos(i))+')"/>'),
 stars:range(10,i=>'<path stroke="none" fill="'+ice[(i+1)%6]+'" d="M0 -6L1.3 -1.4L6 0L1.4 1.3L0 6L-1.2 1.2L-6 0L-1.1 -1.2Z" transform="translate('+(7+(i*13%36))+' '+(9+(i*17%28))+') scale('+(i<3?1:.5)+')"/>'),
 sweep:range(7,i=>'<path stroke="#6effac" opacity="'+((i+1)/7)**2+'" stroke-width="3" d="M'+(4+i*4.2)+' 37l14-30"/>'),
 text:'<path stroke="#ff9e78" stroke-width="3" d="M6 33 16 10l10 23M10 26h12M29 17c14-4 11 4 11 16M40 24c-17-2-14 15 0 6"/>',
 icon:'<path stroke="#fd77a2" stroke-width="2.6" d="M24 37S5 25 5 16C5 5 18 5 24 14 29 5 43 5 43 16Q43 25 24 37Z"/><circle cx="17" cy="20" r="2" fill="#ffaacb" stroke="none"/><circle cx="31" cy="20" r="2" fill="#ffaacb" stroke="none"/>',
 clock:'<g stroke="#62d9fd" stroke-width="2.3"><circle cx="24" cy="22" r="16"/><path d="M24 12v11l7 4"/></g>',
 live:range(7,i=>'<path stroke="'+ice[i%6]+'" stroke-width="3.4" d="M'+(6+i*6)+' '+(21-[3,9,5,16,8,12,3][i])+'V'+(21+[3,9,5,16,8,12,3][i])+'"/>')
};
window.visualIcon=(id,col)=>drawings[id]?svg(drawings[id]):art(id==='turbo'?'wave':id,col);
// A small monochrome set for navigation. Presets keep their colour previews.
const modePaths={
 wave:'M2 9c3-9 7 9 10 0s7 9 10 0M2 15c3-9 7 9 10 0s7 9 10 0',
 cycle:'M20 9A8.5 8.5 0 0 0 5 6L3 9m0-5v5h5m-4 6a8.5 8.5 0 0 0 15 3l2-3m0 5v-5h-5',
 curtain:'M7 5l-4 7 4 7m4-14-4 7 4 7m6-14 4 7-4 7M13 5l4 7-4 7',
 ripple:'M5 10c-1.9 1-3 2.2-3 3.6C2 16.6 6.5 19 12 19s10-2.4 10-5.4c0-1.4-1.1-2.6-3-3.6M8 12c-3.6 1.6-.3 4 4 4s7.6-2.4 4-4M12 3s-2.2 3.2-2.2 4.6a2.2 2.2 0 0 0 4.4 0C14.2 6.2 12 3 12 3Z',
 vortex:'M12 12c0-3.3 5-3.8 6.1-.2 1.6 5.3-5.1 9.6-10.4 6.2-7-4.5-3.1-15.1 5.3-14.6a9.5 9.5 0 0 1 8.5 10.7',
 sweep:'M3 19 10 5m-2 14 7-14m-2 14 7-14',
 comet:'M14 4 3 15m8 0-6 6m14-9-7 7M19 4a4 4 0 1 1-5.7 5.7A4 4 0 0 1 19 4Z',
 aurora:'M3 10v5m4.5-9v12M12 3v13m4.5-9v13M21 9v7',
 stars:'M10 3c.8 5.9 2.1 7.2 8 8-5.9.8-7.2 2.1-8 8-.8-5.9-2.1-7.2-8-8 5.9-.8 7.2-2.1 8-8ZM19 2v4m-2-2h4m-3 12v5m-2.5-2.5h5',
 breathe:'M2 12h3.5C9 12 8 4 12 4s3 8 6.5 8H22M2 16h4c3 0 3 4 6 4s3-4 6-4h4',
 static:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0Z',
 off:'M12 2v10m-5.8-7a9 9 0 1 0 11.6 0',
 text:'M2 19 7.5 5 13 19M4 14h7m4.5-4c3.3-1.4 5.5-.1 5.5 2v7m0-5.8c-8.6-.7-7.6 8.5 0 4.7',
 icon:'M12 20S3 14.3 3 8.9C3 3.5 9.5 2.6 12 7c2.5-4.4 9-3.5 9 1.9C21 14.3 12 20 12 20Z',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 6v6l4 2.5',
 scroll:'M2 5h5l4 7-4 7H2m10-14h5l4 7-4 7h-5',
 alternate:'M3 5l6 7-6 7m18-14-6 7 6 7M12 5v14',
 custom:'M15 6l3 3M7 20l-4 1 1-4L17 4c2.2-2.2 5.2.8 3 3L7 20Zm5-1h9M3 4h.1M7 4h.1M3 8h.1',
 live:'M2 13h3l3-8 4.5 14 3.5-10 2 4h4',
 builtin:'M7 5h10q2 0 2 2v10q0 2-2 2H7q-2 0-2-2V7q0-2 2-2ZM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3'
};
window.modeIcon=id=>'<span class="art" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"><path d="'+modePaths[id]+'"/></svg></span>';
const tr=window.tr||((zh)=>zh), localized=window.localized||(factory=>factory());
// Keep the first shortcuts at their original indexes. A locale change
// only updates the picker. Nothing is inserted until a shortcut is chosen.
const statusSigns=[
 ['开会中','In meeting','会議中'],
 ['开车中','Driving','運転中'],
 ['Coding','Coding','Coding'],
 ['摸鱼中','Taking it easy','息抜き中'],
 ['请勿打扰','Do not disturb','取り込み中'],
 ['休息中','On a break','休憩中'],
 ['直播中','Live','配信中'],
 ['马上回来','Back soon','すぐ戻ります'],
 ['专注中','Focusing','集中中']
];
window.signs=localized(()=>[
 ...statusSigns.map(words=>{const text=tr(...words);return [text,text];}),
 [tr('线上会议','On air','オンエア'),'ON AIR'],
 [tr('开工','Get started','スタート'),'LET’S GO'],
 [tr('下班','Offline','オフライン'),'OFFLINE'],
 [tr('两行状态','Two lines','2 行表示'),'BUSY\nCODING'],
 [tr('双语','Bilingual','二言語'),'嗨\nHELLO'],
 ...[
 [tr('打招呼','Wave','あいさつ'),'(・ω・)ノ'],
 [tr('开心','Happy','うれしい'),'(＾▽＾)'],
 [tr('眨眼','Wink','ウインク'),'(^_−)'],
 [tr('发呆','Daydream','ぼんやり'),'(￣▽￣)'],
 [tr('加油','You can do it','ファイト'),'ᕦ(ò_ó)ᕤ'],
 [tr('惊讶','Surprised','びっくり'),'(⊙_⊙)'],
 [tr('喜欢','Love','大好き'),'(♥‿♥)'],
 [tr('微笑','Smile','笑顔'),':)'],
 [tr('飞奔','Run','ダッシュ'),'ᕕ( ᐛ )ᕗ'],
 [tr('睡觉','Sleep','おやすみ'),'Zzz…'],
 ].map(([label,value])=>[label,value,'faces']),
 ...statusSigns.filter(words=>window.RogLocale?.current()!=='zh-TW'&&tr(...words)!==words[0]).map(words=>[tr(...words),words[0],'zh'])
]);
// The bar samples a single row. Specify its travel direction and palette
// independently, rather than guessing them from the keyboard's direction.
window.recipes=localized(()=>[
 {title:tr('双翼开合','Twin wings','双翼'),desc:tr('两侧开合，下排领先','Both sides fold inward','下の列が先行して開閉'),
  keyboard:{mode:'curtain',palette:'neon',rate:65,drift:90},
  bar:{mode:'curtain',palette:'sunset',rate:65},eye:'#FF3767'},
 {title:tr('晨光斜扫','Daybreak','朝の光'),desc:tr('暖光从左上扫向右下','Warm diagonal sweep','左上から暖色の光'),
  keyboard:{mode:'sweep',palette:'sunset',rate:92,direction:'se'},
  bar:{mode:'sweep',palette:'mono',color:'#FF973F',rate:92,direction:'right'},eye:'#FFBA67'},
 {title:tr('雨落海面','Raindrops','雨の波紋'),desc:tr('蓝色涟漪从左上漾开','Ripples from top left','左上から広がる波紋'),
  keyboard:{mode:'ripple',palette:'ocean',rate:56,x:0,y:0},
  bar:{mode:'ripple',palette:'ocean',rate:56,x:0,y:0},eye:'#399DFF'},
 {title:tr('晚霞旋涡','Sunset swirl','夕焼けの渦'),desc:tr('两道光带偏心旋转','Twin arms spin off center','右寄りの中心を回転'),
  keyboard:{mode:'vortex',palette:'sunset',rate:49,x:68},
  bar:{mode:'vortex',palette:'sunset',rate:49,x:68},eye:'#FF7733'},
 {title:tr('高速巡游','Fast lane','高速クルーズ'),desc:tr('彩虹与霓虹反向流动','Two waves in opposition','逆方向に流れる光'),
  keyboard:{mode:'wave',palette:'rainbow',rate:145,direction:'right'},
  bar:{mode:'wave',palette:'neon',rate:145,direction:'left'},eye:'#B163FF'},
 {title:tr('薄荷极光','Mint aurora','ミントの光'),desc:tr('青绿光幕缓慢上升','Slow, rising green light','ゆっくり昇る緑の光'),
  keyboard:{mode:'aurora',palette:'forest',rate:32,direction:'up'},
  bar:{mode:'aurora',palette:'ocean',rate:32,direction:'right'},eye:'#3DFFCA'},
 {title:tr('冰蓝星河','Ice stars','氷の星空'),desc:tr('键盘闪烁，灯带常亮','Stars over an icy glow','星空と淡い青の光'),
  keyboard:{mode:'stars',palette:'ocean',rate:55},
  bar:{mode:'static',palette:'mono',color:'#59CDFF'},eye:'#59CDFF'},
 {title:tr('霓虹彗星','Neon comet','ネオン彗星'),desc:tr('霓虹光尾从右上掠过','Neon trail from top right','右上から流れる彗星'),
  keyboard:{mode:'comet',palette:'neon',rate:95,direction:'sw'},
  bar:{mode:'comet',palette:'mono',color:'#EA52FF',rate:95,direction:'left'},eye:'#FF52DE'},
 {title:tr('夜航','Night flight','夜間飛行'),desc:tr('暖橙呼吸，琥珀色徽标','Amber and a slow pulse','琥珀色と穏やかな明滅'),
  keyboard:{mode:'breathe',palette:'mono',color:'#E36721',rate:18},
  bar:{mode:'breathe',palette:'mono',color:'#FF9740',rate:18},eye:'#FF9740'}
]);
})();
