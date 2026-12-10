#!/usr/bin/env python3
"""Offline A/B through the complete signed webhook and exclusive Qwen worker.

Both arms use fresh synthetic contacts, the same immutable fixture, local Qwen
and identical validators. No real Meta sends, production DB, training or promotion.
"""
import argparse
import hashlib
import json
from pathlib import Path
from evaluate_galancito_conversations import ROOT, DATA, run, load_cases

def compare_reports(base, candidate):
    def checks(report):
        return {(row["id"], idx, key): bool(value)
                for row in report["results"]
                for idx, turn in enumerate(row["turns"])
                for key, value in turn["checks"].items()}
    a, b = checks(base), checks(candidate)
    same_checks = bool(a) and a.keys() == b.keys()
    missing_candidate = sorted(set(a) - set(b))
    missing_baseline = sorted(set(b) - set(a))
    losses = [list(key) for key in a if a[key] and not b.get(key, False)]
    wins = [list(key) for key in a if not a[key] and b.get(key, False)]
    return {"checks":len(a), "same_checks":same_checks, "missing_candidate_checks":missing_candidate,
            "missing_baseline_checks":missing_baseline, "improvements": wins, "regressions": losses,
            "baseline_passed":base["passed"], "candidate_passed":candidate["passed"],
            "technical_gate": bool(same_checks and base["real_model_verified"] and candidate["real_model_verified"]
                and base["qwen_only_gate"] and candidate["qwen_only_gate"]
                and candidate["passed"] == candidate["conversations"] and not losses),
            "promotion_authorized":False,
            "reason":"Requiere muestra independiente suficiente, revisión humana y prueba VPS; no demuestra mejora de pesos."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--criterion",choices=["context","profile","understanding","naturalness","safety","helpfulness"],default="context")
    parser.add_argument("--variant",choices=["focused","alternative"],default="focused")
    args=parser.parse_args()
    import sys
    sys.path.insert(0,str(ROOT/"apps/backend"))
    from app.ai_defect_learning import candidate_policy
    dataset=DATA/"galancito_hyper_coaching_holdout.jsonl"
    policy=candidate_policy("messenger",args.criterion,args.variant)
    common=dict(real_local=True,contextual=True,loopback=True,fresh_local=True,qwen_only=True)
    base=run(dataset,ROOT,coaching_trial="",**common)
    candidate=run(dataset,ROOT,coaching_trial=policy,**common)
    report={**compare_reports(base,candidate),"criterion":args.criterion,"variant":args.variant,
            "dataset_sha256":hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "policy_sha256":hashlib.sha256(policy.encode()).hexdigest(),
            "conversations":len(load_cases(dataset)),"baseline":base,"candidate":candidate}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("baseline","candidate")},ensure_ascii=False))
    return 0 if report["technical_gate"] else 1

if __name__=="__main__":
    raise SystemExit(main())
