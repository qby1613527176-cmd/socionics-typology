#!/usr/bin/env python3
"""U21 21.6 adaptive-questionnaire runtime (v1.0; doc v7.17.6).

Commands: precheck, validate, render, issue, respond, verify-case.
Deterministic checks only; semantic review must be signed separately (21.6.8.3).
"""
import argparse, csv, hashlib, importlib.util, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT.parent / "unit-21-samples" / "U21-002-freeze-hash" / "recompute_freeze_hash.py"
spec = importlib.util.spec_from_file_location("freeze", SAMPLE)
F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)

RC = ["Response-ID", "Question-ID", "Event-ID", "Observation-type", "Answer-status", "Target-outcome", "Evidence-use", "Original-Response-ID", "notes"]
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
EV = re.compile(r"^EV-[A-Za-z0-9._-]+$")
STAT = ["ANSWERED_VALID", "PARTIAL", "REFUSED", "NO_EXPERIENCE", "AMBIGUOUS", "DUPLICATE", "INVALID", "NO_RESPONSE"]
OUT = ["A-Support", "B-Support", "Mixed", "Other", "No-Experience", "Unable"]
OBS = ["real_past_event", "current_observable_behavior", "hypothetical", "self_evaluation", "no_experience", "not_applicable"]
USE = ["supporting", "non_supporting", "partial_only", "duplicate_not_counted", "none"]
STATE = {"R2_CLOSED", "R2_UNRESOLVED", "R2_INVALID"}
SEM_CRITERIA = ["AB-predictions-distinguishable", "question-neutrality", "bridge-adequacy", "response-supports-target", "independence-contamination", "disclosure-and-derived-view"]


def validate_semantic_review(packet, sr, sr_bytes=None):
    errs = []
    req = ["Semantic-Review-Schema-Version", "Review-ID", "Case-Local-ID", "Round", "Reviewed-Freeze-Hash", "Reviewer-ID", "Independent", "Disposition", "Signed-At", "Checks"]
    for k in req:
        if k not in sr: errs.append("semantic review missing " + k)
    if errs: return errs
    if sr["Semantic-Review-Schema-Version"] != "1.0": errs.append("bad Semantic-Review-Schema-Version")
    if sr["Case-Local-ID"] != packet["Case-Local-ID"] or sr["Round"] != packet["Round"]: errs.append("semantic review case/round mismatch")
    if sr["Reviewed-Freeze-Hash"] != packet.get("Freeze-Hash"): errs.append("semantic review Freeze-Hash mismatch")
    if sr["Independent"] is not True: errs.append("semantic reviewer must be independent (Independent=true)")
    if sr["Disposition"] != "PASS": errs.append("semantic review Disposition must be PASS")
    if not sr["Review-ID"] or not sr["Reviewer-ID"]: errs.append("semantic Review-ID/Reviewer-ID required")
    if not utc(sr["Signed-At"]): errs.append("semantic Signed-At must be UTC")
    elif utc(packet.get("Frozen-At")) and sr["Signed-At"] < packet["Frozen-At"]: errs.append("semantic Signed-At before Freeze-At")
    checks = sr.get("Checks")
    if not isinstance(checks, list): errs.append("semantic Checks must be array")
    else:
        seen = {}
        for c in checks:
            if not isinstance(c, dict) or not c.get("Check") or c.get("Result") not in ("PASS", "REVISE", "FAIL", "NEEDS-ADJUDICATION"):
                errs.append("bad semantic Check item"); continue
            seen[c["Check"]] = c.get("Result")
        for k in SEM_CRITERIA:
            if seen.get(k) != "PASS": errs.append("semantic check missing/not PASS: " + k)
    if sr_bytes is not None and sr.get("Semantic-Review-SHA256") not in (None, "sha256:" + hashlib.sha256(sr_bytes).hexdigest()):
        errs.append("semantic review SHA256 mismatch")
    return errs



def utc(s):
    if not isinstance(s, str) or not UTC.match(s):
        return False
    try:
        datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ"); return True
    except ValueError:
        return False


def rd_json(path):
    return F.load_strict(Path(path).read_text(encoding="utf-8"))


def check(packet, r1=None):
    errs = F.validate_packet(packet, r1)
    if not errs:
        got, ok = F.check_hash(packet)
        if not ok:
            errs.append("Freeze-Hash does not match current canonical payload (got %s)" % got)
    return errs


