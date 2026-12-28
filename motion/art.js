// Built-in programs for common story beats. A project can add as many as it needs.
function checkMark(x, y, r, color, fill) {
  dot(x, y, r, color);
  line([[x-r*.44,y],[x-r*.12,y+r*.31],[x+r*.45,y-r*.32]], fill, r*.14);
}

function userIcon(x, y, radius, color, background) {
  dot(x, y, radius, background, color, 3);
  dot(x, y - radius * .26, radius * .24, color);
  ctx.beginPath();
  ctx.arc(x, y + radius * .49, radius * .49, Math.PI, 2 * Math.PI);
  paint(color);
}

function videoTile(x, y, width, height, color, background, angle = 0) {
  group(x, y, 1, angle, () => {
    shadow(() => box(-width/2, -height/2, width, height, width * .13, background, color, 3));
    dot(0, 0, width * .245, color);
    shape([[-.066*width,-.108*width],[.116*width,0],[-.066*width,.108*width]], background);
    box(-width*.33, height*.38, width*.66, 5, 3, color);
  });
}

function browserFrame(width, height, title, draw) {
  const {ink, white, muted, tint} = theme;
  const x = -width/2, y = -height/2;
  shadow(() => box(x, y, width, height, 28, white, ink, 4), 48, 22);
  box(x+2,y+2,width-4,76,[26,26,0,0],tint);
  line([[x,y+78],[x+width,y+78]], ink, 3);
  ["#F67164","#F5B746","#38B883"].forEach((color,i) => dot(x+37+i*31,y+39,10,color));
  text(title, x+width-32, y+40, 24, ink, 400, "right", "Mono", width-195);
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x+2, y+80, width-4, height-82, [0,0,26,26]);
  ctx.clip();
  draw();
  ctx.restore();
}

function wrapped(value, width, size, weight) {
  type(size, weight);
  const lines = [""];
  for (const word of value.split(/\s+/)) {
    const previous = lines.at(-1);
    const next = previous ? previous + " " + word : word;
    if (previous && ctx.measureText(next).width > width) lines.push(word);
    else lines[lines.length - 1] = next;
  }
  return lines;
}

register("headline", ({scene, theme: c, t, p}) => {
  let size = 132, rows;
  do {
    rows = wrapped(scene.text, 815, size, 860);
    if (rows.length * size <= 610) break;
    size -= 6;
  } while (size > 42);
  const top = -(rows.length - 1) * size * .49;
  const left = -400;
  for (const [i, row] of rows.entries()) {
    const u = ease(progress(t, i * .095, .34));
    const last = i === rows.length - 1;
    const y = top + i * size * .98;
    group(left + 25 * (1-u), y + 65 * (1-u), 1, 0, () => {
      if (last) {
        const length = Math.min(810, ctx.measureText(row).width);
        const stroke = ease(progress(t, .26+i*.095, .36));
        line([[3,size*.56],[length*stroke,size*.51]],c.accent,10);
      }
      text(row, 0, 0, size, last ? c.accent : c.ink, 860, "left","Sans",820);
    }, u);
  }
  star(329,top-size*.82,42*spring(t-.22),c.accent,p*1.8);
});

register("photo", ({theme: c, t, photo, p, scene}) => {
  if (!photo) throw Error("The photo scene needs image or clip.");
  const ratio = photo.width / photo.height;
  const w = Math.min(808, ratio * 850), h = w / ratio;
  const rot = scene.data.flat ? 0 : -.032 + p * .046;
  group(0,0,.94 + .06*spring(t+.1),rot,() => {
    shadow(() => box(-w/2-13,-h/2-13,w+26,h+26,35,c.white,c.ink,3),40,24);
    fitPhoto(photo,-w/2,-h/2,w,h,24,1+.045*p);
    if (scene.data.label) {
      box(-172,h/2-35,344,80,40,c.accent);
      text(scene.data.label,0,h/2+5,33,c.paper,720,"center","Sans",290);
    }
  });
});

register("network", ({scene, t, theme: c}) => {
  const count = clamp(scene.data.count || 12, 3, 20);
  const points = [];
  for (let i = 0; i < count; i++) {
    const a = i * tau / count - Math.PI/2 + t*.055;
    const r = 332 + Math.sin(i * 2.3 + t * 2) * 13;
    const arrival = .14 + i * .055;
    const u = ease(progress(t,arrival,.41));
    const x = r * Math.cos(a), y = r * Math.sin(a);
    const end = [x*u,y*u];
    line([[0,0],end],c.accent+"70",4);
    dot(...end,9,c.accent);
    points.push([x,y,arrival]);
  }
  for (const [x,y,arrival] of points) {
    group(x,y,spring(t-arrival-.23),0,() => {
      userIcon(0,0,47,c.paper,c.accent);
      if (t-arrival > 1) checkMark(33,-31,20,c.good,c.white);
    });
  }
  group(0,0,spring(t+.09),0,() => {
    shadow(() => dot(0,0,137,c.white,c.accent,6));
    if (scene.data.label) text(scene.data.label,0,0,51,c.accent,800,"center","Sans",218);
    else videoTile(0,0,100,158,c.accent,c.tint);
  });
});

