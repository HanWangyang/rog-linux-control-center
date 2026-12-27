/* G835LW. Same projection and fixed-point rounding as effects.band_pixels. */
(() => {
'use strict';
const UNIT=4096,cache=new WeakMap();
function projection(grid,mode,angle){
 const prev=cache.get(grid);
 if(prev&&prev.mode===mode&&prev.angle===angle)return prev;
 const radians=(angle<=90?angle:angle-180)*Math.PI/180;
 const x=Math.round(UNIT*Math.cos(radians)),y=Math.round(UNIT*Math.sin(radians));
 const positions=new Int32Array(grid.length);
 for(const {index,u,v} of grid){
   // The two center LEDs are 33 and 34 on every unfolded scanline.
   const col=mode==='alternate'?Math.floor(Math.abs(2*u-67)/2):u;
   positions[index]=col*x+(7-v)*y;
 }
 const span=Math.min(32*UNIT,Math.max(...positions)-Math.min(...positions)+UNIT);
 const value={positions,span,mode,angle};
 cache.set(grid,value);
 return value;
}
function period(cfg,grid){
 const {mode,angle=0,width=8,gap=0}=cfg;
 if(!Number.isInteger(gap)||gap<0||gap>48)throw new RangeError('光带间距应为 0 至 48 的整数。');
 return gap?width+gap:Math.max(width+8,projection(grid,mode,angle).span/UNIT);
}
function render(cfg,t,grid){
 const {mode,angle=0,direction='right',width=8,floor=0,peak=225,rate=40}=cfg;
 const pitch=period(cfg,grid)*UNIT;
 const {positions}=projection(grid,mode,angle);
 const shift=Math.round((t*(rate/100)%1)*pitch)*(direction==='left'?-1:1);
 const radius=width*UNIT/2,feather=Math.min(radius,4*UNIT,pitch/2-radius);
 const outer=radius+feather,inner=radius-feather;
 const frame=new Uint8Array(positions.length);
 for(let i=0;i<positions.length;i++){
   const delta=Math.abs(positions[i]-shift)%pitch;
   const distance=Math.min(delta,pitch-delta);
   if(distance>=outer)frame[i]=floor;
   else if(distance<=inner)frame[i]=peak;
   else{
     const a=(outer-distance)/(2*feather);
     frame[i]=floor+Math.round((peak-floor)*a*a*(3-2*a));
   }
 }
 return frame;
}
window.Bands=Object.freeze({render,period});
})();