def render_questionnaire(packet):
    """Derived respondent view (no answer key/predictions/outcome/Need-ID)."""
    qmap = {q["Question-ID"]: q for q in packet["Candidates"]}
    label = {"free_text": "自由叙述", "single_option": "选一项", "multi_option": "可多选", "both": "两者都有", "neither": "都不是", "other": "其他", "no_experience": "没遇到过", "unable": "无法判断"}
    lines = ["【补充问卷 · R2】",
             "案例编号：%s｜本轮：%s｜作答截止：%s" % (packet["Case-Local-ID"], packet["Round"], packet["Response-Window"]["End"]),
             "说明：本问卷由第一轮判读中的具体未决点生成，用于补充可观察信息；不是独立验证，不是心理测验，没有“正确类型”。不要求选边；可答“两者都有／都不是／没遇到过／无法判断”。回答仅用于本案例。",
             ""]
    if packet["Non-blind"]["Disclosure"]:
        lines.append("披露：" + packet["Non-blind"]["Disclosure"])
        lines.append("")
    for i, s in enumerate(packet["Selected-Questions"], 1):
        q = qmap[s["Question-ID"]]
        lines.append("%d. [%s] %s" % (i, q["Question-ID"], q["Stem"]))
        if q.get("Options"):
            for o in q["Options"]:
                lines.append("   - %s. %s" % (o["Option-ID"], o["Text"]))
        labels = "、".join(label.get(t, t) for t in q["Allowed-Responses"])
        lines.append("   作答方式：%s；可答：%s" % (q["Response-Form"], labels))
        lines.append("")
    lines.append("结束语：请在 %s 前回复；无须猜测“想被看出什么类型”；不愿答或确实没有经历的题可标注跳过。" % packet["Response-Window"]["End"])
    return "\n".join(lines) + "\n"


def blank_template():
    return "\t".join(RC) + "\n"


def response_template_tsv(packet):
    # template only; one blank row per selected question, no answers
    rows = []
    for i, s in enumerate(packet["Selected-Questions"], 1):
        rows.append({"Response-ID": "RSP-%03d" % i, "Question-ID": s["Question-ID"], "Event-ID": "", "Observation-type": "", "Answer-status": "", "Target-outcome": "", "Evidence-use": "", "Original-Response-ID": "", "notes": ""})
    return rows


def read_responses(path):
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f, delimiter="\t")
        if r.fieldnames != RC:
            return None, ["response TSV header must be: " + "\t".join(RC)]
        return list(r), []


