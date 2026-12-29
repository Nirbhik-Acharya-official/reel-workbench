# Reel Workbench

An MIT-licensed tool for making narrated vertical videos with Antigravity, OpenBot or any model that can write JSON and JavaScript and run local commands. The model writes a script and draws a sequence of scenes in code. Kokoro generates speech and word timings, Chromium draws the frames, and FFmpeg assembles the video. Rendering works offline after setup.

| Code to video | Why two free stamps work |
| --- | --- |
| [![Code-to-video demo](previews/code-to-reel.jpg)](https://raw.githubusercontent.com/Nirbhik-Acharya-official/reel-workbench/main/previews/code-to-reel.mp4) | [![Loyalty card demo](previews/head-start.jpg)](https://raw.githubusercontent.com/Nirbhik-Acharya-official/reel-workbench/main/previews/head-start.mp4) |
| [Plan](examples/code-to-reel.json) · [Animation](examples/bounce.js) | [Plan](examples/head-start.json) · [Animation](examples/head-start.js) |

## Install

On macOS or Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/Nirbhik-Acharya-official/reel-workbench/main/install.sh | sh
```

In Windows PowerShell:

```powershell
irm https://raw.githubusercontent.com/Nirbhik-Acharya-official/reel-workbench/main/install.ps1 | iex
```

The installer provisions Python, Chromium, FFmpeg and Kokoro, verifies a local render, and prints the launcher path. Use that path if the command is missing from your shell. If Playwright reports missing Linux system libraries, install the packages it lists and retry. In a fresh local Antigravity conversation, type `/reel-workbench`. Use a model that can write local files and invoke the launcher.

Use `/ig-reel` to rank hooks, draft and time a script, and render the MP4 on request. The installer includes the companion Instagram writing and audit skills. [Upstream credit and license](skills/ig-reel/SOURCE.md)

```sh
reel-workbench studio demo
reel-workbench studio dashboard --open
```

## Create, review and render

Studio keeps brands, drafts, ideas, references, reusable media, a calendar and exports in a local project. Pass `studio --project /path/to/project` to work outside your current directory. Studio can audition the first line of a draft, approve a script, render it and play the result. Use [the motion guide](MOTION.md) to write animated scenes with Canvas and synchronize them to the script.

```sh
reel-workbench validate my-reel.json
reel-workbench render my-reel.json --preview --keep-scenes --output review
reel-workbench render my-reel.json --output final
```

Exports include an MP4, cover, caption, script, subtitle timings and editable source. To register a draft in Studio, use `studio draft NAME my-reel.json`, then `studio approve NAME` and `studio build NAME`. Use `studio variants NAME --hook "First opening" --hook "Second opening"` to draft alternate hooks.

Review the [visual direction guide](VISUALS.md) before producing a new style with GPT-6 Luna or another model. Preview renders save storyboard JPGs with three poses per scene for inspection. Try the [ice test](examples/ice-test.json) for an example of a shared subject and word-synced motion.

## OpenBot

Install Workbench on the host running your OpenBot agent. Run `reel-workbench openbot /path/to/agent/workspace/skills-to-import` or extract the [skill bundle](downloads/reel-workbench-openbot.zip) into the workspace. Ask the agent to register the extracted `reel-workbench` folder with `create_skill` or revise an existing one with `revise_skill`. Other agents can add it in **Settings → Skills → Local skills**. The agent needs local file and command access. [OpenBot documentation](https://github.com/openbot-hub/openbot/blob/main/docs/architecture/skills-and-plugins.md)

Example request: “Make a 25-second animated explainer from this script. Use Michael and return the MP4, cover and editable source.”

For one OpenBot skill that combines Instagram scripting with video rendering, run `reel-workbench openbot skills-to-import --ig-reel` inside the agent workspace. Ask the agent to register `skills-to-import/ig-reel` using `create_skill`. The existing `reel-workbench` skill can stay installed.

## Voices

Kokoro runs on the CPU and includes 54 presets. Start with Heart or Michael for US English, or Emma or George for British English. [Listen to eight voices](https://raw.githubusercontent.com/Nirbhik-Acharya-official/reel-workbench/main/previews/voices.mp3) in order: Heart, Michael, Emma, George, Bella, Fenrir, Alice and Daniel.

```sh
reel-workbench voice list
reel-workbench voice sample am_michael --speed 1.04 --output michael.wav
```

Set the voice and speed in Studio or in the plan. The voice weights take about 350 MiB on disk. Budget 2 GiB of available RAM for the combined workflow and a few GiB of disk for setup. In a single-thread test on an Apple M4, 14.36 seconds of speech took 9.4 seconds and about 817 MiB of peak process RAM.

## HP laptop server

The server profile targets the four-thread Ryzen 3 3250U, 8 GB RAM and 256 GB NVMe. It uses one inference thread, a single serial batch and 720 × 1280 output. Windows uses a 25% CPU and 2 GiB job memory cap. Linux with systemd and cgroup v2 uses a one-logical-CPU quota and a 2 GiB memory cap with swap disabled for the job. Those limits cover the renderer process tree. OpenBot and the OS run separately.

```sh
reel-workbench server benchmark --runs 3
reel-workbench server batch approved-plans --output finished --limit 20
```

Batch skips complete exports when restarted, verifies video and audio before saving, and pauses for disk space. Use `server --full-hd` before the subcommand for 1080 × 1920. A dedicated Windows install can set `$env:REEL_SERVER='1'` before running the installer. For Linux append `-s -- --server` after `| sh`. This makes regular launcher commands use the caps by default.

20 reels/day gives 72 minutes per reel. 300/day gives 4 minutes 48 seconds per reel. Benchmark your actual plans on the HP. The benchmark measures rendering and verification. Scriptwriting, review, upload and publishing take additional time.

### Linux fallback without a systemd user session

The OpenBot runner and server command accept an existing cgroup v2 cap. If the process is outside a capped cgroup, the server probes whether systemd can create a capped user scope. Rendering requires one of these paths. Plain status, plan validation and voice listing from the OpenBot runner work without a scope.

If OpenBot is already managed by a **system** systemd unit, add the following to that unit's drop-in with `sudo systemctl edit YOUR_OPENBOT.service` and restart it. Use your actual unit name. This budget is shared by OpenBot, the renderer and other descendants of the service.

```ini
[Service]
CPUQuota=100%
MemoryMax=2G
MemorySwapMax=0
```

For a cgroup v2 container hosting OpenBot and Workbench, the equivalent Docker flags are `--cpus=1 --memory=2g --memory-swap=2g`. Keep the bot and renderer in the same capped service or container. Workbench checks the effective controls, including limits inherited from parent cgroups, before it renders.

On a machine with systemd but no user session, you can also benchmark the renderer in a transient **system** service. Run it as your normal account and preserve your project directory.

```sh
sudo systemd-run --wait --pipe --collect --uid="$(id -un)" --working-directory="$PWD" \
  -p CPUQuota=100% -p MemoryMax=2G -p MemorySwapMax=0 \
  "$HOME/.local/bin/reel-workbench" server benchmark --runs 3
```

After updating Workbench, package the new OpenBot skill into a fresh staging directory and use `revise_skill` to update the registration. Pass `--ig-reel` to `reel-workbench openbot` if you use the combined skill.

## Instagram

Local exports require no Meta credentials. Automatic posts, trials, insights and private comment replies require eligible Instagram professional accounts, access tokens and permissions. Publishing requires video URLs Meta can fetch or the AWS CLI and your S3 bucket.

```sh
reel-workbench studio connect mybrand
reel-workbench studio quota mybrand
reel-workbench studio schedule launch mybrand --when now --video-url https://your-host.example/reel.mp4
reel-workbench studio worker
reel-workbench studio insights mybrand
reel-workbench studio report mybrand
```

Set `IG_ACCESS_TOKEN` before connecting. Use a future ISO datetime with an offset for a scheduled post. The worker checks the live account quota. Meta documents up to 100 API-published posts per account in a rolling 24 hours. If a publish result is uncertain, verify it on Instagram before recording the media ID with `studio record-published JOB MEDIA`. [Meta publishing guide](https://developers.facebook.com/documentation/instagram-platform/content-publishing)

Use `studio discover --help` for Business Discovery, `studio reference --help` for local or linked references, and `studio dm-rule --help` for private comment replies. Optional transcription uses the Whisper and FFmpeg CLIs. Private replies require a signed Meta webhook using `IG_WEBHOOK_APP_SECRET` and `IG_WEBHOOK_VERIFY_TOKEN`. Expose only the webhook endpoint through HTTPS and keep Studio local.

This is an independent release. ReelFactory's private engine, hosted services, voice catalog and mobile app are outside its scope.

## License

Workbench source is [MIT](LICENSE). The [bundled fonts](motion/fonts) use their respective OFL licenses. The [Kokoro ONNX engine](https://github.com/thewh1teagle/kokoro-onnx) and [Kokoro weights](https://huggingface.co/hexgrad/Kokoro-82M) use their upstream licenses.
