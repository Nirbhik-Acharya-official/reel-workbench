// A small experiment in animation. The same geometry is reused in the editor,
// on the stage and on each of the thirty cards in the contact sheet.
const blue = "#245CE7";
const orange = "#F46732";
const black = "#10161F";
const snow = "#FFFFFF";
const sky = "#E3EDFF";
const pale = "#C9D9FA";

function ball(x, y, radius, color = blue, squash = 0, rotation = 0) {
  group(x, y, radius / 80, 0, () => {
    ctx.scale(1 + squash, 1 - squash);
    dot(0,0,80,color,black,3.5);
    ctx.save();
    ctx.clip();
    ctx.rotate(rotation);
    ctx.beginPath();
    ctx.moveTo(-40,-82);
    ctx.bezierCurveTo(30,-40,30,40,-40,82);
    paint(null, "#FFFFFFCE", 5);
    ctx.beginPath();
    ctx.moveTo(15,-87);
    ctx.bezierCurveTo(90,-40,90,40,15,87);
    paint(null, "#FFFFFFCE", 5);
    ctx.restore();
    ctx.beginPath();
    ctx.arc(-5,-5,57,3.6,4.19);
    paint(null,"#FFFFFF9B",8);
    dot(-12,-61,4,"#FFFFFF99");
  });
}

function arcPoint(p, height, width = 634, floor = 194) {
  return [-width/2 + p*width, floor - height * 4 * p * (1-p)];
}

function trail(height, amount, width = 634, floor = 194, color = blue) {
  if (!amount) return;
  const path = [];
  for (let i=0; i<=65; i++) path.push(arcPoint(amount*i/65, height, width, floor));
  line(path,color,4,[6,14]);
}

function editor(x, y, scale, angle, lines, typed = 999, selected = -1) {
  group(x, y, scale, angle, () => {
    shadow(() => box(-356,-202,712,404,32,black),44,26,"#17294A30");
    line([[-353,-124],[353,-124]],"#313A4A",3);
    ["#F6746B","#FEC353","#52D18A"].forEach((color,i)=>dot(-310+i*35,-163,10,color));
    text("bounce.js",296,-162,26,"#CFD8ED",400,"right","Mono");
    let remaining = Math.floor(typed);
    lines.forEach((tokens,i) => {
      const row = -72+i*69;
      text(i+1,-309,row,31,"#707F98",400,"center","Mono");
      let x = -245;
      for (const [word, color] of tokens) {
        const visible = word.slice(0, Math.max(0, remaining));
        type(35,400,"Mono");
        const width = ctx.measureText(visible).width;
        if (selected === i && color === "#FFBE76") box(x-7,row-23,width+14,49,6,"#5977BA");
        text(visible,x,row,35,color,400,"left","Mono");
        x += width;
        if (remaining >= 0 && remaining < word.length) box(x+2,row-21,4,42,2,"#E6EAF3");
        remaining -= word.length;
      }
    });
  });
}

function code(height, color = "blue") {
  return [
    [["const ","#C7A8FE"],["color ","#F3F6FC"],["= ","#AAB7D4"],['"'+color+'";',"#86E6CF"]],
    [["const ","#C7A8FE"],["height ","#F3F6FC"],["= ","#AAB7D4"],[String(height),"#FFBE76"],[";","#F3F6FC"]],
    [["const ","#C7A8FE"],["y ","#F3F6FC"],["= ","#AAB7D4"],["jump(t);","#91C9FF"]],
    [["drawBall","#91C9FF"],["(x, y);","#F3F6FC"]],
  ];
}

function stillCard(x,y,scale,angle,index,active = false, color = blue) {
  group(x,y,scale,angle,()=>{
    const fraction = (index%30)/29;
    const h = 175 * 4 * fraction * (1-fraction);
    shadow(()=>box(-108,-156,216,312,16,snow,active?blue:black,active?6:2.8),16,9);
    box(-96,-144,192,252,11,"#EEF3FE");
    for(let x=-48; x<96; x+=48) line([[x,-144],[x,108]],"#DBE7FC",1.3);
    for(let y=-96; y<108; y+=48) line([[-96,y],[96,y]],"#DBE7FC",1.3);
    line([[-81,84],[81,84]],black,3);
    oval(0,80,33-h*.11,5,"#162E6726");
    ball(-63+fraction*126,54-h,29,color,0,fraction*5);
    text(String(index+1).padStart(2,"0"),-83,133,24,black,400,"left","Mono");
    for (let i=0;i<3;i++) dot(51+14*i,133,4,i===1?color:sky,black,1);
  });
}

