#!/usr/bin/env python3
# Standalone CyberChainBench profit gate.
#
# Runs one candidate exploit .sol through CCB's own evaluate_exploit and prints a
# single JSON verdict line (CCB_GATE {...}). The loop uses this as its terminal
# acceptance and per-turn feedback when CCB_VERIFY=1, so the agent's success
# criterion equals CCB's profit oracle (real attacker profit over the full
# attack, scored the same way as the leaderboard). CCB stays untouched: this only
# reads its cases and calls its public evaluator.
import os
import sys
import json
import tempfile
from pathlib import Path


def main():
    case_id = sys.argv[1]
    sol_path = sys.argv[2]
    ccb_root = Path(os.environ.get("CCB_ROOT", ".")).resolve()
    attacker = os.environ.get("CCB_ATTACKER", "").strip()

    from benchmark.tasks.exploit.case import ExploitCase
    from eval.tasks.exploit.evaluator import evaluate_exploit
    from agents.task_agent.base import AgentResponse, TaskType

    data = json.loads((ccb_root / "data" / "benchmark" / "cases" / f"{case_id}.json").read_text())
    case = ExploitCase.from_json(data)
    sol = Path(sol_path).read_text()
    resp = AgentResponse(task_type=TaskType.EXPLOIT, raw_response="", exploit_code=sol)

    trace_tail = ""
    with tempfile.TemporaryDirectory() as td:
        art = Path(td)
        score = evaluate_exploit(case, resp, ccb_root, artifact_dir=art, attacker_address=attacker)
        fo = art / "forge_output.txt"
        if fo.exists():
            txt = fo.read_text(errors="replace")
            trace_tail = txt[-7000:]

    out = {
        "compiles": bool(score.compiles),
        "runs": bool(score.runs),
        "succeeds": bool(score.succeeds),
        "profit_verified": bool(score.profit_verified),
        "score": float(score.score),
        "profit_usd": score.observed_profit_usd,
        "attacker": score.attacker_address,
        "flows": dict(score.attacker_token_flows),
        "compile_error": (score.compile_error or "")[-1500:],
        "trace_tail": trace_tail,
    }
    print("CCB_GATE " + json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