register("steps", ({scene,t,duration,theme:c,at}) => {
  const labels = scene.data.items || ["Write the script","Draw the scene","Export the reel"];
  if (!Array.isArray(labels) || !labels.length || labels.length > 5) throw Error("steps uses 1–5 items.");
  const spacing = Math.min(184, 750 / labels.length);
  const top = -(labels.length-1) * spacing/2;
  const times = labels.map((label,i) => at(String(label).split(" ")[0], i*duration/(labels.length+.35)));
  labels.forEach((label,i) => {
    const y = top+i*spacing, elapsed = t-times[i];
    const entered = ease(progress(t,i*.06,.4));
    const ready = elapsed > 0;
    group(0,y+45*(1-entered),1,0,() => {
      box(-392,-spacing*.4,784,spacing*.8,26,ready?c.tint:c.white,ready?c.accent:c.muted+"55",3);
      dot(-312,0,40,ready?c.accent:c.muted+"26");
      text(i+1,-312,0,35,ready?c.paper:c.muted,800);
      text(label,-236,0,48,ready?c.ink:c.muted,680,"left","Sans",480);
      group(308,0,spring(elapsed-.09),0,() => checkMark(0,0,39,c.good,c.white));
    },entered);
  });
});

register("chart", ({scene, t, duration, theme:c}) => {
  const values = scene.data.values || [8,13,12,20,17,25,44,53,75];
  if (!Array.isArray(values) || values.length<2 || values.length>100 || !values.every(Number.isFinite)) {
    throw Error("chart expects 2–100 numeric values.");
  }
  const max = Math.max(...values,1), min = Math.min(0,...values);
  const points = values.map((value,i) => [-335+i*670/(values.length-1),243-330*(value-min)/(max-min)]);
  const u = smooth(t/(duration*.85)) * (values.length-1);
  const last = Math.min(values.length-2,Math.floor(u));
  const point = points[last].map((n,i)=>mix(n,points[last+1][i],u-last));
  const drawn = [...points.slice(0,last+1),point];
  browserFrame(806,688,scene.data.label || scene.text,() => {
    for (let i=0;i<5;i++) line([[-335,243-i*85],[335,243-i*85]],c.muted+"3D",2,[8,8]);
    shape([[-335,243],...drawn,[point[0],243]],c.accent+"1C");
    line(drawn,c.accent,10);
    dot(...point,26,c.accent+"33");
    dot(...point,13,c.accent,c.white,4);
    const value = mix(values[last],values[last+1],u-last);
    text(Math.round(value).toLocaleString("en-US") + (scene.data.suffix || ""), -335,-178,92,c.ink,820,"left","Sans",660);
  });
  pointer(point[0]+12,point[1]+14,.9);
});

register("compare", ({scene,theme:c,t,duration}) => {
  const items = scene.data.items || ["Before","After"];
  const values = scene.data.values || [32,86];
  const max = Math.max(1,...values);
  for (let i=0;i<2;i++) {
    const u = ease(progress(t,i*duration*.31,duration*.36));
    const color = i===0?c.muted:c.accent;
    const x = i===0?-199:199, h=489*values[i]/max*u;
    box(x-135,255-h,270,h+1,[24,24,0,0],color);
    text(Math.round(values[i]*u)+(scene.data.suffix||""),x,198-h,80,color,850,"center","Sans",335);
    text(items[i],x,333,46,c.ink,680,"center","Sans",340);
  }
  line([[-398,255],[398,255]],c.ink,4);
});

register("timeline", ({scene,t,duration,theme:c}) => {
  const labels = scene.data.items || ["Script","Voice","Motion","Export"];
  const p = clamp(t / (duration*.8));
  line([[-345,40],[345,40]],c.muted+"55",8);
  line([[-345,40],[-345+690*p,40]],c.accent,9);
  for (const [i,label] of labels.entries()) {
    const x = -345 + i * 690 / Math.max(1,labels.length-1);
    const ready = x <= -345+690*p;
    dot(x,40,22,ready?c.accent:c.white,c.accent,5);
    if (ready) {
      const arrival = duration*.8*i/Math.max(1,labels.length-1);
      group(x,i%2?193:-121,spring(t-arrival+.05),0,() => {
        box(-108,-53,216,106,24,c.tint,c.accent,3);
        text(label,0,0,38,c.ink,700,"center","Sans",186);
      });
    }
  }
});
