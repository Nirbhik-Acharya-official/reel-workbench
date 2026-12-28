# Write a scene in code

A reel is a JSON plan and optional plain JavaScript. A model can write both files through any editor. Each drawing function receives a clock and the words that the local voice is speaking. The renderer calls it 30 times per second inside an offline browser worker, sends each drawing to FFmpeg, then joins the scenes with the voice.

Use the complete [example plan](examples/code-to-reel.json) and [animation source](examples/bounce.js) to see how one object can carry a story across multiple scenes.

## Minimal project

Save this as `plan.json` alongside `rise.js`.

```json
{
  "title": "A simple jump",
  "caption": "One curve and a clock.",
  "renderer": "motion",
  "style": "paper",
  "voice": "af_heart",
  "program": "rise.js",
  "scenes": [
    {
      "text": "Jump",
      "art": "jump",
      "narration": "On the word jump, the ball takes off.",
      "emphasis": ["jump"],
      "effects": [{"sound":"pop","at":"jump"}]
    }
  ]
}
```

Write the drawing in `rise.js`.

```js
register("jump", ({ t, at, theme }) => {
  const u = progress(t, at("jump"), 0.96);
  const height = 4 * u * (1 - u) * 420;
  line([[-365, 230], [365, 230]], theme.ink, 5);
  oval(0, 222, 90 - height / 8, 12, theme.ink + "26");
  dot(0, 150 - height, 78, theme.accent, theme.ink, 4);
});
```

Run `reel-workbench render plan.json --output first-cut --keep-scenes`. For an inexpensive first pass, add `--preview` and use another output folder. Edit `420` to change the bounce. Identical utterances reuse cached narration.

## Scene contract

- Use one or more `register("unique-name", draw)` calls. All names in the JSON must have a corresponding drawing. Only run trusted local programs. The worker gets embedded fonts, the requested image or video frame, caption timings and scene data. It has no Node APIs or network access.
- Drawing coordinates are centered on the illustration. Put the important content within x = −405…405 and y = −425…425. Leave room for the captions above and platform controls below. The cover uses the first drawing at 69% of its duration, scaled down under the title. Use `cover` to choose a different composition.
- Every draw receives `ctx` (Canvas 2D), `t` (seconds within scene), `time` (seconds in reel), `p` (fraction), `duration`, `index`, `frame`, `amplitude`, `photo`, `cover`, `theme`, `scene`, and `at`. Each frame starts clean. Compute motion from the clock. Avoid timers, external imports, unseeded randomness and mutable counters.
- `at("jump", 0.3)` returns a spoken word's local start time, ignoring case and punctuation, with a fallback of 0.3 seconds. `at(2)` targets the third word. `scene.words` contains text, start and end in seconds. `scene.levels` gives one voice amplitude per frame. `scene.data` is arbitrary JSON for your drawing.
- Use `progress(t,start,duration)`, `ease(u)`, `smooth(u)`, `spring(elapsed,stiffness)`, `clamp(u)` and `mix(a,b,u)`. Use seconds for elapsed time and values from zero to one for interpolation. Angles are radians.
- Helpers include `group(x,y,scale,angle,draw,opacity)`, `box(x,y,w,h,radius,fill,stroke,width)`, `oval(x,y,rx,ry,fill,stroke,width)`, `dot(x,y,r,fill,stroke,width)`, `shape(points,fill,stroke,width)`, `line(points,color,width,dash)` and `text(value,x,y,size,color,weight,align,family,maxWidth)`. The three font families are Sans, Serif and Mono. See [the runtime](motion/runtime.js) and [the drawing library](motion/art.js) for all helpers.
- The four primary looks are `paper`, `studio`, `blueprint` and `punch`. Set hex overrides in `colors` for `ink`, `paper`, `accent`, `tint`, `muted`, `warm`, `good`, and `white`. Use `theme` colors to make a scene respond to brand changes.
- Choose `transition` from `pop`, `slide`, or `cut`. Put important changes on cue words. For continuous motion across cuts, match the last pose to the next first pose.
- Optional `emphasis` words are italicized. Set `breaks` to word counts where a new caption phrase should start, e.g. `[4, 8]`. Use `captions: false` at plan level to hide them. Optional `effects` entries take a `sound` of click, tap, pop, paper or sweep, and `at` as a word or a time in seconds.
- Set a short `byline` or a named `presenter` at plan level. The illustrated hosts are pip, dot, luna, kit, sol, bea, max and remy. Their mouths follow narration volume. A file path instead uses a circular portrait with a voice-reactive outline.
- Use a local `image` or `clip` in a scene to get a bitmap in `photo`. Call `fitPhoto(photo,x,y,width,height,radius,zoom)`. Clips loop to fill the scene and supply visuals only. Keep original files with your project.

## Built-in illustrations

No JS file is needed for a built-in drawing. Use the scene's `art` and `data` fields.

| art | data |
| --- | --- |
| network | `count` for people and an optional `label` for the hub |
| steps | `items` for up to five short instructions |
| chart | `values`, `label`, optional `suffix` |
| compare | two `items` with two positive `values` and optional `suffix` |
| timeline | up to four short `items` |
| photo | local scene image or clip, optional `flat` and `label` in data |
| headline | the scene's text |

Use observed figures for charts. Use custom drawings when the story depends on a particular object or process.