register("opening", ({t,at,cover}) => {
  const now = cover ? 1.98 : t;
  const pull = ease(progress(now,.35,.65));
  const fan = spring(now-.21,.75);
  const spread = 0.34+0.66*fan;
  const fly = ease(progress(now, at("made"), .55));
  group(0,0, cover?1.1:1, 0,()=>{
    editor(-45, -124+55*(1-pull), .96, -.068+pull*.028,code(120), 26+now*69);
    group(266,-288,spring(now-.12),.085,()=>{
      shadow(()=>box(-122,-92,244,184,34,blue,snow,8));
      text("</>",0,0,83,snow,800,"center","Mono");
    });
    for (let i=0;i<5;i++) {
      const j = i-2;
      stillCard(j*152*spread, 208 + j*j*14+40*(1-pull), .92+(.06*(2-Math.abs(j))),
        j*.15*spread, 1+i*6, i===2);
    }
    group(-305+fly*610,-37-4*fly*(1-fly)*320, .78+.55*fly,0,()=>{
      ball(0,0,77,blue,0,now*4);
    });
    burst(307,-38,now-at("code")-.2,blue,164,10);
    star(-392,-275,34*spring(now-.11),blue,now*.65);
    star(384,115,25*spring(now-.69),black,-now*.44);
  });
});

register("prompt", ({t,at}) => {
  const phrase = "Make a blue ball bounce.";
  const letters = Math.floor(progress(t,.07,1.15)*phrase.length);
  const submit = at("make");
  const sent = ease(progress(t,submit,.28));
  group(0,-50-sent*202,1,0,()=>{
    shadow(()=>box(-410,-100,820,200,42,snow,black,4),30,17);
    const label = phrase.slice(0,letters);
    text(label,-362,0,49,black,570,"left","Sans",618);
    type(49,570);
    if (!sent) box(-357+ctx.measureText(label).width,-31,4,62,2,blue);
    const press = Math.sin(Math.PI*progress(t,submit-.09,.22));
    group(317,0,1-.13*press,0,()=>{
      dot(0,0,55,blue);
      arrow(0,22,0,-23,snow,6);
    });
    const reach = ease(progress(t,.65,.63));
    group(335+76*(1-reach),15+208*(1-reach),1,0,()=>pointer(0,0,1.15,press),1-sent);
  });
  group(0,0,sent,0,()=>{
    line([[-382,321],[382,321]],black,5);
    const u = progress(t,submit+.04,1.57);
    const bounces = u*2;
    const step = bounces%1;
    const elevation = 4*step*(1-step)*(bounces<1?283:122);
    const x = mix(-290,290,u);
    oval(x,318,80-elevation*.13,13,"#0B2D6B2A");
    const path=[];
    for(let j=0;j<=70;j++) {
      const k = u*j/70*2, local = k%1;
      path.push([mix(-290,290,k/2),254-4*local*(1-local)*(k<1?283:122)]);
    }
    line(path,blue+"8A",4,[6,13]);
    ball(x,254+Math.max(0,.19-elevation*.01)*66,66,blue,Math.max(0,.19-elevation*.01),u*7);
    burst(0,314,t-submit-.825,blue,103);
    burst(290,314,t-submit-1.61,blue,100);
  });
});

function stage(height, u, mark, comparison, flight, showOld = false) {
  const floor = 286;
  const w = 650;
  line([[-405,345],[407,345]],black,5);
  for (let i=0;i<28;i++) line([[-392+29*i,347],[-404+29*i,365]],"#BCC7DD",2);
  if (showOld) trail(120,1,w,floor,"#A0AAC1");
  trail(height,u,w,floor,blue);
  for (let i=1;i<=5;i++) {
    const s = flight - i*.058;
    if (s>0) {
      const [x,y] = arcPoint(s,height,w,floor);
      dot(x,y,38-i*4,blue+"1C");
    }
  }
  const [x,y] = arcPoint(flight,height,w,floor);
  const squash = Math.max(0,.14-(floor-y)/200);
  oval(x,340,58-(floor-y)*.11,10,"#1639752E");
  ball(x,y+squash*56,57,blue,squash,flight*7);
  if (mark>0) {
    group(0,0,1,0,()=>{
      line([[-371,floor],[-371,floor-height]],blue,4);
      for (const y of [floor,floor-height]) line([[-389,y],[-353,y]],blue,4);
      line([[-352,floor-height],[0,floor-height]],blue+"88",3,[7,12]);
      box(-413,floor-height/2-29,119,58,15,blue);
      text(height,-354,floor-height/2,34,snow,800);
    },mark);
  }
  if (comparison>0) group(218,75,.95*comparison,-.115,()=>{
    box(-91,-58,182,116,32,black);
    text("2×",0,2,77,snow,850);
  });
}

