/* G835L RGB preview. The spatial field matches scenes.py. All coordinates are
 * normalized from the top-left corner of the keyboard. rate is in centihertz;
 * drift changes the row-to-row speed on the keyboard. The eye is sampled at
 * (.8, 0), the bar at eight equally spaced points along the bottom edge.
 *
 * Scenes.draw(deck,cfg,t,mirror,zoneTimes) paints both front zones and returns
 * the eye hex. Optional zoneTimes overrides t for individual zones in seconds.
 * Scenes.lid(cfg,t,zoneTimes) samples both visible RGB zones without the deck.
 * Scenes.color(zone,x,y,t,part) returns a #RRGGBB string for a single site.
 * Scenes.palettes exposes six stops per loop, or [] for a single custom color.
 * Static and breathing lamps take their color directly from the zone.
 */
(() => {
  'use strict';
  const palettes=Object.freeze({
    rainbow:Object.freeze(['#FF2452','#FFAF15','#91EF25','#00E7CE','#3284FF','#AE35FF']),
    ocean:Object.freeze(['#2744ED','#138DFA','#04E5EB','#77FFCE','#31B7F8','#6551FF']),
    sunset:Object.freeze(['#EE316E','#FF5127','#FFBE23','#FFA766','#FF508F','#9F43FF']),
    forest:Object.freeze(['#008770','#00D986','#9DEE29','#E7FA6F','#3EE670','#05B7AB']),
    neon:Object.freeze(['#933AFF','#FE2BD7','#FF6698','#FB29EA','#16EEFF','#314DFF']),
    mono:Object.freeze([])
  });
  const axes={right:[1,0],left:[-1,0],up:[0,-1],down:[0,1],se:[1,1],sw:[-1,1],ne:[1,-1],nw:[-1,-1]};
  const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
  const table=Object.fromEntries(Object.entries(palettes).map(([name,list])=>[name,list.map(rgb)]));
  const hex=Array.from({length:256},(_,i)=>i.toString(16).padStart(2,'0').toUpperCase());
  const tau=2*Math.PI;
  const crest=v=>.5+.5*Math.cos(tau*v);
  const byte=x=>hex[Math.min(255,Math.floor(.5+x))];
  const light=(rgb,level)=>'#'+byte(rgb[0]*level)+byte(rgb[1]*level)+byte(rgb[2]*level);
  function mix(colors,tone,level) {
    const p=(tone-Math.floor(tone))*6,i=Math.floor(p),f=p-i;
    const a=colors[i%6], b=colors[(i+1)%6];
    return '#'+byte((a[0]+(b[0]-a[0])*f)*level)
              +byte((a[1]+(b[1]-a[1])*f)*level)
              +byte((a[2]+(b[2]-a[2])*f)*level);
  }
  function field(zone,part,seconds){
    const mode=zone.mode;
    if(mode==='off')return ()=> '#000000';
    if(mode==='static')return ()=> zone.color.toUpperCase();
    const base=rgb(zone.color), colors=table[zone.palette], mono=zone.palette==='mono';
    const [dx,dy]=axes[zone.direction],ox=zone.x/100,oy=zone.y/100;
    const drift=part==='keyboard'?zone.drift*.006:0;
    const phase=seconds*zone.rate/100;
    if(mode==='curtain'){
      // Row offsets vanish on each reversal. Every key row closes and
      // reopens together even after hours of playback.
      const beat=phase-Math.floor(phase), closing=beat<.5;
      const step=closing?beat*2:beat*2-1;
      const lead=part==='keyboard' ? .25*zone.drift/100*Math.sin(.5*tau*step) : 0;
      const width=part==='bar' ? .104 : .062;
      const extent=part==='keyboard' ? .95 : 1;
      return (x,y)=>{
        const b=y-oy;
        const p=step+lead*b/Math.max(oy,1-oy);
        const ease=p*p*(3-2*p);
        const gap=(closing?1-ease:ease)*extent;
        const left=ox*(1-gap),right=ox+(1-ox)*gap;
        const dist=Math.min(Math.abs(x-left),Math.abs(x-right))/width;
        const focus=.78+.22*Math.exp(-10*b*b);
        const level=part==='eye' ? .22+.78*(1-gap)
          : .014+focus*(.81*Math.exp(-dist*dist)+.176*Math.exp(-.18*dist*dist));
        const tone=beat+.28*b+.10*Math.min(1,dist);
        return mono?light(base,level):mix(colors,tone,level);
      };
    }
    return (x,y)=>{
      const t=phase*(1+drift*(2*y-1));
      if(mode==='breathe')return light(base,.07+.93*crest(t));
      const u=(dx*x+dy*y+(dx<0)+(dy<0))/(Math.abs(dx)+Math.abs(dy));
      const a=x-ox,b=y-oy;
      let level=1,tone;
      if(mode==='wave'||mode==='cycle'){
        tone=mode==='wave'?.86*u-.065-t:-t-.08;
        if(mono)level=.10+.90*crest(tone);
      }else if(mode==='ripple'||mode==='vortex'){
        const radius=Math.hypot(a,b*.58);
        if(mode==='ripple'){
          const q=1.72*radius-t;
          level=.12+.88*crest(q)**2;
          tone=q+.44*radius-.1;
        }else{
          const q=Math.atan2(b*.58,a)/tau+radius*.94-t;
          level=mono?.17+.83*crest(q):.48+.52*crest(2*q);
          tone=q;
        }
      }else if(mode==='aurora'){
        const wind=Math.sin(tau*(u-t));
        const height=y-.5-.29*wind-.12*Math.sin(tau*(1.7*x+.16*y));
        level=.14+.72*Math.exp(-6*height*height)+.14*crest(2*u-t);
        tone=.22+.30*wind+.26*x+.10*y+.12*Math.cos(tau*(.5*y+t));
      }else if(mode==='stars'){
        let seed;
        if(part==='bar'){
          // Spread the eight peaks across the cycle, including repeated bends.
          seed=(3*Math.floor(x*7+.5)%8)/8;
        }else{
          const i=Math.floor(x*8192+.5),j=Math.floor(y*8192+.5);
          seed=(73*i+151*j+79*i*j+5*i*i)%991/991;
        }
        level=.065+.935*crest(seed-t)**7;
        tone=3*seed-t;
      }else if(mode==='comet'){
        const x=t-.89*u, gap=x-Math.floor(x);
        const trail=Math.max(Math.exp(-6*gap),Math.exp(-290*(1-gap)**2));
        level=.05+.95*trail;
        tone=t+.15*u+.10*Math.sin(tau*gap);
      }else if(mode==='sweep'){
        const q=.91*u-t;
        level=.08+.69*crest(q)**8+.23*crest(q+.19)**13;
        tone=q+.53*u-.1;
      }else return '#000000';
      return mono?light(base,level):mix(colors,tone,level);
    };
  }
  function color(zone,x,y,t,part='keyboard'){return field(zone,part,t)(x,y);}
  function eye(cfg,t){return color(cfg.eye,.80,0,t,'eye');}
  function lid(cfg,t,zoneTimes,legacyStrip=false){
    // Until the 0.8 helper is upgraded, match its original star positions.
    const part=legacyStrip&&cfg.bar.mode==='stars'?'legacyBar':'bar';
    const bar=field(cfg.bar,part,zoneTimes?.bar??t);
    const strip=Array.from({length:8},(_,i)=>bar(i/7,1));
    const gain=[0,.61,.8,1][cfg.brightness];
    return {badge:eye(cfg,zoneTimes?.eye??t),strip,gain};
  }
  function draw(deck,cfg,t,mirror,zoneTimes,legacyStrip=false){
    const key=field(cfg.keyboard,'keyboard',zoneTimes?.keyboard??t);
    const {badge,strip,gain}=lid(cfg,t,zoneTimes,legacyStrip);
    if(deck.renderField)deck.renderField(key,strip,gain);
    else deck.render(Array.from({length:32},(_,i)=>key(i/31,.5)),strip.flatMap(v=>[v,v]),gain);
    if(mirror)mirror(badge,strip,gain);
    return badge;
  }
  window.Scenes=Object.freeze({palettes,draw,lid,eye,color});
})();
