import pickle, sys, time, json, copy
sys.path.insert(0, "/home/s-md-naqeeb/Desktop/PRISM/src"); sys.path.insert(0, "/home/s-md-naqeeb/Desktop/Nexus-main")
import torch
torch.set_num_threads(4)
from prism.scoring import PrismScorer
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator, PRISM_PHONETIC_CANDIDATES
rows = pickle.load(open(sys.argv[1], "rb"))
fp = PrismScorer("/home/s-md-naqeeb/Desktop/PRISM/artifacts/prism-s-v1/best.pt", "/home/s-md-naqeeb/Desktop/PRISM/artifacts/tokenizer_v2/prism_kn16k.model")
q = copy.copy(fp); q.model = torch.ao.quantization.quantize_dynamic(copy.deepcopy(fp.model), {torch.nn.Linear}, dtype=torch.qint8)
coord = TriBranchCoordinator.__new__(TriBranchCoordinator)
jobs = []
for r in rows:
    ev = r["evaluation"]
    pool = TriBranchCoordinator.candidate_pool(coord, ev, PRISM_PHONETIC_CANDIDATES)
    jobs.append((pool, ev.left_context, ev.right_context))
res = {}
for name, s in (("fp32", fp), ("int8_dynamic", q)):
    s.score_candidates(left_context=jobs[0][1], right_context=jobs[0][2], candidates=jobs[0][0], pll_variant="word_l2r", normalization="sum")
    t = time.perf_counter(); out = []
    for pool, l, rr in jobs:
        out.append([x["candidate"] for x in s.score_candidates(left_context=l, right_context=rr, candidates=pool, pll_variant="word_l2r", normalization="sum")])
    res[name] = (time.perf_counter() - t, out)
a, b = res["fp32"][1], res["int8_dynamic"][1]
print(json.dumps({"examples": len(jobs), "fp32_seconds": round(res["fp32"][0], 1), "int8_seconds": round(res["int8_dynamic"][0], 1),
  "speedup": round(res["fp32"][0] / res["int8_dynamic"][0], 2), "prism_top1_agreement": sum(x[0] == y[0] for x, y in zip(a, b)),
  "full_ranking_identical": sum(x == y for x, y in zip(a, b))}))
