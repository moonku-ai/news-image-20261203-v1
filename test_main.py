#!/usr/bin/env python3
"""Local tests for news-image-20261203-v1. Pure stdlib; run:
python3 test_main.py
"""
import ast
import hashlib
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main as M

FAILURES = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def run_main(env_extra=None):
    env = dict(os.environ)
    env.pop("MAKEFUN_OUTPUT_DIR", None)
    if env_extra:
        env.update(env_extra)
    out = subprocess.run(
        [sys.executable, "main.py"], cwd=os.path.dirname(os.path.abspath(__file__)),
        capture_output=True, text=True, env=env)
    return out


def test_stdlib_only():
    tree = ast.parse(open("main.py", encoding="utf-8").read())
    allowed = {"os", "struct", "sys", "zlib", "base64", "hashlib",
               "fontdata", "imgdata"}  # sibling data modules, also stdlib-only
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mods.add((node.module or "").split(".")[0])
    check("stdlib-only imports", mods <= allowed, "imports=%s" % sorted(mods))


def test_determinism():
    outs = []
    for i in range(2):
        d = "/tmp/ni03-test-%d" % i
        r = run_main({"MAKEFUN_OUTPUT_DIR": d})
        assert r.returncode == 0, r.stderr
        data = open(os.path.join(d, "entry.png"), "rb").read()
        outs.append(data)
    check("deterministic (2 runs identical)",
          outs[0] == outs[1],
          "sha256 %s" % hashlib.sha256(outs[0]).hexdigest())
    check("size <= 1 MiB", len(outs[0]) <= 1024 * 1024,
          "%d bytes" % len(outs[0]))
    w, h = struct.unpack_from(">II", outs[0], 16)
    check("1024x1024 PNG", (w, h) == (1024, 1024), "%dx%d" % (w, h))
    check("exit 0", True)


def test_story_counts():
    total = 1 + len(M.SECONDARY) + len(M.BRIEFS)
    check("31 stories total", total == 31, "got %d" % total)
    nums = [n for n, _, _ in M.BRIEFS]
    check("briefs numbered 8-31", nums == list(range(8, 32)), str(nums))
    regions = {}
    for _, region, _ in M.BRIEFS:
        regions[region] = regions.get(region, 0) + 1
    # Hero + secondary region tally must match the published counts.
    all_regions = ["EUROPE"] + [M.REGION_OF[c["region"]] for c in M.SECONDARY]
    all_regions += [r for _, r, _ in M.BRIEFS]
    # Briefs store place names for some; map brief regions to continents.
    brief_continent = {
        "ASIA": "ASIA", "MIDDLE EAST": "MIDDLE EAST", "AMERICAS": "AMERICAS",
        "EUROPE": "EUROPE", "AFRICA": "AFRICA", "OCEANIA": "OCEANIA",
    }
    counts = {}
    for r in all_regions:
        r = brief_continent.get(r, r)
        counts[r] = counts.get(r, 0) + 1
    expected = dict(M.REGION_COUNTS)
    check("region counts match", counts == expected,
          "%s vs %s" % (counts, expected))


def test_no_date_traps_in_main_list():
    traps = ["29 Nov", "26 Nov", "25 Nov", "12 Nov", "23 Nov"]
    main_text = (
        M.HERO["headline"] + M.HERO["body"]
        + "".join(c["headline"] + c["body"] for c in M.SECONDARY)
        + "".join(t for _, _, t in M.BRIEFS))
    bad = [t for t in traps if t in main_text]
    check("no older-date strings in main list", not bad, str(bad))
    dc = " ".join(M.DATE_CHECK)
    check("date check names the traps",
          all(t in dc for t in traps), dc)


def test_atlas_coverage():
    import base64
    from fontdata import FONT_BLOB
    blob = base64.b64decode(FONT_BLOB)
    styles = M.parse_atlas(blob)
    # Every character used by the copy must exist in every style it is
    # drawn with; simplest: require full coverage in all styles.
    texts = [
        "THE WORLD DESK", "IN ONE DAY", "FRONT PAGE", "No. 338 \u2022 2026",
        "31 stories \u2022 6 regions", "THURSDAY 3 DECEMBER 2026",
        "THE DAY\u2019S WORLD NEWS",
        "The day\u2019s world news, reported Thursday 3 December 2026 "
        "\u2014 every story below was reported today.",
        "KYIV AT DUSK \u2014 ILLUSTRATION",
        M.HERO["headline"], M.HERO["body"], M.HERO["source"],
        "MORE TODAY \u2014 24 STORIES IN BRIEF", "31 STORIES IN ALL",
        "THE DAY IN NUMBERS", "THE DAY IN HOURS",
        "DATE CHECK \u2014 NOT TODAY\u2019S NEWS",
        "Sources: BBC, Reuters, AP, The Times, AFP, IOM, EUNAVFOR, "
        "Xinhua \u2014 3 December 2026",
        "HOW SURE: REPORTED = confirmed by officials or wires  "
        "\u2022  CLAIM = one source, not verified  "
        "\u2022  ONGOING = still developing",
    ]
    for c in M.SECONDARY:
        texts += [c["region"], c["tag"], c["headline"], c["body"]]
    for _, region, text in M.BRIEFS:
        texts.append(region + " \u2014 " + text)
    for when, label in M.TIMELINE:
        texts += [when, label]
    for value, label in M.NUMBERS:
        texts += [value, label]
    texts += M.DATE_CHECK
    texts += ["%s %d" % (r, n) for r, n in M.REGION_COUNTS]
    missing = set()
    for style in styles.values():
        for t in texts:
            for ch in t:
                if ord(ch) not in style["glyphs"]:
                    missing.add((ch, hex(ord(ch))))
    check("atlas covers every used character", not missing, str(missing))


def test_build_runs_clean():
    cv = M.build()
    check("build() completes without assertion", cv is not None)
    # Spot-check: masthead pixel is green, paper corner is paper.
    check("masthead colour", tuple(cv.px[0:3]) == M.GREEN,
          str(tuple(cv.px[0:3])))
    i = ((1023 * 1024) + 1023) * 3
    check("paper corner", tuple(cv.px[i:i + 3]) == M.PAPER,
          str(tuple(cv.px[i:i + 3])))


if __name__ == "__main__":
    test_stdlib_only()
    test_determinism()
    test_story_counts()
    test_no_date_traps_in_main_list()
    test_atlas_coverage()
    test_build_runs_clean()
    print()
    if FAILURES:
        print("FAILURES: %d — %s" % (len(FAILURES), FAILURES))
        sys.exit(1)
    print("ALL TESTS PASSED")
