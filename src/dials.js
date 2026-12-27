/* Monospaced pixel dials for the 810-LED SCAR lid. Rows match dials.py. */
(() => {
'use strict';
const defaultZone='Asia/Shanghai', formats=new Map();
// Some WebKit builds ship older daylight-saving data than Ubuntu. Cache one
// offset per visible zone and minute, obtained from the same clock as the lid.
const offsets=new Map();
function calibrate(zone,minute,minutes){
  if(!Number.isInteger(minutes)||Math.abs(minutes)>1440)return;
  if(offsets.size>=20)offsets.delete(offsets.keys().next().value);
  offsets.set(zone,{minute,minutes});
}
function calibrated(zone,at){
  const entry=offsets.get(zone);
  if(entry?.minute===Math.floor(at/60000))return entry.minutes;
}
// A formatter is expensive. Reuse it for frames, but let the local clock
// follow changes to the desktop time zone while the application stays open.
function time(zone=defaultZone,at=Date.now()){
  const minutes=calibrated(zone,at);
  if(minutes!==undefined)return new Date(at+minutes*60000).toISOString().slice(11,19);
  if(zone==='local'){
    const d=new Date(at);
    return [d.getHours(),d.getMinutes(),d.getSeconds()].map(v=>String(v).padStart(2,'0')).join(':');
  }
  if(!formats.has(zone)){
    let f;
    try{f=new Intl.DateTimeFormat('en-GB',{timeZone:zone,hourCycle:'h23',hour:'2-digit',minute:'2-digit',second:'2-digit'});}
    catch{return '--:--:--';}
    if(formats.size>=20)formats.delete(formats.keys().next().value);
    formats.set(zone,f);
  }
  return formats.get(zone).format(at);
}
function offset(zone=defaultZone,at=Date.now()){
  const minutes=calibrated(zone,at);
  if(minutes!==undefined)return offsetLabel(minutes);
  if(time(zone,at).startsWith('-'))return '';
  // Include the date when comparing wall times near the international date line.
  const parts=new Intl.DateTimeFormat('en-GB',{timeZone:zone==='local'?undefined:zone,
    year:'numeric',month:'numeric',day:'numeric',hourCycle:'h23',hour:'numeric',minute:'numeric'}).formatToParts(at);
  const p=Object.fromEntries(parts.map(v=>[v.type,+v.value]));
  const delta=Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute)/60000-Math.floor(at/60000);
  return offsetLabel(delta);
}
function offsetLabel(delta){
  const mins=Math.abs(delta)%60;
  return 'UTC'+(delta<0?'-':'+')+Math.floor(Math.abs(delta)/60)+(mins?':'+String(mins).padStart(2,'0'):'');
}
const CLEAN={
  5:[[7,5,5,5,7],[2,6,2,2,7],[7,1,7,4,7],[7,1,3,1,7],[5,5,7,1,1],[7,4,7,1,7],[3,4,7,5,7],[7,1,2,2,2],[7,5,7,5,7],[7,5,7,1,6]],
  6:[[6,9,9,9,9,6],[2,6,2,2,2,7],[6,9,1,2,4,15],[14,1,6,1,1,14],[2,6,10,15,2,2],[15,8,14,1,1,14],[6,8,14,9,9,6],[15,1,2,2,4,4],[6,9,6,9,9,6],[6,9,9,7,1,6]],
  7:[[6,9,9,9,9,9,6],[2,6,2,2,2,2,7],[6,9,1,2,4,8,15],[14,1,1,6,1,1,14],[2,6,10,10,15,2,2],[15,8,8,14,1,1,14],[6,8,8,14,9,9,6],[15,1,1,2,2,4,4],[6,9,9,6,9,9,6],[6,9,9,7,1,1,6]],
  9:[[14,17,17,17,17,17,17,17,14],[4,12,20,4,4,4,4,4,31],[14,17,1,1,2,4,8,16,31],[30,1,1,2,12,2,1,1,30],[2,6,6,10,18,18,31,2,2],[31,16,16,16,30,1,1,17,14],[6,8,16,16,30,17,17,17,14],[31,1,2,2,4,4,8,8,8],[14,17,17,17,14,17,17,17,14],[14,17,17,17,15,1,1,2,12]],
  11:[[14,17,17,17,17,17,17,17,17,17,14],[4,12,20,4,4,4,4,4,4,4,31],[14,17,1,1,1,2,2,4,4,8,31],[30,1,1,1,2,12,2,1,1,17,14],[2,2,6,6,10,10,18,31,2,2,2],[31,16,16,16,30,1,1,1,1,17,14],[6,8,16,16,16,30,17,17,17,17,14],[31,1,1,2,2,4,4,8,8,8,8],[14,17,17,17,17,14,17,17,17,17,14],[14,17,17,17,17,15,1,1,1,2,12]],
  13:[[28,34,65,65,65,65,65,65,65,65,65,34,28],[8,24,40,72,8,8,8,8,8,8,8,8,127],[62,65,1,1,1,2,4,8,16,32,64,64,127],[62,65,1,1,1,2,28,2,1,1,1,65,62],[4,4,12,12,20,20,36,36,68,127,4,4,4],[127,64,64,64,64,126,1,1,1,1,1,65,62],[14,16,32,64,64,92,98,65,65,65,65,34,28],[127,1,1,2,2,4,4,8,8,16,16,16,16],[62,65,65,65,65,34,28,34,65,65,65,65,62],[28,34,65,65,65,65,35,29,1,1,2,4,56]],
};
const HEAVY=[[14,31,27,27,27,27,27,27,27,31,14],[6,14,30,6,6,6,6,6,6,31,31],[30,31,3,3,7,6,12,24,24,31,31],[30,31,3,3,14,14,3,3,3,31,30],[3,3,7,7,15,11,27,31,31,3,3],[31,31,24,24,30,31,3,3,3,31,30],[14,30,24,24,30,31,27,27,27,31,14],[31,31,3,3,6,6,12,12,12,12,12],[14,31,27,27,27,14,27,27,27,31,14],[14,31,27,27,27,31,15,3,3,15,14]];
const SEGMENTS=["abcdef","bc","abdeg","abcdg","bcfg","acdfg","acdefg","abc","abcdefg","abcdfg"];
function seven(n,w,h,x,y){
  const active=SEGMENTS[n],mid=Math.floor(h/2);
  const edge=x===0||x===w-1;
  if(y===0||y===mid||y===h-1){
    const segment=y===0?'a':y===mid?'g':'d';
    if(!edge)return active.includes(segment)?255:0;
    const [hi,lo]=x===0?'fe':'bc';
    if(y===mid&&active.includes(hi)&&active.includes(lo)&&!active.includes(segment))return 255;
    if((y!==h-1&&active.includes(hi))||(y!==0&&active.includes(lo))){
      return active.includes(segment)?(h<9?180:100):130;
    }
    return 0;
  }
  if(!edge)return 0;
  const segment=y<mid?(x===0?'f':'b'):(x===0?'e':'c');
  return active.includes(segment)?255:0;
}
const glyphs=new Map();
function glyph(face,w,h,n){
  const key=face+'-'+h+'-'+n;
  if(glyphs.has(key))return glyphs.get(key);
  const rows=face==='bold'&&h===11?HEAVY[n]:CLEAN[h][n];
  const ink=(x,y)=>x>=0&&x<w&&y>=0&&y<h&&(rows[y]&(1<<(w-1-x)));
  function sample(x,y){
    if(face==='digital')return seven(n,w,h,x,y);
    if(ink(x,y))return 255;
    if(face==='bold'&&h!==11){
      if(ink(x-1,y)||ink(x+1,y)){
        if(w<5)return n===1?115:80;
        if(n===1&&ink(x-1,y))return 225;
        const left=x<Math.floor(w/2);
        return (left&&ink(x-1,y))||(!left&&ink(x+1,y))?206:90;
      }
      if(ink(x,y-1)||ink(x,y+1))return h>=9?142:70;
    }
    return 0;
  }
  const data=Array.from({length:h},(_,y)=>Uint8Array.from({length:w},(_,x)=>sample(x,y)));
  glyphs.set(key,data);
  return data;
}
function frame(label,layout,face,size,grid){
  const groups=label.length/2,large=size==='large',flat=layout==='horizontal';
  const [w,h]=flat?(large?[4,6]:[3,5]):groups===2?(large?[7,13]:[5,9]):(large?[5,11]:[4,7]);
  const digits=Array.from(label,n=>glyph(face,w,h,+n));
  const out=new Uint8Array(grid.length);
  if(flat){
    // Sample each logical dot across two staggered rows.
    for(let i=0;i<groups;i++){
      const offset=(2*i-groups+1)*8,x0=27-(2*w+1)+offset,y0=41-h+offset;
      for(const {index,x,y} of grid){
        const col=Math.floor((x-x0)/2),row=Math.floor((y-y0)/2);
        if(col>=0&&col<2*w+1&&row>=0&&row<h&&col!==w){
          out[index]=digits[2*i+Math.floor(col/(w+1))][row][col%(w+1)];
        }
      }
    }
  }else{
    const gap=w===7?2:1, colon=gap,field=2*w+gap,advance=field+2*gap+colon;
    const left=Math.floor((68-(groups-1)*advance-field)/2),top=Math.floor((15-h)/2);
    for(const {index,u,v} of grid){
      const y=14-v-top;
      if(u<left||y<0||y>=h)continue;
      const i=Math.floor((u-left)/advance),x=(u-left)%advance;
      if(i>=groups)continue;
      if(x<w)out[index]=digits[2*i][y][x];
      else if(x>=w+gap&&x<field)out[index]=digits[2*i+1][y][x-w-gap];
      else if(i+1<groups&&x>=field+gap&&x<field+gap+colon){
        if(y===Math.floor(h/3)||y===h-1-Math.floor(h/3))out[index]=205;
      }
    }
  }
  return out;
}
function render(p,grid){
  const label=time(p.timezone).replace(/:/g,'').slice(0,p.seconds===false?4:6);
  if(label.startsWith('-'))return new Uint8Array(grid.length);
  return frame(label,p.layout||'diagonal',p.face||'clean',p.size||'large',grid);
}
window.Dials=Object.freeze({time,offset,defaultZone,calibrate,render,frame});
})();
