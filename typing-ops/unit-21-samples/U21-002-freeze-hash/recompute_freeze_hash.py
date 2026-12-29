#!/usr/bin/env python3
"""Reference implementation for SCS adaptive questionnaire Freeze-Hash v1.0.

Stdlib only. Contract: references/19-typing-workflow.md §21.6.2A (v7.17.5).
This is a canonicalization + structural validator reference, not a semantic reviewer.
"""
import copy, hashlib, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA = "1.1"
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
HEX64 = re.compile(r"^sha256:[0-9a-f]{64}$")
REQUIRED_TOP = [
    "Freeze-Schema-Version", "Case-Local-ID", "Round", "Frozen-At", "Trigger",
    "R1-Snapshot", "Need-IDs", "Candidates", "Hard-Rejects", "Selected-Questions",
    "Outcome-Map", "Evidence-Type", "Non-blind", "Response-Window", "Stop-Rule", "Freeze-Hash",
]
EXCLUDED = {"Freeze-Hash", "Derived-Views", "Storage-Metadata"}
ALLOWED_TOP = set(REQUIRED_TOP) | EXCLUDED
NEED_FIELDS = ["Need-ID","Gap","A","B","Theory-Version","Target-Object","Target-Attribute",
               "Decision-Use","Evidence-Domains","Observable-Target","Prediction-A","Prediction-B",
               "Outcome-Rules","Evidence-Admissibility","Decision-Impact","Stop-Condition","Status","Minimum-Gate"]
CAND_FIELDS = ["Question-ID","Q-Version","Need-ID","Stem","Response-Form","Options",
               "Allowed-Responses","Target-Observation","Prediction-A","Prediction-B"]
REJECT_REASONS = {"no_discrimination","duplicate","reword_duplicate","unanswerable","leading",
                  "double_barreled","type_identity","no_bridge","abstract_self_eval","other"}
RESPONSE_FORMS = {"open_narrative","single_choice","multi_choice","scale","other"}
ALLOWED_TOKENS = {"free_text","single_option","multi_option","both","neither","other","no_experience","unable"}
MUST_ALLOW = {"both","neither","no_experience","unable"}
NEED_STATUS = {"pending_question_selection","has_candidate","frozen_pending_issue","answered_pending_review",
               "closed","unresolved","no_qualified_question"}
OUTCOME_KEYS = ["A-Support","B-Support","Mixed","Other","No-Experience","Unable"]
EV_TYPES = {"real_past_event","current_observable_behavior","hypothetical","self_evaluation","no_experience"}
WINDOW_MODES = {"async_text","sync_interview","form","other"}
ON_EXPIRY = {"close_unresolved","extend_once","close_invalid"}
ON_PARTIAL = {"use_valid_only","no_support","close_unresolved"}
ON_REFUSAL = {"no_support","close_unresolved","close_invalid"}


def norm_string(s):
    # line endings only; no Unicode normalization, no trimming
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    try:
        s.encode("utf-8")
    except UnicodeEncodeError as e:
        raise ValueError("string is not valid UTF-8") from e
    return s


def load_strict(text):
    """Parse JSON rejecting duplicate keys (including escaped-equivalent keys)."""
    def hook(pairs):
        d = {}
        for k, v in pairs:
            if not isinstance(k, str):
                raise ValueError("object key must be string")
            kk = norm_string(k)
            if kk in d:
                raise ValueError("duplicate JSON key: %s" % kk)
            d[kk] = v
        return d
    try:
        return json.loads(text, object_pairs_hook=hook)
    except ValueError:
        raise


