"""Prepare, validate, blind and publish runs for Pixel Bench."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import re
import shutil
from statistics import median
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "pixel-art"
sys.path.insert(0, str(SKILL / "tools"))
import grid

CRITERIA = ("readability", "silhouette", "form", "palette", "cleanliness", "brief", "appeal")
ROUTES = ("code", "grid", "construct")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def slug(value):
    require(isinstance(value, str) and SLUG.fullmatch(value), f"invalid identifier: {value!r}")
    return value


def finite(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def load_briefs(path):
    suite = read(path)
    require(suite["schema"] == 1 and suite["split"] in ("screening", "holdout"), "unsupported suite")
    slug(suite["suite"])
    revisions = suite["budget"]["revisions"]
    require(type(revisions) is int and 0 <= revisions <= 10, "invalid revision budget")
    briefs = {}
    for brief in suite["briefs"]:
        ident = slug(brief["id"])
        require(ident not in briefs, f"duplicate brief: {ident}")
        require(brief["kind"] in ("object", "character"), f"{ident}: invalid kind")
        require(len(brief["size"]) == 2 and all(type(n) is int and 1 <= n <= 256 for n in brief["size"]),
                f"{ident}: invalid canvas")
        require(type(brief["colors"]) is int and 1 <= brief["colors"] <= len(grid.KEYS), f"{ident}: invalid color budget")
        require(all(isinstance(brief[k], str) and brief[k].strip() for k in ("title", "prompt")), f"{ident}: empty brief")
        briefs[ident] = brief
    require(briefs, "empty suite")
    return suite, briefs


def prompt(args):
    suite, briefs = load_briefs(args.briefs)
    brief = briefs[args.brief]
    width, height = brief["size"]
    print(brief["prompt"])
    print(f"Deliver art.png and art.txt for a {width}×{height} transparent canvas. Use original artwork and "
          f"at most {brief['colors']} opaque colors. Use Python to produce the art and no more than "
          f"{suite['budget']['revisions']} revision passes after the initial render. No image generation.")
    print("art.txt contains one 'key = #rrggbb' line per palette entry followed by a line '---' "
          "and one character per pixel. A period represents transparency.")
    if args.route != "code":
        print(f"Read the supplied pixel-art skill and use its {args.route.title()} route for this run.")


def artwork(folder, brief):
    with Image.open(folder / "art.png") as source:
        require(source.format == "PNG" and getattr(source, "n_frames", 1) == 1, "expected a single-frame PNG")
        require(source.size == tuple(brief["size"]), f"expected canvas {brief['size']}, got {source.size}")
        pixels = np.array(source.convert("RGBA"))
    alpha = pixels[..., 3]
    require(np.isin(alpha, [0, 255]).all(), "PNG contains partially transparent pixels")
    opaque = alpha == 255
    require(opaque.any(), "PNG contains no artwork")
    require(len(np.unique(pixels[opaque], axis=0)) <= brief["colors"], "PNG exceeds the color budget")
    try:
        palette, rows = grid.parse((folder / "art.txt").read_text(encoding="utf-8"))
    except SystemExit as error:
        raise ValueError(str(error)) from error
    require(len(palette) <= brief["colors"], "sprite text exceeds the palette budget")
    require(all(color[3] == 255 for color in palette.values()), "palette entries must be opaque")
    rendered = np.array(grid.to_image(palette, rows))
    require(rendered.shape == pixels.shape, "sprite text has a different canvas")
    require(np.array_equal(rendered[..., 3], alpha) and np.array_equal(rendered[opaque], pixels[opaque]),
            "visible pixels differ between PNG and sprite text")
    pixels[~opaque] = 0
    return Image.fromarray(pixels)


def load_run(path):
    run = read(path)
    require(run["schema"] == 1, "unsupported run")
    slug(run["id"])
    suite, briefs = load_briefs(path.parent / run["briefs"])
    trials = {}
    combinations = set()
    for trial in run["trials"]:
        ident = slug(trial["id"])
        require(ident not in trials, f"duplicate trial: {ident}")
        brief = briefs[trial["brief"]]
        require(trial["route"] in ROUTES, f"{ident}: invalid route")
        for key in ("model", "effort", "revision"):
            require(isinstance(trial[key], str) and trial[key].strip(), f"{ident}: invalid {key}")
        require(type(trial["replicate"]) is int and trial["replicate"] > 0, f"{ident}: invalid replicate")
        key = tuple(trial[k] for k in ("brief", "model", "effort", "route", "revision", "replicate"))
        require(key not in combinations, f"{ident}: duplicate trial conditions")
        combinations.add(key)
        require(trial["status"] in ("complete", "failed", "pending"), f"{ident}: invalid status")
        if trial["status"] != "pending":
            require(finite(trial["seconds"]), f"{ident}: invalid duration")
            for field in ("costUsd", "outputTokens"):
                require(trial.get(field) is None or finite(trial[field]), f"{ident}: invalid {field}")
            require(type(trial["revisions"]) is int and 0 <= trial["revisions"] <= suite["budget"]["revisions"],
                    f"{ident}: revision budget exceeded")
        if trial["status"] == "failed":
            require(isinstance(trial["reason"], str) and trial["reason"].strip(), f"{ident}: record the failure reason")
        if trial["status"] == "complete":
            try:
                artwork(path.parent / "art" / ident, brief)
            except (OSError, ValueError) as error:
                raise ValueError(f"{ident}: {error}") from error
        trials[ident] = trial
    identifiers = set()
    for pair in run["pairs"]:
        ident = slug(pair["id"])
        require(ident not in identifiers, f"duplicate pair: {ident}")
        identifiers.add(ident)
        a, b = (trials[pair[side]] for side in ("a", "b"))
        require(a is not b and all(a[k] == b[k] for k in ("brief", "model", "effort", "replicate")),
                f"{ident}: paired trials must share brief, model, effort and replicate")
    return run, suite, briefs, trials


def plan(args):
    suite, briefs = load_briefs(args.briefs)
    require(not args.run.exists(), "run already exists")
    trials = []
    pairs = []
    for brief in briefs.values():
        if args.comparison == "skill":
            conditions = (("code", "baseline"), ("grid" if max(brief["size"]) <= 32 else "construct", args.revision))
        elif args.comparison == "routes":
            if max(brief["size"]) != 32 or brief["kind"] != "character":
                continue
            conditions = (("grid", args.revision), ("construct", args.revision))
        else:
            if max(brief["size"]) <= 32:
                continue
            conditions = (("construct", args.previous_revision), ("construct", args.revision))
        for replicate in range(1, args.replicates + 1):
            pair_id = f"{brief['id']}-{replicate}"
            a, b = (f"{pair_id}-{label}" for label in ("a", "b"))
            pairs.append({"id": pair_id, "a": a, "b": b})
            for ident, (route, revision) in zip((a, b), conditions):
                trials.append(dict(id=ident, brief=brief["id"], route=route, revision=revision,
                                   model=args.model, effort=args.effort, replicate=replicate, status="pending"))
    require(pairs, "no briefs qualify for this comparison")
    require(args.revision != args.previous_revision or args.comparison != "construct", "choose two distinct revisions")
    require(not (args.run.parent / "briefs.json").exists(), "choose a fresh run directory")
    write(args.run.parent / "briefs.json", suite)
    write(args.run, dict(schema=1, id=slug(args.run.stem), briefs="briefs.json", trials=trials, pairs=pairs))


def record(args):
    run, suite, briefs, trials = load_run(args.run)
    trial = trials[args.trial]
    require(trial["status"] == "pending", "trial has already been recorded")
    require(finite(args.seconds) and (args.cost_usd is None or finite(args.cost_usd)), "invalid duration or cost")
    require(args.output_tokens is None or args.output_tokens >= 0, "invalid token count")
    require(0 <= args.revisions <= suite["budget"]["revisions"], "revision budget exceeded")
    require(args.failure is None or args.failure.strip(), "record a failure reason")
    if args.art:
        require(args.failure is None, "choose an art folder or a failure reason")
        target = args.run.parent / "art" / args.trial
        with TemporaryDirectory(dir=args.run.parent) as temp:
            stage = Path(temp)
            for name in ("art.png", "art.txt"):
                shutil.copyfile(args.art / name, stage / name)
            artwork(stage, briefs[trial["brief"]])
            target.mkdir(parents=True, exist_ok=True)
            for name in ("art.png", "art.txt"):
                (stage / name).replace(target / name)
    else:
        require(args.failure is not None, "choose an art folder or a failure reason")
        trial["reason"] = args.failure
    trial.update(status="complete" if args.art else "failed", seconds=args.seconds, revisions=args.revisions,
                 costUsd=args.cost_usd, outputTokens=args.output_tokens)
    with TemporaryDirectory(dir=args.run.parent) as temp:
        manifest = Path(temp) / "run.json"
        write(manifest, run)
        manifest.replace(args.run)


def token(run, judge, pair):
    return hashlib.sha256(f"{run['id']}\0{judge}\0{pair['id']}".encode()).hexdigest()


def blind_pair(run, pair, judge, alternate):
    swap = int(token(run, "side-order", pair), 16) % 2 != alternate
    return (pair["b"], pair["a"]) if swap else (pair["a"], pair["b"])


def blind(args):
    from html import escape

    run, _, briefs, trials = load_run(args.run)
    require(not args.out.exists(), "choose a fresh review directory")
    cards = []
    ballots = []
    order = list(run["pairs"])
    random.Random(f"{run['id']}:{args.judge}").shuffle(order)
    for pair in order:
        if any(trials[pair[side]]["status"] != "complete" for side in ("a", "b")):
            continue
        ident = token(run, args.judge, pair)[:16]
        brief = briefs[trials[pair["a"]]["brief"]]
        figures = []
        for label, trial in zip(("left", "right"), blind_pair(run, pair, args.judge, args.alternate)):
            image = artwork(args.run.parent / "art" / trial, brief)
            images = []
            for scale in (1, 4):
                for name, shade in (("light", grid.LIGHT), ("dark", grid.DARK)):
                    file = args.out / f"{ident}-{label}-{name}-{scale}.png"
                    file.parent.mkdir(parents=True, exist_ok=True)
                    grid.on_ground(image, shade, scale).save(file)
                    images.append(f'<img src="{file.name}" alt="{label} at {scale}× on {name}">')
            figures.append(f"<figure><figcaption>{label.title()}</figcaption>{''.join(images)}</figure>")
        cards.append(f"<section><h2>{escape(brief['title'])} · {ident}</h2><p>{escape(brief['prompt'])}</p>"
                     f"<div class='pair'>{''.join(figures)}</div></section>")
        ballots.append({"id": ident, "winner": None, "reason": "", "scores": {
            side: {criterion: None for criterion in CRITERIA} for side in ("left", "right")}})
    require(cards, "no complete pairs to review")
    write(args.out / "ballot.json", {"judge": args.judge, "alternate": args.alternate, "reviews": ballots})
    (args.out / "index.html").write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Blind sprite review</title>"
        "<style>body{font:16px system-ui;margin:2rem}section{border-top:1px solid #aaa}.pair{display:flex;flex-wrap:wrap}"
        "figure{margin:1rem}img{vertical-align:top;margin:4px;image-rendering:pixelated}</style>"
        "<h1>Blind sprite review</h1><p>Review each pair at 1× first. Record left, right or tie, a reason, "
        "and 1–10 scores for each criterion in ballot.json.</p>" + "".join(cards) + "</html>", encoding="utf-8")


def reviews(paths, run, pairs):
    collected = {pair["id"]: [] for pair in pairs}
    seen = set()
    for path in paths:
        ballot = read(path)
        judge = slug(ballot["judge"])
        require(type(ballot["alternate"]) is int and ballot["alternate"] in (0, 1), "invalid side order")
        lookup = {token(run, judge, pair)[:16]: pair for pair in pairs}
        for review in ballot["reviews"]:
            pair = lookup[review["id"]]
            key = (judge, pair["id"])
            require(key not in seen, f"duplicate ballot for {judge}/{pair['id']}")
            seen.add(key)
            winner = review["winner"]
            if winner is None:
                continue
            require(winner in ("left", "right", "tie"), "invalid winner")
            require(isinstance(review["reason"], str) and review["reason"].strip(), "review requires a reason")
            for side in ("left", "right"):
                scores = review["scores"][side]
                require(set(scores) == set(CRITERIA) and all(type(v) is int and 1 <= v <= 10 for v in scores.values()),
                        "each criterion needs an integer score from 1 to 10")
            left, right = blind_pair(run, pair, judge, ballot["alternate"])
            sides = {"left": "a" if left == pair["a"] else "b", "right": "a" if right == pair["a"] else "b"}
            collected[pair["id"]].append({
                "winner": sides.get(winner, "tie"), "reason": review["reason"],
                "scores": {side: review["scores"][position] for position, side in sides.items()},
            })
    return collected


def summary(pairs):
    votes = [vote["winner"] for pair in pairs for vote in pair["reviews"]]
    by_brief = {}
    for pair in pairs:
        by_brief.setdefault(pair["brief"]["id"], []).extend(v["winner"] for v in pair["reviews"])
    fractions = [sum({"a": 1, "tie": .5, "b": 0}[vote] for vote in group) / len(group)
                 for group in by_brief.values() if group]
    interval = None
    if len(fractions) >= 2:
        rng = np.random.default_rng(0)
        samples = rng.choice(fractions, (2000, len(fractions))).mean(axis=1)
        interval = [round(float(p), 4) for p in np.quantile(samples, [.05, .95])]
    result = {
        "pairs": len(pairs), "briefs": len(by_brief), "judgedBriefs": len(fractions),
        "aWins": votes.count("a"), "ties": votes.count("tie"), "bWins": votes.count("b"),
        "aWinShare90": interval,
    }
    for side in ("a", "b"):
        attempts = [pair[side] for pair in pairs]
        metrics = {}
        for field in ("seconds", "costUsd", "outputTokens"):
            values = [attempt[field] for attempt in attempts if attempt.get(field) is not None]
            metrics[field] = median(values) if values else None
        result[side] = dict(attempted=sum(a["status"] != "pending" for a in attempts),
                            failed=sum(a["status"] == "failed" for a in attempts), **metrics)
    return result


def publish(args):
    run, suite, briefs, trials = load_run(args.run)
    require(not args.out.exists(), "choose a fresh export directory")
    if suite["split"] == "holdout":
        require(all(t["status"] != "pending" for t in trials.values()), "finish all holdout trials before release")
    complete = [pair for pair in run["pairs"] if all(trials[pair[s]]["status"] == "complete" for s in ("a", "b"))]
    ballots = reviews(args.ballots, run, complete)
    require(any(ballots.values()), "publication needs at least one completed blind review")
    pairs = []
    for pair in run["pairs"]:
        brief = briefs[trials[pair["a"]]["brief"]]
        row = dict(id=pair["id"], brief=brief, reviews=ballots.get(pair["id"], []))
        for side in ("a", "b"):
            trial = trials[pair[side]]
            row[side] = {key: trial.get(key) for key in (
                "route", "revision", "model", "effort", "status", "seconds", "costUsd", "outputTokens", "revisions", "reason")}
            if trial["status"] == "complete":
                row[side]["image"] = f"images/{trial['id']}.png"
        pairs.append(row)
    require(pairs, "no publishable pairs")
    for row in pairs:
        for side in ("a", "b"):
            if not row[side].get("image"):
                continue
            target = args.out / row[side]["image"]
            target.parent.mkdir(parents=True, exist_ok=True)
            trial_id = target.stem
            artwork(args.run.parent / "art" / trial_id, row["brief"]).save(target)
    write(args.out / "results.json", {
        "schema": 1, "run": run["id"], "suite": suite["suite"], "split": suite["split"],
        "summary": summary(pairs), "pairs": pairs,
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("plan", help="create a run manifest in a fresh private directory")
    prepare.add_argument("--briefs", type=Path, default=ROOT / "bench/briefs.json")
    prepare.add_argument("--model", required=True)
    prepare.add_argument("--effort", required=True)
    prepare.add_argument("--revision", required=True)
    prepare.add_argument("--previous-revision")
    prepare.add_argument("--comparison", choices=("skill", "routes", "construct"), default="skill")
    prepare.add_argument("--replicates", type=int, default=1, choices=range(1, 21), metavar="1–20")
    prepare.add_argument("run", type=Path)
    make_prompt = commands.add_parser("prompt", help="write a single trial prompt to stdout")
    make_prompt.add_argument("--briefs", type=Path, default=ROOT / "bench/briefs.json")
    make_prompt.add_argument("brief")
    make_prompt.add_argument("route", choices=ROUTES)
    save = commands.add_parser("record", help="validate and record one trial result")
    save.add_argument("run", type=Path)
    save.add_argument("trial")
    outcome = save.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--art", type=Path)
    outcome.add_argument("--failure")
    save.add_argument("--seconds", type=float, required=True)
    save.add_argument("--revisions", type=int, required=True)
    save.add_argument("--cost-usd", type=float)
    save.add_argument("--output-tokens", type=int)
    check = commands.add_parser("validate", help="check the manifest and completed PNG/text submissions")
    check.add_argument("run", type=Path)
    review = commands.add_parser("blind", help="write anonymous review images and a ballot")
    review.add_argument("run", type=Path)
    review.add_argument("out", type=Path)
    review.add_argument("--judge", type=slug, required=True)
    review.add_argument("--alternate", type=int, choices=(0, 1), default=0)
    export = commands.add_parser("publish", help="export reviewed results to a new directory")
    export.add_argument("run", type=Path)
    export.add_argument("out", type=Path)
    export.add_argument("ballots", type=Path, nargs="+")
    args = cli.parse_args()
    try:
        if args.command == "validate":
            _, _, briefs, trials = load_run(args.run)
            counts = {status: sum(t["status"] == status for t in trials.values())
                      for status in ("complete", "failed", "pending")}
            print(f"{len(briefs)} briefs • " + " • ".join(f"{n} {status}" for status, n in counts.items()))
        else:
            if args.command == "plan":
                require(args.comparison != "construct" or args.previous_revision, "--previous-revision is required")
            {"plan": plan, "prompt": prompt, "record": record, "blind": blind, "publish": publish}[args.command](args)
    except (KeyError, OSError, TypeError, ValueError) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
