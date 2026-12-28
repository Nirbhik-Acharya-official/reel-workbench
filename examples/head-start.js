// Two cards. Eight visits. One small difference.
const sea = "#006D65", glass = "#C7EEE8", ivory = "#FFFDF6", black = "#1A2023";
function littleCar(turn=0) {
  oval(0,91,238,12,"#18192026");
  // Curved roof, quarter window and a small radio aerial.
  line([[-106,-64],[-139,-122]],black,4);
  dot(-139,-122,5,black);
  ctx.beginPath();
  ctx.moveTo(-212,-6); ctx.lineTo(-140,-83);
  ctx.quadraticCurveTo(-117,-107,-75,-106);
  ctx.lineTo(40,-106); ctx.quadraticCurveTo(73,-105,96,-80);
  ctx.lineTo(152,-20); ctx.bezierCurveTo(209,-14,233,0,232,47);
  ctx.lineTo(231,61); ctx.lineTo(-228,61);
  ctx.quadraticCurveTo(-247,6,-212,-6);
  paint("#FF7846",black,5);
  shape([[-168,-20],[-108,-85],[-32,-85],[-32,-20]],glass,black,5);
  shape([[-11,-85],[55,-85],[119,-20],[-11,-20]],glass,black,5);
  for(const x of [-91,31]) line([[x,-32],[x+29,-73]],"#FFFFFFC7",8);
  box(-23,-10,133,58,9,null,black,3);
  box(-4,-1,24,6,3,black);
  box(-240,36,44,15,5,ivory,black,4);
  box(198,34,45,17,6,ivory,black,4);
  box(198,4,29,20,10,"#FFE89B",black,4);
  box(-230,1,25,22,7,"#BD2912",black,4);
  for(const x of [-141,147]) group(x,55,1,turn,()=>{
    dot(0,0,45,black);
    dot(0,0,30,ivory);
    dot(0,0,16,sea,black,3);
    dot(0,-21,4,black);
  });
}

function seal(x,y,r,angle,ink) {
  group(x,y,r/54,angle,()=>{
    dot(0,0,50,null,ink,6);
    dot(0,0,40,null,ink,2);
    const points = Array.from({length:10},(_,i)=>{
      const a=tau*i/10, d=i%2?15:31;
      return [d*Math.sin(a),-d*Math.cos(a)];
    });
    shape(points,ink);
    for(let i=0;i<6;i++) {
      const a=i*7.2;
      dot(Math.sin(a)*44,Math.cos(a)*44,1.6,ink);
    }
  });
}

function receipt(total,stamps,ink,arrive=10) {
  shadow(()=>box(-356,-208,712,416,32,ivory,black,4),34,17,"#4C2E2030");
  box(-354,-206,708,96,[30,30,0,0],ink);
  group(-270,-155,.21,0,()=>littleCar());
  text("Bubble Wash",-194,-148,49,ivory,850,"left");
  text("CLUB CARD",319,-149,24,ivory,400,"right","Mono");
  line([[-330,134],[330,134]],ink,2,[8,9]);
  for(const x of [-355,355]) dot(x,134,13,theme.paper);
  text("Collect all stamps for a free wash",0,172,28,ink,650);
  const row=total/2;
  for(let i=0;i<total;i++){
    const x=(i%row-(row-1)/2)*(row===5?130:152), y=i>=row?67:-47;
    group(x,y,spring(arrive-.041*i,1.55),0,()=>{
      dot(0,0,47,ink+"0C",ink+"68",2);
      if (i<stamps) seal(0,0,51,-.2+(i%4)*.15,i<2&&row===5?theme.accent:ink);
      else text(i+1,0,2,26,ink+"96",400,"center","Mono");
    });
  }
}

register("wash",({t,at,cover,theme:c})=>{
  const enter=ease(progress(t,.02,.6)), reveal=cover?1:smooth(progress(t,at("two",1.6)-.42,.46));
  group(-890*(1-enter),24-149*reveal,1.38-.12*reveal,.022*Math.sin(t*4),()=>littleCar(enter*14));
  for(let i=0;i<14;i++){
    const u=(t*.53+i*.381)%1, x=(i%2?1:-1)*(75+(i*79)%282)+Math.sin(i+t*1.9)*33;
    const y=20-u*430, r=(16+((i*13)%28))*Math.sin(u*Math.PI);
    dot(x,y,r,"#C8F3EEA6",sea+"BA",2);
    dot(x-r*.38,y-r*.36,r*.19,ivory);
  }
  for(const [x,y,d] of [[-345,-96,.16],[269,-302,.44],[361,-135,.64]])
    star(x,y,(24+10*Math.sin(t*5+d*7))*spring(t-d),sea,t*.2);
  group(0,400-175*reveal,.28+reveal*.55,-.06,()=>{
    shadow(()=>box(-310,-144,620,288,36,ivory,black,5));
    line([[-258,-87],[258,-87]],black,3,[8,9]);
    line([[-258,87],[258,87]],black,3,[8,9]);
    for(let i=0;i<2;i++){
      const dt=cover?1:t-at(i?"stamps":"two",1.6+i*.39);
      const x=-151+i*302;
      dot(x,0,73,c.tint);
      group(x,0,spring(dt,1.6),i?.16:-.18,()=>seal(0,0,91,0,c.accent));
      burst(x,0,dt,c.accent,121,8);
    }
  },reveal);
});

