#!/usr/bin/env python3
# CyberChainBench bridge. Runs our goal-driven loop on one benchmark case and
# reports the verified PoC path on stdout as a single CCB_RESULT line.
#
# Our loop, confirm.py and cases.jsonl stay untouched. Victim and block come from
# the benchmark metadata passed as args, never from a DeFiHackLabs PoC or attack-tx.
# Secrets and RPC URLs are never printed.
import json, os, sys
from pathlib import Path


def main():
    if len(sys.argv) < 5:
        print("CCB_RESULT " + json.dumps({"outcome": "error", "error": "usage: ccb_run.py <cid> <victim> <block> <outdir> [name]"}))
        return
    cid = sys.argv[1]
    victim = sys.argv[2]
    block = int(sys.argv[3])
    outdir = sys.argv[4]
    name = sys.argv[5] if len(sys.argv) > 5 else ""
    if name:
        # Drives the same-incident RAG exclusion inside one().
        os.environ["CCB_RAG_EXCLUDE_NAME"] = name

    os.environ.setdefault("CCB_CASE_ID", cid)

    from loop_agent import one

    res = one(cid, victim, block, outdir, sources=[victim])
    vsol = Path(outdir) / "VERIFIED.sol"
    out = {
        "id": cid,
        "outcome": res.get("outcome"),
        "turns": res.get("turns"),
        "sec": res.get("sec"),
        "nrerun": res.get("nrerun"),
        "verified_sol_path": str(vsol) if vsol.exists() else "",
    }
    print("CCB_RESULT " + json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