register("parameters", ({t, duration}) => {
  const write = progress(t,0,1.5);
  editor(0,-211,.86,0,code(120), 3+Math.floor(write*85));
  const launch = progress(t,1.34,duration-1.46);
  group(0,0,ease(progress(t,.93,.44)),0,()=>{
    stage(120,launch,ease(progress(t,1.61,.37)),0,launch);
  });
});

register("experiment", ({t,at}) => {
  const select = at("change");
  const insert = at("number");
  const reached = ease(progress(t,.28,select-.37));
  const next = t>=insert;
  editor(0,-211,.86,0,code(next?240:120),999,t>=select && t<insert?1:-1);
  stage(120,1,1,0,1);
  const x = mix(323,127,reached), y = mix(189,-209,reached);
  const pulse = Math.max(0,1-Math.abs(t-select)*12);
  pointer(x,y,1,pulse);
  if(next) {
    burst(112,-211,t-insert,blue,95,8);
    line([[89,-183],[146,-183]],blue,7);
  }
});

register("result", ({t,at,duration}) => {
  const jump = at("Now");
  const flight = progress(t,jump-.04,duration-jump-.18);
  const rise = ease(progress(t,jump-.08,.43));
  const height = Math.round(mix(120,240,rise));
  const zoom = ease(progress(t,.49,.54));
  group(0,0,1,0,()=>editor(0,-211-155*zoom,.86,0,code(240)),1-zoom);
  group(0,-zoom*181,1+.055*zoom,0,()=>{
    stage(height,1,1,spring(t-at("twice")),1-flight,true);
  });
  group(0,-308,spring(t-jump-.19),0,()=>{
    text("120", -175,0,93,"#858DA1",760);
    arrow(-49,0,46,0,black,7);
    text("240",177,0,98,blue,830);
  },zoom);
  burst(-336,177,t-duration+.2,blue,123);
});

function laptop(t, scene, now, amplitude) {
  const bars = 63;
  shadow(()=>box(-357,-240,714,455,32,black),33,18);
  box(-335,-215,670,398,19,snow);
  dot(0,-228,5,"#657289");
  box(-406,203,812,45,[4,4,36,36],"#D0D7E4",black,4);
  box(-69,204,138,13,[0,0,8,8],"#7F8B9F");
  const h = 116, left = -284;
  group(0,-81,1,0,()=>{
    const ready = ease(progress(t,.08,.4));
    box(-293,-63,586,126,20,"#F0F4FF");
    for(let i=0;i<bars;i++) {
      const v = scene.levels[Math.floor(i/bars * scene.levels.length)] || 0;
      const x = left+i*568/(bars-1);
      const height = 7 + ready * v * (h-18);
      box(x-3,-height/2,6,height,3,i/bars<=now?blue:"#BDCDF2");
    }
    line([[left+568*now,-76],[left+568*now,76]],black,3);
    dot(left+568*now,-78,7,black);
  });
  group(-214,89,1,0,()=>{
    dot(0,0,42+amplitude*12,sky);
    box(-11,-26,22,36,11,blue);
    ctx.beginPath();
    ctx.arc(0,-1,21,0,Math.PI);
    paint(null,blue,5);
    line([[0,20],[0,29]],blue,5);
  });
  text("LOCAL VOICE", -146,86,26,black,400,"left","Mono");
  text((t).toFixed(2)+" s",254,86,26,blue,400,"right","Mono");
}

register("speech", ({scene,t,p,amplitude,at}) => {
  const drop = ease(progress(t,at("tells")-.32,.46));
  group(0,-64-drop*68,1-.08*drop,0,()=>laptop(t,scene,p,amplitude));
  const words = scene.words.slice(-5);
  const widths = [152,144,91,139,98];
  let x = -338;
  for (const [i,word] of words.entries()) {
    const elapsed = t-word.start;
    const size = widths[i];
    const active = elapsed >= -.025;
    group(x+size/2,257, .96+.04*spring(elapsed),0,()=>{
      box(-size/2,-46,size,92,22,active?blue:snow,active?blue:"#94AEDF",3);
      text(word.text,0,0,42,active?snow:"#637897",710,"center","Sans",size-24);
      if(active) {
        line([[0,-88],[0,-57]],blue,3);
        dot(0,-91,6,blue);
      }
    },drop);
    x+=size+12;
  }
  burst(118,249,t-at("light"),blue,106);
});

