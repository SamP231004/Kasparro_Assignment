"""Command line: python -m kvis.cli <command>

  initdb                      create tables (SQLite file or Neon via DATABASE_URL)
  import                      import the pack from PACK_DIR
  analyse [--mode M] [--record] [--dataset ID]
                              run a full analysis (loops over time-budgeted batches)
  output [--analysis ID]      write out/analysis_output.json (scores, coverage, diagnostics, remedies)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .auth import Identity
from .config import ROOT, load_settings
from .db import connect, init_db
from .ingest import import_records, load_pack
from .pipeline import get_analysis, run_batch, start_analysis
from .report_builder import build_report_content

CLI_ACTOR = Identity("cli-analyst", "analyst")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kvis")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("initdb")
    sub.add_parser("import")
    a = sub.add_parser("analyse")
    a.add_argument("--mode", default=None)
    a.add_argument("--dataset", default=None)
    a.add_argument("--record", action="store_true", help="record local/live outputs into replay/")
    a.add_argument("--response-ids", default=None,
                   help="comma-separated subset (e.g. re-record one failed response); the rest are skipped")
    o = sub.add_parser("output")
    o.add_argument("--analysis", default=None)
    o.add_argument("--active-hours", type=float, default=None)
    args = ap.parse_args(argv)
    s = load_settings()

    if args.cmd == "initdb":
        print(f"initialised {init_db(s)} database")
        return 0
    init_db(s)
    with connect(s) as db:
        if args.cmd == "import":
            body, status = import_records(db, s, load_pack(s.pack_dir), CLI_ACTOR.actor, "pack")
            print(json.dumps({k: body[k] for k in ("dataset_id", "reused", "counts")}, indent=1), f"HTTP-equivalent {status}")
            return 0
        if args.cmd == "analyse":
            ds = args.dataset or (db.one("SELECT dataset_id FROM datasets ORDER BY imported_at DESC") or {}).get("dataset_id")
            if not ds:
                print("no dataset; run `python -m kvis.cli import` first", file=sys.stderr)
                return 1
            ids = [x.strip() for x in args.response_ids.split(",") if x.strip()] if args.response_ids else None
            res, _ = start_analysis(db, s, CLI_ACTOR, ds, args.mode, ids, None, record_replay=args.record)
            while res["status"] == "partial":
                print(f"  progress: {res['counts']}")
                res = run_batch(db, s, res["analysis_id"], record_replay=args.record)
            print(json.dumps({k: res[k] for k in ("analysis_id", "status", "execution_mode", "model_id", "counts", "llm")},
                             indent=1))
            return 0
        if args.cmd == "output":
            an = args.analysis or (db.one("SELECT analysis_id FROM analysis_runs WHERE status != 'partial' "
                                         "ORDER BY started_at DESC") or {}).get("analysis_id")
            if not an:
                print("no finished analysis", file=sys.stderr)
                return 1
            content = build_report_content(db, an)
            a = get_analysis(db, an)
            out = {"execution_mode": a["execution_mode"], "model_id": a["model_id"],
                   "model_quality_verified": a["model_quality_verified"], "versions": a["versions"],
                   "coverage": a["counts"], "llm_usage": a["llm"],
                   "scores": {k: content["scores"][k] for k in ("scoring_version", "formula", "weights",
                              "denominator_rule", "by_segment", "by_segment_engine", "by_category", "paired_engine_inclusion",
                              "competitor_mentions_valid_responses")},
                   "diagnostics": content["diagnostics"], "remedies": content["remedies"],
                   "failures": a["failures"], "needs_review": a["needs_review"],
                   "context": content["context"], "caveat": content["meta"]["caveat"],
                   "active_time_hours": args.active_hours}
            path = ROOT / "out" / "analysis_output.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"wrote {path}")
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
