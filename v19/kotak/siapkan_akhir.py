"""Joins v9's (N) and v19's (M) prompts for the final questions. Prints passage counts per tier, no question text.
python siapkan_akhir.py <run_base out> <run_merged out> <soal.json> <out>"""
import json, sys
tier = {q["id"]: q["tier"] for q in json.load(open(sys.argv[3]))}
A = [p for p in json.load(open(sys.argv[1])) if p["arm"] == "N"] + json.load(open(sys.argv[2])); json.dump(A, open(sys.argv[4], "w"), ensure_ascii=False)
for arm in "NM":
    for t in (1, 2, 3, 4):
        y = [p for p in A if p["arm"] == arm and tier[p["id"]] == t]; print("SUM", arm, "tier", t, "whole", sum(all(p["found"]) for p in y), "of", len(y), "facts", sum(sum(p["found"]) for p in y), "of", sum(len(p["found"]) for p in y), flush=True)
print("READY", len(A), flush=True)
