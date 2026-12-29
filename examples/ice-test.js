// Original experiment illustration. Each pose is derived from the frame clock.
const metalTop = "#B7CBCD", metalFace = "#8EA7A9", woodTop = "#D6A477", woodFace = "#A97654";
function benchHalf(x, material, melt) {
  const metal = material === "Metal";
  const face = metal ? metalFace : woodFace;
  const top = metal ? metalTop : woodTop;
  group(x, 0, 1, 0, () => {
    oval(0, 177, 172, 25, "#20272221");
    shape([[-162,83],[162,83],[162,145],[-162,145]], face, theme.ink, 4);
    shape([[-162,83],[-119,14],[131,14],[162,83]], top, theme.ink, 4);
    for(let i=0;i<6;i++){
      if(metal) line([[-128+i*16, 104+i*4], [96+i*10, 104+i*4]], "#F3FFFF55", 2);
      else {
        ctx.beginPath(); ctx.moveTo(-151, 95+i*9);
        ctx.bezierCurveTo(-71, 110+i*6, -19, 78+i*11, 150, 92+i*9);
        paint(null,"#75472D80",2.5);
      }
    }
    oval(0, 63, 40 + 94*melt, 9+14*melt, "#ECFBFE99", "#548D93", 2);
    group(0, 63, Math.max(0, 1-melt), -.12*melt, iceSolid);
    text(material, 0, 237, 47, theme.ink, 720);
  });
}

function iceSolid() {
  const side=ctx.createLinearGradient(-89,-158,100,0);
  side.addColorStop(0,"#F7FFFF"); side.addColorStop(1,"#7FC0C3");
  shape([[-91,-115],[-33,-172],[102,-152],[61,-98]],"#E7FFFF",theme.ink,4);
  shape([[61,-98],[102,-152],[101,-65],[60,-7]],"#7DBEC2",theme.ink,4);
  shape([[-91,-115],[61,-98],[60,-7],[-96,-28]],side,theme.ink,4);
  line([[-73,-108],[-74,-48],[-38,-44],[-19,-71]],"#FFFFFFB0",5);
  line([[-19,-161],[64,-151],[45,-130]],"#FFFFFFD0",5);
  for(const [x,y,r] of [[25,-55,11],[6,-40,5],[-49,-74,8]]) dot(x,y,r,"#E6FFFF85","#5C9DA184",2);
}
function tableLabel(label) {
  line([[-352,-287],[-108,-287]],theme.ink+"45",2);
  line([[108,-287],[352,-287]],theme.ink+"45",2);
  text(label,0,-287,22,theme.muted,400,"center","Mono");
}

register("ice-pair",({t,p,cover,theme:c})=>{
  tableLabel("ROOM TEMPERATURE");
  const settle = cover ? 1 : ease(progress(t,0,.53));
  group(0, 56*(1-settle), 1.03+.09*settle,0,()=>{
    benchHalf(-194,"Metal",.019+.13*p);
    benchHalf(194,"Wood",.015+.019*p);
  });
  group(0,-167,1,0,()=>text("Which melts first?",0,0,73,c.ink,400,"center","Serif"));
});

register("ice-result",({t,at,theme:c})=>{
  tableLabel("ROOM TEMPERATURE");
  const elapsed=t-at("melts",1.9)+.38, u=smooth(progress(elapsed,0,.7));
  group(0,0,1.12,0,()=>{
    benchHalf(-194,"Metal",.15+.76*u);
    benchHalf(194,"Wood",.034+.055*u);
  });
  group(-194,-95,spring(elapsed+.14),-.07,()=>{
    box(-100,-32,200,64,32,c.accent);
    text("MELTS FIRST",0,0,23,c.white,400,"center","Mono");
  });
  burst(-195,26,t-at("faster",2.4),c.accent,120,8);
});

function thermalPath(reverse,t,c,start) {
  shadow(()=>box(-305,-103,610,340,28,"#91ACA6",c.ink,3),40,16);
  box(-305,-103,610,305,28,c.tint,c.ink,3);
  for(let i=1;i<5;i++) line([[-305,-103+i*61],[305,-103+i*61]],c.accent+"21",2);
  for(let i=0;i<11;i++){
    const lane=i%4, u=(Math.max(0,t-start)*1.15+i*.142)%1;
    if(t<start+i*.025) continue;
    const x=-262+((i*78)%524);
    const alpha=Math.sin(Math.PI*u);
    const y=reverse?mix(-140,169,u):mix(178,-143,u);
    group(x,y,1,reverse?Math.PI:0,()=>arrow(0,26,0,-27,c.warm,7),alpha);
  }
  text("M E T A L",0,279,25,c.accent,650,"center","Mono");
}

register("heat-path",({t,at,theme:c})=>{
  thermalPath(false,t,c,at("heat",.75));
  group(0,-95,1.2,0,iceSolid);
  text("Heat flows in",0,-332,73,c.ink,400,"center","Serif");
});

register("ice-payoff",({t,at,theme:c})=>{
  thermalPath(true,t,c,at("colder",1.55));
  group(-18,-117,1,-.17,()=>{
    ctx.beginPath();
    ctx.moveTo(-194,-83); ctx.lineTo(-97,-69);
    ctx.quadraticCurveTo(-43,-87,0,-57);
    ctx.lineTo(42,-44); ctx.lineTo(216,-38);
    ctx.bezierCurveTo(249,-38,250,-6,209,-5);
    ctx.lineTo(120,0); ctx.quadraticCurveTo(128,26,88,31);
    ctx.quadraticCurveTo(20,48,-49,25);
    ctx.lineTo(-194,17); ctx.closePath();
    paint("#F0BB94",c.ink,4);
    line([[46,5],[85,4],[119,0]],"#AD785A",3);
    line([[191,-32],[215,-31],[216,-19]],"#AD785A",3);
    box(-221,-93,72,122,15,c.accent,c.ink,4);
  });
  text("Heat flows out",0,-332,73,c.ink,400,"center","Serif");
});