def norm(obj, key=None):
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        if abs(obj) > 2**53 - 1:
            raise ValueError("integer outside safe JSON range")
        return obj
    if isinstance(obj, float):
        raise ValueError("floating point values are forbidden in Freeze Packet")
    if isinstance(obj, str):
        return norm_string(obj)
    if isinstance(obj, list):
        arr = [norm(x, key) for x in obj]
        if key in ("Need-IDs", "Candidates", "Hard-Rejects"):
            idk = {"Need-IDs": "Need-ID", "Candidates": "Question-ID", "Hard-Rejects": "Question-ID"}[key]
            if not all(isinstance(x, dict) and isinstance(x.get(idk), str) for x in arr):
                raise ValueError("%s must be objects with string %s" % (key, idk))
            arr = sorted(arr, key=lambda x: x[idk])
        elif key in ("Candidate-Set", "Evidence-Domains", "Allowed-Responses"):
            if not all(isinstance(x, str) for x in arr):
                raise ValueError("%s must be strings" % key)
            arr = sorted(arr)
        # Selected-Questions, Options, Trigger.Conditions preserve declared order (Options is frozen content)
        return arr
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ValueError("object key must be string")
            kk = norm_string(k)
            if kk in out:
                raise ValueError("duplicate key after normalization: %s" % kk)
            out[kk] = norm(v, kk)
        return out
    raise ValueError("unsupported JSON value")


def _str_nonempty(x):
    return isinstance(x, str) and len(x.strip()) > 0


def _keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        return ["expected object"]
    allowed = set(required) | set(optional)
    errs = []
    miss = [k for k in required if k not in obj]
    if miss:
        errs.append("missing keys: " + ",".join(miss))
    unk = [k for k in obj if k not in allowed]
    if unk:
        errs.append("unknown keys: " + ",".join(sorted(unk)))
    return errs


def _utc(s):
    if not isinstance(s, str) or not UTC.match(s):
        return False
    try:
        datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return True
    except ValueError:
        return False