def validate_responses(packet, rows):
    errs = []
    qids = {s["Question-ID"] for s in packet["Selected-Questions"]}
    ev = packet["Evidence-Type"]; om = packet["Outcome-Map"]
    by_id = {}
    for i, r in enumerate(rows, 2):
        rid = r.get("Response-ID", "")
        tag = "row %d (%s)" % (i, rid or "?")
        for c in RC:
            if c not in r:
                errs.append(tag + " missing column " + c)
        if not rid:
            errs.append(tag + " empty Response-ID")
        elif rid in by_id:
            errs.append(tag + " duplicate Response-ID")
        else:
            by_id[rid] = r
    for rid, r in by_id.items():
        tag = "response %s" % rid
        qid = r.get("Question-ID", ""); st = r.get("Answer-status", ""); out = r.get("Target-outcome", "")
        obs = r.get("Observation-type", ""); use = r.get("Evidence-use", ""); evid = r.get("Event-ID", ""); orig = r.get("Original-Response-ID", "").strip()
        if qid not in qids:
            errs.append(tag + " Question-ID not in frozen Selected-Questions"); continue
        if st not in STAT: errs.append(tag + " bad Answer-status")
        if out not in OUT: errs.append(tag + " bad Target-outcome")
        if obs not in OBS: errs.append(tag + " bad Observation-type")
        if use not in USE: errs.append(tag + " bad Evidence-use")
        frozen_obs = ev.get(qid)
        def evrule(obs):
            if obs in ("real_past_event", "current_observable_behavior"):
                if not EV.match(evid): errs.append(tag + " Event-ID must be EV-* for " + obs)
            elif obs in ("hypothetical", "self_evaluation", "no_experience", "not_applicable"):
                if evid != "N/A": errs.append(tag + " Event-ID must be N/A for " + obs)
            else:
                errs.append(tag + " bad Observation-type")
        if st == "ANSWERED_VALID":
            if out not in ("A-Support", "B-Support", "Mixed", "Other"): errs.append(tag + " ANSWERED_VALID outcome invalid")
            if obs != frozen_obs: errs.append(tag + " Observation-type must equal frozen Evidence-Type")
            want = "supporting" if out in ("A-Support", "B-Support") else "non_supporting"
            if use != want: errs.append(tag + " Evidence-use must be " + want)
            if orig: errs.append(tag + " Original-Response-ID must be blank")
            evrule(obs)
        elif st == "PARTIAL":
            if out not in ("A-Support", "B-Support", "Mixed", "Other"): errs.append(tag + " PARTIAL outcome invalid")
            if obs != frozen_obs: errs.append(tag + " Observation-type must equal frozen Evidence-Type")
            if use != "partial_only": errs.append(tag + " PARTIAL Evidence-use must be partial_only")
            if orig: errs.append(tag + " Original-Response-ID must be blank")
            evrule(obs)
        elif st == "AMBIGUOUS":
            if out not in ("Mixed", "Unable"): errs.append(tag + " AMBIGUOUS outcome must be Mixed/Unable")
            if obs not in (frozen_obs, "not_applicable"): errs.append(tag + " AMBIGUOUS Observation-type invalid")
            if use != "non_supporting": errs.append(tag + " AMBIGUOUS Evidence-use must be non_supporting")
            if orig: errs.append(tag + " Original-Response-ID must be blank")
            evrule(obs if obs == "not_applicable" else obs)
        elif st in ("REFUSED", "NO_RESPONSE", "INVALID"):
            if out != "Unable": errs.append(tag + " " + st + " outcome must be Unable")
            if obs != "not_applicable": errs.append(tag + " " + st + " Observation-type must be not_applicable")
            if evid != "N/A": errs.append(tag + " " + st + " Event-ID must be N/A")
            if use != "none": errs.append(tag + " " + st + " Evidence-use must be none")
            if orig: errs.append(tag + " Original-Response-ID must be blank")
        elif st == "NO_EXPERIENCE":
            if out != "No-Experience": errs.append(tag + " NO_EXPERIENCE outcome must be No-Experience")
            if obs != "no_experience": errs.append(tag + " NO_EXPERIENCE Observation-type must be no_experience")
            if evid != "N/A": errs.append(tag + " NO_EXPERIENCE Event-ID must be N/A")
            if use != "none": errs.append(tag + " NO_EXPERIENCE Evidence-use must be none")
            if orig: errs.append(tag + " Original-Response-ID must be blank")
        elif st == "DUPLICATE":
            if not orig: errs.append(tag + " DUPLICATE requires Original-Response-ID")
            elif orig not in by_id: errs.append(tag + " DUPLICATE original Response-ID not found")
            elif orig == rid: errs.append(tag + " DUPLICATE cannot reference itself")
            else:
                o = by_id[orig]
                if o.get("Answer-status") == "DUPLICATE": errs.append(tag + " DUPLICATE cannot reference another DUPLICATE")
                for k in ("Question-ID", "Event-ID", "Observation-type", "Target-outcome"):
                    if r.get(k) != o.get(k): errs.append(tag + " DUPLICATE %s must match original" % k)
                if use != "duplicate_not_counted": errs.append(tag + " DUPLICATE Evidence-use must be duplicate_not_counted")
                if obs in ("real_past_event", "current_observable_behavior") and not EV.match(evid):
                    errs.append(tag + " DUPLICATE Event-ID must be EV-*")
    # per-Need closure (v7.17.7): all frozen Need-IDs are key Needs
    q_to_need = {q["Question-ID"]: q["Need-ID"] for q in packet["Candidates"] if q["Question-ID"] in qids}
    need_q = {n["Need-ID"]: [] for n in packet["Need-IDs"]}
    for s_ in packet["Selected-Questions"]:
        qid_ = s_["Question-ID"]
        if qid_ in q_to_need: need_q.setdefault(q_to_need[qid_], []).append(qid_)
    need_results = []
    totalA = totalB = usable = 0
    for nid, qlist in need_q.items():
        evA, evB = set(), set()
        rows_need = 0
        for rid, r in by_id.items():
            if r.get("Question-ID") not in qlist: continue
            st = r.get("Answer-status"); out = r.get("Target-outcome"); use = r.get("Evidence-use")
            if st in ("ANSWERED_VALID", "PARTIAL", "AMBIGUOUS", "NO_EXPERIENCE", "REFUSED", "NO_RESPONSE"): rows_need += 1
            if st in ("ANSWERED_VALID", "PARTIAL", "AMBIGUOUS"): usable += 1
            key = r.get("Event-ID") if r.get("Event-ID") != "N/A" else "RID:" + rid
            if use == "supporting" and out == "A-Support": evA.add(key)
            if use == "supporting" and out == "B-Support": evB.add(key)
        a, b = len(evA), len(evB)
        totalA += a; totalB += b
        if a > 0 and b == 0: nst = "RESOLVED_A"
        elif b > 0 and a == 0: nst = "RESOLVED_B"
        else: nst = "UNRESOLVED"
        need_results.append({"Need-ID": nid, "Status": nst, "A-Support-Count": a, "B-Support-Count": b, "Valid-Rows": rows_need})
    nrows = len(by_id)
    non_invalid = [r for r in by_id.values() if r.get("Answer-status") != "INVALID"]
    if nrows > 0 and not non_invalid:
        state = "R2_INVALID"; lifecycle = "INVALID"
    elif all(x["Status"] in ("RESOLVED_A", "RESOLVED_B") for x in need_results):
        state = "R2_CLOSED"; lifecycle = "CLOSED"
    else:
        state = "R2_UNRESOLVED"; lifecycle = "UNRESOLVED"
    return errs, {"Status": state, "Invocation-Exit": state, "Case-Lifecycle-State": lifecycle, "A-Support-Count": totalA, "B-Support-Count": totalB, "Usable-Count": usable, "Rows": nrows, "Need-Results": need_results}


