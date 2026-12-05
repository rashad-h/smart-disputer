"""CLI: python -m disputer run --pack data/pack --client hughes --notice mock/hughes/dispute_notice_DP-2026-0412.json [--extra DIR ...]"""
import argparse, json, sys
from pathlib import Path
from .agent import Case


def main(argv=None):
    ap = argparse.ArgumentParser(prog="disputer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build a case and write case.json")
    r.add_argument("--pack", default="data/pack"); r.add_argument("--client", required=True)
    r.add_argument("--notice", required=True); r.add_argument("--extra", nargs="*", default=[])
    r.add_argument("--answers", default=None); r.add_argument("--out", default="out/case.json")
    a = ap.parse_args(argv)
    answers = json.loads(Path(a.answers).read_text()) if a.answers and Path(a.answers).exists() else {}
    case = Case(a.pack, a.client, a.notice, [Path(e) for e in a.extra], answers).run()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(case, indent=2, ensure_ascii=False))
    c = case["coverage"]
    print(f"{case['case_id']}: {c['found']} of {c['total']} | {case['recommendation']['action']} | risks {len(case['risks'])} | flags {len(case['flags'])} | wrote {a.out}")
    for q in case["open_questions"]:
        if not q["answer"]:
            print("  ASK:", q["text"])


if __name__ == "__main__":
    main()