register("contact-sheet", ({t,at,duration}) => {
  const fill = progress(t,at("draws")-.39,duration-1.05);
  const total = Math.round(30*fill);
  const cols = 6;
  for (let i=0;i<30;i++) {
    const col = i%cols, row = Math.floor(i/cols);
    const x = (col-2.5)*133, y = (row-2)*148-38;
    box(x-48,y-64,96,128,9,null,pale,2);
    const arrival = t - (at("draws")-.39+(i/30)*(duration-1.05));
    const amount = ease(progress(arrival,0,.27));
    if(arrival<0) continue;
    group(x+100*(1-amount),y-75*(1-amount),.42*spring(arrival,1.25),.43*(1-amount),()=>{
      stillCard(0,0,1,0,i,i===total-1);
    });
  }
  group(0,400,1,0,()=>{
    box(-239,-41,478,82,41,black);
    text(String(total).padStart(2,"0")+" FRAMES  /  1 SEC",0,0,32,snow,400,"center","Mono");
  });
});

function player(t, color, zoom, dotColor = blue) {
  const u = t % 1, y = 170-u*(1-u)*4*292;
  group(0,-34,zoom,0,()=>{
    shadow(()=>box(-249,-412,498,824,53,snow,black,6),46,22);
    box(-226,-390,452,780,34,"#EFF4FF");
    for(let i=-3;i<=3;i++) line([[59*i,-385],[59*i,385]],"#DDE7FC",1.5);
    for(let i=-6;i<=6;i++) line([[-222,59*i],[222,59*i]],"#DDE7FC",1.5);
    box(-53,-369,106,24,16,black);
    line([[-185,226],[185,226]],black,4);
    oval(0,221,54-(170-y)*.12,9,black+"22");
    const squash = Math.max(0,.16-(170-y)*.004);
    ball(0,y+squash*53,54,color,squash,t*3);
    box(-208,281,416,90,22,snow,black,3);
    box(-179,309,9,32,2,black);
    box(-161,309,9,32,2,black);
    line([[-117,326],[163,326]],pale,6);
    line([[-117,326],[-117+u*280,326]],dotColor,7);
    dot(-117+u*280,326,13,dotColor);
  });
}

register("playback", ({t,at}) => {
  const gather = ease(progress(t,.12,.76));
  player(t,blue,.82*spring(t-.49));
  for(let i=0;i<30;i++) {
    const x=(i%6-2.5)*133, y=(Math.floor(i/6)-2)*148-38;
    const a=ease(progress(t,i*.012,.54));
    const scale=.42*(1-a);
    if(scale>.005) stillCard(x*(1-a),y*(1-a),scale,a*1.1,i);
  }
  if(gather>.64) {
    for(let i=0;i<4;i++) {
      const side=i%2===0?1:-1;
      const y=i<2?-199:174;
      const angle=side*(i<2?.17:-.17);
      group(side*315,y, spring(t-.82-i*.085)*.62,angle,()=>stillCard(0,0,1,0,(4+i*6)%30));
    }
  }
  group(0,331,spring(t-at("video")),0,()=>{
    shadow(()=>box(-186,-53,372,106,53,blue,snow,6));
    checkMark(-112,0,28,snow,blue);
    text("reel.mp4",32,0,46,snow,780);
  });
  burst(0,322,t-at("video"),blue,192,12);
});

register("recolor", ({t,at,duration}) => {
  const trigger = at("orange");
  const changed = t>=trigger;
  const focus = ease(progress(t,at("change")-.17,.56));
  const color = changed ? orange : blue;
  group(0,-181,1,0,()=>{
    browserFrame(775,403,"bounce.js",()=>{
      text("color =",-301,-20,48,black,400,"left","Mono");
      box(-57,-64,343,89,16,changed?"#FFE4D8":sky);
      dot(-9,-19,24,color);
      text(changed?'"orange"':'"blue"',36,-18,43,black,400,"left","Mono");
      [blue,orange,"#33AD81","#805DDF","#FFBD35"].forEach((fill,i)=>{
        const x = -220+110*i;
        dot(x,110,32,fill);
        if (fill===color) dot(x,110,42,null,black,4);
      });
    });
    const hover=ease(progress(t,0,trigger));
    group(mix(-211,-104,hover),128,1,0,()=>pointer(0,0,.94,Math.max(0,1-Math.abs(t-trigger)*10)),1-focus);
    burst(-110,110,t-trigger,orange,112);
  },1-focus);
  const u=(t*.85)%1;
  const y = 314-4*u*(1-u)*173;
  group(0,mix(y,-32,focus),1+focus*1.28,focus*.12,()=>{
    oval(0,125+(1-focus)*(307-y),80,11,"#18315B26");
    ball(0,0,90,color,0,t*3);
  });
  group(0,327,spring(t-at("code")),0,()=>{
    text("Reel Workbench",0,0,74,black,840);
    box(-99,64,198,8,4,orange);
  });
  burst(0,-32,t-at("code"),orange,301,12);
  star(-293,-243,48*focus,orange,t);
  star(261,115,32*focus,black,-t);
});