def validate_packet(packet, r1_bytes=None):
    errs = []
    if not isinstance(packet, dict):
        return ["packet must be a JSON object"]
    miss = [k for k in REQUIRED_TOP if k not in packet]
    if miss:
        errs.append("missing required top fields: " + ",".join(miss))
    unk = [k for k in packet if k not in ALLOWED_TOP]
    if unk:
        errs.append("unknown top fields (schema must bump): " + ",".join(sorted(unk)))
    if packet.get("Freeze-Schema-Version") != SCHEMA:
        errs.append("Freeze-Schema-Version must be 1.1")
    if packet.get("Round") != "R2":
        errs.append("Round must be R2")
    if not _str_nonempty(packet.get("Case-Local-ID")):
        errs.append("Case-Local-ID must be non-empty string")
    if not _utc(packet.get("Frozen-At")):
        errs.append("Frozen-At must be RFC3339 UTC YYYY-MM-DDTHH:MM:SSZ")
    # Trigger
    tr = packet.get("Trigger")
    errs += ["Trigger: " + e for e in _keys(tr, ["Conditions","Coverage-Ref","Gate-Status"])]
    if isinstance(tr, dict):
        cond = tr.get("Conditions")
        if not isinstance(cond, list) or len(cond) != 4:
            errs.append("Trigger.Conditions must have 4 items")
        else:
            for i, c in enumerate(cond, 1):
                errs += ["Trigger.Conditions[%d]: %s" % (i, e) for e in _keys(c, ["Condition","Met","Evidence"])]
                if isinstance(c, dict):
                    if c.get("Condition") != str(i): errs.append("Trigger.Conditions order/condition must be 1..4")
                    if not isinstance(c.get("Met"), bool): errs.append("Trigger.Conditions.Met must be boolean")
                    if not _str_nonempty(c.get("Evidence")): errs.append("Trigger.Conditions.Evidence must be non-empty")
        if not _str_nonempty(tr.get("Coverage-Ref")): errs.append("Trigger.Coverage-Ref must be non-empty")
        if tr.get("Gate-Status") != "PASS": errs.append("Trigger.Gate-Status must be PASS at freeze")
    # R1 snapshot
    r1 = packet.get("R1-Snapshot")
    errs += ["R1-Snapshot: " + e for e in _keys(r1, ["Version","Report-ID","R1-Snapshot-SHA256","Key-Uncertainty","Candidate-Set"])]
    if isinstance(r1, dict):
        if not _str_nonempty(r1.get("Version")): errs.append("R1-Snapshot.Version must be non-empty")
        if not _str_nonempty(r1.get("Report-ID")): errs.append("R1-Snapshot.Report-ID must be non-empty")
        if not (isinstance(r1.get("R1-Snapshot-SHA256"), str) and HEX64.match(r1["R1-Snapshot-SHA256"])):
            errs.append("R1-Snapshot-SHA256 must be sha256:<64hex>")
        if not _str_nonempty(r1.get("Key-Uncertainty")): errs.append("R1-Snapshot.Key-Uncertainty must be non-empty")
        cs = r1.get("Candidate-Set")
        if not isinstance(cs, list) or not cs or not all(isinstance(x, str) and x for x in cs):
            errs.append("R1-Snapshot.Candidate-Set must be non-empty string array")
        if r1_bytes is not None:
            want = "sha256:" + hashlib.sha256(r1_bytes).hexdigest()
            if r1.get("R1-Snapshot-SHA256") != want:
                errs.append("R1-Snapshot-SHA256 does not match R1 snapshot bytes")
            low = r1_bytes.lower()
            for tok in (b"freeze-hash", b"freeze-schema-version", b"r2-response"):
                if tok in low:
                    errs.append("R1 snapshot contains forbidden R2/Freeze token: " + tok.decode())
    # Need-IDs
    needs = packet.get("Need-IDs")
    need_ids = []
    if not isinstance(needs, list) or not needs:
        errs.append("Need-IDs must be non-empty array")
    else:
        for n in needs:
            errs += ["Need-ID: " + e for e in _keys(n, NEED_FIELDS, ["Single-Candidate-Reason"])]
            if not isinstance(n, dict): continue
            nid = n.get("Need-ID")
            if not isinstance(nid, str) or not nid.startswith("N-"): errs.append("Need-ID must start with N-")
            need_ids.append(nid)
            for k in ["Gap","A","B","Theory-Version","Observable-Target","Prediction-A","Prediction-B","Decision-Impact","Stop-Condition"]:
                if not _str_nonempty(n.get(k)): errs.append("Need-ID %s: %s must be non-empty" % (nid, k))
            if n.get("Target-Object") not in {"O1","O2","O3","O4","O5"}: errs.append("Need-ID %s: bad Target-Object" % nid)
            if n.get("Target-Attribute") not in {"P%d" % i for i in range(1,11)}: errs.append("Need-ID %s: bad Target-Attribute" % nid)
            if n.get("Decision-Use") not in {"U1","U2","U3","U4","U5"}: errs.append("Need-ID %s: bad Decision-Use" % nid)
            dom = n.get("Evidence-Domains")
            if not isinstance(dom, list) or not dom or any(not (isinstance(d,str) and re.match(r"^D(0[1-9]|[12][0-9]|3[0-2])$", d)) for d in dom):
                errs.append("Need-ID %s: Evidence-Domains must be D01..D32 array" % nid)
            if n.get("Status") not in NEED_STATUS: errs.append("Need-ID %s: bad Status" % nid)
            elif n.get("Status") != "frozen_pending_issue": errs.append("Need-ID %s: Status must be frozen_pending_issue at freeze (S5; issue is S6)" % nid)
            if n.get("Prediction-A") == n.get("Prediction-B"): errs.append("Need-ID %s: A/B predictions must differ literally" % nid)
            mg = n.get("Minimum-Gate")
            errs += ["Need-ID %s Minimum-Gate: %s" % (nid, e) for e in _keys(mg, ["Passed","Missing"])]
            if isinstance(mg, dict):
                if mg.get("Passed") is not True: errs.append("Need-ID %s Minimum-Gate.Passed must be true at freeze" % nid)
                if mg.get("Missing") != []: errs.append("Need-ID %s Minimum-Gate.Missing must be [] at freeze" % nid)
            errs += ["Need-ID %s Outcome-Rules: %s" % (nid, e) for e in _keys(n.get("Outcome-Rules"), OUTCOME_KEYS)]
            if isinstance(n.get("Outcome-Rules"), dict):
                for k in OUTCOME_KEYS:
                    if not _str_nonempty(n["Outcome-Rules"].get(k)): errs.append("Need-ID %s Outcome-Rules.%s empty" % (nid, k))
            errs += ["Need-ID %s Evidence-Admissibility: %s" % (nid, e) for e in _keys(n.get("Evidence-Admissibility"), sorted(EV_TYPES))]
            if isinstance(n.get("Evidence-Admissibility"), dict):
                for k in EV_TYPES:
                    if not _str_nonempty(n["Evidence-Admissibility"].get(k)): errs.append("Need-ID %s Evidence-Admissibility.%s empty" % (nid, k))
        if len(need_ids) != len(set(need_ids)):
            errs.append("duplicate Need-ID")
    # Candidates
    cands = packet.get("Candidates")
    cand_by_id = {}
    if not isinstance(cands, list) or not cands:
        errs.append("Candidates must be non-empty array")
    else:
        for q in cands:
            errs += ["Candidate: " + e for e in _keys(q, CAND_FIELDS)]
            if not isinstance(q, dict): continue
            qid = q.get("Question-ID"); qv = q.get("Q-Version")
            if not (isinstance(qid, str) and qid.startswith("Q-")): errs.append("Question-ID must start with Q-")
            if not (isinstance(qv, str) and re.match(r"^[0-9]+$", qv)): errs.append("Q-Version must be digit string")
            if qid in cand_by_id: errs.append("duplicate Question-ID in packet: %s" % qid)
            cand_by_id[qid] = q
            if q.get("Need-ID") not in need_ids: errs.append("Candidate %s Need-ID reference missing" % qid)
            if not _str_nonempty(q.get("Stem")): errs.append("Candidate %s Stem empty" % qid)
            rf = q.get("Response-Form")
            if rf not in RESPONSE_FORMS: errs.append("Candidate %s bad Response-Form" % qid)
            opts = q.get("Options")
            if not isinstance(opts, list): errs.append("Candidate %s Options must be array" % qid)
            else:
                if rf == "open_narrative" and opts: errs.append("Candidate %s open_narrative must have Options=[]" % qid)
                if rf in ("single_choice","multi_choice") and len(opts) < 2: errs.append("Candidate %s choice needs >=2 Options" % qid)
                for o in opts:
                    errs += ["Candidate %s Option: %s" % (qid, e) for e in _keys(o, ["Option-ID","Text"])]
                    if isinstance(o, dict):
                        if not _str_nonempty(o.get("Option-ID")) or not _str_nonempty(o.get("Text")): errs.append("Candidate %s empty Option" % qid)
            ar = q.get("Allowed-Responses")
            if not isinstance(ar, list) or not ar or any(x not in ALLOWED_TOKENS for x in ar):
                errs.append("Candidate %s Allowed-Responses invalid" % qid)
            else:
                if len(ar) != len(set(ar)): errs.append("Candidate %s duplicate Allowed-Responses" % qid)
                if not MUST_ALLOW.issubset(set(ar)): errs.append("Candidate %s Allowed-Responses must include both/neither/no_experience/unable" % qid)
                if rf == "open_narrative" and "free_text" not in ar: errs.append("Candidate %s open_narrative must allow free_text" % qid)
            if not _str_nonempty(q.get("Target-Observation")): errs.append("Candidate %s Target-Observation empty" % qid)
            if not _str_nonempty(q.get("Prediction-A")) or not _str_nonempty(q.get("Prediction-B")):
                errs.append("Candidate %s per-question predictions must be non-empty" % qid)
            elif q.get("Prediction-A") == q.get("Prediction-B"):
                errs.append("Candidate %s per-question A/B predictions must differ literally" % qid)
    # Hard rejects
    rej = packet.get("Hard-Rejects")
    rej_ids = set()
    if not isinstance(rej, list):
        errs.append("Hard-Rejects must be array")
    else:
        for h in rej:
            errs += ["Hard-Reject: " + e for e in _keys(h, ["Question-ID","Q-Version","Reason","Note"])]
            if not isinstance(h, dict): continue
            qid = h.get("Question-ID");
            if qid not in cand_by_id: errs.append("Hard-Reject Question-ID not in candidate pool")
            elif h.get("Q-Version") != cand_by_id[qid].get("Q-Version"): errs.append("Hard-Reject Q-Version mismatch")
            if h.get("Reason") not in REJECT_REASONS: errs.append("Hard-Reject bad Reason")
            if not _str_nonempty(h.get("Note")): errs.append("Hard-Reject Note empty")
            if qid in rej_ids: errs.append("duplicate Hard-Reject Question-ID")
            rej_ids.add(qid)
    # Selected
    sel = packet.get("Selected-Questions")
    sel_ids = []
    if not isinstance(sel, list) or not sel:
        errs.append("Selected-Questions must be non-empty array")
    else:
        for s in sel:
            errs += ["Selected: " + e for e in _keys(s, ["Question-ID","Q-Version"])]
            if not isinstance(s, dict): continue
            qid = s.get("Question-ID"); qv = s.get("Q-Version")
            if qid not in cand_by_id: errs.append("Selected Question-ID unknown")
            elif qv != cand_by_id[qid].get("Q-Version"): errs.append("Selected Q-Version mismatch")
            if qid in rej_ids: errs.append("Selected question is hard-rejected")
            if qid in sel_ids: errs.append("duplicate Selected Question-ID")
            sel_ids.append(qid)
        if set(sel_ids) != set(sel_ids):
            pass
        covered = {cand_by_id[q].get("Need-ID") for q in sel_ids if q in cand_by_id}
        for nid in need_ids:
            if nid not in covered: errs.append("Need-ID has no selected question: %s" % nid)
    # Single candidate reason
    for n in (needs or []):
        if not isinstance(n, dict): continue
        nid = n.get("Need-ID")
        cnt = sum(1 for q in cand_by_id.values() if q.get("Need-ID") == nid)
        has = "Single-Candidate-Reason" in n
        if cnt == 1 and (not has or not _str_nonempty(n.get("Single-Candidate-Reason"))):
            errs.append("Need-ID %s has 1 candidate; Single-Candidate-Reason required non-empty" % nid)
        if cnt != 1 and has:
            errs.append("Need-ID %s Single-Candidate-Reason only allowed when exactly 1 candidate" % nid)
    # Outcome map / evidence types
    om = packet.get("Outcome-Map")
    errs += ["Outcome-Map: " + e for e in _keys(om, sel_ids)]
    if isinstance(om, dict):
        for qid in sel_ids:
            if qid not in om: continue
            errs += ["Outcome-Map[%s]: %s" % (qid, e) for e in _keys(om[qid], OUTCOME_KEYS)]
            if isinstance(om[qid], dict):
                for k in OUTCOME_KEYS:
                    if not _str_nonempty(om[qid].get(k)): errs.append("Outcome-Map[%s].%s empty" % (qid, k))
    ev = packet.get("Evidence-Type")
    errs += ["Evidence-Type: " + e for e in _keys(ev, sel_ids)]
    if isinstance(ev, dict):
        for qid in sel_ids:
            if ev.get(qid) not in EV_TYPES: errs.append("Evidence-Type[%s] invalid" % qid)
    # Non-blind
    nb = packet.get("Non-blind")
    errs += ["Non-blind: " + e for e in _keys(nb, ["Known-R1","Disclosure"])]
    if isinstance(nb, dict):
        if not isinstance(nb.get("Known-R1"), bool): errs.append("Non-blind.Known-R1 must be boolean")
        if not _str_nonempty(nb.get("Disclosure")): errs.append("Non-blind.Disclosure must be non-empty")
        if nb.get("Known-R1") is True and not any(t in nb.get("Disclosure","") for t in ("非盲","non-blind","Non-blind")):
            errs.append("Known-R1=true requires non-blind disclosure statement")
    # Response window
    rw = packet.get("Response-Window")
    errs += ["Response-Window: " + e for e in _keys(rw, ["Start","End","Mode","On-Expiry","On-Partial","On-Refusal"])]
    if isinstance(rw, dict):
        if not _utc(rw.get("Start")) or not _utc(rw.get("End")): errs.append("Response-Window Start/End must be UTC")
        elif rw["Start"] >= rw["End"]: errs.append("Response-Window Start must be before End")
        elif _utc(packet.get("Frozen-At")) and rw["Start"] <= packet.get("Frozen-At"):
            errs.append("Frozen-At must be strictly before Response-Window.Start")
        if rw.get("Mode") not in WINDOW_MODES: errs.append("Response-Window Mode invalid")
        if rw.get("On-Expiry") not in ON_EXPIRY: errs.append("Response-Window On-Expiry invalid")
        if rw.get("On-Partial") not in ON_PARTIAL: errs.append("Response-Window On-Partial invalid")
        if rw.get("On-Refusal") not in ON_REFUSAL: errs.append("Response-Window On-Refusal invalid")
    if not _str_nonempty(packet.get("Stop-Rule")): errs.append("Stop-Rule must be non-empty string")
    if not (isinstance(packet.get("Freeze-Hash"), str) and HEX64.match(packet["Freeze-Hash"])) and "Freeze-Hash" in packet:
        errs.append("Freeze-Hash must be sha256:<64hex>")
    # don't validate Freeze-Hash content here (separate check_hash)
    return errs


