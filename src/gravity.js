/* Progressive vertical motion on real or strip columns. See gravity.py. */
(()=>{
'use strict';
const cache=new WeakMap();
function geometry(grid){
 if(cache.has(grid))return cache.get(grid);
 const columns=new Map();
 for(const point of grid){
   if(!columns.has(point.x))columns.set(point.x,[]);
   columns.get(point.x).push(point);
 }
 for(const path of columns.values())path.sort((a,b)=>a.y-b.y);
 const state={columns:Array.from(columns.entries()).sort((a,b)=>a[0]-b[0])};
 cache.set(grid,state);
 return state;
}
function plan(data,effect,grid,order,depths){
 const state=geometry(grid);
 if(effect===state.effect&&order===state.order&&state.target.every((v,i)=>v===data[i])&&
    (depths===state.depths||depths&&state.depths&&depths.every((v,i)=>v===state.depths[i])))return state.program;
 const layered=effect==='sand'&&order!=='sweep';
 const lanes=[],program=[];
 let top=Infinity,bottom=-Infinity;
 for(const [x,path] of state.columns){
   const grains=[];
   for(let dest=path.length-1;dest>=0;dest--){
     const {y,index,u=x,v=14-y}=path[dest];
     if(!data[index])continue;
     const d=14-v;
     let layer=y;
     if(layered){
       layer=order==='height'?u+d:d;
       if(order==='rows'&&depths)layer=-depths[index];
     }
     grains.push({dest,y:layer,level:data[index]});
     top=Math.min(top,layer);bottom=Math.max(bottom,layer);
   }
   if(depths)grains.sort((a,b)=>b.y-a.y);
   if(grains.length)lanes.push({x,path,grains});
 }
 lanes.forEach(({x,path,grains},col)=>{
   const last=path.length-1;
   const across=col/Math.max(1,lanes.length-1);
   const stream=((113*x+41*x*x+5)%149)/149;
   const start=.445*across+.031*stream;
   let previous=-1;
   grains.forEach(({dest,y,level},rank)=>{
     let launch,duration,source;
     if(effect==='rise'){
       launch=.41*(bottom-y)/Math.max(1,bottom-top);
       duration=.29;
       source=Math.min(last,dest+9);
     }else if(layered){
       const land=.15+.56*(bottom-y)/Math.max(1,bottom-top);
       if(land-previous<.064){
         duration=.022;
         source=Math.max(0,dest-2);
       }else{
         duration=.076+.071*stream;
         source=0;
         previous=land;
       }
       launch=land-duration;
     }else{
       const jitter=((43*x+101*y+17*x*y+29*y*y)%211)/211;
       const fraction=(rank+.42*jitter)/grains.length;
       let land=start+.124+.149*fraction;
       duration=(.076+.048*dest/14)*(.9+.10*jitter);
       source=0;
       if(lanes.length===1&&grains.length===1)duration=land=.26;
       else if(land-previous<.057){
         duration=.022;
         source=Math.max(0,dest-2);
       }else previous=land;
       launch=land-duration;
     }
     program.push({launch,duration,path,source,dest,level});
   });
 });
 state.effect=effect;state.order=order;state.target=Uint8Array.from(data);state.program=program;
 state.depths=depths&&Uint8Array.from(depths);
 return program;
}
function render(data,effect,p,grid,order='sweep',depths=null){
 if(effect!=='rise'&&effect!=='sand')throw new Error('Unknown vertical motion');
 if(!['sweep','rows','height'].includes(order))throw new Error('Unknown sand order');
 if(p<=0)return new Uint8Array(data.length);
 if(p>=.75){
   if(p<=.90)return Uint8Array.from(data);
   const gain=Math.max(0,10*(1-p));
   return Uint8Array.from(data,v=>Math.round(v*gain));
 }
 const out=new Uint8Array(data.length),settled=[];
 for(const grain of plan(data,effect,grid,order,depths)){
   const {launch,duration,path,source,dest,level}=grain;
   if(p<=launch)continue;
   const t=(p-launch)/duration;
   if(t>=1){settled.push(grain);continue;}
   const f=effect==='sand'?t*t:1-(1-t)*(1-t);
   const pos=source+(dest-source)*f;
   const value=level*(Math.min(1,t*4)*(effect==='sand'?.68+.32*t:1));
   const at=Math.floor(pos),frac=pos-at;
   let slot=path[at].index;
   out[slot]=Math.max(out[slot],Math.round(value*(1-frac)));
   if(frac&&at+1<path.length){
     slot=path[at+1].index;
     out[slot]=Math.max(out[slot],Math.round(value*frac));
   }
 }
 for(const {path,dest,level} of settled)out[path[dest].index]=level;
 return out;
}
window.Gravity=Object.freeze({render});
})();