register("two-cards",({t,at})=>{
  const k=spring(t-.12);
  group(0,-280,k,-.04,()=>{
    text("The original card",0,4,86,sea,400,"center","Serif");
  });
  group(0,10+640*(1-k),1,-.045+.021*Math.sin(t*2),()=>receipt(8,0,sea,t-.24));
  group(0,326,spring(t-at("eight",3.3)),0,()=>text("8 washes to go",0,0,53,black,750));
});

register("stamps",({t,at,theme:c})=>{
  const hits=[at("two",2.06),at("stamped",2.65)];
  const n=hits.filter(x=>t>=x).length;
  const drag=ease(progress(t,0,.44));
  const thump=hits.reduce((v,h)=>v+14*Math.exp(-Math.abs(t-h)*26),0);
  group(0,-280,1,0,()=>text("The head start",0,0,86,c.accent,400,"center","Serif"),
    1-smooth(progress(t,hits[0]-.5,.2)));
  group((1-drag)*930,20+thump,1,.045,()=>{
    receipt(10,n,black,t-.15);
    hits.forEach((hit,i)=>{
      const elapsed=t-hit, x=-260+130*i;
      burst(x,-46,elapsed,c.accent,92,7);
      const s=clamp(1-Math.abs(elapsed)*3.7);
      group(x,-45-174*(1-s*s),.72-.06*s,-.15+.14*s,()=>{
        box(-30,-184,60,128,18,"#BD6639",black,5);
        oval(0,-174,56,57,"#FF9D5D",black,5);
        oval(-18,-193,16,9,"#FFCF98");
        box(-100,-63,200,55,15,"#FF9D5D",black,5);
        box(-97,-19,194,20,6,c.accent,black,5);
      },clamp(4*s));
    });
  });
  group(0,328,spring(t-.5),0,()=>text(n===2?"8 washes to go":"10 spaces",0,0,54,black,740));
});

register("race",({t,at,theme:c})=>{
  const step=progress(t,at("eight",.92)-.22,1.37), filled=Math.floor(step*8);
  group(-122,-194,.74,-.042,()=>receipt(8,filled,sea));
  group(122,161,.74,.044,()=>receipt(10,2+filled,black));
  const s=spring(t-at("free",2.44));
  group(0,-14,s,-.17,()=>{
    shadow(()=>dot(0,0,150,c.accent,ivory,9),32,12);
    text("FREE",0,-20,77,ivory,920);
    text("WASH",0,45,45,ivory,800);
  });
  burst(0,0,t-at("free",2.44),c.accent,214,14);
});

function redemptions(left,right,shown) {
  text("Cards redeemed",0,-344,78,black,850);
  text("AFTER NINE MONTHS",0,-267,29,theme.muted,400,"center","Mono");
  line([[0,-180],[0,315]],black+"2A",2,[6,10]);
  [left,right].forEach((n,i)=>{
    const color=i?theme.accent:sea;
    group(i?207:-207,10,1,0,()=>{
      for(let j=0;j<100;j++){
        const x=(j%10-4.5)*32, y=(4.5-Math.floor(j/10))*32;
        dot(x,y,11,"#DEDCD4");
        dot(x,y,12*clamp(n-j),color);
      }
      text(i?"Head start":"Original",0,-199,44,black,720);
      if(!i || shown) text(Math.round(n)+"%",0,261,122,color,840);
      else text("?",0,261,114,black+"5C",500,"center","Serif");
    });
  });
  text("NUNES & DRÈZE  /  2006",0,407,22,theme.muted,400,"center","Mono");
}
register("rewards",({t,at})=>redemptions(19*ease(progress(t,at("nineteen",1.6),.78)),0,false));
register("compare-rewards",({t,at,theme:c})=>{
  const elapsed=t-at("rose",1.5);
  redemptions(19,34*smooth(progress(elapsed,0,.89)),elapsed>=0);
  burst(207,264,t-at("percent",2.64),c.accent,157,10);
});

register("progress",({t,at,theme:c})=>{
  group(0,-226,1,0,()=>{
    text("The endowed",0,-38,89,black,790);
    text("progress effect",0,58,110,c.accent,400,"center","Serif");
  });
  const start=ease(progress(t,at("start",.57)-.16,.44));
  const close=smooth(progress(t,at("closer",2.10)-.74,.88));
  const travel=2*start+8*close;
  const x=-354+travel*69;
  line([[-354,172],[336,172]],black+"31",10);
  line([[-354,172],[x,172]],sea,10);
  for(let i=0;i<11;i++) dot(-354+69*i,172,14,i<=travel?sea:ivory,sea,4);
  line([[336,148],[336,-38]],black,6);
  for(let i=0;i<4;i++) for(let j=0;j<3;j++)
    box(333-i*19,-38+j*19,19,19,(i+j)%2?0:1,(i+j)%2?black:ivory);
  group(x,105,.44,-.04*Math.sin(travel*Math.PI),()=>littleCar(travel*2));
  burst(329,85,t-at("closer",2.1),c.accent,131,10);
  group(0,328,spring(t-.48),0,()=>text("Same effort. Different feeling.",0,0,45,black,690));
});

