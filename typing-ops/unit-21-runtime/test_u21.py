#!/usr/bin/env python3
import copy, csv, hashlib, importlib.util, json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
U21 = ROOT / "u21.py"
DEMO = BASE / "unit-21-samples" / "U21-003-004-demo" / "C-DEMO-001"
SAMPLE = BASE / "unit-21-samples" / "U21-002-freeze-hash"
Fspec = importlib.util.spec_from_file_location("freeze", SAMPLE / "recompute_freeze_hash.py")
F = importlib.util.module_from_spec(Fspec); Fspec.loader.exec_module(F)
RESULTS = []

def rec(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))

def run(args):
    return subprocess.run([sys.executable, str(U21)] + args, capture_output=True, text=True)

def run_sh(args):
    return subprocess.run(args, capture_output=True, text=True)

def load_json(p): return json.loads(Path(p).read_text(encoding="utf-8"))

def write_json(p, o): Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def fresh_case(tmp):
    d = Path(tmp) / "case"; shutil.copytree(DEMO, d, ignore=shutil.ignore_patterns("generated", "__pycache__")); return d

def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1/2 sample v1.1 + legacy + node
        r = run_sh([sys.executable, str(SAMPLE / "recompute_freeze_hash.py"), "--tests"])
        rec("U21-002 v1.1 sample 46/46 + legacy", r.returncode == 0 and "passed: 46/46" in r.stdout and "legacy v1.0 vector still passes" in r.stdout, r.stdout.splitlines()[-1] if r.stdout else r.stderr[:80])
        r = run_sh(["node", str(SAMPLE / "independent_recompute.mjs")])
        rec("Node independent recompute matches canonical", r.returncode == 0 and "match true canonical_json_match true" in r.stdout, r.stdout.strip()[-80:])
        r = run_sh([sys.executable, str(SAMPLE / "legacy-v1.0" / "recompute_freeze_hash.py"), "--tests"])
        rec("Legacy v1.0 44/44 old hash", r.returncode == 0 and "passed: 44/44" in r.stdout and "d10666f2" in r.stdout, r.stdout.splitlines()[-1] if r.stdout else r.stderr[:80])
        # 3 precheck
        r = run(["precheck", str(DEMO / "freeze-packet.json"), "--r1", str(DEMO / "r1-snapshot.txt")])
        rec("S0 precheck PASS", r.returncode == 0 and "S0_OK" in r.stdout, r.stdout.strip())
        p = load_json(DEMO / "freeze-packet.json")
        # 4 no trigger
        d = fresh_case(tmp / "notrig"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Trigger"]["Conditions"][0]["Met"] = False; write_json(pp, q)
        r = run(["precheck", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("S0 no trigger -> NO_QUESTION", r.returncode == 10 and "NO_QUESTION" in r.stdout, r.stdout.strip())
        # 5 gate fail
        d = fresh_case(tmp / "gate"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Trigger"]["Gate-Status"] = "FAIL"; write_json(pp, q)
        r = run(["precheck", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("S0 gate fail -> NO_QUESTION", r.returncode == 10 and "NO_QUESTION" in r.stdout, r.stdout.strip())
        # 6 missing need target
        d = fresh_case(tmp / "need"); pp = d / "freeze-packet.json"; q = load_json(pp); del q["Need-IDs"][0]["Target-Attribute"]; write_json(pp, q)
        r = run(["validate", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("Need missing Target-Attribute blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 7 candidate prediction equal
        d = fresh_case(tmp / "pred"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Candidates"][0]["Prediction-B"] = q["Candidates"][0]["Prediction-A"]; write_json(pp, q)
        r = run(["validate", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("Candidate A=B prediction blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 8 all candidates hard-rejected -> NO_QUESTION via select
        d = fresh_case(tmp / "rejectall"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Hard-Rejects"] = [{"Question-ID": x["Question-ID"], "Q-Version": x["Q-Version"], "Reason": "no_discrimination", "Note": "all rejected"} for x in q["Candidates"]]; q["Selected-Questions"] = []; write_json(pp, q)
        r = run(["select", str(pp)]); rec("All candidates hard-rejected -> NO_QUESTION", r.returncode == 0 and "NO_QUESTION" in r.stdout, r.stdout.strip())
        # 9 hash mismatch
        d = fresh_case(tmp / "hash"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Stop-Rule"] += " changed"; write_json(pp, q)
        r = run(["validate", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("Changed field with old hash blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 10 rejected re-selected
        d = fresh_case(tmp / "reselect"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Selected-Questions"].append({"Question-ID": "Q-CAND-03", "Q-Version": "1"}); write_json(pp, q)
        r = run(["validate", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("Hard-rejected re-selected blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 11 non-blind disclosure missing
        d = fresh_case(tmp / "nb"); pp = d / "freeze-packet.json"; q = load_json(pp); q["Non-blind"]["Disclosure"] = ""; write_json(pp, q)
        r = run(["validate", str(pp), "--r1", str(d / "r1-snapshot.txt")]); rec("Non-blind disclosure missing blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 11b semantic review must be independent PASS
        sr = load_json(DEMO / "semantic-review.json"); sr["Disposition"] = "REVISE"
        srp = tmp / "semantic-revise.json"; write_json(srp, sr)
        d0 = fresh_case(tmp / "semfail"); od0 = d0 / "gen"; run(["render", str(d0 / "freeze-packet.json"), "--r1", str(d0 / "r1-snapshot.txt"), "--outdir", str(od0)])
        r = run(["issue", str(d0 / "freeze-packet.json"), "--r1", str(d0 / "r1-snapshot.txt"), "--semantic-review", str(srp), "--outdir", str(od0), "--issued-at", "2026-12-29T03:45:00Z"])
        rec("Semantic REVISE blocks issue", r.returncode == 1 and "semantic review invalid" in r.stdout, r.stdout.strip()[:80])
        # 12 options order -> different hash, both valid
        q = copy.deepcopy(p); q["Candidates"][2]["Response-Form"] = "single_choice"; q["Candidates"][2]["Options"] = [{"Option-ID":"A","Text":"alpha"},{"Option-ID":"B","Text":"beta"}]; q["Candidates"][2]["Allowed-Responses"].append("single_option")
        q1 = copy.deepcopy(q); q2 = copy.deepcopy(q); q2["Candidates"][2]["Options"].reverse()
        ok = F.freeze_hash(q1) != F.freeze_hash(q2) and F.validate_packet(q1, (DEMO / "r1-snapshot.txt").read_bytes()) == [] and F.validate_packet(q2, (DEMO / "r1-snapshot.txt").read_bytes()) == []
        rec("Options reorder -> different hash (both valid)", ok)
        # 13 render views
        d = fresh_case(tmp / "render"); od = d / "gen"; r = run(["render", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--outdir", str(od)])
        qhtml = (od / "respondent-questionnaire.md").read_text(encoding="utf-8") if (od / "respondent-questionnaire.md").exists() else ""
        ok = r.returncode == 0 and (od / "response-template.tsv").exists() and not any(x in qhtml for x in ("Prediction-A", "Prediction-B", "Outcome-Map", "Freeze-Hash", "Need-ID"))
        rec("S5 render questionnaire/template; no answer key", ok, r.stdout.strip())
        hdr = (od / "response-template.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t") if (od / "response-template.tsv").exists() else []
        rec("Response template header exact", hdr == ["Response-ID","Question-ID","Event-ID","Observation-type","Answer-status","Target-outcome","Evidence-use","Original-Response-ID","notes"], str(hdr))
        # 14 issue + no overwrite
        r = run(["issue", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--semantic-review", str(DEMO / "semantic-review.json"), "--outdir", str(od), "--issued-at", "2026-12-29T03:45:00Z"])
        iss = load_json(od / "issuance.json") if (od / "issuance.json").exists() else {}
        rec("S6 issue creates ISSUED_PAUSED record", r.returncode == 0 and iss.get("State") == "ISSUED_PAUSED" and iss.get("Freeze-Hash") == p["Freeze-Hash"], r.stdout.strip())
        r2 = run(["issue", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--semantic-review", str(DEMO / "semantic-review.json"), "--outdir", str(od), "--issued-at", "2026-12-29T03:45:00Z"])
        rec("S6 refuses overwrite issuance", r2.returncode == 1, r2.stdout.strip())
        # 15-17 responses statuses
        for fn, expect in [("responses-all-statuses.tsv", "R2_CLOSED"), ("responses-unresolved.tsv", "R2_UNRESOLVED"), ("responses-invalid.tsv", "R2_INVALID")]:
            od2 = d / ("out-" + fn)
            r = run(["respond", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--issuance", str(od / "issuance.json"), "--responses", str(DEMO / fn), "--outdir", str(od2)])
            cl = load_json(od2 / "closure.json") if (od2 / "closure.json").exists() else {}
            rec("S7 " + fn + " -> " + expect, r.returncode == 0 and cl.get("Status") == expect, str(cl.get("Status")))
        cl = load_json(d / "out-responses-all-statuses.tsv" / "closure.json")
        rec("All-statuses counts: A=1,B=0,usable=3,dup=1", cl.get("A-Support-Count") == 1 and cl.get("B-Support-Count") == 0 and cl.get("Usable-Count") == 3 and cl.get("Same-Event-Duplicates-Not-Counted") == 1, str(cl))
        # 17b NO_EXPERIENCE only -> R2_UNRESOLVED (not invalid)
        od_noexp = d / "out-noexp"
        r = run(["respond", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--issuance", str(od / "issuance.json"), "--responses", str(DEMO / "responses-noexperience.tsv"), "--outdir", str(od_noexp)])
        cln = load_json(od_noexp / "closure.json") if (od_noexp / "closure.json").exists() else {}
        rec("All NO_EXPERIENCE -> R2_UNRESOLVED", r.returncode == 0 and cln.get("Status") == "R2_UNRESOLVED" and cln.get("Case-Lifecycle-State") == "UNRESOLVED", str(cln.get("Status")))
        # 17c zero responses wait vs expiry
        empty = tmp / "empty.tsv"; empty.write_text("\t".join(["Response-ID","Question-ID","Event-ID","Observation-type","Answer-status","Target-outcome","Evidence-use","Original-Response-ID","notes"]) + "\n", encoding="utf-8")
        od_wait = d / "out-wait"
        r = run(["respond", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--issuance", str(od / "issuance.json"), "--responses", str(empty), "--outdir", str(od_wait)])
        clw = load_json(od_wait / "closure.json") if (od_wait / "closure.json").exists() else {}
        rec("S6 waiting can resume: empty not expired -> ISSUED_PAUSED/WAITING_ANSWER", r.returncode == 0 and clw.get("Invocation-Exit") == "ISSUED_PAUSED" and clw.get("Case-Lifecycle-State") == "WAITING_ANSWER", str(clw.get("Status")))
        od_exp = d / "out-expired"
        r = run(["respond", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--issuance", str(od / "issuance.json"), "--responses", str(empty), "--outdir", str(od_exp), "--expired"])
        cle = load_json(od_exp / "closure.json") if (od_exp / "closure.json").exists() else {}
        rec("S7 expired with no responses -> R2_UNRESOLVED", r.returncode == 0 and cle.get("Status") == "R2_UNRESOLVED", str(cle.get("Status")))
        # 17d per-Need closure: Need1 A-support + Need2 NO_EXPERIENCE -> not R2_CLOSED
        q2 = copy.deepcopy(p)
        n2 = copy.deepcopy(q2["Need-IDs"][0]); n2["Need-ID"] = "N-C-DEMO-001-R2-02"; n2["Single-Candidate-Reason"] = "fictional one-candidate two-need test"
        q2["Need-IDs"].append(n2)
        q3 = copy.deepcopy(q2["Candidates"][0]); q3["Question-ID"] = "Q-R2-03"; q3["Q-Version"] = "1"; q3["Need-ID"] = "N-C-DEMO-001-R2-02"; q3["Stem"] = "Fictional second Need question: what happened next?"
        q2["Candidates"].append(q3)
        q2["Selected-Questions"].append({"Question-ID": "Q-R2-03", "Q-Version": "1"})
        q2["Outcome-Map"]["Q-R2-03"] = copy.deepcopy(q2["Outcome-Map"]["Q-R2-01"])
        q2["Evidence-Type"]["Q-R2-03"] = "self_evaluation"
        q2["Freeze-Hash"] = "sha256:" + "0"*64
        h2 = F.freeze_hash(q2); q2["Freeze-Hash"] = h2
        d2n = fresh_case(tmp / "twoneed"); pp2 = d2n / "freeze-packet.json"; write_json(pp2, q2)
        sr2 = load_json(DEMO / "semantic-review.json"); sr2["Reviewed-Freeze-Hash"] = h2; sr2["Review-ID"] = "SR-C-DEMO-001-R2-02"; write_json(d2n / "semantic-review.json", sr2)
        od2n = d2n / "gen"
        r = run(["render", str(pp2), "--r1", str(d2n / "r1-snapshot.txt"), "--outdir", str(od2n)])
        r = run(["issue", str(pp2), "--r1", str(d2n / "r1-snapshot.txt"), "--semantic-review", str(d2n / "semantic-review.json"), "--outdir", str(od2n), "--issued-at", "2026-12-29T03:45:00Z"])
        rp = tmp / "two-need.tsv"
        with open(rp, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t"); w.writerow(["Response-ID","Question-ID","Event-ID","Observation-type","Answer-status","Target-outcome","Evidence-use","Original-Response-ID","notes"])
            w.writerow(["R-01","Q-R2-01","EV-001","real_past_event","ANSWERED_VALID","A-Support","supporting","","need1 A"])
            w.writerow(["R-02","Q-R2-03","N/A","no_experience","NO_EXPERIENCE","No-Experience","none","","need2 no exp"])
        od2n2 = d2n / "out2"
        r = run(["respond", str(pp2), "--r1", str(d2n / "r1-snapshot.txt"), "--issuance", str(od2n / "issuance.json"), "--responses", str(rp), "--outdir", str(od2n2)])
        cl2 = load_json(od2n2 / "closure.json") if (od2n2 / "closure.json").exists() else {}
        nres = {x["Need-ID"]: x["Status"] for x in cl2.get("Need-Results", [])}
        rec("One Need A-support + another Need NO_EXPERIENCE -> R2_UNRESOLVED (not closed)", r.returncode == 0 and cl2.get("Status") == "R2_UNRESOLVED" and nres.get("N-C-DEMO-001-R2-01") == "RESOLVED_A" and nres.get("N-C-DEMO-001-R2-02") == "UNRESOLVED", str(cl2.get("Status")) + " " + str(nres))
        # 17e respondent view tamper blocks issue/respond
        dvt = fresh_case(tmp / "viewtamper"); odvt = dvt / "gen"
        run(["render", str(dvt / "freeze-packet.json"), "--r1", str(dvt / "r1-snapshot.txt"), "--outdir", str(odvt)])
        vp = odvt / "respondent-questionnaire.md"; vp.write_text(vp.read_text(encoding="utf-8") + "\nTAMPERED\n", encoding="utf-8")
        r = run(["issue", str(dvt / "freeze-packet.json"), "--r1", str(dvt / "r1-snapshot.txt"), "--semantic-review", str(DEMO / "semantic-review.json"), "--outdir", str(odvt), "--issued-at", "2026-12-29T03:45:00Z"])
        rec("Tampered respondent view blocks issue", r.returncode == 1 and "Respondent view" in r.stdout, r.stdout.strip()[:80])
        # 17f retrieve priority
        idx_match = DEMO / "qbank-index-match.json"; idx_demo = DEMO / "qbank-index-demo.json"
        outr1 = tmp / "retr1.json"
        r = run(["retrieve", str(DEMO / "freeze-packet.json"), "--qbank-index", str(idx_match), "--generated", str(DEMO / "freeze-packet.json"), "--out", str(outr1)])
        lr1 = load_json(outr1) if outr1.exists() else {}
        rec("Retrieve prefers qualified existing qbank question", r.returncode == 0 and lr1.get("Need-Results", [{}])[0].get("Decision") == "USE_EXISTING" and lr1["Need-Results"][0]["Matched-Existing"][0]["Source"] == "qbank", str(lr1.get("Need-Results", [{}])[0].get("Decision")))
        outr2 = tmp / "retr2.json"
        r = run(["retrieve", str(DEMO / "freeze-packet.json"), "--qbank-index", str(idx_demo), "--generated", str(DEMO / "freeze-packet.json"), "--out", str(outr2)])
        lr2 = load_json(outr2) if outr2.exists() else {}
        rec("No qualified existing -> GENERATE_NEW", r.returncode == 0 and lr2.get("Need-Results", [{}])[0].get("Decision") == "GENERATE_NEW", str(lr2.get("Need-Results", [{}])[0].get("Decision")))
        outr3 = tmp / "retr3.json"
        r = run(["retrieve", str(DEMO / "freeze-packet.json"), "--qbank-index", str(idx_demo), "--out", str(outr3)])
        lr3 = load_json(outr3) if outr3.exists() else {}
        rec("No qualified existing + no generated -> NO_QUALIFIED_QUESTION", r.returncode == 3 and lr3.get("Need-Results", [{}])[0].get("Decision") == "NO_QUALIFIED_QUESTION", str(lr3.get("Need-Results", [{}])[0].get("Decision")))
        # 17g response --view mismatch blocked
        dview = fresh_case(tmp / "viewresp"); run(["render", str(dview / "freeze-packet.json"), "--r1", str(dview / "r1-snapshot.txt"), "--outdir", str(dview / "gen")]); run(["issue", str(dview / "freeze-packet.json"), "--r1", str(dview / "r1-snapshot.txt"), "--semantic-review", str(DEMO / "semantic-review.json"), "--outdir", str(dview / "gen"), "--issued-at", "2026-12-29T03:45:00Z"])
        vbad = tmp / "badview.md"; vbad.write_text("not the issued questionnaire", encoding="utf-8")
        r = run(["respond", str(dview / "freeze-packet.json"), "--r1", str(dview / "r1-snapshot.txt"), "--issuance", str(dview / "gen" / "issuance.json"), "--responses", str(DEMO / "responses-all-statuses.tsv"), "--outdir", str(dview / "out"), "--view", str(vbad)])
        rec("Respondent view hash mismatch blocks S7", r.returncode == 1 and "Respondent view hash" in r.stdout, r.stdout.strip()[:80])
        # 18 negative response combos
        for name, mut in [
            ("NO_EXPERIENCE cannot support A", lambda rows: rows[4].__setitem__("Target-outcome", "A-Support")),
            ("REFUSED cannot be B support", lambda rows: rows[3].__setitem__("Target-outcome", "B-Support")),
            ("DUPLICATE requires original", lambda rows: rows[7].__setitem__("Original-Response-ID", "RSP-NOPE")),
        ]:
            rows = list(csv.DictReader(open(DEMO / "responses-all-statuses.tsv", encoding="utf-8"), delimiter="\t")); mut(rows)
            fp = tmp / ("badresp-%d.tsv" % len(RESULTS)); fp.parent.mkdir(exist_ok=True)
            with open(fp, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t"); w.writeheader(); w.writerows(rows)
            od3 = tmp / ("badrespout-%d" % len(RESULTS)); r = run(["respond", str(d / "freeze-packet.json"), "--r1", str(d / "r1-snapshot.txt"), "--issuance", str(od / "issuance.json"), "--responses", str(fp), "--outdir", str(od3)])
            rec(name + " blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
        # 19 R1/freeze unchanged in verify-case
        d2 = fresh_case(tmp / "verify"); before = {f: hashlib.sha256((d2 / f).read_bytes()).hexdigest() for f in ("freeze-packet.json", "r1-snapshot.txt")}
        r = run(["verify-case", str(d2)]); after = {f: hashlib.sha256((d2 / f).read_bytes()).hexdigest() for f in ("freeze-packet.json", "r1-snapshot.txt")}
        vr = load_json(d2 / "generated" / "verify-report.json") if (d2 / "generated" / "verify-report.json").exists() else {}
        rec("verify-case S0-S7 PASS + R1/freeze unchanged", r.returncode == 0 and before == after and vr.get("R1-And-Freeze-Unchanged") is True and vr.get("S7") == "R2_CLOSED", r.stdout.strip())
        # 20 packet changed after issuance
        d3 = fresh_case(tmp / "changed"); od4 = d3 / "gen"; run(["render", str(d3 / "freeze-packet.json"), "--r1", str(d3 / "r1-snapshot.txt"), "--outdir", str(od4)]); run(["issue", str(d3 / "freeze-packet.json"), "--r1", str(d3 / "r1-snapshot.txt"), "--semantic-review", str(DEMO / "semantic-review.json"), "--outdir", str(od4), "--issued-at", "2026-12-29T03:45:00Z"])
        q = load_json(d3 / "freeze-packet.json"); q["Stop-Rule"] += " tampered"; write_json(d3 / "freeze-packet.json", q)
        r = run(["respond", str(d3 / "freeze-packet.json"), "--r1", str(d3 / "r1-snapshot.txt"), "--issuance", str(od4 / "issuance.json"), "--responses", str(DEMO / "responses-all-statuses.tsv"), "--outdir", str(d3 / "out")])
        rec("Packet changed after issuance blocked", r.returncode == 1, r.stdout.splitlines()[0] if r.stdout else "")
    print("U21-003/004 RUNTIME TEST REPORT")
    for n, ok, d in RESULTS:
        print(("PASS " if ok else "FAIL ") + n + ((" | " + d) if d else ""))
    print("passed: %d/%d" % (sum(1 for _, ok, _ in RESULTS if ok), len(RESULTS)))
    return all(ok for _, ok, _ in RESULTS)

if __name__ == "__main__":
    sys.exit(0 if main() else 1)
