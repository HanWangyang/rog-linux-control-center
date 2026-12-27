/* Browser sketches. IDs and ordering follow asusctl/rog-anime/src/usb.rs.
 * The first option is the upstream software default for each stage.
 * Shapes and timing are illustrative, independent of the USB controller. */
(() => {
'use strict';
const tr=window.tr||((zh)=>zh);
const animation=(id,...labels)=>Object.freeze({id,get label(){return tr(...labels);}});
const stages=Object.freeze({
 awake:Object.freeze([
   animation('BinaryBannerScroll','二进制滚屏','Binary scroll','バイナリスクロール'),
   animation('RogLogoGlitch','徽标故障','Logo glitch','ロゴのグリッチ')]),
 boot:Object.freeze([
   animation('GlitchConstruction','故障拼合','Glitch assembly','グリッチ合成'),
   animation('StaticEmergence','渐显','Fade in','フェードイン')]),
 sleep:Object.freeze([
   animation('BannerSwipe','横幅掠过','Banner swipe','バナースワイプ'),
   animation('Starfield','星空','Starfield','星空')]),
 shutdown:Object.freeze([
   animation('GlitchOut','故障消散','Glitch fade','グリッチ消滅'),
   animation('SeeYa','再见','See you','またね')])
});
const clamp=x=>Math.max(0,Math.min(1,x));
const ease=x=>{const u=clamp(x);return u*u*(3-2*u);};
const glow=(x,r)=>ease(1-Math.abs(x)/r);
const wave=x=>.5+.5*Math.cos(x*2*Math.PI);
const phase=(t,period,offset=0)=>(t/period+offset)%1;
const bit=(row,width,x)=>x>=0&&x<width&&(row&(1<<(width-x-1)))?1:0;
function sample(shape,x){
 const i=Math.floor(x),a=shape(i);
 return a+(x-i)*(shape(i+1)-a);
}
// Hand-drawn 9 by 9 letterforms. The three slanted letters leave the
// outer tapered columns free for trails and fragments during transitions.
const letters=[
 [0x1fe,0x1ff,0x183,0x183,0x1fe,0x1fc,0x19c,0x18e,0x187],
 [0x07c,0x0fe,0x183,0x183,0x183,0x183,0x183,0x0fe,0x07c],
 [0x07f,0x0ff,0x180,0x180,0x19f,0x19f,0x183,0x0ff,0x07e]
];
function mark(x,d){
 const row=d-3;
 if(row<0||row>=9)return 0;
 return sample(i=>{
   const letter=letters[Math.floor(i/11)];
   return letter?bit(letter[row],9,i%11):0;
 },x-18-Math.floor((10-row)/4));
}
const digits=[[14,17,17,17,17,17,17,17,14],[4,12,20,4,4,4,4,4,31]];
const stream='0101100100011011';
function binary(x,d,t){
 const cursor=x+9*t;
 if(d===1||d===13)return sample(i=>Math.floor(i/7)%2?86:34,cursor)*ease((27-Math.abs(x-33.5))/8);
 if(d<3||d>11)return 0;
 const light=sample(i=>bit(digits[stream[Math.floor(i/7)%stream.length]][d-3],5,i%7),cursor);
 return light*ease((25-Math.abs(x-33.5))/6)*(176+79*glow(x-33.5,13));
}
const offsets=[-7,5,5,-3,-3,8,8,-5,4];
function glitch(x,d,t){
 const p=phase(t,3.6),scan=24*p-5;
 const shift=(offsets[d-3]||0)*(glow(d-scan,2.3)-.32*glow(d-scan+3,1.6));
 const ink=mark(x-shift,d);
 const echo=mark(x+shift*.55,d)*Math.abs(shift)*12;
 return Math.max(echo,ink*(186+69*glow(d-scan,3)));
}
function assemble(x,d,t){
 const p=phase(t,4,.24);
 const slide=1-ease((p-((d*5)%9)*.026)/.35);
 const ink=mark(x-(offsets[d-3]||0)*slide*2.4,d);
 const shine=glow(x-((p-.49)*165+d*.45),8);
 return ink*(1-ease((p-.82)/.18))*(188+67*shine)*(1-slide*.72)*ease(p/.12);
}
function emerge(x,d,t){
 const p=phase(t,4.8,.36);
 const r=Math.hypot(x-33.5,1.6*(d-7));
 const amount=ease((p-r*.018)/.29)*(1-ease((p-.72)/.28));
 return mark(x,d)*amount*(195+60*glow(p-r*.018-.24,.15));
}
function swipe(x,d,t){
 const p=phase(t,4.6,.42);
 const edge=x-(7-d)*.68-(p*132-32);
 const panel=ease((5.5-Math.abs(d-7))/1.5)*ease((20-Math.abs(edge))/2);
 const rails=(glow(edge-22,1.8)+.45*glow(edge-26,1.7))*ease((7-Math.abs(d-7))/2);
 return Math.max(244*rails,173*panel*(1-mark(x,d)),mark(x,d)*(1-panel)*94);
}
// Fixed emitter selection makes pauses, replays and frame skips deterministic.
const seed=i=>((i*137+i*i*13+31)%997)/997;
const rays=[[0,0],[1,0],[-1,0],[0,1],[0,-1]];
function stars(x,d,t){
 let light=0;
 for(const [dx,dy] of rays){
   const a=x+dx,b=d+dy;
   if(b<0||b>14||a<b||a>67-b)continue;
   const i=b*68+a;
   if(seed(i)>.09)continue;
   const pulse=wave(t/(2.5+3*seed(i+79))+seed(i+43));
   const core=dx===0&&dy===0;
   light=Math.max(light,core?14+241*pulse*pulse:120*ease((pulse-.79)/.21));
 }
 return light;
}
function disperse(x,d,t){
 const p=phase(t,4.3,.5);
 const fly=ease((p-.31-((d*7)%9)*.027)/.41);
 const shift=fly*(offsets[d-3]||0)*3;
 const ink=mark(x-shift,d);
 const trail=mark(x-shift*.56,d)*fly*.45;
 return 222*Math.max(ink,trail)*(1-fly)*ease(p/.2);
}
const farewell=[
 [15,16,16,14,1,1,30],[31,16,16,30,16,16,31],[31,16,16,30,16,16,31],
 [17,17,10,4,4,4,4],[14,17,17,31,17,17,17]
];
function seeYa(x,d,t){
 const p=phase(t,4.8,.35);
 const fade=1-ease((p-.74)/.26);
 let value=0;
 for(let i=0;i<5;i++){
   const col=x-16-6*i-(i>=3?3:0);
   if(bit(farewell[i][d-4],5,col))value=224*ease((p-i*.062)/.1);
 }
 if(x>=50&&x<54&&d===10)value=255*wave(p*4)*ease(p/.08);
 return value*fade;
}
const sketches=new Map([
 ['BinaryBannerScroll',binary],['RogLogoGlitch',glitch],
 ['GlitchConstruction',assemble],['StaticEmergence',emerge],
 ['BannerSwipe',swipe],['Starfield',stars],
 ['GlitchOut',disperse],['SeeYa',seeYa]
]);
function render(id,elapsedSeconds=0){
 const out=new Uint8Array(window.animeGrid.length);
 const draw=sketches.get(id);
 if(!draw)return out;
 const t=Number.isFinite(elapsedSeconds)?Math.max(0,elapsedSeconds):0;
 for(const {index,u,v} of window.animeGrid)out[index]=Math.round(draw(u,14-v,t));
 return out;
}
window.Firmware=Object.freeze({render,stages});
})();
