#!/usr/bin/env python3
"""Routing regression: BM25(positive) - lambda * BM25(negative) over skill descriptions."""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aet_core import EXPLICIT_SKILLS, FrontmatterParser  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/routing_cases.json"
STOP = frozenset("a an and the of to for in on or with use when is are be this that it as by from at into not do".split())
K1, B = 1.5, 0.75


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOP]


def split_description(description: str) -> tuple[str, str]:
    sentences = re.split(r"(?<=\.)\s+", description)
    pos = [s for s in sentences if not s.lower().startswith("do not use")]
    neg = [s for s in sentences if s.lower().startswith("do not use")]
    return " ".join(pos), " ".join(neg)


def load_skills(root: Path = ROOT) -> dict[str, dict[str, list[str]]]:
    skills = {}
    for entry in sorted((root / "skills").glob("*/SKILL.md")):
        name = entry.parent.name
        meta = FrontmatterParser.parse(entry.read_text(encoding="utf-8"))
        pos, neg = split_description(str(meta["description"]))
        skills[name] = {"pos": tokenize(name.replace("-", " ") + " " + name.replace("-", " ") + " " + pos),
                        "neg": tokenize(neg)}
    return skills


class BM25:
    def __init__(self, docs: dict[str, list[str]]):
        self.docs = docs
        self.avg = sum(len(d) for d in docs.values()) / max(1, len(docs))
        df = Counter(t for d in docs.values() for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def score(self, query: list[str], name: str) -> float:
        doc = self.docs[name]
        tf = Counter(doc)
        total = 0.0
        for term in query:
            if term not in tf:
                continue
            f = tf[term]
            total += self.idf[term] * f * (K1 + 1) / (f + K1 * (1 - B + B * len(doc) / self.avg))
        return total


def candidates(prompt: str, skills: dict) -> list[str]:
    mentioned = {n for n in skills if re.search(r"(?<![\w$])\$" + re.escape(n) + r"(?![\w-])", prompt)}
    return [n for n in skills if n not in EXPLICIT_SKILLS or n in mentioned]


def route(prompt: str, skills: dict, lam: float) -> list[tuple[str, float]]:
    query = tokenize(prompt.replace("$", " "))
    pos = BM25({n: s["pos"] for n, s in skills.items()})
    neg = BM25({n: s["neg"] or ["_"] for n, s in skills.items()})
    scored = [(n, pos.score(query, n) - lam * neg.score(query, n)) for n in candidates(prompt, skills)]
    return sorted(scored, key=lambda x: -x[1])


def run(root: Path = ROOT) -> list[str]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    lam, margin = data["lambda"], data["min_margin"]
    skills = load_skills(root)
    failures = []
    for case in data["cases"]:
        ranked = route(case["prompt"], skills, lam)
        top, second = ranked[0], ranked[1] if len(ranked) > 1 else (None, 0.0)
        gap = top[1] - second[1]
        if top[0] != case["expected"]:
            shared = sorted(set(tokenize(case["prompt"])) & set(skills[top[0]]["pos"]))
            failures.append(f"{case['id']}: routed to {top[0]} not {case['expected']} (overlap: {shared}) :: {case['prompt']}")
        elif gap < margin:
            shared = sorted(set(skills[top[0]]["pos"]) & set(skills[second[0]]["pos"]) & set(tokenize(case["prompt"])))
            failures.append(f"{case['id']}: margin {gap:.3f} < {margin} vs {second[0]} (overlap: {shared})")
    return failures


def main() -> int:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    failures = run()
    if failures:
        print("Skill routing: FAIL")
        for f in failures:
            print("ERROR:", f)
        return 1
    print(f"Skill routing: PASS ({len(data['cases'])} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
