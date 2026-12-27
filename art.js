/* Small purpose-drawn symbols and a 68-row AniMe light simulation. */
(() => {
'use strict';
const icons={
 settings:'<path d="m9.8 3 .5-1h3.4l.7 2.6 2.2 1.3 2.6-.7 1.8 3.1-1.9 2v3.2l1.9 2-1.8 3.1-2.6-.7-2.2 1.3-.7 2.6h-3.4l-.7-2.6-2.2-1.3-2.6.7L3 15.5l1.9-2v-3.2L3 8.3l1.8-3.1 2.6.7 2.2-1.3z"/><circle cx="12" cy="12" r="3.4"/>',
 archive:'<rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9m-9 4h4"/>',
 picture:'<rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M3 17l5-5 4 4 5-6 4 4"/>',
 import:'<path d="M12 3v12m-5-5 5 5 5-5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
 export:'<path d="M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
 single:'<rect x="3" y="5" width="18" height="14" rx="3"/><circle cx="12" cy="12" r="2.25" fill="currentColor" stroke="none"/>',
 monitor:'<rect x="2.6" y="4" width="18.8" height="13" rx="2"/><path d="M12 17v3m-4 0h8"/>',
 lightsOn:'<rect x="2.5" y="12.5" width="19" height="6.5" rx="2"/><path d="M6 15.8h.4m5.4 0h.4m5.4 0h.4M12 4v4M3.7 6.2 6.2 9m14.1-2.8L17.8 9"/>',
 home:'<path d="m2 11 10-8.5L22 11m-17.5-2v11a1 1 0 0 0 1 1H10v-7h4v7h4.5a1 1 0 0 0 1-1V9"/>',
 code:'<path d="m7 7-5 5 5 5m10-10 5 5-5 5M14.5 4l-5 16"/>',
 work:'<rect x="2" y="6.5" width="20" height="14" rx="2.4"/><path d="M8.5 6.5V4.8A1.8 1.8 0 0 1 10.3 3h3.4a1.8 1.8 0 0 1 1.8 1.8v1.7M2 11.5c6 3 14 3 20 0M12 12.3v3"/>',
 meeting:'<rect x="2" y="5.5" width="13.5" height="13" rx="2.5"/><path d="M15.5 10 22 6.5v11L15.5 14"/>',
 book:'<path d="M12 6v14c-3.4-2-6-2.3-10-1.6V4.5C6 3.8 8.6 4 12 6c3.4-2 6-2.2 10-1.5v13.9c-4-.7-6.6-.4-10 1.6"/>',
 game:'<path d="M8 6h8c3.3 0 4.8 3 5.8 9.8.6 4.3-2.7 5.6-5.3 2l-1.7-2.2H9.2l-1.7 2.2c-2.6 3.6-5.9 2.3-5.3-2C3.2 9 4.7 6 8 6ZM6 10.9h4m-2-2v4m7.2-1h.2m1.9-2.1h.2"/>',
 video:'<path d="M3 14v-2a9 9 0 0 1 18 0v2"/><rect x="3" y="12" width="4.7" height="8.5" rx="2"/><rect x="16.3" y="12" width="4.7" height="8.5" rx="2"/>',
 focus:'<circle cx="12" cy="12" r="9.6"/><circle cx="12" cy="12" r="5.6"/><circle cx="12" cy="12" r="1.55" fill="currentColor" stroke="none"/>',
 moon:'<path d="M20.9 14.4A9.2 9.2 0 0 1 9.6 3.1a9.2 9.2 0 1 0 11.3 11.3Z"/>',
 coffee:'<path d="M3 8h14v5a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6V8Zm14 1h1.6a3 3 0 1 1 0 6h-2M2 21.5h17M6 2v2.5M10 2v2.5M14 2v2.5"/>',
 pin:'<path d="M15 3l6 6-3.5 1-4 4-.5 5-8-8 5-.5 4-4zM9 15l-6 6"/>',
 dark:'<path d="m3 3 18 18M12 4v3m8-1-2.5 3M9 12.5H4.5a2 2 0 0 0-2 2V17a2 2 0 0 0 2 2H16M16 12.5h3.5a2 2 0 0 1 2 2V17M6 15.8h.4m5.4 0h.4"/>',
 device:'<rect x="3.5" y="4.5" width="17" height="12" rx="2"/><path d="M2 19.5h20M8 11h.3M12 11h.3M16 11h.3" />',
 globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
 search:'<circle cx="10.5" cy="10.5" r="6.7"/><path d="m15.5 15.5 5 5"/>',
 eye:'<path d="M2 12Q6.4 5 12 5t10 7q-4.4 7-10 7T2 12Z"/><circle cx="12" cy="12" r="3.3"/>',
 bar:'<rect x="2" y="7.5" width="20" height="9" rx="3"/><path d="M5.5 12H7m4.25 0h1.5M17 12h1.5"/>',
 keyboard:'<rect x="1.8" y="5.2" width="20.4" height="13.6" rx="2.3"/><path d="M5.6 9h.2m3.9 0h.2m4 0h.2m4 0h.2M5.6 12.3h.2m3.9 0h.2m4 0h.2m4 0h.2M8.3 15.6h7.4"/>',
 lid:'<path d="M4 16V6.5C4 5.1 4.8 4 6 4h12c1.2 0 2 1.1 2 2.5V16M2 19h20"/><path d="m9.2 10.6 2.1 1.9 4-4"/>',
 // Dot rows follow the downward slope and clipped ends of the lid panel.
 matrix:Array.from({length:4},(_,r)=>Array.from({length:7-r},(_,c)=>
   '<circle stroke="none" fill="currentColor" r="1.12" cx="'+(2.1+c*3.3)+'" cy="'+(4.35+(r+c)*2.55)+'"/>').join('')).join(''),
 bookmark:'<path d="M5.6 20.5v-16c0-1 .6-1.5 1.5-1.5h9.8c.9 0 1.5.5 1.5 1.5v16l-6.4-4z"/>',
 down:'<path d="m6 9 6 6 6-6"/>', pause:'<path stroke-width="3.4" d="M8.5 6v12m7-12v12"/>',
 play:'<path d="M6.5 4.5 19 12 6.5 19.5Z" fill="currentColor"/>',
 reset:'<path d="M4 4v6h6M4.5 9a8.4 8.4 0 1 1 .5 7.1"/>',
 info:'<circle cx="12" cy="12" r="9.3"/><path d="M12 11v5m0-9v.5"/>',
 check:'<path d="m4.5 12 5 5L20 6.8" stroke-width="2.3"/>',
 add:'<path d="M12 4v16M4 12h16"/>',x:'<path d="m6 6 12 12M6 18 18 6"/>',
 sun:'<circle cx="12" cy="12" r="4.4"/><path d="M12 1.8v2m0 16.4v2M1.8 12h2m16.4 0h2M4.7 4.7l1.5 1.5m11.6 11.6 1.5 1.5m0-14.6-1.5 1.5M6.2 17.8l-1.5 1.5"/>',
 speed:'<path d="M4.3 18a9.3 9.3 0 1 1 15.4 0ZM12 14l4.1-6M4 12h1m2-5 1 1m4-3v1m7 6h1"/><circle cx="12" cy="14.1" r="1.15" fill="currentColor"/>',
 direction:'<path d="m3 11 17-7-7 17-2-8z"/>',color:'<path d="M12 3C9.7 6.2 5 10.5 5 14.4A7 7 0 0 0 19 14C19 10.3 14 5.8 12 3ZM8.5 14.8q.5 2 2.6 2.4"/>',
 delete:'<path d="M3 6h18M6 6l1 14h10l1-14m-9 0V3h6v3m-5 4v6m4-6v6"/>',
 shield:'<path d="M12 2 4 5v6c0 4.5 3.1 8.1 8 10.5 4.9-2.4 8-6 8-10.5V5zM9 12l2 2 4-4"/>',
 power:'<path d="M12 2.8v9m-5.3-6a8.3 8.3 0 1 0 10.6 0"/>',
 arrow:'<path d="M4 12h16m-7-7 7 7-7 7"/>',
 next:'<path d="m9 5 7 7-7 7"/>',
};
window.icon=(name,deg=0)=>'<i aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.75" style="transform:rotate('+deg+'deg)">'+icons[name]+'</svg></i>';
let serial=0;
const arr=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
window.art=(id,col)=>{
 const uid='art'+(++serial);
 const rainbow=['#fc3392','#ff5147','#ffbf4e','#89f44a','#2af1ce','#2eafff','#9059ff'];
 const grad=(list,radial=false)=>'<'+(radial?'radial':'linear')+'Gradient id="'+uid+'">'+arr(list.length,i=>'<stop offset="'+i/(list.length-1)+'" stop-color="'+list[i]+'"/>')+'</'+(radial?'radial':'linear')+'Gradient>';
 let shapes='';
 if(id==='wave'){
   shapes=grad(rainbow)+arr(6,i=>'<path d="M2 '+(24+i*1.4)+' C13 '+(-8+i*2.7)+' 26 '+(53-i*1.5)+' 46 '+(11+i*1.8)+'" stroke="url(#'+uid+')" stroke-width="1.7" opacity="'+(1-i*.09)+'"/>');
 }else if(id==='cycle'){
   shapes=arr(45,i=>'<path transform="rotate('+i*8+' 24 22)" d="M24 4l2 7" stroke="hsl('+i*8+',95%,62%)" stroke-width="2.2"/>');
 }else if(id==='breathe'){
   shapes=arr(6,i=>'<ellipse cx="24" cy="22" rx="'+(20-i*3.4)+'" ry="'+(15-i*2.35)+'" stroke="#bb86ff" opacity="'+(.23+i*.143)+'" stroke-width="1.55"/>')+'<circle cx="24" cy="22" r="2.4" fill="#efd6ff"/>';
 }else if(id==='static'){
   shapes=grad(['#6ff4fd','#22c9f9','#1588f4'])+arr(5,i=>'<path d="M'+(4+i*7.35)+' 35l11-26" stroke="url(#'+uid+')" stroke-width="4.4"/>');
 }else if(id==='comet'){
   shapes=grad(['#f0582b00','#ff6227','#ffce63'])+'<g transform="rotate(-32 24 22)" stroke="url(#'+uid+')" stroke-width="3.5"><path d="M8 14h24m-28 8h39M10 30h23"/></g>';
 }else if(id==='custom'){
   shapes=arr(6,y=>arr(6,x=>'<circle cx="'+(7+5.2*x)+'" cy="'+(10+5.2*y)+'" r="1.6" fill="#ff8291" opacity="'+((x+y)%6<3?.88:.26)+'"/>'))+
    '<path d="M25 36l2-6L40 17l4 4-13 13z" fill="#211a25" stroke="#ff8594" stroke-width="2" stroke-linejoin="round"/><path d="M37 20l4 4" stroke="#ff8594" stroke-width="1.5"/>';
 }else if(id==='alternate'){
   shapes=arr(8,x=>arr(6,y=>'<circle cx="'+(6+5*x)+'" cy="'+(10+5*y)+'" r="1.7" fill="'+(x<4?'#72f8c6':'#99afff')+'" opacity="'+(Math.abs(y-(x<4?x+1:8-x))<=1?1:.17)+'"/>'));
 }else if(id==='builtin'||id==='scroll'){
   shapes=arr(8,x=>arr(6,y=>'<circle cx="'+(6+5*x)+'" cy="'+(10+5*y)+'" r="1.7" fill="'+(id==='builtin'?'#f0efff':'#76dcff')+'" opacity="'+(id==='builtin'?1-Math.abs((x-y)-1)*.12: ((x+y)%5<2?1:.15))+'"/>'));
 }else if(id==='chip'){
   shapes='<rect x="7" y="5" width="34" height="34" rx="10" stroke="#ffffff40" fill="'+col+'"/>';
 }else shapes='<g stroke="#969da9" stroke-width="1.8" transform="translate(3 1) scale(1.75)">'+icons.power+'</g>';
 return '<span class="art" aria-hidden="true"><svg fill="none" viewBox="0 0 48 44" stroke-linecap="round">'+shapes+'</svg></span>';
};
// STRIX G835L. The driver consumes 68 successive rows, left to right.
// Half-step x positions give the physical stagger. The point editor uses
// the exact same wire index and projection as the lid illustration.
const grid=[], rows=[];
for(let r=0;r<68;r++){
 const width=Math.min(15,1+(r>>1)),row=[];
 for(let c=0;c<width;c++){
   const d=width-1-c; // F2 arrow calibration: r and d increase DOWN the outer lid.
   const point=Object.freeze({index:grid.length,r,c,x:r-2*d,y:r,u:r-d,v:14-d});
   grid.push(point);row.push(point);
 }
 rows.push(row);
}
window.animeGrid=Object.freeze(grid);
window.mountLid=(el)=>{
 // An edge of the matrix advances one pitch on each axis per row.
 // The inlay, machining marks and matrix target all follow this slope on both pages.
 const x0=88,y0=37,dx=5.17,dy=3.54,slope=dy/dx;
 const angle=Math.atan2(dy,dx)*180/Math.PI;
 const margin=15;
 const upper=y0-x0*slope-margin;
 const lower=y0-x0*slope+2*14*dy+margin;
 const dot=({index,x,y})=>`<circle data-led="${index+1}" cx="${x0+x*dx}" cy="${y0+y*dy}" r="2.03"/>`;
 const points=rows.map(row=>`<g class="pixel-row"><g>${row.slice(0,7).map(dot).join('')}</g><g>${row.slice(7).map(dot).join('')}</g></g>`).join('');
 // Hold each of the same eight colours used by the deck for part of its
 // width. A single bright star should retain a luminous centre.
 const stops=arr(16,i=>`<stop offset="${i/15}" stop-color="#000000"/>`);
 // Share the plate's left edge, lower edge and corner with the point grid.
 // The vent separates the two targets and belongs to neither.
 const {x:left,top:plateTop,w:width,bottom,barBottom,frame}=window.mountDeck.lidPlan;
 const radius=14,ventHeight=11,barTop=bottom+ventHeight+2;
 const plateHeight=bottom-plateTop;
 // The RGB view leaves extra space below the vent for its hit area.
 // Centre the closed machine on the ring when rotating between views.
 const ringY=plateTop-4,ringH=plateHeight+26;
 const centerOffset=frame.y+frame.h/2-ringY-ringH/2;
 // Top-down lid views use the whole underbody. Shape the diffuse halo
 // once, then animate only the same eight lamp samples as the front view.
 const spill=[[118,.012],[102,.018],[87,.024],[74,.029],[62,.04],[52,.055],
              [43,.068],[35,.08],[28,.1],[22,.13],[17,.16],[12,.22]];
 const top=left*slope+upper,right=(bottom-upper)/slope;
 const triangle=`M${left} ${top+24}Q${left} ${top} ${left+24} ${top+24*slope}
   L${right-38} ${bottom-38*slope}Q${right} ${bottom} ${right-42} ${bottom}
   H${left+radius}A${radius} ${radius} 0 0 1 ${left} ${bottom-radius}Z`;
 el.innerHTML=`<svg viewBox="${frame.x} ${frame.y} ${frame.w} ${frame.h}" xmlns="http://www.w3.org/2000/svg" role="presentation">
 <defs>
   <linearGradient id="lid-metal" x1="0" y1="0" x2=".76" y2="1"><stop stop-color="#353943"/><stop offset=".6" stop-color="#242730"/><stop offset="1" stop-color="#1b1e25"/></linearGradient>
   <linearGradient id="lid-edge" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#80858f"/><stop offset=".42" stop-color="#474e5c"/><stop offset="1" stop-color="#343a46"/></linearGradient>
   <linearGradient id="lip"><stop stop-color="#34363e"/><stop offset=".5" stop-color="#1a1b21"/><stop offset="1" stop-color="#343740"/></linearGradient>
   <pattern id="lid-dots" width="5" height="5" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".55" fill="#111219" opacity=".75"/></pattern>
   <rect id="lid-inset" x="49" y="${plateTop+4}" width="542" height="${plateHeight-8}" rx="11"/>
   <clipPath id="lid-trim"><use href="#lid-inset"/></clipPath>
   <pattern id="ribs" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="2" height="4" fill="#05060a"/></pattern>
   <filter id="drop" x="-40%" y="-70%" width="180%" height="240%"><feGaussianBlur stdDeviation="8"/></filter>
   <linearGradient id="lid-strip" gradientUnits="userSpaceOnUse" x1="48" x2="592">${stops}</linearGradient>
   <linearGradient id="lid-desk" gradientUnits="userSpaceOnUse" x1="48" x2="592">${stops}</linearGradient>
   <linearGradient id="lid-strip-glint" gradientUnits="userSpaceOnUse" x1="48" x2="592">${stops}</linearGradient>
   <linearGradient id="lid-base" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="#171920"/><stop offset=".32" stop-color="#353945"/>
    <stop offset=".64" stop-color="#15171d"/><stop offset="1" stop-color="#08090d"/>
   </linearGradient>
   <rect id="lid-ring-path" x="41" y="${ringY}" width="558" height="${ringH}" rx="18"/>
   <mask id="lid-ring-diffusion" maskUnits="userSpaceOnUse" x="-20" y="${plateTop-66}" width="680" height="${plateHeight+150}" style="mask-type:alpha">
    <g stroke="#fff" fill="none">
     ${window.mountDeck.diffusion(spill,(w,a)=>`<use href="#lid-ring-path" stroke-width="${w}" opacity="${a}"/>`)}
    </g>
   </mask>
   <path id="lid-beam" d="M51 314Q51 324 61 324H579Q589 324 589 314"/>
   <!-- Scatter the light down the desk while retaining the colour of
        each individual section. Only the alpha mask is blurred. -->
   <linearGradient id="lid-reflection" x1="0" x2="0" y1="0" y2="1">
    <stop stop-color="#fff"/><stop offset=".22" stop-color="#fff" stop-opacity=".67"/>
    <stop offset=".56" stop-color="#fff" stop-opacity=".23"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>
   </linearGradient>
   <filter id="lid-spill" filterUnits="userSpaceOnUse" x="0" y="287" width="640" height="139">
    <feGaussianBlur stdDeviation="14 9"/>
   </filter>
   <mask id="lid-diffusion" maskUnits="userSpaceOnUse" x="0" y="287" width="640" height="139" style="mask-type:alpha">
    <path d="M51 316H589L619 401H21Z" fill="url(#lid-reflection)" opacity=".77" filter="url(#lid-spill)"/>
    <g stroke="#fff" fill="none" stroke-linecap="round">
     <use href="#lid-beam" stroke-width="32" opacity=".30" filter="url(#lid-spill)"/>
     <use href="#lid-beam" stroke-width="23" opacity=".22" filter="url(#drop)"/>
     <use href="#lid-beam" stroke-width="15" opacity=".24"/>
    </g>
   </mask>
   <mask id="eye-mask" mask-type="alpha"><image href="lid-logo.svg" x="445" y="58" width="100" height="100"/></mask>
   <g id="eye-shape" mask="url(#eye-mask)"><rect x="442" y="50" width="110" height="110" fill="currentColor"/></g>
 </defs>
 <g id="lid-art" style="--ring-offset:${centerOffset}px">
 <rect class="daylight" x="45" y="${plateTop+7}" width="550" height="${plateHeight+20}" rx="16" fill="#24334c" opacity=".29" filter="url(#drop)"/>
 <rect x="53" y="25" width="534" height="291" rx="17" fill="#06070a" opacity=".92" filter="url(#drop)"/>
 <g id="lid-foot">
  <path fill="url(#lid-base)" d="M51 297H589L595 314Q595 330 579 330H61Q45 330 45 314Z" stroke="#07080d" stroke-width="2"/>
  <path d="M61 315H579" stroke="#555865" stroke-width="1.4" fill="none"/>
  <use href="#lid-beam" fill="none" stroke="#242731" stroke-width="10" stroke-linecap="round"/>
  <g id="lid-lit" fill="none" stroke="url(#lid-strip)" stroke-linecap="round" style="mix-blend-mode:screen">
   <rect y="287" width="640" height="139" stroke="none" class="reflection" style="--desk-paint:url(#lid-desk)" fill="url(#lid-strip)" mask="url(#lid-diffusion)"/>
   <use href="#lid-beam" stroke-width="10"/>
   <use href="#lid-beam" stroke="url(#lid-strip-glint)" stroke-width="3.5"/>
  </g>
 </g>
 <g id="lid-ring" pointer-events="none">
  <g class="daylight" transform="translate(0 7)" fill="#24334c" opacity=".3" filter="url(#drop)"><use href="#lid-ring-path"/></g>
  <use href="#lid-ring-path" fill="#14161d" stroke="#363945" stroke-width="5"/>
  <!-- The operator sees the same left-to-right order as on the keyboard.
       Turning the entire laptop around also turns the lamp field around. -->
  <g id="lid-ring-lit" transform="translate(640 0) scale(-1 1)" fill="none" stroke="url(#lid-strip)" style="mix-blend-mode:screen">
   <rect x="-20" y="${plateTop-66}" width="680" height="${plateHeight+150}" stroke="none" class="reflection" style="--desk-paint:url(#lid-desk)" fill="url(#lid-strip)" mask="url(#lid-ring-diffusion)"/>
   <use href="#lid-ring-path" stroke-width="7.5"/>
   <use href="#lid-ring-path" stroke="url(#lid-strip-glint)" stroke-width="2.8"/>
  </g>
 </g>
 <g id="lid-shell">
 <rect x="45" y="22" width="550" height="288" rx="14" fill="#090b0f" stroke="#3a3f48"/>
 <rect id="lid-plate" x="${left}" y="${plateTop}" width="${width}" height="${plateHeight}" rx="${radius}" fill="url(#lid-metal)" stroke="url(#lid-edge)" stroke-width="1.6"/>
 <use href="#lid-inset" fill="url(#lid-dots)" opacity=".42"/>
 <g clip-path="url(#lid-trim)">
  <path id="lid-band" d="M49 ${49*slope+upper}L${(297-upper)/slope} 297H${(297-lower)/slope}L49 ${49*slope+lower}Z" fill="#12151c" opacity=".36"/>
  <path d="M49 ${49*slope+upper}L${(297-upper)/slope} 297" stroke="#9ea1b1" opacity=".15" stroke-width="1.25"/>
 </g>
 <g id="lid-top" transform="translate(0 ${plateTop-7})">
  <path d="M59 9H581" stroke="#9ca0aa" opacity=".36"/>
  <path d="M241 13h158l-6 5H247Z" fill="#181a20" opacity=".6"/>
 </g>
 </g>
 <g transform="translate(190 ${190*slope+upper-19}) rotate(${angle})" fill="#93969e" opacity=".65">
  <path d="M0 0l3-6h3L3 0zm7 0 3-6h3l-3 6zm7 0 3-6h3l-3 6z"/>
  <path d="M25-3h64m4 0h6" stroke="#93969e" stroke-width="1.1"/>
 </g>
 <g id="lid-vent" transform="translate(0 ${bottom})">
  <rect x="51" width="538" height="${ventHeight}" rx="3" fill="url(#lip)" stroke="#0a0a0d"/>
  <rect x="160" y="1.5" width="320" height="8" rx="2" fill="url(#ribs)"/>
  <path d="M56 1H134L123 10H56ZM506 1H584V10H517Z" fill="#3d414e" opacity=".8"/>
 </g>
 <g id="matrix-dots" fill="#fff">${points}</g>
 <g id="mark" color="#14151b" transform="translate(0 -65)"><use href="#eye-shape" filter="url(#drop)" opacity=".85"/><use href="#eye-shape"/></g>
 <g id="lid-targets" pointer-events="none" stroke="#ffa4b0" stroke-opacity=".96" stroke-width="2.4" fill="#ff536a" fill-opacity=".11">
  <rect id="lid-hover-eye" x="415" y="-20" width="160" height="132" rx="21" opacity="0"/>
  <path id="lid-hover-matrix" d="${triangle}" opacity="0"/>
  <rect id="lid-hover-bar" x="20" y="${barTop}" width="600" height="${barBottom-barTop}" rx="12" stroke-width="1.6" opacity="0"/>
 </g>
 </g>
 </svg>`;
 const lamps=Array.from(el.querySelectorAll('[data-led]'));
 const mark=el.querySelector('#mark');
 const svg=el.querySelector('svg'),lit=el.querySelectorAll('#lid-lit,#lid-ring-lit');
 const strip=el.querySelectorAll('#lid-strip stop'),glints=el.querySelectorAll('#lid-strip-glint stop');
 const desk=window.mountDeck.reflection(strip,el.querySelectorAll('#lid-desk stop'));
 const zones=['eye','bar','matrix'];
 const highlights=Object.fromEntries(zones.map(k=>[k,el.querySelector('#lid-hover-'+k)]));
 // A tall matrix editor can shorten the preview. Keep the same clickable
 // height as RGB in this window, using the lid's blank headroom if needed.
 // Only layout changes need measuring, never an animation frame.
 const shell=el.closest('#shell');
 let rgb;
 if(shell&&window.ResizeObserver){
   const fit=()=>{
     const base=barBottom-barTop;
     if(shell.dataset.page==='power'){
       highlights.bar.setAttribute('height',base);
       svg.style.transform=svg.style.overflow='';
       return;
     }
     const scale=svg.getScreenCTM()?.d;
     if(!scale)return;
     if(shell.dataset.page==='aura')rgb={scale,innerWidth,innerHeight};
     const same=rgb&&rgb.innerWidth===innerWidth&&rgb.innerHeight===innerHeight;
     const space=(el.getBoundingClientRect().height-frame.h*scale)/2;
     const headroom=plateTop-frame.y+2*space/scale-2;
     const height=same?Math.min(base+headroom,base*rgb.scale/scale):base;
     const lift=Math.max(0,(height-base)*scale-space);
     highlights.bar.setAttribute('height',height);
     svg.style.transform=lift?'translateY(-'+lift+'px)':'';
     svg.style.overflow=height>base?'visible':'';
   };
   const size=new ResizeObserver(fit);
   size.observe(el);
   size.observe(shell.querySelector('#deck'));
 }
 const previous=[],levels=new Uint8Array(lamps.length);
 let hover=null,power=-1,brightness=-1,eyeColor;
 // The narrow luminous core is derived from each sample, so an unlit
 // section remains dark even when neighbouring segments are on.
 const glint=color=>{
   const channels=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16));
   const white=Math.max(...channels)*.58;
   return 'rgb('+channels.map(value=>Math.round(.52*value+white)).join(',')+')';
 };
 function drawBar(colors,gain){
   const opacity=colors.some(color=>color!=='#000000')?gain:0;
   if(power!==opacity){lit.forEach(group=>group.setAttribute('opacity',opacity));power=opacity;}
   if(!opacity)return;
   colors.forEach((color,i)=>{
     if(previous[i]===color)return;
     const shine=glint(color);
     for(let j=2*i;j<2*i+2;j++){
       strip[j].setAttribute('stop-color',color);
       desk.paint(j,color);
       glints[j].setAttribute('stop-color',shine);
     }
     previous[i]=color;
   });
 }
 const draw=(page,p,t,eye,frame,barColors,gain=1)=>{
   drawBar(barColors,gain);
   const color=eye&&eye!=='#000000'?eye:'#101218';
   if(eyeColor!==color){mark.setAttribute('color',color);eyeColor=color;}
   const panelGain=[0,.47,.73,.94][p.brightness]||0;
   // Firmware sketches are supplied only on the labeled reference page.
   const data=page==='matrix'&&p.mode!=='off'?frame:null;
   for(let i=0;i<lamps.length;i++){
     const value=data?.[i]||0;
     if(levels[i]===value&&panelGain===brightness)continue;
     // An inactive dot has only its faint base fill. Leave the exact
     // composited edge of each lit dot unchanged at all brightness levels.
     if(value&&panelGain)lamps[i].setAttribute('opacity',(.06+panelGain*value/255).toFixed(4));
     else if(lamps[i].hasAttribute('opacity'))lamps[i].removeAttribute('opacity');
     levels[i]=value;
   }
   brightness=panelGain;
 };
 draw.svg=svg;
 draw.daylight=desk.enable;
 draw.hit=(x,y)=>{
   const point=new DOMPoint(x,y);
   return zones.find(k=>highlights[k].isPointInFill(point))||null;
 };
 draw.highlight=zone=>{
   const next=zones.includes(zone)?zone:null;
   if(hover===next)return;
   if(hover)highlights[hover].setAttribute('opacity',0);
   if(next)highlights[next].setAttribute('opacity',1);
   hover=next;
 };
 return draw;
};
})();
