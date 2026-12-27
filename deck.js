/* SCAR 18 G835L • US keyboard. Key positions follow the ASUS G835L manual,
 * The perimeter is a top-view approximation of the underbody diffuser.
 * Geometry stays static. Direct-mode previews update only active emitters. */
(() => {
  'use strict';
  let serial = 0;
  const digits = ['~','!','@','#','$','%','^','&','*','(',')','_','+'];
  const escape = text => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // Both drawings use one plan of the machine. Keep their independent
  // artwork units, projecting the plate and hit baseline at a uniform scale.
  const body={x:27,y:7,w:986,h:733};
  const lid={x:45,w:550,bottom:301};
  const ratio=lid.w/body.w;
  // Let the deck determine the shared baseline. A fixed height below the
  // vent on the lid would stretch just the lower edge of the deck target.
  const rim=(offset,r)=>({x:20-offset,y:-offset,w:1000+2*offset,h:747+2*offset,r});
  const outer=rim(106.5,42),inner=rim(-18,8);
  lid.barBottom=lid.bottom+(outer.y+outer.h-body.y-body.h)*ratio;
  // Keep the previous framing scale, now centred on the symmetrical rim.
  const frame={w:1230,h:1050};
  frame.x=body.x+(body.w-frame.w)/2;
  frame.y=body.y+(body.h-frame.h)/2;
  const projected={
    x:lid.x+(frame.x-body.x)*ratio,y:lid.bottom+(frame.y-body.y-body.h)*ratio,
    w:frame.w*ratio,h:frame.h*ratio
  };
  function mountDeck(el) {
    const uid = 'scarDeck' + (++serial) + '-';
    const url = id => 'url(#' + uid + id + ')';
    const round = n => Math.round(n*10)/10;
    const keyPaths = [], symbols = [], glyphs = [];
    // Every emitter represented in effects._KEYS. Positions are in the
    // 615-unit drawing, including the multiple LEDs under long keycaps.
    const sites={
      25:[82,116.2,150.4,184.6,218.8],
      56:[14,82,116.2,150.4,184.6,230,264.2,298.4,332.6,378,412.2,446.4,480.6,518,546.4,574.8,603.2],
      92:[14,48,82,116,150,184,218,252,286,320,354,388,422,451,469,487,518,546.4,574.8,604],
      132:[22,65,99,133,167,201,235,269,303,337,371,405,439,477,518,546.4,574.8],
      152:[604],
      172:[27,74,108,142,176,210,244,278,312,346,380,414,444,464,485,518,546.4,574.8],
      212:[35,60,91,125,159,193,227,261,295,329,363,397,424,439,454,481,518,546.4,574.8],
      232:[604],
      252:[18,56,90,124,160,193,226,259,292,328,362,396,447,481,515,547,575]
    };
    const tiles=[], sampleSites=[];
    // The original keyboard drawing is 615 units wide. Keep its horizontal
    // spacing, including the offsets of the arrow keys and numeric pad.
    const sx = x => round(57 + x * (926 / 615));
    function addText(text, x, y, size, weight=650, align='middle') {
      glyphs.push(`<text x="${round(x)}" y="${round(y + size*.345)}" font-size="${size}" font-weight="${weight}" text-anchor="${align}">${escape(text)}</text>`);
    }
    function icon(x,y,d,scale=1,solid=false) {
      // Inline the absolute path so every legend uses the same gradient.
      let pos = 0;
      const p=d.replace(/-?(?:\d*\.)?\d+/g, n=>round(parseFloat(n)*scale + (pos++%2 ? y : x)));
      if (solid) glyphs.push('<path d="'+p+'"/>');
      else symbols.push(p);
    }
    const speaker='M-6 -2L-3 -2L0 -5L0 5L-3 2L-6 2Z';
    const fan='M0 -1Q-2 -7 1 -7Q5 -7 4 -5L1 0Q7 -2 7 1Q7 5 5 4L0 1Q2 7 -1 7Q-5 7 -4 5L-1 0Q-7 2 -7 -1Q-7 -5 -5 -4L0 -1Z';
    const fnIcons=[
      speaker+'M3 -2L7 2M3 2L7 -2',
      'M-7 -2L2 -2L2 4L-7 4ZM-5 1L-5 1M-2 1L-2 1M0 1L0 1M4 -3L8 -3',
      'M-7 -2L2 -2L2 4L-7 4ZM-5 1L-5 1M-2 1L-2 1M0 1L0 1M4 -3L8 -3M6 -5L6 -1',
      'AURA',fan,
      'M-6 -2L-6 -5L-3 -5M3 -5L6 -5L6 -2M6 2L6 5L3 5M-3 5L-6 5L-6 2M-2 0L2 0',
      'M-4 -3C0 -3 0 3 -4 3C-8 3 -8 -3 -4 -3M-4 -6L-4 -5M-4 5L-4 6M-9 0L-10 0M1 0L2 0M5 0L9 0',
      'M-4 -3C0 -3 0 3 -4 3C-8 3 -8 -3 -4 -3M-4 -6L-4 -5M-4 5L-4 6M-9 0L-10 0M1 0L2 0M5 0L9 0M7 -2L7 2',
      'M-7 -5L3 -5L3 -2L0 -2L0 2L-7 2ZM0 -2L7 -2L7 5L0 5Z',
      'M-6 -5L6 -5L6 5L-6 5ZM-6 2L6 2M0 2L0 5M-8 -7L8 7',
      'M2 -6C-7 -6 -7 6 1 6Q4 6 6 3Q-2 4 2 -6Z',
      'M-7 -1L-7 -3L-1 -2L4 -6L5 -5L3 -1L7 0L7 1L2 1L-1 6L-2 6L-2 1L-7 0Z'
    ];
    const special=[
      speaker+'M3 0L8 0',speaker+'M3 0L8 0M5.5 -2.5L5.5 2.5',
      'M-2 -2L-2 -4Q-2 -7 0 -7Q2 -7 2 -4L2 1M-5 -1Q-5 5 0 5L0 7M5 -1L5 1M-2 7L2 7M-7 -7L7 7',fan,
      'M-8 0Q0 -4 8 -5L1 1L5 0L-3 5L-8 1L-3 2L3 -3L-4 0Z'
    ];
    function key(px, y, width, height, label, sub='', kind='') {
      let x=sx(px), w=round(width*926/615), c=round(x+w/2), m=round(y+height/2-.8);
      const row=Math.floor(y+height/2);
      const bulbs=sites[row].filter(v=>v>=px&&v<=px+width);
      // Cover the keycap and its backlit border. Longer keys blend the
      // physical lamp centres, instead of arbitrarily splitting the cap.
      const box=`x="${x-3.5}" y="${y-3.5}" width="${w+7}" height="${height+7}"`;
      const attrs='class="sample"';
      if(bulbs.length===1){
        tiles.push(`<rect ${box} ${attrs}/>`);
      }else{
        const id=uid+'cap'+keyPaths.length;
        const points=bulbs.map(v=>`<stop ${attrs} offset="${(v-px)/width}"/>`).join('');
        tiles.push(`<linearGradient id="${id}">${points}</linearGradient><rect ${box} fill="url(#${id})"/>`);
      }
      for(const v of bulbs)sampleSites.push([v/615,(row-16)/253]);
      keyPaths.push(`<rect x="${x}" y="${y}" width="${w}" height="${height}" rx="4.6"/>`);
      if (kind==='M' || kind==='F') {
        const d=(kind==='M' ? special : fnIcons)[parseInt(label.slice(1),10)-1];
        if(d==='AURA') addText('AURA',c-7.4,m,5.8,700);
        else icon(c-(label.length>2?10.5:8.8),m,d,kind==='M'?0.88:0.82,label==='M5');
        addText(label,c+(label.length>2?7.3:9.9),m,kind==='M'?9:8.8,700);
      } else if(kind==='win') {
        addText('SUPER',c,m,9.1,700);
      } else if(kind==='back'){
        icon(c,m,'M-9 0L9 0M-5 -4L-9 0L-5 4',1);
      } else if(kind==='enter'){
        addText(label,c-7,m,9.5);
        icon(c+19,m,'M5 -5L5 1L-5 1M-2 -2L-5 1L-2 4',.85);
      } else if(kind==='num-enter'){
        addText('ENTER',c,m-5,7.1);
        icon(c,m+7,'M5 -5L5 1L-5 1M-2 -2L-5 1L-2 4',.85);
      } else if(kind==='space'){
        icon(c,m-1,'M-22 -1L22 -1',1.05);
      } else if(kind==='num'){
        addText(label,c,m-(sub?4:0),13.7,600);
        if(sub) addText(sub,c,m+8,7,600);
      } else if(kind==='arrow'){
        const paths={'U':'M-5 2L0 -3L5 2Z','D':'M-5 -2L0 3L5 -2Z','R':'M-2 -5L3 0L-2 5Z','L':'M2 -5L-3 0L2 5Z'};
        icon(c,m-3.5,paths[label],1,true);
        addText(sub,c,m+7,7,650);
      } else if(kind==='two'){
        addText(label,c,m-5,7.4);
        addText(sub,c,m+5,7.4);
      } else if(kind==='sym'){
        addText(sub,c-9,m-7.8,8,600);
        addText(label,c+1,m+2,13.2);
      } else {
        const size = label.length===1 ? 14.5 : (label.length===2 ? 11 : (label.length>5?8.2:9.3));
        addText(label,c,m,size,label.length===1?600:650);
      }
    }
    // Dedicated macro row and the function strip.
    for(let i=0;i<5;i++)key(68+i*34.2,16,28.2,18,'M'+(i+1),'','M');
    key(0,45,28.5,22,'ESC');
    for(let i=0;i<12;i++)key(68+(i%4)*34.2+Math.floor(i/4)*148,45,28.2,22,'F'+(i+1),'','F');
    [['DELETE','INSERT'],['PAUSE','BREAK'],['PRTSC','SYSRQ'],['HOME','END']].forEach(([a,b],i)=>key(507+i*28.4,45,22.8,22,a,b,'two'));
    // Uniform 40-unit row pitch below the function strip.
    ['`','1','2','3','4','5','6','7','8','9','0','-','='].forEach((l,i)=>key(i*34,76,28.5,33,l,digits[i],'sym'));
    key(442,76,53.5,33,'','','back');
    key(0,116,45,33,'TAB');
    [...'QWERTYUIOP'].forEach((l,i)=>key(50.5+i*34,116,28.5,33,l));
    key(390.5,116,28.5,33,'[','{','sym');
    key(424.5,116,28.5,33,']','}','sym');
    key(458.5,116,37,33,'\\','|','sym');
    key(0,156,54,33,'CAPS');
    [...'ASDFGHJKL'].forEach((l,i)=>key(59.5+i*34,156,28.5,33,l));
    key(365.5,156,28.5,33,';',':','sym');
    key(399.5,156,28.5,33,"'",'"','sym');
    key(433.5,156,62,33,'ENTER','','enter');
    key(0,196,71,33,'SHIFT');
    [...'ZXCVBNM'].forEach((l,i)=>key(76.5+i*34,196,28.5,33,l));
    [[',','<'],['.','>'],['/','?']].forEach(([a,b],i)=>key(314.5+i*34,196,28.5,33,a,b,'sym'));
    key(416.5,196,45,33,'SHIFT');
    key(467,196,28.5,33,'U','PGUP','arrow');
    key(0,236,36.5,33,'CTRL');
    key(42,236,28.5,33,'FN');
    key(76,236,28.5,33,'','','win');
    key(110,236,28.5,33,'ALT');
    key(144,236,164.5,33,'','','space');
    key(314,236,28.5,33,'ALT');
    key(348,236,28.5,33,'PRTSC');
    key(382,236,28.5,33,'CTRL');
    key(433,236,28.5,33,'L','HOME','arrow');
    key(467,236,28.5,33,'D','PGDN','arrow');
    key(501,236,28.5,33,'R','END','arrow');
    [['NUM','/','*','−'],['7','8','9'],['4','5','6'],['1','2','3']].forEach((row,j)=>row.forEach((l,i)=>{
      const legends=[[],['HOME','▲','PGUP'],['◀','','▶'],['END','▼','PGDN']];
      key(507+i*28.4,76+j*40,22.8,33,l,legends[j][i],j?'num':'');
    }));
    key(592.2,116,22.8,73,'+');
    key(592.2,196,22.8,73,'ENTER','','num-enter');
    key(535.4,236,22.8,33,'0','INS','num');
    key(563.8,236,22.8,33,'.','DEL','num');
    const stops=(n)=>Array.from({length:n},(_,i)=>`<stop offset="${i/(n-1)}" stop-color="#000000"/>`).join('');
    const use=(id,attr='')=>`<use href="#${uid}${id}" ${attr}/>`;
    // The LED sites describe a left-to-right field. Continue the same field
    // along the back, with the two edge colors wrapping around the corners.
    // The wide and narrow lobes are static, so animation just changes stops.
    // 399 × 298 mm, G835LW repair manual p. 105. The 1000-unit chassis
    // excludes the preview's desk glow. The key matrix keeps its local axes.
    // Use the same contours for hover and hit testing. Increasing the desk
    // margin shouldn't also round off the corners or move the inner edge.
    const rounded=({x,y,w,h,r})=>{
      const corner='a'+r+' '+r+' 0 0 1 ';
      return 'M'+(x+r)+' '+y+'H'+(x+w-r)+corner+r+' '+r+
        'V'+(y+h-r)+corner+(-r)+' '+r+'H'+(x+r)+corner+(-r)+' '+(-r)+
        'V'+(y+r)+corner+r+' '+(-r)+'Z';
    };
    const inside=(x,y,{x:l,y:t,w,h,r})=>
      Math.hypot(Math.max(0,l+r-x,x-l-w+r),Math.max(0,t+r-y,y-t-h+r))<=r;
    const spill=[[184,.013],[162,.019],[143,.021],[126,.027],[111,.034],
                 [98,.038],[86,.046],[74,.054],[63,.063],[53,.082],
                 [44,.092],[35,.116],[27,.142],[20,.17],[16,.18]];
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${frame.x} ${frame.y} ${frame.w} ${frame.h}" width="${frame.w}" height="${frame.h}" aria-hidden="true" focusable="false" style="display:block;width:100%;height:100%;overflow:visible;pointer-events:none">
    <defs>
      <linearGradient id="${uid}rgb" gradientUnits="userSpaceOnUse" x1="56" x2="984">${stops(32)}</linearGradient>
      <linearGradient id="${uid}bar" gradientUnits="userSpaceOnUse" x1="20" x2="1020">${stops(16)}</linearGradient>
      <linearGradient id="${uid}desk" gradientUnits="userSpaceOnUse" x1="20" x2="1020">${stops(16)}</linearGradient>
      <linearGradient id="${uid}shell" x1=".2" y1="0" x2=".77" y2="1">
        <stop stop-color="#343842"/><stop offset=".38" stop-color="#21242d"/>
        <stop offset=".72" stop-color="#282c34"/><stop offset="1" stop-color="#1e222b"/>
      </linearGradient>
      <linearGradient id="${uid}trackpad" x1=".15" y1="0" x2=".88" y2="1">
        <stop stop-color="#1a1e26"/><stop offset="1" stop-color="#222630"/>
      </linearGradient>
      <linearGradient id="${uid}hinge" x2="0" y2="1">
        <stop stop-color="#434955"/><stop offset=".2" stop-color="#22252d"/>
        <stop offset=".68" stop-color="#343842"/><stop offset="1" stop-color="#15171c"/>
      </linearGradient>
      <linearGradient id="${uid}cap" x2="0" y2="1">
        <stop stop-color="#383b42"/><stop offset=".08" stop-color="#262930"/><stop offset=".47" stop-color="#191b22"/>
        <stop offset=".92" stop-color="#15171c"/><stop offset="1" stop-color="#34373f"/>
      </linearGradient>
      <linearGradient id="${uid}bevel" x2="0" y2="1">
        <stop stop-color="#b5bfcf" stop-opacity=".26"/><stop offset=".21" stop-color="#777f91" stop-opacity=".15"/>
        <stop offset=".8" stop-color="#15161a" stop-opacity=".05"/><stop offset="1" stop-color="black" stop-opacity=".63"/>
      </linearGradient>
      <pattern id="${uid}vent" width="6" height="12" patternUnits="userSpaceOnUse" patternTransform="skewX(-18)">
        <rect width="3" height="12" fill="#08090c"/>
      </pattern>
      <filter id="${uid}blur" x="-12%" y="-22%" width="124%" height="150%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="3.8"/></filter>
      <rect id="${uid}strip" x="20" y="0" width="1000" height="747" rx="26" fill="none"/>
      <mask id="${uid}spill" maskUnits="userSpaceOnUse" x="-80" y="-92" width="1200" height="940" style="mask-type:alpha">
        <g stroke="#fff" transform="translate(0,5)">
          ${diffusion(spill,(w,a)=>use('strip',`stroke-width="${w}" opacity="${a}"`))}
        </g>
        ${use('strip','stroke="#fff" stroke-width="27" opacity=".15"')}
        ${use('strip','stroke="#fff" stroke-width="18" opacity=".22"')}
      </mask>
      <g id="${uid}keys">${keyPaths.join('')}</g>
      <g id="${uid}letters" font-family="DejaVu Sans, sans-serif" letter-spacing=".1">${glyphs.join('')}</g>
      <path id="${uid}icons" d="${symbols.join('')}" stroke-width="1.28" stroke-linejoin="round" stroke-linecap="round" fill="none"/>
      <!-- Shape the entire lamp field in one luminance mask. The dark
           keycaps carve holes for the metal; the legends remain lit. -->
      <mask id="${uid}lampMask" maskUnits="userSpaceOnUse" x="0" y="0" width="1040" height="280">
        ${use('keys',`fill="white" stroke="white" stroke-width="2.8" transform="translate(0 1.1)" opacity=".66" filter="${url('blur')}"`)}
        ${use('keys','fill="white" stroke="white" stroke-width="2.9" transform="translate(0 .65)" opacity=".83"')}
        ${use('keys','fill="black" stroke="black" stroke-width="1.1"')}
        ${use('keys','fill="white" opacity=".075"')}
        ${use('letters','fill="white"')}
        ${use('icons','stroke="white"')}
      </mask>
    </defs>
    <g class="daylight" fill="#24334c" mask="${url('spill')}" transform="translate(0 14)" opacity=".49">
      <rect x="-80" y="-92" width="1200" height="940"/>
    </g>
    <rect class="bar-lamp reflection" style="--desk-paint:${url('desk')};mix-blend-mode:screen" x="-80" y="-92" width="1200" height="940" fill="${url('bar')}" mask="${url('spill')}"/>
    <rect x="18" y="-2" width="1004" height="751" rx="28" fill="#0c0d10" stroke="#363947" stroke-width="3"/>
    <g class="bar-lamp">
      ${use('strip',`stroke="${url('bar')}" stroke-width="14"`)}
      ${use('strip',`stroke="${url('bar')}" stroke-width="5" style="mix-blend-mode:screen"`)}
    </g>
    <!-- The keyboard occupies the upper part of the base. Leave the palm
         rests unlit and keep their outline visible when RGB is disabled. -->
    <rect data-part="chassis" x="${body.x}" y="${body.y}" width="${body.w}" height="${body.h}" rx="21" fill="${url('shell')}" stroke="#626774" stroke-width="2"/>
    <path d="M40 723 Q41 735 57 735H983Q999 735 1000 723" fill="none" stroke="#9196a3" opacity=".28" stroke-width="2"/>
    <rect x="37" y="15" width="966" height="53" rx="10" fill="#12141b"/>
    <rect x="43" y="22" width="954" height="30" rx="6" fill="${url('hinge')}" stroke="#505360"/>
    <rect x="115" y="37" width="810" height="9" rx="4" fill="#11131a"/>
    <rect x="118" y="37" width="804" height="9" rx="4" fill="${url('vent')}"/>
    <path d="M119 52H920" stroke="#878b95" stroke-opacity=".25" stroke-width="2"/>
    <g fill="${url('hinge')}" stroke="#080a10" stroke-width="3">
      <rect x="51" y="13" width="41" height="71" rx="6"/>
      <rect x="948" y="13" width="41" height="71" rx="6"/>
    </g>
    <path d="M56 26H87M953 26H984" fill="none" stroke="#737885" stroke-width="2"/>
    <g fill="#abb2be"><rect x="491" y="77" width="10" height="3" rx="1.5"/><rect x="515" y="77" width="10" height="3" rx="1.5"/><rect x="539" y="77" width="10" height="3" rx="1.5" opacity=".38"/></g>
    <rect x="244" y="474" width="377" height="249" rx="8" fill="none" stroke="#4d515c" stroke-width="2.6"/>
    <rect data-part="trackpad" x="244" y="472" width="377" height="249" rx="8" fill="${url('trackpad')}" stroke="#10131a" stroke-width="3.4"/>
    <path d="M250 474H615" stroke="#595e69" opacity=".66" stroke-width="1.7"/>
    <g transform="translate(520 124) scale(.932 1.20) translate(-520 0)">
    <g class="keyplate">
    <path d="M956 18L965 11H980L989 18V29L980 36H965L956 29Z" stroke="#51545d" stroke-width="1.1" fill="#111318"/>
    <path d="M972.5 17V23M969 19A6 6 0 1 0 976 19" fill="none" stroke="#b8bec9" stroke-width="1.7" stroke-linecap="round"/>
    ${use('keys','fill="#08090d" stroke="#08090c" stroke-width="5" transform="translate(0 1.4)"')}
    ${use('keys',`fill="${url('cap')}" stroke="${url('bevel')}" stroke-width="1.1"`)}
    ${use('letters','fill="#8a8f9c" opacity=".5"')}
    ${use('icons','stroke="#8a8f9c" opacity=".5"')}
    </g>
    <g class="lamp">
      <g mask="${url('lampMask')}">
        <g id="${uid}field" display="none">${tiles.join('')}</g>
        <rect id="${uid}normal" width="1040" height="280" fill="${url('rgb')}"/>
      </g>
      ${use('letters','fill="#fff" opacity=".19"')}
      ${use('icons','stroke="#fff" opacity=".19"')}
    </g>
    </g>
    <g stroke="#ffa4b0" stroke-width="3" stroke-opacity=".96">
      <rect data-hit="keyboard" x="80" y="130" width="880" height="329" rx="13" fill="#ff536a" fill-opacity=".11" opacity="0"/>
      <g data-hit="bar" opacity="0">
        <path fill-rule="evenodd" fill="#ff536a" fill-opacity=".095" stroke="none"
              d="${rounded(outer)} ${rounded(inner)}"/>
        <path d="${rounded(outer)}" fill="none"/>
      </g>
    </g></svg>`;
    el.innerHTML=svg;
    const root=el.firstElementChild;
    // Keep keycap geometry in SVG and rasterize only the stationary legends
    // and bevels at the current display scale. Keep the vector plate visible
    // through size changes and if WebKit cannot cache a local SVG image.
    const plate=root.querySelector('.keyplate');
    // Never serialize the live gradients or the settings of the user.
    const plateDefs=['cap','bevel','keys','letters','icons'].map(id=>
      root.querySelector('#'+uid+id).outerHTML).join('');
    let revision=0, waitPlate=0, cachedPlate=null;
    async function cachePlate(id){
      if(id!==revision||!plate.isConnected||!root.clientWidth||!root.clientHeight)return;
      const m=plate.getScreenCTM(),d=window.devicePixelRatio||1;
      if(!m||m.b||m.c||!(m.a>0&&m.d>0))return;
      // The outer SVG is painted at a pixel-snapped origin. Match it so the
      // cached keycaps align with the live SVG mask at fractional sizes.
      const r=root.getBoundingClientRect();
      m.e+=Math.round(r.left*d)/d-r.left;
      m.f+=Math.round(r.top*d)/d-r.top;
      const box=plate.getBBox(),ax=d*m.a,ay=d*m.d;
      const x=(Math.floor((box.x-6)*ax+m.e*d)-m.e*d)/ax;
      const y=(Math.floor((box.y-6)*ay+m.f*d)-m.f*d)/ay;
      const w=Math.ceil((box.x+box.width+6-x)*ax),h=Math.ceil((box.y+box.height+6-y)*ay);
      if(!(w>0&&h>0&&w*h<=900000))return;
      const ns='http://www.w3.org/2000/svg';
      const data='<svg xmlns="'+ns+'" width="'+w+'" height="'+h+'">'+'<defs>'+plateDefs+'</defs>'+
        '<g transform="scale('+ax+' '+ay+') translate('+(-x)+' '+(-y)+')">'+plate.innerHTML+'</g></svg>';
      try{
        const image=new Image();
        image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(data);
        await image.decode();
        if(id!==revision)return;
        const canvas=document.createElement('canvas');
        canvas.width=w;canvas.height=h;
        canvas.getContext('2d').drawImage(image,0,0);
        const cache=document.createElementNS(ns,'image');
        for(const [k,v] of [['x',x],['y',y],['width',w/ax],['height',h/ay],['preserveAspectRatio','none']])cache.setAttribute(k,v);
        cache.onload=()=>{
          if(id===revision){plate.style.display='none';cache.style.visibility='';}
        };
        cache.style.visibility='hidden';
        const png=canvas.toDataURL();
        if(!png.startsWith('data:image/png'))return;
        plate.after(cache);
        cachedPlate=cache;
        cache.setAttribute('href',png);
      }catch{ /* Use the original vectors. */ }
    }
    function adjustPlate(){
      const id=++revision;
      clearTimeout(waitPlate);
      cachedPlate?.remove();cachedPlate=null;plate.style.display='';
      waitPlate=setTimeout(()=>cachePlate(id),160);
    }
    new ResizeObserver(adjustPlate).observe(root);
    window.addEventListener('resize',adjustPlate);
    const gradient=root.querySelector('#'+uid+'rgb');
    const keyStops=[...gradient.querySelectorAll('stop')];
    const barStops=[...root.querySelectorAll('#'+uid+'bar stop')];
    const desk=reflection(barStops,root.querySelectorAll('#'+uid+'desk stop'));
    const keyLamp=root.querySelector('.lamp');
    const barLamps=root.querySelectorAll('.bar-lamp');
    const hitLayers=root.querySelectorAll('[data-hit]');
    let hover=null;
    const oldKeys=[], oldBar=[];
    const sampleNodes=Array.from(root.querySelectorAll('#'+uid+'field .sample'),(node,i)=>({
      node,point:sampleSites[i],prop:node.localName==='stop'?'stop-color':'fill',last:''
    }));
    const normalLayer=root.querySelector('#'+uid+'normal');
    const fieldLayer=root.querySelector('#'+uid+'field');
    let direct=false;
    function useField(on){
      if(direct===on)return;
      direct=on;
      normalLayer.style.display=on?'none':'inline';
      fieldLayer.style.display=on?'inline':'none';
    }
    let strength, keyLit, barLit, axis='horizontal';
    function setStops(nodes, colors, previous) {
      for(let i=0;i<nodes.length;i++) {
        const value=colors[i] || '#000000';
        if(value!==previous[i]) {
          nodes[i].setAttribute('stop-color',value);
          if(nodes===barStops)desk.paint(i,value);
          previous[i]=value;
        }
      }
    }
    function dim(level,k,b){
      if(strength===level && k===keyLit && b===barLit)return;
      keyLit=k;barLit=b;
      keyLamp.setAttribute('opacity',k?level:0);
      barLamps.forEach(group=>group.setAttribute('opacity',b?level:0));
      strength=level;
    }
    return {
      svg:root,
      daylight:desk.enable,
      hit(x,y){
        // Spare desk area outside all four edges belongs to the strip.
        // The palm rests, trackpad and hinge gap are intentionally inert.
        if(inside(x,y,{x:80,y:130,w:880,h:329,r:13}))return 'keyboard';
        return inside(x,y,outer)&&!inside(x,y,inner)?'bar':null;
      },
      highlight(zone){
        if(hover===zone)return;
        hover=zone;
        hitLayers.forEach(node=>node.setAttribute('opacity',node.dataset.hit===zone?1:0));
      },
      renderField(key,strip,glow=1) {
        useField(true);
        let lit=false;
        for(const item of sampleNodes){
          const value=key(item.point[0],item.point[1]);
          if(value!=='#000000')lit=true;
          if(item.last!==value){
            item.node.setAttribute(item.prop,value);
            item.last=value;
          }
        }
        const bar=strip.flatMap(v=>[v,v]);
        setStops(barStops,bar,oldBar);
        dim(glow,lit,strip.some(v=>v!=='#000000'));
      },
      render(colors,barColors,glow=1,orientation='horizontal') {
        useField(false);
        if(axis!==orientation){
          axis=orientation;
          const [x1,x2,y1,y2]=axis==='vertical'?[0,0,16,269]:[56,984,0,0];
          gradient.setAttribute('x1',x1);
          gradient.setAttribute('x2',x2);
          gradient.setAttribute('y1',y1);
          gradient.setAttribute('y2',y2);
        }
        const level=Math.max(0,Math.min(1,glow));
        const k=colors.some(v=>v!=='#000000'), b=barColors.some(v=>v!=='#000000');
        dim(level,k,b);
        if (level>0) {
          setStops(keyStops,colors,oldKeys);
          setStops(barStops,barColors,oldBar);
        }
      }
    };
  }
  // Screen blending disappears on a light desk. Keep the reflected hue
  // and vary its alpha with the actual emitter, down to zero for an off LED.
  // Use the same static diffusion masks as at night, no frame-wide filter.
  function reflect(stop,color){
    const rgb=parseInt(color.slice(1),16),r=rgb>>16,g=rgb>>8&255,b=rgb&255;
    const peak=Math.max(r,g,b);
    const scale=255/(peak||255);
    stop.setAttribute('stop-color','rgb('+Math.round(r*scale)+','+Math.round(g*scale)+','+Math.round(b*scale)+')');
    stop.setAttribute('stop-opacity',peak/255);
  }
  // Lighter desks expose steps in the falloff. Split each band into
  // finer strokes with the same combined alpha. Build the mask only once.
  function diffusion(bands,stroke){
    const day=bands.map(([width,alpha],i)=>{
      const delta=width-(bands[i+1]?.[0]??width-4);
      const count=Math.max(2,Math.round(delta/2.8));
      const a=(1-Math.pow(1-alpha,1/count)).toFixed(4);
      return Array.from({length:count},(_,j)=>stroke(width+delta*((j+.5)/count-.5),a)).join('');
    }).join('');
    const night=bands.map(([width,alpha])=>stroke(width,alpha)).join('');
    return `<g class="daylight">${day}</g><g class="night-spill">${night}</g>`;
  }
  mountDeck.diffusion=diffusion;
  // While dark, avoid updating a second gradient for every animation frame.
  // On a theme change copy the visible frame, including a paused preview.
  function reflection(source,stops){
    let enabled=false;
    return {
      enable(on){
        enabled=on;
        if(on)source.forEach((s,i)=>reflect(stops[i],s.getAttribute('stop-color')));
      },
      paint(i,color){if(enabled)reflect(stops[i],color);}
    };
  }
  mountDeck.reflection=reflection;
  mountDeck.lidPlan=Object.freeze({...lid,top:lid.bottom-body.h*ratio,frame:Object.freeze(projected)});
  window.mountDeck=mountDeck;
})();