def validate_issuance(packet, r1, iss):
    errs = []
    req = ["Issuance-Schema-Version", "Issuance-ID", "Case-Local-ID", "Round", "Freeze-Hash", "R1-Snapshot-SHA256", "Respondent-View-SHA256", "External-Delivery-Status", "External-Delivery-Receipt-SHA256", "Issued-At", "Issued-By", "Channel", "State", "Case-Lifecycle-State", "Semantic-Review-ID", "Semantic-Review-SHA256"]
    for k in req:
        if k not in iss: errs.append("issuance missing " + k)
    if errs: return errs
    if iss["Issuance-Schema-Version"] != "1.0": errs.append("bad Issuance-Schema-Version")
    if iss["Case-Local-ID"] != packet["Case-Local-ID"] or iss["Round"] != packet["Round"]: errs.append("issuance case/round mismatch")
    if iss["Freeze-Hash"] != packet.get("Freeze-Hash"): errs.append("issuance Freeze-Hash mismatch")
    if iss["R1-Snapshot-SHA256"] != "sha256:" + hashlib.sha256(r1).hexdigest(): errs.append("issuance R1 hash mismatch")
    if not utc(iss["Issued-At"]): errs.append("issuance Issued-At must be UTC")
    elif utc(packet["Frozen-At"]) and iss["Issued-At"] < packet["Frozen-At"]: errs.append("Issued-At before Frozen-At")
    if iss["State"] != "ISSUED_PAUSED": errs.append("issuance State must be ISSUED_PAUSED")
    if iss.get("Case-Lifecycle-State") != "WAITING_ANSWER": errs.append("issuance Case-Lifecycle-State must be WAITING_ANSWER")
    if not (isinstance(iss.get("Respondent-View-SHA256"), str) and re.match(r"^sha256:[0-9a-f]{64}$", iss["Respondent-View-SHA256"])): errs.append("issuance Respondent-View-SHA256 required")
    if iss.get("External-Delivery-Status") not in ("NOT_VERIFIED", "VERIFIED"): errs.append("issuance External-Delivery-Status invalid")
    elif iss.get("External-Delivery-Status") == "VERIFIED" and not (isinstance(iss.get("External-Delivery-Receipt-SHA256"), str) and re.match(r"^sha256:[0-9a-f]{64}$", iss["External-Delivery-Receipt-SHA256"])): errs.append("VERIFIED delivery requires receipt sha256")
    elif iss.get("External-Delivery-Status") == "NOT_VERIFIED" and iss.get("External-Delivery-Receipt-SHA256") != "": errs.append("NOT_VERIFIED delivery must have empty receipt")
    if not iss["Semantic-Review-ID"] or not (isinstance(iss["Semantic-Review-SHA256"], str) and re.match(r"^sha256:[0-9a-f]{64}$", iss["Semantic-Review-SHA256"])): errs.append("issuance semantic review ID/hash required")
    if not iss["Issuance-ID"] or not iss["Issued-By"] or not iss["Channel"]: errs.append("issuance ID/by/channel required")
    return errs


