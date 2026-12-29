---
name: ig-reel
description: Develop an Instagram Reel from a topic or script with scored hooks, a timed script and caption. Render an editable narrated MP4 with Reel Workbench when requested. Use for Instagram reel scripts, original animated reels and follow-ups informed by Studio insights.
---

# Instagram reel

<!-- runtime -->

Read [the upstream workflow](upstream.md) and [hook formulas](hooks.json) for the writing method. This integration uses the brand and voice in the current Reel Workbench project when available. If there is no profile, write from the supplied brief and ask only for missing facts that change the reel. Read a swipe file or established writing profile if the user has one. See [the voice worksheet](voice.example.md) for its format.

1. Draft three distinct, truthful opening lines. Put one per line in a temporary file and run `python3 SKILL_DIR/hookscore.py hooks.txt` from the project, substituting the directory of this skill. Use the scores to compare hooks and explain the strongest option. Never present a score as measured audience performance.
2. Write a spoken script and separate short on-screen text. Run `python3 SKILL_DIR/beats.py script.txt --target 30`, or use the requested duration. Revise long beats, vague lines and weak payoffs. Use the sibling `ig-human` and `ig-caption` tools for a final editorial and caption pass. Keep the user's voice and factual claims intact. Verify timing again after edits.
3. For a script or plan request, return the hooks, selected script, on-screen beats and caption. For a request to generate a video, read VISUALS.md and MOTION.md from Reel Workbench, or the rendering workflow bundled with OpenBot. Plan a visible subject and a change on every beat. Convert the final beats into JSON scenes with `text` and `narration`. Use local voice timings, visually demonstrate the idea, and open the preview storyboard JPGs as images to check visual clarity before exporting the final video. A tested beat sheet is an estimate. The renderer times each scene against the generated voice.
4. If the user asks to improve performance, use cached `studio report` or refresh `studio insights ACCOUNT` when an account is connected. Compare similar posts and identify one testable change for the next reel. Use `ig-audit` for a deeper review if reach, shares or other needed data are available.
5. Deliver the requested files. Schedule or publish only with explicit authorization for the account, reel and time.

If the renderer is unavailable, complete the script and explain how to install Workbench. See [the setup guide](https://github.com/Nirbhik-Acharya-official/reel-workbench#install). For a smoke check with no topic, run `hookscore.py` and `beats.py` on short synthetic input, then report the results without rendering or publishing.
