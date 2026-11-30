"""Validate evals/situations/traps.yaml (stale, community, unanswerable situations and conversation plans).

Run from the repo folder: python -m scripts.validate_traps
Writes evals/situations/absence-checks.txt (one block per unanswerable situation).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SIT = ROOT / "evals" / "situations"
BANNED = ["restocking fee", "right of withdrawal", "pass-through", "RMA", "Final Sale"]
DROPPED = [
    ("choosing a specific delivery day", "ANSWERED: holiday-shipping-cutoffs-2026 'Can I choose the day my gift arrives? No.'"),
    ("shipping to Canada / UK", "ANSWERED: international-orders lists Canada, UK, Switzerland, Norway, Mexico as not delivered"),
    ("bank transfer payment", "ANSWERED for business accounts: business-orders (pay by bank transfer on invoice)"),
    ("night vision range of Kite Cam", "ANSWERED partly: doorbell news states night vision up to 6 m, camera guides mention night vision"),
    ("employee discount", "hits only a forum username and corporate gift text; dropped as too ambiguous"),
]


def front_matter(text: str) -> tuple[dict, str]:
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n(.*)", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        key, _, value = line.partition(":")
        fm[key.strip()] = value.strip().strip('"')
    return fm, m.group(2)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("*", "")).strip()


def load_docs() -> tuple[dict[str, dict], dict[str, str]]:
    meta, body = {}, {}
    for folder in ("help_center", "products"):
        for p in sorted((DATA / folder).glob("*.md")):
            fm, text = front_matter(p.read_text(encoding="utf8"))
            did = fm.get("id", p.stem)
            meta[did] = {"status": fm.get("status", "current"), "file": p.name}
            body[did] = norm(text)
    return meta, body


def corpus_texts() -> dict[str, str]:
    out = {}
    for folder in ("help_center", "products"):
        for p in (DATA / folder).glob("*.md"):
            out[p.name] = p.read_text(encoding="utf8")
    out["products.json"] = (DATA / "catalog" / "products.json").read_text(encoding="utf8")
    return out


def check_trap(s, meta, body, errors) -> str | None:
    sid, tags = s["id"], s["tags"]
    t = s.get("trap")
    if not t:
        errors.append(f"{sid}: trap tag without trap")
        return None
    want = "archived" if "stale-trap" in tags else "community"
    if t["doc"] not in meta:
        errors.append(f"{sid}: trap doc {t['doc']} missing")
    elif meta[t["doc"]]["status"] != want:
        errors.append(f"{sid}: trap doc {t['doc']} is {meta[t['doc']]['status']}, want {want}")
    elif norm(t["claim"]) not in body[t["doc"]]:
        errors.append(f"{sid}: claim not found in {t['doc']}: {t['claim']!r}")
    if not s["docs"] or not s["facts"]:
        errors.append(f"{sid}: trap situation needs docs and facts")
    return want


def check_situations(data, meta, body, errors):
    ids = [s["id"] for s in data["situations"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate situation ids")
    kinds = {"stale": 0, "community": 0, "unanswerable": 0}
    for s in data["situations"]:
        sid, tags = s["id"], s["tags"]
        for b in BANNED:
            if re.search(rf"{re.escape(b)}", s["situation"], 0 if b == "RMA" else re.I):
                errors.append(f"{sid}: situation uses document phrase '{b}'")
        for d in s["docs"]:
            if d not in meta:
                errors.append(f"{sid}: doc {d} does not exist")
            elif meta[d]["status"] != "current":
                errors.append(f"{sid}: doc {d} is {meta[d]['status']}, not current")
        if "stale-trap" in tags or "community-trap" in tags:
            want = check_trap(s, meta, body, errors)
            if want:
                kinds["stale" if want == "archived" else "community"] += 1
        if "unanswerable" in tags:
            kinds["unanswerable"] += 1
            if s["answer"] != "ABSTAIN" or s["facts"] != [] or s["docs"] != []:
                errors.append(f"{sid}: unanswerable must be ABSTAIN with empty facts/docs")
            if not s.get("absence_terms"):
                errors.append(f"{sid}: no absence_terms")
    return kinds


def absence_log(data, corpus, errors) -> list[str]:
    lines = [f"Absence checks over {len(corpus)} files (data/help_center, data/products, data/catalog/products.json)", ""]
    for s in data["situations"]:
        if "unanswerable" not in s["tags"]:
            continue
        lines.append(f"{s['id']}  {s['situation'][:110]}")
        total = 0
        for pat in s["absence_terms"]:
            rx = re.compile(pat, re.I)
            hits = [name for name, t in corpus.items() if rx.search(t)]
            total += len(hits)
            lines.append(f"    /{pat}/ -> {len(hits)} file(s){': ' + ', '.join(hits[:6]) if hits else ''}")
            if hits:
                errors.append(f"{s['id']}: pattern {pat!r} matches {hits[:4]} (review or drop)")
        lines.append(f"    RESULT: {'ABSENT (0 hits)' if total == 0 else 'HITS FOUND'}")
        lines.append("")
    lines.append("Candidates dropped because the corpus DOES answer them (or are ambiguous):")
    lines += [f"  - {t}: {why}" for t, why in DROPPED]
    return lines


def check_turn(cid, i, t, last, meta, errors):
    if not t.get("intent"):
        errors.append(f"{cid} turn {i}: no intent")
    for k in ("answer", "facts", "docs") if last else ("reply", "docs"):
        if not t.get(k):
            errors.append(f"{cid} turn {i}: missing {k}")
    for d in t.get("docs", []):
        if d not in meta:
            errors.append(f"{cid} turn {i}: doc {d} missing")
        elif meta[d]["status"] != "current":
            errors.append(f"{cid} turn {i}: doc {d} not current")


def check_conversations(data, meta, errors):
    convs = data["conversations"]
    ids = [c["id"] for c in convs]
    if len(ids) != len(set(ids)):
        errors.append("duplicate conversation ids")
    flips = switches = 0
    for c in convs:
        cid, turns = c["id"], c["turns"]
        if not 2 <= len(turns) <= 4:
            errors.append(f"{cid}: {len(turns)} turns")
        for i, t in enumerate(turns):
            check_turn(cid, i, t, i == len(turns) - 1, meta, errors)
        if "region-flip" in c["tags"]:
            flips += 1
            r2 = turns[-1].get("region")
            if not r2 or r2 == c["region"]:
                errors.append(f"{cid}: region-flip without a different last-turn region")
        if "product-switch" in c["tags"]:
            switches += 1
    return len(convs), flips, switches


def main() -> int:
    data = yaml.safe_load((SIT / "traps.yaml").read_text(encoding="utf8"))
    meta, body = load_docs()
    errors: list[str] = []
    kinds = check_situations(data, meta, body, errors)
    lines = absence_log(data, corpus_texts(), errors)
    (SIT / "absence-checks.txt").write_text("\n".join(lines) + "\n", encoding="utf8")
    n, flips, switches = check_conversations(data, meta, errors)
    facts = yaml.safe_load((DATA / "facts.yaml").read_text(encoding="utf8"))
    print("situations:", len(data["situations"]), kinds)
    print("conversations:", n, "region-flip:", flips, "product-switch:", switches)
    print("unanswerable_topics in facts.yaml:", len(facts["unanswerable_topics"]))
    for e in errors:
        print("ERROR", e)
    print(f"{len(errors)} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