def cmd_precheck(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes() if getattr(a, "r1", None) else None
    tr = p.get("Trigger", {})
    conds = tr.get("Conditions", []) if isinstance(tr, dict) else []
    trig = isinstance(conds, list) and len(conds) == 4 and all(isinstance(c, dict) and c.get("Met") is True for c in conds) and tr.get("Gate-Status") == "PASS"
    if not trig:
        print("NO_QUESTION: S0 trigger conditions not met / Gate not PASS"); return 10
    errs = check(p, r1)
    if errs:
        print("S0_SCHEMA_ERROR: " + "; ".join(errs[:5])); return 2
    print("S0_OK"); return 0


def cmd_validate(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes() if getattr(a, "r1", None) else None
    errs = check(p, r1)
    if errs:
        print("\n".join(errs)); return 1
    print("VALID", F.freeze_hash(p)); return 0


def cmd_render(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes(); errs = check(p, r1)
    if errs: print("invalid packet: " + "; ".join(errs[:5])); return 1
    out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
    (out / "respondent-questionnaire.md").write_text(render_questionnaire(p), encoding="utf-8")
    rows = response_template_tsv(p)
    with open(out / "response-template.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RC, delimiter="\t"); w.writeheader(); w.writerows(rows)
    rep = {"Stage": "S5", "Freeze-Hash": F.freeze_hash(p), "Canonical-Bytes": len(F.canonical_bytes(p)), "Selected-Questions": [s["Question-ID"] for s in p["Selected-Questions"]], "Need-Status": "frozen_pending_issue", "Issued": False}
    (out / "s5-report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("S5_RENDERED", out); return 0


def cmd_issue(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes(); errs = check(p, r1)
    if errs: print("invalid packet: " + "; ".join(errs[:5])); return 1
    if any(n.get("Status") != "frozen_pending_issue" for n in p["Need-IDs"]):
        print("S5 packet must be frozen_pending_issue (not already issued)"); return 1
    sr_path = Path(a.semantic_review); sr = rd_json(sr_path); sr_bytes = sr_path.read_bytes()
    errs = validate_semantic_review(p, sr, sr_bytes)
    if errs: print("semantic review invalid: " + "; ".join(errs[:8])); return 1
    if not utc(a.issued_at): print("bad --issued-at (UTC required)"); return 1
    outdir = Path(a.outdir); outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / "issuance.json"
    if out.exists(): print("issuance.json already exists; refusing overwrite"); return 1
    # never trust a stale/hand-edited respondent view: regenerate from current packet and compare
    view_bytes = render_questionnaire(p).encode("utf-8")
    view_path = outdir / "respondent-questionnaire.md"
    if view_path.exists() and view_path.read_bytes() != view_bytes:
        print("Respondent view on disk does not match current Freeze Packet; refusing issue"); return 1
    if getattr(a, "view", None):
        if Path(a.view).read_bytes() != view_bytes:
            print("--view content does not match regenerated respondent view; refusing issue"); return 1
    view_path.write_bytes(view_bytes)
    view_sha = "sha256:" + hashlib.sha256(view_bytes).hexdigest()
    if getattr(a, "delivery_verified", False):
        receipt = getattr(a, "delivery_receipt", "") or ""
        if not re.match(r"^sha256:[0-9a-f]{64}$", receipt):
            print("--delivery-verified requires --delivery-receipt sha256:<64hex>"); return 1
        ext_status, ext_receipt = "VERIFIED", receipt
    else:
        ext_status, ext_receipt = "NOT_VERIFIED", ""
    iss = {"Issuance-Schema-Version": "1.0", "Issuance-ID": "ISS-%s-%s-01" % (p["Case-Local-ID"], p["Round"]), "Case-Local-ID": p["Case-Local-ID"], "Round": p["Round"], "Freeze-Hash": F.freeze_hash(p), "R1-Snapshot-SHA256": "sha256:" + hashlib.sha256(r1).hexdigest(), "Respondent-View-SHA256": view_sha, "External-Delivery-Status": ext_status, "External-Delivery-Receipt-SHA256": ext_receipt, "Issued-At": a.issued_at, "Issued-By": a.issuer, "Channel": a.channel, "State": "ISSUED_PAUSED", "Case-Lifecycle-State": "WAITING_ANSWER", "Freeze-Packet-Status-At-Issue": "frozen_pending_issue", "Semantic-Review-ID": sr["Review-ID"], "Semantic-Review-SHA256": "sha256:" + hashlib.sha256(sr_bytes).hexdigest()}
    errs = validate_issuance(p, r1, iss)
    if errs: print("issuance invalid: " + "; ".join(errs)); return 1
    out.write_text(json.dumps(iss, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ISSUED_PAUSED", out); return 0


def cmd_respond(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes(); errs = check(p, r1)
    if errs: print("invalid packet: " + "; ".join(errs[:5])); return 1
    iss = rd_json(a.issuance); errs = validate_issuance(p, r1, iss)
    if errs: print("invalid issuance: " + "; ".join(errs)); return 1
    if iss["Freeze-Hash"] != F.freeze_hash(p): print("Freeze-Hash changed after issuance"); return 1
    if getattr(a, "view", None):
        if "sha256:" + hashlib.sha256(Path(a.view).read_bytes()).hexdigest() != iss.get("Respondent-View-SHA256"):
            print("Respondent view hash does not match issuance; blocking S7"); return 1
    rows, errs = read_responses(a.responses)
    if errs: print("\n".join(errs)); return 1
    outdir = Path(a.outdir); outdir.mkdir(parents=True, exist_ok=True)
    if len(rows) == 0 and not getattr(a, "expired", False):
        waiting = {"Invocation-Exit": "ISSUED_PAUSED", "Case-Lifecycle-State": "WAITING_ANSWER", "Status": "ISSUED_PAUSED", "Rows": 0, "Need-Results": [], "Freeze-Unchanged": True, "R1-Unchanged": True, "Issuance-ID": iss["Issuance-ID"], "Freeze-Hash": F.freeze_hash(p)}
        (outdir / "closure.json").write_text(json.dumps(waiting, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ISSUED_PAUSED waiting for real responses"); return 0
    errs, summary = validate_responses(p, rows)
    if errs: print("response validation failed:\n" + "\n".join(errs[:20])); return 1
    if getattr(a, "expired", False) and len(rows) == 0:
        summary["Status"] = "R2_UNRESOLVED"; summary["Invocation-Exit"] = "R2_UNRESOLVED"; summary["Case-Lifecycle-State"] = "UNRESOLVED"
    with open(outdir / "r2-diff.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t"); w.writerow(RC + ["Counted", "Count-Reason"])
        for r in rows:
            counted = "YES" if r["Evidence-use"] == "supporting" else "NO"
            reason = "supporting" if counted == "YES" else r["Evidence-use"]
            w.writerow([r[c] for c in RC] + [counted, reason])
    closure = {"Invocation-Exit": summary["Invocation-Exit"], "Case-Lifecycle-State": summary["Case-Lifecycle-State"], "Status": summary["Status"], "A-Support-Count": summary["A-Support-Count"], "B-Support-Count": summary["B-Support-Count"], "Usable-Count": summary["Usable-Count"], "Rows": summary["Rows"], "Need-Results": summary["Need-Results"], "Freeze-Unchanged": True, "R1-Unchanged": True, "Issuance-ID": iss["Issuance-ID"], "Freeze-Hash": F.freeze_hash(p), "Same-Event-Duplicates-Not-Counted": sum(1 for r in rows if r["Answer-status"] == "DUPLICATE"), "Stop-Rule": "Same Need-ID/observation target only one round; unresolved -> stop; no re-ask."}
    (outdir / "closure.json").write_text(json.dumps(closure, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(summary["Status"]); return 0


def cmd_select(a):
    p = rd_json(a.packet); r1 = Path(a.r1).read_bytes() if getattr(a, "r1", None) else None
    cands = {q["Question-ID"] for q in p.get("Candidates", [])}
    rej = {h["Question-ID"] for h in p.get("Hard-Rejects", [])}
    if not p.get("Selected-Questions") and cands and cands <= rej:
        print("NO_QUESTION: all candidates hard-rejected (legal closure)"); return 0
    errs = check(p, r1)
    if errs: print("INVALID: " + "; ".join(errs[:5])); return 1
    print("S4_SELECTED", len(p["Selected-Questions"])); return 0


def cmd_verify_case(a):
    case = Path(a.case); out = Path(a.outdir) if a.outdir else case / "generated"; out.mkdir(parents=True, exist_ok=True)
    pfile = case / "freeze-packet.json"; rfile = case / "r1-snapshot.txt"; resp = case / "responses.tsv"
    before = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (pfile, rfile)}
    p = rd_json(pfile); r1 = rfile.read_bytes(); errs = check(p, r1)
    if errs: print("S5 INVALID: " + "; ".join(errs[:5])); return 1
    if not all(n.get("Status") == "frozen_pending_issue" for n in p["Need-IDs"]): print("S5 invalid status"); return 1
    view_bytes = render_questionnaire(p).encode("utf-8")
    iss_path = out / "issuance.json"
    if iss_path.exists():
        iss = rd_json(iss_path); errs = validate_issuance(p, r1, iss)
        if errs: print("S6 invalid: " + "; ".join(errs)); return 1
        if iss.get("Respondent-View-SHA256") != "sha256:" + hashlib.sha256(view_bytes).hexdigest():
            print("Respondent view hash does not match issuance; refusing"); return 1
    view_path = out / "respondent-questionnaire.md"
    if view_path.exists() and view_path.read_bytes() != view_bytes:
        print("Respondent view on disk was modified; refusing"); return 1
    view_path.write_bytes(view_bytes)
    with open(out / "response-template.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RC, delimiter="\t"); w.writeheader(); w.writerows(response_template_tsv(p))
    sr_path = case / "semantic-review.json"
    if not sr_path.exists(): print("semantic-review.json missing (independent signed review required)"); return 1
    sr = rd_json(sr_path); sr_bytes = sr_path.read_bytes(); errs = validate_semantic_review(p, sr, sr_bytes)
    if errs: print("semantic review invalid: " + "; ".join(errs[:8])); return 1
    if not iss_path.exists():
        iss = {"Issuance-Schema-Version": "1.0", "Issuance-ID": "ISS-%s-%s-01" % (p["Case-Local-ID"], p["Round"]), "Case-Local-ID": p["Case-Local-ID"], "Round": p["Round"], "Freeze-Hash": F.freeze_hash(p), "R1-Snapshot-SHA256": "sha256:" + hashlib.sha256(r1).hexdigest(), "Respondent-View-SHA256": "sha256:" + hashlib.sha256(view_bytes).hexdigest(), "External-Delivery-Status": "NOT_VERIFIED", "External-Delivery-Receipt-SHA256": "", "Issued-At": a.issued_at, "Issued-By": "DEMO-ISSUER", "Channel": "async_text", "State": "ISSUED_PAUSED", "Case-Lifecycle-State": "WAITING_ANSWER", "Freeze-Packet-Status-At-Issue": "frozen_pending_issue", "Semantic-Review-ID": sr["Review-ID"], "Semantic-Review-SHA256": "sha256:" + hashlib.sha256(sr_bytes).hexdigest()}
        errs = validate_issuance(p, r1, iss)
        if errs: print("S6 invalid: " + "; ".join(errs)); return 1
        iss_path.write_text(json.dumps(iss, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        iss = rd_json(iss_path)
    rows, errs = read_responses(resp)
    if errs: print("\n".join(errs)); return 1
    errs, summary = validate_responses(p, rows)
    if errs: print("response validation failed:\n" + "\n".join(errs[:20])); return 1
    with open(out / "r2-diff.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t"); w.writerow(RC + ["Counted", "Count-Reason"])
        for r in rows:
            counted = "YES" if r["Evidence-use"] == "supporting" else "NO"
            w.writerow([r[c] for c in RC] + [counted, "supporting" if counted == "YES" else r["Evidence-use"]])
    closure = {"Invocation-Exit": summary["Invocation-Exit"], "Case-Lifecycle-State": summary["Case-Lifecycle-State"], "Status": summary["Status"], "A-Support-Count": summary["A-Support-Count"], "B-Support-Count": summary["B-Support-Count"], "Usable-Count": summary["Usable-Count"], "Rows": summary["Rows"], "Need-Results": summary["Need-Results"], "Freeze-Unchanged": True, "R1-Unchanged": True, "Issuance-ID": iss["Issuance-ID"], "Freeze-Hash": F.freeze_hash(p), "Same-Event-Duplicates-Not-Counted": sum(1 for r in rows if r["Answer-status"] == "DUPLICATE")}
    (out / "closure.json").write_text(json.dumps(closure, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    after = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (pfile, rfile)}
    unchanged = before == after
    rep = {"Stage-Sequence": ["S0", "S5", "S6", "S7"], "S0": "PASS", "S5": "PASS", "S6": "ISSUED_PAUSED", "S7": summary["Status"], "Invocation-Exit": summary["Invocation-Exit"], "Case-Lifecycle-State": summary["Case-Lifecycle-State"], "R1-And-Freeze-Unchanged": unchanged, "Freeze-Hash": F.freeze_hash(p), "Need-Results": summary["Need-Results"], "Outcome": summary}
    (out / "verify-report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(summary["Status"], "UNCHANGED" if unchanged else "CHANGED"); return 0 if unchanged else 1


def cmd_retrieve(a):
    p = rd_json(a.packet); idx = rd_json(a.qbank_index); gen = rd_json(a.generated) if getattr(a, "generated", None) else {"Candidates": []}
    entries = idx.get("Entries", [])
    gen_cands = gen.get("Candidates", [])
    results = []
    any_missing = False
    for n in p.get("Need-IDs", []):
        nid = n["Need-ID"]
        matched = [e for e in entries if e.get("Fit") == "qualified" and nid in e.get("Reviewed-Need-IDs", [])]
        excluded = [e for e in entries if nid in e.get("Reviewed-Need-IDs", []) and e.get("Fit") != "qualified"]
        if matched:
            decision = "USE_EXISTING"; used = [{"Question-ID": e["Question-ID"], "Q-Version": e["Q-Version"], "Source": "qbank"} for e in matched]
        else:
            g = [c for c in gen_cands if c.get("Need-ID") == nid]
            if g:
                decision = "GENERATE_NEW"; used = [{"Question-ID": c["Question-ID"], "Q-Version": c["Q-Version"], "Source": "generated"} for c in g]
            else:
                decision = "NO_QUALIFIED_QUESTION"; used = []; any_missing = True
        results.append({"Need-ID": nid, "Decision": decision, "Matched-Existing": used, "Excluded-Existing": [{"Question-ID": e["Question-ID"], "Q-Version": e["Q-Version"], "Reason": e.get("Reason", "")} for e in excluded]})
    log = {"Retrieval-Schema-Version": "1.0", "Case-Local-ID": p["Case-Local-ID"], "Round": p["Round"], "Qbank-Version": idx.get("Qbank-Version", "unknown"), "Qbank-Index-Scope": idx.get("Scope", "unspecified"), "Note": "qualification requires specific Need-ID review; D01-D32 label match alone is not qualification", "Need-Results": results}
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("NO_QUALIFIED_QUESTION" if any_missing else "RETRIEVAL_OK", out); return 3 if any_missing else 0


def main():
    ap = argparse.ArgumentParser(prog="u21.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("precheck"); p.add_argument("packet"); p.add_argument("--r1"); p.set_defaults(fn=cmd_precheck)
    p = sub.add_parser("validate"); p.add_argument("packet"); p.add_argument("--r1"); p.set_defaults(fn=cmd_validate)
    p = sub.add_parser("render"); p.add_argument("packet"); p.add_argument("--r1", required=True); p.add_argument("--outdir", required=True); p.set_defaults(fn=cmd_render)
    p = sub.add_parser("issue"); p.add_argument("packet"); p.add_argument("--r1", required=True); p.add_argument("--semantic-review", required=True); p.add_argument("--outdir", required=True); p.add_argument("--issued-at", required=True); p.add_argument("--issuer", default="DEMO-ISSUER"); p.add_argument("--channel", default="async_text"); p.add_argument("--view"); p.add_argument("--delivery-verified", action="store_true"); p.add_argument("--delivery-receipt", default=""); p.set_defaults(fn=cmd_issue)
    p = sub.add_parser("respond"); p.add_argument("packet"); p.add_argument("--r1", required=True); p.add_argument("--issuance", required=True); p.add_argument("--responses", required=True); p.add_argument("--outdir", required=True); p.add_argument("--view"); p.add_argument("--expired", action="store_true"); p.set_defaults(fn=cmd_respond)
    p = sub.add_parser("select"); p.add_argument("packet"); p.add_argument("--r1"); p.set_defaults(fn=cmd_select)
    p = sub.add_parser("verify-case"); p.add_argument("case"); p.add_argument("--outdir"); p.add_argument("--issued-at", default="2026-12-29T03:45:00Z"); p.set_defaults(fn=cmd_verify_case)
    p = sub.add_parser("retrieve"); p.add_argument("packet"); p.add_argument("--qbank-index", required=True); p.add_argument("--generated"); p.add_argument("--out", required=True); p.set_defaults(fn=cmd_retrieve)
    a = ap.parse_args(); sys.exit(a.fn(a))

if __name__ == "__main__":
    main()
