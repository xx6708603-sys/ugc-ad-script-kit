# Guide: From Template to Published UGC Ad

This guide walks through the full workflow: pick a template, fill it with
your real specifics, generate subtitles, shoot or AI-generate the video, and
publish without crossing compliance lines.

## 1. Pick a template

| Your situation | Template |
|---|---|
| You used the product and can report a real result | `templates/product-review.md` |
| The product fixes one annoying, specific problem | `templates/problem-solution.md` |
| The product just arrived; first impressions are the content | `templates/unboxing.md` |
| Viewers are choosing between two real options | `templates/comparison.md` |

Every template follows the same 30-second spine:
**Hook (0–3s) → Pain (3–8s) → Demo (8–22s) → Proof (22–27s) → CTA (27–30s)**.
The demo gets the most time on purpose: viewers believe what they see, not
what they are told.

## 2. Fill in the slots — specificity rules

- **One pain, stated concretely.** "My coffee goes cold before I finish it"
  beats "bad cups". If your `{pain}` could describe ten products, rewrite it.
- **Numbers must be yours.** Durations, prices, and metrics come from your
  own use. If you did not measure it, describe it without a number.
- **Include one honest drawback.** A review with zero downsides reads as an
  ad read; one real drawback makes the positives credible.
- **Write for the ear.** Read each line aloud. If you run out of breath,
  split the line — the subtitle tool will thank you too.
- **One idea per line.** Each script line becomes one subtitle cue (or a few,
  if it is long). Lines of roughly 10–20 Chinese characters or 6–12 English
  words subtitle cleanly.

## 3. Generate subtitles with srt_builder.py

Save your filled script as plain text, one spoken line per line:

```text
[3] I used this mug every day for two weeks. Honest verdict:
My coffee used to go cold before I finished it.
[6] Watch: poured at 8am, still hot at 3pm.
```

- `[seconds]` at the start of a line pins its duration (use it for the hook
  and CTA, where timing matters most).
- Without a prefix, duration is estimated from speaking speed: Chinese at
  4 characters/second, English at 2.5 words/second. Mixed lines add both.
- Lines starting with `#` are comments; blank lines are ignored.

Run the builder:

```bash
python3 srt_builder.py my_script.txt -o my_subtitles.srt
```

Useful flags:

| Flag | Default | When to change it |
|---|---|---|
| `--gap` | `0.2` | Raise to `0.3`–`0.4` for slower, calmer delivery |
| `--max-chars` | `42` | Lower to ~20–24 for vertical video with large subtitle text |
| `--cps` | `4.0` | Raise for fast talkers, lower for deliberate delivery |
| `--wps` | derived | Set explicitly if your English pace differs from your Chinese pace |

Then import the `.srt` into your editor (CapCut, Premiere, DaVinci Resolve
all accept SRT) and nudge individual cues against the actual voice track.
Treat the generated timing as a strong first draft, not gospel: real speech
has pauses the estimator cannot know about.

## 4. Shoot or AI-generate the video

### If you film yourself

- Product in frame from the first frame; hook spoken to camera.
- Demo in one continuous close-up; do not cut inside the key action.
- Same framing for before/after so the change is undeniable.
- Natural light, phone at eye level, room quiet enough that subtitles are a
  bonus rather than a necessity.

### If you AI-generate

- **Anchor identity and product first.** Generate or select one reference
  image for the person (face, outfit) and one for the product (packaging,
  color, logo placement). Reuse them for every shot; check each generated
  segment frame-by-frame for face drift, extra accessories, and product
  morphing before accepting it. Re-generate only the failed segment.
- **One action per segment.** Short segments (5–10s) with a single clear
  action stay consistent far better than one long generation.
- **First-frame discipline.** Describe the starting frame (who, where,
  holding what) and let the prompt cover only the motion. New objects
  appearing mid-shot are the most common tell.
- **Voice:** use your own recorded voice or a licensed voice. Do not clone
  a real person's voice without their permission.
- **Subtitles:** burn in the SRT from step 3 — AI video with clean,
  correctly timed subtitles consistently outperforms raw generations.

## 5. Compliance red lines (do not cross)

1. **Label AI content.** Any AI-generated face, voice, or scene gets a
   visible "AI-generated" / "AI 生成" label while it is on screen, plus the
   platform's AI toggle where available. Label placement: opening seconds
   and CTA at minimum; full duration is safest.
2. **No efficacy or income claims.** Do not claim a product cures, treats,
   or prevents anything, and do not promise earnings ("make $X/day").
   Describe your observed experience; let viewers draw conclusions.
3. **No impersonation.** An AI presenter is not a real customer, doctor, or
   expert. Never attribute quotes or results to invented people.
4. **No fake social proof.** Do not invent review counts, "sold out"
   claims, or before/after results. Before/after must be the same real
   subject under comparable conditions, with time compression labeled.
5. **Disclose commercial relationships.** Gifted products, sponsorships, and
   affiliate links are disclosed in the video (first 3 seconds) and in the
   caption, per platform rules.
6. **Prices are perishable.** Re-check every price and offer on the landing
   page immediately before posting; edit or unpin stale CTAs.

When in doubt, ask: *could I show the evidence for this sentence on screen?*
If not, cut the sentence.

## 6. Publish checklist

- [ ] Hook lands in the first 3 seconds with the product visible
- [ ] Subtitles checked against the final audio, cue by cue
- [ ] AI label present (if any AI content) + platform toggle set
- [ ] Sponsorship/affiliate disclosure in video and caption
- [ ] Price and link verified at posting time
- [ ] No banned claims (efficacy, income, fake scarcity, impersonation)
- [ ] Caption repeats the CTA and the disclosure; link pinned
