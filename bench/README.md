# Paired sprite studies

The screening suite contains 12 original briefs. The three canvas cohorts are
16×16 objects, 32×32 objects and characters, and 48×64 characters. Each brief
has a subject, transparent canvas and palette budget. Keep historical Pixel
Bench results in their existing pages and use **Sprite study** for new runs.

## Prepare a run

Run these commands from the project root with Python 3.10+ and the skill's
Pillow, NumPy and SciPy dependencies.

```sh
work=$(mktemp -d)
run="$work/screening-001.json"
python -I bench/pixel_bench.py plan --model "$MODEL_ID" --effort "$EFFORT" \
  --revision "$(git rev-parse HEAD)" "$run"
python -I bench/pixel_bench.py validate "$run"
python -I bench/pixel_bench.py prompt health-potion code
python -I bench/pixel_bench.py prompt health-potion grid
```

Use an exact model identifier and record the skill revision actually supplied,
including local modifications if applicable. Start a fresh isolated session
for each trial. Give each session its individual prompt and the same Python
tools, model, effort and revision budget. Supply the pinned skill directory
only for Grid and Construct. Keep the other attempt, run manifest, previous
scores and review notes outside the session. Keep the generator's log with its
artifact and record actual elapsed time, revisions and usage if available.

The default compares freeform code against the skill's default route. Use
`--comparison routes` for Grid versus Construct on 32×32 characters, and
`--comparison construct --previous-revision REV` for old versus revised
Construct on large characters. That last comparison requires two snapshots of
the skill. `--replicates N` creates matched repetitions. Log failed attempts
with a reason and count them in the denominator. Report new image-model runs
separately.

## Record and review

Each successful trial produces `art.png` and `art.txt` in its own folder.
The validator requires exact canvas dimensions, one PNG frame, a bounded
palette of opaque colors, binary alpha and byte-for-byte agreement of visible
pixels. Leave unreported usage fields absent.

```sh
python -I bench/pixel_bench.py record "$run" health-potion-1-a \
  --art "$BASELINE_OUTPUT" --seconds "$BASELINE_SECONDS" --revisions 1
python -I bench/pixel_bench.py record "$run" health-potion-1-b \
  --art "$SKILL_OUTPUT" --seconds "$SKILL_SECONDS" --revisions 1
python -I bench/pixel_bench.py validate "$run"
python -I bench/pixel_bench.py blind "$run" "$work/review-1" --judge reviewer-1
python -I bench/pixel_bench.py blind "$run" "$work/review-2" --judge reviewer-2 --alternate 1
```

To record a failure, pass `--failure "reason"` in place of `--art`.
Use `--cost-usd` and `--output-tokens` for measured usage. Record trials
serially within a run. Freeze the recorded artifacts before making the
review folders.

Each reviewer gets only their review folder. The two folders use opposite
left/right assignments for each pair. Look at both 1× views before zooming.
Score readability, silhouette, form, palette, cleanliness, fidelity to the
brief and appeal from 1 to 10. Mark left, right or tie and explain the
decision in terms of what reads at game size. Keep artist and model ballots in
separate review runs when reporting their agreement.

## Holdout and publication

Before comparing releases, freeze the candidate and prespecify a time and cost
budget and a useful win-share margin. For example, switch the 32×32 default
for a cohort only if the lower bound of the 90% brief-level interval for the
candidate exceeds 55% and validity and budget targets hold. Disclose the
sample size and keep the current default when the result is inconclusive.
Ties count as half a win when computing the interval. It is omitted for
fewer than two judged briefs and can be unstable with a small cohort.

Have a separate curator author the final evaluation briefs after the skill
revision is frozen. Use the example manifest schema with `"split": "holdout"`
and pass its path to `plan --briefs`. Store the complete held-out manifest
privately and give each drawing session one brief.

```sh
python -I bench/pixel_bench.py publish "$run" site/study/screening-001 \
  "$work/review-1/ballot.json" "$work/review-2/ballot.json"
```

Add the reviewed run ID to `site/study/index.json`. Each export includes
technical outcomes, actual durations and costs when available, paired reviews,
canonical PNGs and the brief-level interval. Review text should be appropriate
for public release. The viewer keeps A/B aggregate results within a single run.
Only publish genuine reviews and publish the entire final holdout cohort
together. Test fixtures belong outside the public study index.

## Sprite handoff between the four repos

With `pixelact` and `pixelfx` checked out beside this repository and
`ASEPRITE_PATH` pointing to the Aseprite binary used by `aseprite-ai-artist`,
run the courier through an editor round trip and a small motion preview.

```sh
work=$(mktemp -d)
python -I skills/pixel-art/tools/render_figure.py skills/pixel-art/examples/courier.py "$work" courier
"$ASEPRITE_PATH" -b "$work/courier_1x.png" --save-as "$work/courier.aseprite"
"$ASEPRITE_PATH" -b "$work/courier.aseprite" --save-as "$work/courier-export.png"
python -I bench/handoff_frames.py --foot 19 30 --effect 24 15 \
  "$work/courier-export.png" > "$work/frames.json"
node bench/handoff.mjs "$work/frames.json" "$work/preview"
```

Coordinates use the original canvas with positive Y down. Keep frames on
the same canvas and encode the contact anchor and effect anchor explicitly.
The preview uses PixelAct's baked sprite track and PixelFX's collect burst.
It saves three frames and their anchors, including the repeatable contact
point on landing. Additional PNG arguments can supply a separate airborne
drawing in the second slot. Keep the original 1× PNG and sprite text as source
assets. The composited effect preview can have partial alpha.
