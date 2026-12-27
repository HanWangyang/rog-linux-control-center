/* SCAR 18 · preview and stills use the hardware order from art.js.
   Along the band use (u,14-v). Upright text uses staggered (x,y). */
(() => {
'use strict';
const ICONS={"heart": [0, 3612, 7998, 16383, 16383, 16383, 8190, 4092, 2040, 1008, 480, 192, 0], "coffee": [1088, 2176, 1088, 0, 8190, 8187, 8179, 8190, 4080, 2016, 0, 16380, 8184], "game": [0, 0, 3612, 8190, 16383, 15351, 12767, 15359, 15903, 15375, 14343, 0, 0], "smile": [1008, 4092, 7182, 6150, 13107, 13107, 12291, 13323, 13299, 6150, 7182, 4092, 1008], "bolt": [252, 504, 1008, 2016, 4032, 8190, 8188, 504, 1008, 960, 1920, 1536, 2048], "music": [14, 254, 2022, 1542, 1542, 1542, 1542, 1566, 1598, 7740, 15872, 15360, 0], "car": [0, 2040, 4092, 3084, 6150, 16383, 16383, 10233, 10233, 16383, 6150, 6150, 0], "moon": [224, 964, 1934, 3844, 7936, 7936, 7936, 8064, 4066, 4094, 2044, 1016, 224]};
const grid=window.animeGrid, EM=40;
const clamp=(n,min=0,max=255)=>Math.max(min,Math.min(max,n));
const cache=new Map();
const strip=grid.map(({index,u,v})=>({index,u,v,x:u,y:14-v}));
// Each original LED samples a 180° view around the middle of the complete
// 40×15 band. The trapezoid has unequal row lengths, not reversible wiring.
const turned=grid.map(({index,u,v,x,y})=>({index,u:67-u,v:14-v,x:53-x,y:81-y}));
const turnedStrip=turned.map(({index,u,v})=>({index,u,v,x:u,y:14-v}));
const turnedGravity=turned.map(({index,u,v,x,y})=>({index,u,v,x:x+14,y:y-14}));
const address=new Map(grid.map(({index,u,v})=>[u*15+14-v,index]));
function lines(raw,n){
 const text=raw.trim(), chars=Array.from(text);
 if(n===1||chars.length<2)return [text.replace('\n',' ')];
 if(text.includes('\n'))return text.split('\n',2).map(s=>s.trim());
 const mid=Math.ceil(chars.length/2);
 let pos=mid,best=Infinity;
 chars.forEach((ch,i)=>{
   if(ch===' '&&Math.abs(i-mid)<best){pos=i;best=Math.abs(i-mid);}
 });
 return [chars.slice(0,pos).join('').trim(),chars.slice(pos).join('').trim()];
}
function raster(text,width,height,vertical,flat,moving,cuts=null,light=false){
 const canvas=document.createElement('canvas');
 const ctx=canvas.getContext('2d',{willReadFrequently:true});
 const chars=Array.from(text), len=chars.length;
 const font=(light?'400 ':'700 ')+EM+'px "Noto Sans CJK SC","Noto Sans SC","DejaVu Sans",sans-serif';
 ctx.font=font;
 canvas.width=vertical?EM+8:Math.ceil(ctx.measureText(text).width)+16;
 canvas.height=vertical?(EM+8)*len:EM*2;
 ctx.font=font;ctx.fillStyle='#fff';
 let rows,cols;
 if(vertical){
   ctx.textAlign='center';
   chars.forEach((c,i)=>ctx.fillText(c,(EM+8)/2,(EM+8)*i+EM));
   rows=moving?18*len:Math.min(height,16*len);
   cols=Math.min(width,Math.max(2,Math.round(rows/len/(moving?1.44:1.08))));
 }else{
   ctx.fillText(text,8,EM+8);
   rows=height;
   const units=chars.reduce((n,c)=>n+(c.codePointAt(0)<128?.61:1),0);
   cols=Math.max(2,Math.round(units*rows/(flat?1.44:1)));
   if(!moving&&cols>width){rows=Math.max(5,Math.round(rows*width/cols));cols=width;}
 }
 // Filter the complete area each diode covers rather than point-sampling
 // thin strokes. Canvas and FreeType can differ slightly in text hinting.
 const w=canvas.width,h=canvas.height;
 const pixels=ctx.getImageData(0,0,w,h).data;
 let x0=w,x1=0,y0=h,y1=0;
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   if(!pixels[4*(y*w+x)+3])continue;
   x0=Math.min(x0,x);x1=Math.max(x1,x+1);y0=Math.min(y0,y);y1=Math.max(y1,y+1);
 }
 if(x0>=x1)return null;
 if(cuts){
   const [start,end,span]=vertical?[y0,y1,rows]:[x0,x1,cols];
   chars.forEach((_,i)=>{
     const advance=vertical?(EM+8)*(i+1):8+ctx.measureText(chars.slice(0,i+1).join('')).width;
     cuts.push(clamp(Math.round((advance-start)*span/(end-start)),0,span));
   });
   cuts[cuts.length-1]=span;
 }
 const data=new Uint8Array(rows*cols);
 const edge=(origin,end,n,i)=>origin+Math.round(i*(end-origin)/n);
 for(let j=0;j<rows;j++){
   const ya=Math.min(y1-1,edge(y0,y1,rows,j)),yb=Math.max(ya+1,edge(y0,y1,rows,j+1));
   for(let i=0;i<cols;i++){
     const xa=Math.min(x1-1,edge(x0,x1,cols,i)),xb=Math.max(xa+1,edge(x0,x1,cols,i+1));
     let sum=0;
     for(let y=ya;y<yb;y++)for(let x=xa;x<xb;x++)sum+=pixels[4*(y*w+x)+3];
     data[j*cols+i]=clamp(Math.round((sum/((yb-ya)*(xb-xa))-10)*1.30));
   }
 }
 return {cols,rows,data};
}
function strips(p){
 const moving=p.rate>0,rotate=p.rotate180===true;
 const key=JSON.stringify([p.text,p.layout,p.lines,moving,!!p.motion,p.face,p.size,rotate]);
 if(cache.has(key))return cache.get(key);
 const parts=lines(p.text,p.lines), vertical=p.layout==='vertical',flat=p.layout==='horizontal';
 const list=[];
 parts.forEach((line,i)=>{
   if(!line)return;
   let w,h,x0,y0;
   if(flat){
     const large=moving||Array.from(line).length===1;
     w=large?14:18;h=large?16:12;
     x0=(parts.length===1?18:9+18*i)+(large?2:0);y0=x0+29-h;
   }else if(vertical){
     const large=moving||Array.from(line).length===1;
     w=large?12:10;h=large?18:20;
     x0=(parts.length===1?22:29-14*i)-(large?1:0);y0=x0+29-h;
   }else{
     w=40;h=parts.length===1?13:7;
     x0=14;y0=parts.length===1?1:i*8;
   }
   const bitmap=textBitmap(line,w,h,vertical,flat,moving,null,p.face||'classic',p.size||'large',
                           !!p.motion&&(moving||Array.from(line).length<=6));
   if(!bitmap)return;
   const {cols,rows,data}=bitmap;
   x0+=Math.max(0,Math.floor((w-cols)/2));y0+=Math.max(0,Math.floor((h-rows)/2));
   const points=[];
   (rotate?turned:grid).forEach(({index,u,v,x,y})=>{
     if(!flat&&!vertical&&(u<14||u>53))return;
     const xi=(flat||vertical?x:u)-x0,yi=(flat||vertical?y:14-v)-y0;
     if(vertical){
       if(xi>=0&&xi<cols)points.push([index,yi,xi]);
     }else if(yi>=0&&yi<rows)points.push([index,xi,yi*cols]);
   });
   const span=vertical?rows:cols,stride=vertical?cols:1;
   const cycle=Math.max(flat||vertical?32:48,span+(flat||vertical?9:12));
   list.push({points,span,stride,cycle,data});
 });
 if(cache.size>=20)cache.delete(cache.keys().next().value);
 cache.set(key,list);
 return list;
}
function text(p,t,out){
 const shift=t*p.rate/100*(p.layout==='horizontal'?8.5:12);
 const base=Math.floor(shift),phase=shift-base;
 for(const {points,span,stride,cycle,data} of strips(p)){
   for(const [addr,pos,start] of points){
     let head=pos+base;
     if(p.rate)head=((head%cycle)+cycle)%cycle;
     const a=head>=0&&head<span?data[start+head*stride]:0;
     const tail=(head+1)%cycle,b=tail<span?data[start+tail*stride]:0;
     out[addr]=phase?Math.round(a+(b-a)*phase):a;
   }
 }
}
function icon(p,t,out,view){
 const glyph=ICONS[p.icon],phase=t*p.rate/100;
 view.forEach(({index,u,v})=>{
   const d=14-v;
   if(u>=27&&u<=40&&d>=1&&d<=13&&(glyph[d-1]&(1<<(40-u))))out[index]=255;
   else if(d>=2&&d<=12){
     const edge=Math.min(u,67-u)+Math.abs(d-7);
     if([16,17,21,22,26,27].includes(edge)){
       const k=Math.floor((edge-16)/5);
       out[index]=p.rate?Math.round(115+95*Math.cos(2*Math.PI*(phase-k/3))):45+45*k;
     }
   }
 });
}

// Fixed 5×7 cells for short alphanumeric labels. Keep these masks and the
// animation timings paired with signage.py. Never shift the USB byte indices.
const letters={"A":[14,17,17,31,17,17,17],"B":[30,17,17,30,17,17,30],"C":[14,17,16,16,16,17,14],"D":[30,17,17,17,17,17,30],"E":[31,16,16,30,16,16,31],"F":[31,16,16,30,16,16,16],"G":[14,17,16,23,17,17,15],"H":[17,17,17,31,17,17,17],"I":[14,4,4,4,4,4,14],"J":[7,2,2,2,2,18,12],"K":[17,18,20,24,20,18,17],"L":[16,16,16,16,16,16,31],"M":[17,27,21,21,17,17,17],"N":[17,25,25,21,19,19,17],"O":[14,17,17,17,17,17,14],"P":[30,17,17,30,16,16,16],"Q":[14,17,17,17,21,18,13],"R":[30,17,17,30,20,18,17],"S":[15,16,16,14,1,1,30],"T":[31,4,4,4,4,4,4],"U":[17,17,17,17,17,17,14],"V":[17,17,17,17,17,10,4],"W":[17,17,17,21,21,21,10],"X":[17,17,10,4,10,17,17],"Y":[17,17,10,4,4,4,4],"Z":[31,1,2,4,8,16,31],"a":[0,0,14,1,15,17,15],"b":[16,16,22,25,17,17,30],"c":[0,0,14,17,16,17,14],"d":[1,1,13,19,17,17,15],"e":[0,0,14,17,31,16,14],"f":[6,9,8,28,8,8,8],"g":[0,15,17,17,15,1,14],"h":[16,16,22,25,17,17,17],"i":[4,0,12,4,4,4,14],"j":[2,0,6,2,2,18,12],"k":[16,16,18,20,24,20,18],"l":[12,4,4,4,4,4,14],"m":[0,0,26,21,21,17,17],"n":[0,0,22,25,17,17,17],"o":[0,0,14,17,17,17,14],"p":[0,30,17,17,30,16,16],"q":[0,15,17,17,15,1,1],"r":[0,0,22,25,16,16,16],"s":[0,0,15,16,14,1,30],"t":[8,8,28,8,8,9,6],"u":[0,0,17,17,17,19,13],"v":[0,0,17,17,17,10,4],"w":[0,0,17,17,21,21,10],"x":[0,0,17,10,4,10,17],"y":[0,17,17,17,15,1,14],"z":[0,0,31,2,4,8,31],"0":[14,17,19,21,25,17,14],"1":[4,12,4,4,4,4,14],"2":[14,17,1,2,4,8,31],"3":[30,1,1,14,1,1,30],"4":[2,6,10,18,31,2,2],"5":[31,16,16,30,1,1,30],"6":[14,16,16,30,17,17,14],"7":[31,1,2,4,8,8,8],"8":[14,17,17,14,17,17,14],"9":[14,17,17,15,1,1,14]," ":[0,0,0,0,0,0,0],".":[0,0,0,0,0,6,6],"-":[0,0,0,14,0,0,0],"!":[4,4,4,4,4,0,4],"?":[14,17,1,2,4,0,4],":":[0,4,4,0,4,4,0],"+":[0,4,4,31,4,4,0],"/":[1,1,2,4,8,16,16],"_":[0,0,0,0,0,0,31]};
const layers=new Map();
function letterBitmap(chars,height,moving=false){
 if(!chars.every(c=>letters[c]))return null;
 const scale=height>=13&&(moving||chars.length<=3)?2:1;
 const cols=(chars.length*6-1)*scale,rows=7*scale;
 const data=Uint8Array.from({length:rows*cols},(_,i)=>{
   const x=Math.floor((i%cols)/scale),y=Math.floor(i/(cols*scale));
   return (x%6<5 && (letters[chars[Math.floor(x/6)]][y]&(16>>(x%6))))?255:0;
 });
 return {cols,rows,data};
}
const textSizes={small:8,medium:10,large:12};
const pixelTables=new Map();
function pixelGlyph(size,char){
 // Same sorted, fixed-length records as _pixel_glyph in signage.py.
 if(!window.ROGPixel?.[size])return null;
 if(!pixelTables.has(size))pixelTables.set(size,atob(window.ROGPixel[size]));
 const data=pixelTables.get(size),stride=3+Math.ceil(size*size/8),code=char.codePointAt(0);
 let lo=0,hi=Math.floor(data.length/stride);
 while(lo<hi){
   const mid=(lo+hi)>>1,at=mid*stride;
   const key=(data.charCodeAt(at)<<16)|(data.charCodeAt(at+1)<<8)|data.charCodeAt(at+2);
   if((key>>4)===code)return [key&15,data.slice(at+3,at+stride)];
   if((key>>4)<code)lo=mid+1;else hi=mid;
 }
 return null;
}
function resizeText(bitmap,width,height){
 const {cols:w,rows:h}=bitmap;
 let src=bitmap.data;
 if(w===width&&h===height)return bitmap;
 if(w!==width){
   const out=new Uint8Array(width*h);
   for(let y=0;y<h;y++)for(let x=0;x<width;x++){
     const a=x*w,b=a+w;
     let area=0;
     for(let i=Math.floor(a/width);i*width<b;i++){
       area+=src[y*w+i]*(Math.min(b,(i+1)*width)-Math.max(a,i*width));
     }
     out[y*width+x]=Math.round(area/w);
   }
   src=out;
 }
 if(h!==height){
   const out=new Uint8Array(width*height);
   for(let y=0;y<height;y++)for(let x=0;x<width;x++){
     const a=y*h,b=a+h;
     let area=0;
     for(let i=Math.floor(a/height);i*height<b;i++){
       area+=src[i*width+x]*(Math.min(b,(i+1)*height)-Math.max(a,i*height));
     }
     out[y*width+x]=Math.round(area/h);
   }
   src=out;
 }
 return {cols:width,rows:height,data:src};
}
function pixelRaster(word,width,height,vertical,flat,moving,cuts,size){
 const points=[],edges=[];
 let cursor=0,left=Infinity,top=Infinity,right=-1,bottom=-1;
 for(const char of word){
   const glyph=pixelGlyph(size,char);
   if(!glyph)return null;
   const [advance,mask]=glyph;
   const x0=vertical?Math.floor((size-advance)/2):cursor,y0=vertical?cursor:0;
   const before=points.length;
   for(let y=0;y<size;y++)for(let x=0;x<advance;x++){
     const bit=y*size+x;
     if(!(mask.charCodeAt(bit>>3)&(1<<(bit&7))))continue;
     const xx=x+x0,yy=y+y0;
     left=Math.min(left,xx);top=Math.min(top,yy);
     right=Math.max(right,xx);bottom=Math.max(bottom,yy);
     points.push([xx,yy]);
   }
   if(before===points.length&&char.trim())return null;
   cursor+=vertical?size:advance;
   edges.push(cursor);
 }
 if(!points.length)return null;
 const w=right-left+1,h=bottom-top+1;
 const ink=new Uint8Array(w*h);
 for(const [x,y] of points)ink[(y-top)*w+x-left]=255;
 const cols=moving&&!vertical?w:Math.min(width,w);
 let rows=vertical||flat?Math.round(h*144/100):h;
 if(!(moving&&vertical))rows=Math.min(height,rows);
 if(cuts){
   const [start,span,target]=vertical?[top,h,rows]:[left,w,cols];
   edges.forEach(v=>cuts.push(clamp(Math.round((v-start)*target/span),0,target)));
   cuts[cuts.length-1]=target;
 }
 const raster=resizeText({cols:w,rows:h,data:ink},cols,rows);
 if(vertical||flat){
   const data=raster.data,out=data.slice();
   data.forEach((level,j)=>{
     if(!level)return;
     const y=Math.floor(j/cols),x=j%cols;
     for(const k of [y?j-cols:j,y+1<rows?j+cols:j,x?j-1:j,x+1<cols?j+1:j]){
       out[k]=Math.max(out[k],Math.floor((level+1)/3));
     }
   });
   raster.data=out;
 }
 return raster;
}
function textBitmap(word,width,height,vertical,flat,moving,cuts,face,size,allowLetters=true){
 const em=textSizes[size],chars=Array.from(word);
 if(face==='pixel'){
   const exact=pixelRaster(word,width,height,vertical,flat,moving,cuts,em);
   if(exact)return exact;
 }
 const latin=allowLetters&&!vertical&&!flat&&face==='classic'&&letterBitmap(chars,height,moving);
 const source=latin||raster(word,width,height===14?12:height,vertical,flat,moving,cuts,face!=='classic');
 if(!source)return null;
 const {cols,rows}=source;
 const limit=moving&&!vertical?cols:Math.min(width,cols);
 const w=Math.max(1,Math.round(limit*em/12)),h=Math.max(1,Math.round(rows*em/12));
 if(cuts){
   if(latin)chars.forEach((_,i)=>cuts.push(Math.min(cols,(i+1)*6*(rows/7))));
   const [src,dst]=vertical?[rows,h]:[cols,w];
   cuts.forEach((v,i)=>cuts[i]=Math.round(v*dst/src));
   cuts[cuts.length-1]=dst;
 }
 return resizeText(source,w,h);
}
function layer(word,layout,row,count,face='classic',size='large'){
 const key=JSON.stringify([word,layout,row,count,face,size]);
 if(layers.has(key))return layers.get(key);
 const vertical=layout==='vertical',flat=layout==='horizontal';
 const chars=Array.from(word),large=chars.length===1;
 let width,height,x0,y0;
 if(flat){
   width=large?14:18;height=large?16:12;
   x0=(count===1?18:9+18*row)+(large?2:0);y0=x0+29-height;
 }else if(vertical){
   width=large?12:10;height=large?18:20;
   x0=(count===1?22:29-14*row)-(large?1:0);y0=x0+29-height;
 }else{
   width=36;height=count===1?14:7;
   x0=16;y0=count===1?0:row*8;
 }
 const edges=[];
 const bmp=textBitmap(word,width,height,vertical,flat,false,edges,face,size);
 if(!bmp)return null;
 const {cols:w,rows:h,data:ink}=bmp;
 const left=x0+Math.floor((width-w)/2);
 const top=!vertical&&!flat&&count===1?Math.floor((15-h)/2):y0+Math.floor((height-h)/2);
 const shape={left,top,w,h,ink,edges};
 if(layers.size>=64)layers.delete(layers.keys().next().value);
 layers.set(key,shape);
 return shape;
}
function iconLayer(name){
 if(layers.has(name))return layers.get(name);
 const ink=Uint8Array.from({length:14*13},(_,i)=>ICONS[name][Math.floor(i/14)]&(1<<(13-i%14))?255:0);
 const shape={left:27,top:1,w:14,h:13,ink,edges:Array.from({length:12},(_,i)=>i+3)};
 layers.set(name,shape);
 return shape;
}
function paint(out,shape,layout,count,effect,p,depths=null,view=grid){
 let {left,top,w,h,ink,edges}=shape;
 const diagonal=layout==='diagonal';
 const bottoms=depths&&new Int16Array(edges.length).fill(-1),glyphPoints=depths&&[];
 let gain=1,scale=1,cut=null;
 if(effect==='bounce'){
   const travel=1-Math.abs(2*((p+.25)%1)-1);
   const hit=Math.max(0,1-Math.min(travel,1-travel)/.16);
   scale=1-.29*hit*hit;
   left=14+(40-w*scale)*travel;
 }else if(effect==='scroll')left=14+(13+40*p)%40;
 else if(effect==='type')cut=edges[Math.min(edges.length-1,Math.floor(p*edges.length/.63))];
 else if(effect==='pulse')gain=.15+.85*(.5+.5*Math.cos(2*Math.PI*p));
 if(effect==='type')gain*=Math.min(1,(1-p)/.1);
 for(const {index,u,v,x,y} of view){
   if(diagonal&&(u<14||u>53))continue;
   const yy=(diagonal?14-v:y)-top;
   if(yy<0||yy>=h)continue;
   let xx=((diagonal?u:x)-left+.5)/scale-.5;
   if(effect==='scroll'&&xx< -1)xx+=40;
   if(xx<=-1||xx>=w)continue;
   if(cut!==null&&(layout==='vertical'?yy:xx)>=cut)continue;
   const base=Math.floor(xx),fraction=xx-base;
   const j=yy*w+base;
   const a=base>=0?ink[j]:0,b=base+1<w?ink[j+1]:0;
   const level=Math.round((a+(b-a)*fraction)*gain);
   out[index]=Math.max(out[index],level);
   if(depths&&level){
     const glyph=edges.findIndex(edge=>edge>(layout==='vertical'?yy:xx));
     bottoms[glyph]=Math.max(bottoms[glyph],yy);
     glyphPoints.push({index,glyph,yy});
   }
 }
 if(depths)for(const {index,glyph,yy} of glyphPoints)depths[index]=bottoms[glyph]-yy;
}
function bounce(data,p,rotate=false){
 // Translate the whole frame by the same number of real LEDs on each row.
 let left=68,right=68;
 for(const {index,x,y} of grid)if(data[index]){
   left=Math.min(left,x);right=Math.min(right,67-y);
 }
 if(rotate)[left,right]=[right,left];
 const amount=1-Math.abs(4*(p%.5)-1);
 const delta=(rotate?-1:1)*Math.round((p<.5?right:-left)*Math.min(1,amount/.92));
 const moved=new Uint8Array(810);
 for(const {index,u,v} of grid)if(data[index])moved[address.get((u+delta)*15+14-v)]=data[index];
 return moved;
}
function revealText(out,shapes,layout,edge,gain,view=grid){
 const vertical=layout==='vertical',diagonal=layout==='diagonal';
 if(view===turned&&!diagonal)edge+=vertical?14:-14;
 const cuts=new Float64Array(68).fill(edge);
 for(const {left,top,w,h,edges} of shapes){
   const [origin,extent,start,span]=vertical?[top,h,left,w]:[left,w,top,h];
   if(edge<=origin||edge>=origin+extent)continue;
   let boundary=0;
   for(const n of edges)if(Math.abs(origin+n-edge)<Math.abs(origin+boundary-edge))boundary=n;
   cuts.fill(origin+boundary,start,start+span);
 }
 for(const {index,u,v,x,y} of view){
   const along=diagonal?u:vertical?y:x,cross=diagonal?14-v:vertical?x:y;
   out[index]=along<(cuts[cross]??edge)?Math.round(out[index]*gain):0;
 }
}
function animateSign(cfg,t,out){
 const isIcon=cfg.mode==='icon',rate=cfg.rate;
 const rotate=cfg.rotate180===true,view=rotate?turned:grid;
 let effect=cfg.motion??(isIcon?'arrows':'scroll');
 if(isIcon&&effect==='arrows')return icon(cfg,t,out,view);
 if(!isIcon&&(!cfg.motion||(effect==='scroll'&&rate)))return text(cfg,t,out);
 if(!rate)effect='still';
 const duration=({bounce:2.6,pulse:2.2,scroll:3.2})[effect]||3;
 const p=effect==='still'?0:(t*rate/100/duration)%1;
 const layout=isIcon?'diagonal':cfg.layout;
 const vertical=effect==='rise'||effect==='sand';
 const physical=vertical&&cfg.axis==='physical';
 const reveal=(effect==='type'||effect==='pulse')&&cfg.invert;
 const bouncing=effect==='bounce'&&!isIcon;
 const draw=vertical||bouncing||reveal?'still':effect;
 const shapes=[];
 const byLetter=effect==='sand'&&cfg.sandOrder==='rows'&&!isIcon&&!cfg.invert;
 const depths=byLetter?new Uint8Array(810):null;
 if(isIcon)paint(out,iconLayer(cfg.icon),'diagonal',1,draw,p,depths,view);
 else{
   const phrases=lines(cfg.text,cfg.lines);
   phrases.forEach((word,i)=>{
     const shape=word&&layer(word,layout,i,phrases.length,cfg.face||'classic',cfg.size||'large');
     if(shape){shapes.push(shape);paint(out,shape,layout,phrases.length,draw,p,depths,view);}
   });
 }
 if(vertical||reveal){
   if(cfg.invert)for(let i=0;i<out.length;i++)out[i]=255-out[i];
   const paths=rotate?(physical?turnedGravity:turnedStrip):(physical?grid:strip);
   if(vertical)out.set(window.Gravity.render(out,effect,p,paths,cfg.sandOrder,depths));
   else if(effect==='pulse'){
     const gain=.15+.85*(.5+.5*Math.cos(2*Math.PI*p));
     for(let i=0;i<out.length;i++)out[i]=Math.round(out[i]*gain);
   }else{
     revealText(out,shapes,layout,68*Math.min(1,p/.63),Math.min(1,10*(1-p)),view);
   }
 }
 if(bouncing)out.set(bounce(out,p,rotate));
}
function levels(values,out){
 grid.forEach(({index,u,v})=>{
   const x=u-14;
   if(x>=0&&x<40&&x%5!==4){
     const band=Math.floor(x/5)*2+Math.floor((x%5)/2);
     out[index]=Math.round(clamp(15*values[band]/255-v,0,1)*(255-6*(14-v)));
   }
 });
}
function render(p,elapsed=0){
 const out=new Uint8Array(810);
 if(p.mode==='text'||p.mode==='icon'){
   animateSign(p,elapsed,out);
   const built=p.rate>0&&['sand','rise','type','pulse'].includes(p.motion);
   if(p.invert&&!built)for(let i=0;i<out.length;i++)out[i]=255-out[i];
 }
 else if(p.mode==='clock')return window.Dials.render(p,p.rotate180===true?turned:grid);
 else if(p.mode==='levels')levels(p.levels,out);
 return out;
}
// Use the renderer's actual wrapping rules for the optional readability hint.
function dense(p){
 return lines(p.text,p.lines).some(line=>{
   const chars=Array.from(line);
   if(p.layout==='vertical')return chars.length>2;
   const length=chars.reduce((n,c)=>n+(c.codePointAt(0)<128?.6:1),0);
   return length>(p.layout==='diagonal'?4:1.9);
 });
}
// Keep in sync with power.turn_drawing. The long and short edges swap sides.
function turnDrawing(data){
 const corners=new Set([[0,0],[67,0],[14,14],[53,14]].map(([u,d])=>data[address.get(u*15+d)]));
 const background=corners.size===1&&data.filter(n=>n===data[0]).length>data.length/2?data[0]:0;
 const result=new Uint8Array(810).fill(background);
 let scale=1;
 for(const {u,v,index} of grid)if(data[index]!==background)
   scale=Math.min(scale,(39+2*(14-v))/Math.abs(67-2*u));
 for(const {u,v,index} of grid)if(data[index]!==background){
   const dest=address.get(Math.floor(34+(33.5-u)*scale)*15+v);
   if(Math.abs(data[index]-background)>Math.abs(result[dest]-background))result[dest]=data[index];
 }
 return result;
}
window.Signage=Object.freeze({render,dense,turnDrawing});
})();