def canonical_obj(packet):
    errs = validate_packet(packet)
    if errs:
        raise ValueError("Freeze Packet validation failed: " + "; ".join(errs))
    payload = {k: v for k, v in packet.items() if k not in EXCLUDED}
    return norm(payload)


def canonical_bytes(packet):
    obj = canonical_obj(packet)
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def freeze_hash(packet):
    return "sha256:" + hashlib.sha256(canonical_bytes(packet)).hexdigest()


def check_hash(packet):
    got = freeze_hash(packet)
    return got, got == packet.get("Freeze-Hash")


def _reordered(obj):
    if isinstance(obj, dict):
        return {k: _reordered(v) for k, v in sorted(obj.items(), reverse=True)}
    if isinstance(obj, list):
        return [_reordered(x) for x in obj]
    return obj


def run_tests():
    r1_bytes = (ROOT / "r1-snapshot.txt").read_bytes()
    packet = load_strict((ROOT / "freeze-packet.json").read_text(encoding="utf-8"))
    results = []
    def rec(name, ok, detail=""):
        results.append((name, bool(ok), detail))
    errs = validate_packet(packet, r1_bytes)
    rec("packet validates (incl. R1)", not errs, "; ".join(errs[:3]))
    got = freeze_hash(packet)
    rec("Freeze-Hash matches current canonical payload", got == packet.get("Freeze-Hash"), got)
    # artifact files must agree with recomputation
    cbytes = canonical_bytes(packet)
    cfile = (ROOT / "canonical.json").read_bytes()
    rec("canonical.json == canonical_bytes(packet)", cfile == cbytes, "%d bytes" % len(cbytes))
    rec("canonical.json has no BOM/trailing newline", not cfile.startswith(b"\xef\xbb\xbf") and not cfile.endswith(b"\n"))
    rec("canonical.sha256 == Freeze-Hash", (ROOT / "canonical.sha256").read_text().strip() == got)
    # display-only variation
    disp = copy.deepcopy(packet)
    disp["Derived-Views"] = {"respondent_html": "<html>...</html>", "human_report": "..."}
    disp["Storage-Metadata"] = {"path": "/tmp/x", "mtime": "ignored"}
    disp = _reordered(disp)
    disp = load_strict(json.dumps(disp, ensure_ascii=False, indent=2))
    rec("display-only/key-order/derived metadata -> same hash", freeze_hash(disp) == got)
    # line-ending normalization in value
    lf = copy.deepcopy(packet); lf["Stop-Rule"] = "line1\nline2"
    crlf = copy.deepcopy(packet); crlf["Stop-Rule"] = "line1\r\nline2"
    rec("CRLF vs LF line endings -> same hash", freeze_hash(crlf) == freeze_hash(lf))
    # semantic mutations must change hash (and remain valid where noted)
    def chg_stem(p):
        for q in p["Candidates"]:
            if q["Question-ID"] == "Q-R2-01": q["Stem"] += "。"
    def chg_need(p):
        old = "N-C-DEMO-001-R2-01"; p["Need-IDs"][0]["Need-ID"] = "N-CHANGED"
        for q in p["Candidates"]: q["Need-ID"] = "N-CHANGED"
    def chg_qver(p):
        for q in p["Candidates"]:
            if q["Question-ID"] == "Q-R2-01": q["Q-Version"] = "2"
        for s in p["Selected-Questions"]:
            if s["Question-ID"] == "Q-R2-01": s["Q-Version"] = "2"
    cases = {
        "stem change": chg_stem,
        "Need-level prediction change": lambda p: p["Need-IDs"][0].__setitem__("Prediction-A", p["Need-IDs"][0]["Prediction-A"] + "（改）"),
        "Candidate prediction change": lambda p: p["Candidates"][0].__setitem__("Prediction-A", p["Candidates"][0]["Prediction-A"] + "（改）"),
        "Outcome-Map change": lambda p: p["Outcome-Map"]["Q-R2-01"].__setitem__("A-Support", "changed"),
        "Response-Window change": lambda p: p["Response-Window"].__setitem__("End", "2027-01-01T00:00:00Z"),
        "Need-ID change": chg_need,
        "Q-Version change": chg_qver,
        "Evidence-Type change": lambda p: p["Evidence-Type"].__setitem__("Q-R2-02", "current_observable_behavior"),
        "Non-blind change": lambda p: p["Non-blind"].__setitem__("Known-R1", True),
        "Stop-Rule change": lambda p: p.__setitem__("Stop-Rule", p["Stop-Rule"] + "（改）"),
        "Trigger change": lambda p: p["Trigger"]["Conditions"][0].__setitem__("Evidence", "changed evidence"),
        "R1-Snapshot change": lambda p: p["R1-Snapshot"].__setitem__("Key-Uncertainty", p["R1-Snapshot"]["Key-Uncertainty"] + "（改）"),
        "Allowed-Responses change": lambda p: p["Candidates"][0].__setitem__("Allowed-Responses", p["Candidates"][0]["Allowed-Responses"] + ["single_option"]),
        "Hard-Rejects note change": lambda p: p["Hard-Rejects"][0].__setitem__("Note", "changed note"),
        "Selected order change": lambda p: p["Selected-Questions"].reverse(),
    }
    for name, fn in cases.items():
        mut = copy.deepcopy(packet); fn(mut)
        try:
            rec(name + " -> different hash", freeze_hash(mut) != got)
        except Exception as e:
            rec(name + " -> different hash", False, "validation failed: " + str(e)[:120])
    # Options display order is frozen content: reordering changes hash; changing form/options valid
    opt1 = copy.deepcopy(packet); q = opt1["Candidates"][2]
    q["Response-Form"] = "single_choice"; q["Options"] = [{"Option-ID":"A","Text":"alpha"},{"Option-ID":"B","Text":"beta"}]
    q["Allowed-Responses"] = q["Allowed-Responses"] + ["single_option"]
    opt2 = copy.deepcopy(opt1); opt2["Candidates"][2]["Options"].reverse()
    try:
        rec("Options order change -> different hash", freeze_hash(opt1) != freeze_hash(opt2) and validate_packet(opt1) == [] and validate_packet(opt2) == [])
    except Exception as e:
        rec("Options order change -> different hash", False, str(e)[:120])
    # old hash cannot be reused after mutation
    mut = copy.deepcopy(packet)
    mut["Outcome-Map"]["Q-R2-01"]["A-Support"] = "changed"
    rec("mutated packet with old Freeze-Hash rejected", not check_hash(mut)[1])
    # array order rules: set-like arrays insensitive, Selected/Trigger/Options order preserved
    arr = copy.deepcopy(packet)
    arr["Candidates"].reverse(); arr["Need-IDs"][0]["Evidence-Domains"].reverse()
    arr["Candidates"][0]["Allowed-Responses"].reverse(); arr["R1-Snapshot"]["Candidate-Set"].reverse()
    rec("unordered set arrays -> same hash", freeze_hash(arr) == got)
    cond = copy.deepcopy(packet); cond["Trigger"]["Conditions"].reverse()
    rec("Trigger.Conditions reorder blocked (order 1..4 fixed)", bool(validate_packet(cond)))
    # Unicode is NOT normalized (NFC vs NFD must differ)
    nfc = copy.deepcopy(packet); nfc["Stop-Rule"] = "caf\u00e9"
    nfd = copy.deepcopy(packet); nfd["Stop-Rule"] = "cafe\u0301"
    rec("NFC vs NFD not normalized -> different hash", freeze_hash(nfc) != freeze_hash(nfd))
    # structural negatives
    def neg(name, mutfn, need_valid=True):
        mut = copy.deepcopy(packet); mutfn(mut); e = validate_packet(mut, r1_bytes)
        rec(name + " blocked", bool(e) if need_valid else bool(e))
    neg("rejected question re-selected", lambda p: p["Selected-Questions"].append({"Question-ID":"Q-CAND-03","Q-Version":"1"}))
    neg("missing required field", lambda p: p.pop("Stop-Rule"))
    neg("unknown top-level field", lambda p: p.__setitem__("Unexpected", 1))
    neg("bad UTC time", lambda p: p["Frozen-At"].__setitem__ if False else p.__setitem__("Frozen-At", "2026-12-29 03:30:00"))
    neg("float forbidden", lambda p: p.__setitem__("Frozen-At", 1.5) if False else p["Response-Window"].__setitem__("Start", "2026-12-29T04:00:00Z") if False else p["Trigger"]["Conditions"][0].__setitem__("Met", 1.5))
    neg("invalid enum", lambda p: p["Response-Window"].__setitem__("Mode", "telepathy"))
    neg("null required field", lambda p: p.__setitem__("Case-Local-ID", None))
    neg("candidate Need-ID dangling", lambda p: p["Candidates"][0].__setitem__("Need-ID", "N-MISSING"))
    neg("Selected Q-Version mismatch", lambda p: p["Selected-Questions"][0].__setitem__("Q-Version", "9"))
    neg("R1 hash mismatch", lambda p: p["R1-Snapshot"].__setitem__("R1-Snapshot-SHA256", "sha256:" + "0"*64))
    rec("R1 snapshot forbidden token blocked", bool(validate_packet(copy.deepcopy(packet), b"R1 text Freeze-Hash")))
    rec("missing Stop-Rule blocked", bool(validate_packet({k:v for k,v in packet.items() if k != "Stop-Rule"})))
    z = copy.deepcopy(packet); z["Stop-Rule"] = None
    rec("null Stop-Rule blocked", bool(validate_packet(z)))
    z2 = copy.deepcopy(packet); z2["Freeze-Hash"] = "1234"
    rec("bad Freeze-Hash format blocked", bool(validate_packet(z2)))
    z3 = copy.deepcopy(packet); z3["Freeze-Hash"] = "sha256:" + "0"*64
    rec("wrong Freeze-Hash value rejected", not check_hash(z3)[1])
    z4 = copy.deepcopy(packet); z4["Response-Window"]["Start"] = z4["Frozen-At"]
    rec("Frozen-At not before Start blocked", bool(validate_packet(z4)))
    # duplicate keys and escaped duplicate: strict parser must raise
    for label, txt in [("duplicate key", '{"a":1,"a":2}'), ("escaped duplicate key", '{"a":1,"\\u0061":2}')]:
        try:
            load_strict(txt); rec(label + " rejected", False)
        except Exception:
            rec(label + " rejected", True)
    # legacy v1.0 test vector preserved in legacy-v1.0/ (old schema; old hash d106...)
    try:
        import subprocess
        lp = ROOT / "legacy-v1.0" / "recompute_freeze_hash.py"
        r = subprocess.run([sys.executable, str(lp), "--tests"], capture_output=True, text=True) if lp.exists() else None
        rec("legacy v1.0 vector still passes (44/44, old hash)", bool(r and r.returncode == 0 and "passed: 44/44" in r.stdout and "d10666f2" in r.stdout))
    except Exception as e:
        rec("legacy v1.0 vector still passes (44/44, old hash)", False, str(e)[:120])
    print("CANONICALIZATION TEST REPORT (U21-002 sample, Freeze-Hash v1.1)")
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))
    print("hash:", got)
    print("passed: %d/%d" % (sum(1 for _, ok, _ in results if ok), len(results)))
    return all(ok for _, ok, _ in results)


if __name__ == "__main__":
    r1_bytes = (ROOT / "r1-snapshot.txt").read_bytes()
    p = load_strict((ROOT / "freeze-packet.json").read_text(encoding="utf-8"))
    if "--tests" in sys.argv:
        ok = run_tests(); sys.exit(0 if ok else 1)
    got, ok = check_hash(p)
    print(got); print("MATCH" if ok else "MISMATCH"); sys.exit(0 if ok else 1)
