// The face follows the dry vocal track. Effects never move the mouth.
const cast = {
  pip:  ["#FDB77D","#38202A","#3D6CF5","curl",true],
  dot:  ["#A66746","#301E24","#F37452","bun",false],
  luna: ["#F6C39F","#161D32","#966FEF","bob",false],
  kit:  ["#D69464","#B64125","#287C65","crop",true],
  sol:  ["#8D5739","#211D25","#E5AD33","curl",false],
  bea:  ["#FFC49C","#BE492F","#49489B","bob",true],
  max:  ["#BB7656","#132F49","#259EB1","crop",false],
  remy: ["#F1AC76","#272338","#DF585F","bun",true],
};

function drawPresenter({theme:c, time, amplitude, t}, name, portrait) {
  const bounce = Math.sin(time*3.1)*4 + amplitude*5;
  const eye = .1 + .9 * clamp(Math.abs((time+1.2)%3.15 - 1.6) * 16);
  const gesture = ease(progress(t,.17,.36)) - smooth(progress(t,1.48,.53));
  const outline = "#151A22";
  group(525,1502-bounce,.88,Math.sin(time*2.2)*.024,() => {
    if (portrait) {
      dot(0,0,134,c.white,c.ink,4);
      dot(0,0,128+amplitude*12,null,c.accent,6);
      fitPhoto(portrait,-119,-119,238,238,119);
      return;
    }
    const [skin,hair,shirt,style,glasses] = cast[name] || cast.pip;
    if (style==="bob") box(-128,-129,256,233,80,hair,outline,5);
    if (style==="bun") dot(42,-155,58,hair,outline,5);
    group(97,68,1,-.42-.77*gesture,() => {
      box(-14,-32,129,55,27,shirt,outline,5);
      ctx.beginPath();
      ctx.moveTo(99,-22);
      ctx.quadraticCurveTo(119,-44,142,-39);
      ctx.lineTo(183,-39);
      ctx.bezierCurveTo(201,-39,201,-17,183,-17);
      ctx.lineTo(156,-17);
      ctx.quadraticCurveTo(169,-7,159,2);
      ctx.quadraticCurveTo(164,14,151,19);
      ctx.quadraticCurveTo(147,31,127,26);
      ctx.lineTo(99,16);
      ctx.closePath();
      paint(skin,outline,5);
      line([[145,-14],[156,-17]],outline,3);
      line([[145,2],[159,2]],outline,3);
    });
    box(-128,45,256,119,[65,65,14,14],shirt,outline,5);
    box(-34,16,68,74,28,skin,outline,5);
    for (const x of [-99,99]) dot(x,-23,26,skin,outline,5);
    box(-103,-144,206,207,[81,81,83,83],skin,outline,5);
    if (style==="crop") {
      box(-105,-146,210,66,[53,53,16,16],hair,outline,5);
    } else if (style==="curl") {
      for (let i=0;i<6;i++) {
        const x = -94+i*37;
        dot(x,-98-37*Math.sin(i*Math.PI/5),35,hair);
      }
    } else {
      group(-45,-114,1,-.31,()=>oval(0,0,74,44,hair));
      group(59,-113,1,.57,()=>oval(0,0,62,37,hair));
    }
    for (const x of [-43,43]) {
      oval(x,-32,9,15*eye,outline);
      line([[x-13,-58],[x+9,-60]],outline,6);
      if (glasses) dot(x,-33,33,null,outline,6);
    }
    if (glasses) line([[-10,-35],[10,-35]],outline,6);
    const open = 3+Math.sqrt(amplitude)*20;
    oval(0,14,22,open,outline);
    if (amplitude>.16) oval(0,14+open*.45,11,open*.34,"#F69083");
    line([[-70,121],[-42,121]],"#FFFFFF",6);
  });
}
