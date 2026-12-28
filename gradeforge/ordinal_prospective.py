"""Prospective research evidence. No production authorization is granted here."""
import json
import time
from datetime import datetime, timezone
from .ordinal_registry import digest, encode
from .ordinal_release import POLICY_VERSION, assess
from . import ordinal_model as om
from . import gem_model as gm
from . import ordinal_leakage as leakage

class ProspectiveRegistry:
    def __init__(self, registry):
        self.registry=registry
        self.ds=registry.ds
        self.store=registry.store
        with self.store._conn() as c:
            for table in ("prospective_protocols","prospective_predictions","prospective_outcomes","prospective_reports"):
                c.execute(f"CREATE TABLE IF NOT EXISTS {table}(id TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL)")
                for op in ("UPDATE","DELETE"):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable prospective evidence'); END")
    def _put(self,c,table,key,payload):
        c.execute(f"INSERT INTO {table} VALUES (?,?,?)",(key,encode(payload),digest(payload)))
    def _get(self,c,table,key):
        row=c.execute(f"SELECT payload,sha FROM {table} WHERE id=?",(key,)).fetchone()
        if not row: raise ValueError("Missing prospective evidence")
        value=json.loads(row["payload"])
        if digest(value)!=row["sha"]: raise ValueError("Prospective evidence integrity failure")
        return value
    def preregister(self,version,*,target_n,reviewer):
        if type(target_n) is not int or target_n<200 or not reviewer.strip():
            raise ValueError("Protocol requires at least 200 cards and a reviewer")
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM ordinal_versions WHERE id=?",(version,)).fetchone()
            if not row or row["status"]!="research_evaluated": raise ValueError("Evaluated candidate required")
            model=json.loads(row["model"])
            report=json.loads(row["evaluation"])
            seal=c.execute("SELECT * FROM ordinal_seals WHERE version=?",(version,)).fetchone()
            if not seal or digest(model)!=seal["model_sha"] or digest(report)!=seal["evaluation_sha"]:
                raise ValueError("Candidate evidence integrity failure")
            if any(self._get(c,"prospective_protocols",r[0])["version"]==version for r in c.execute("SELECT id FROM prospective_protocols")):
                raise ValueError("Only one prospective protocol per model version")
            protocol=dict(version=version,snapshot=row["snapshot"],model_sha=digest(model),
                policy=POLICY_VERSION,target_n=target_n,reviewer=reviewer,created=time.time(),
                selection="consecutive eligible cards; no outcome-based exclusion")
            key=digest(protocol)
            self._put(c,"prospective_protocols",key,protocol)
            return key
    def freeze(self,protocol_id,uid,analysis_id):
        # Only server-stored analyses; never accept probabilities from a client.
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            protocol=self._get(c,"prospective_protocols",protocol_id)
            card=c.execute("SELECT * FROM cards WHERE card_uid=?",(uid,)).fetchone()
            sub=c.execute("SELECT * FROM submissions WHERE card_uid=?",(uid,)).fetchone()
            img=c.execute("SELECT * FROM card_images WHERE card_uid=? AND analysis_id=? AND phase='pre_grading'",(uid,analysis_id)).fetchone()
            if not card or card["origin"]!="real_physical_card" or card["excluded"] or not card["rights_attested"] or sub or not img:
                raise ValueError("Unsubmitted eligible real card with pre-grading analysis required")
            snap=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(protocol["snapshot"],)).fetchone()
            if not snap or digest(json.loads(snap["payload"]))!=protocol["snapshot"]:
                raise ValueError("Snapshot integrity failure")
            if any(r["card_uid"]==uid or r["group_key"]==card["group_key"] for r in json.loads(snap["payload"])):
                raise ValueError("Prospective cohort overlaps development cohort")
            if c.execute("SELECT 1 FROM ordinal_test_groups WHERE group_key=?",(card["group_key"],)).fetchone():
                raise ValueError("Previously tested group")
            existing=[self._get(c,"prospective_predictions",r[0]) for r in c.execute("SELECT id FROM prospective_predictions")]
            if any(r["card_uid"]==uid or r["group_key"]==card["group_key"] or r["analysis_id"]==analysis_id for r in existing):
                raise ValueError("Prospective card, group or analysis already enrolled")
            if sum(r["protocol"]==protocol_id for r in existing)>=protocol["target_n"]:
                raise ValueError("Protocol enrollment closed")
            row=c.execute("SELECT model FROM ordinal_versions WHERE id=?",(protocol["version"],)).fetchone()
            model=json.loads(row["model"])
            if digest(model)!=protocol["model_sha"]: raise ValueError("Model changed")
            rec=self.store.get(analysis_id)
            if not rec or not rec["result"].get("gem"): raise ValueError("Missing assessment")
            snap=gm.snapshot(rec["result"]["gem"],rec["result"])
            ceiling=snap["grade_ceiling"]["conservative"]
            prediction=om.research_distribution(model,snap["features"],ceiling)
            payload=dict(protocol=protocol_id,card_uid=uid,group_key=card["group_key"],
                analysis_id=analysis_id,card_type=card["card_type"],finish=card["finish"],
                snapshot=snap,prediction=prediction,frozen=time.time())
            key=digest(payload)
            leakage.reserve(c,[payload],"validation","prospective:"+protocol_id)
            self._put(c,"prospective_predictions",key,payload)
            return key
    def record_outcome(self,prediction_id):
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            p=self._get(c,"prospective_predictions",prediction_id)
            sub=c.execute("SELECT * FROM submissions WHERE card_uid=?",(p["card_uid"],)).fetchone()
            if not sub or sub["verification_status"]!="verified" or not sub["cert"] or not sub["verified_by"] or sub["cert_page_grade"]!=sub["grade"]:
                raise ValueError("Human-verified PSA certification required")
            if not sub["grade_date"] or sub["grade_date"]<=datetime.fromtimestamp(p["frozen"],timezone.utc).date().isoformat():
                raise ValueError("Professional grade date must follow prediction freeze date")
            if not sub["submitted_on"] or sub["submitted_on"]<=datetime.fromtimestamp(p["frozen"],timezone.utc).date().isoformat():
                raise ValueError("Submission date must follow prediction freeze date")
            protocol=self._get(c,"prospective_protocols",p["protocol"])
            if sub["verified_by"]==protocol["reviewer"]:
                raise ValueError("Independent outcome verifier required")
            outcome=dict(prediction=prediction_id,submission=dict(sub),recorded=time.time())
            self._put(c,"prospective_outcomes",prediction_id,outcome)
            return outcome

    def report(self,protocol_id):
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            report=self._report(c,protocol_id)
            existing=c.execute("SELECT id FROM prospective_reports WHERE id=?",(protocol_id,)).fetchone()
            if existing:
                if self._get(c,"prospective_reports",protocol_id)!=report:
                    raise ValueError("Prospective report changed")
            else:
                self._put(c,"prospective_reports",protocol_id,report)
            return report

    def _report(self,c,protocol_id):
        import numpy as np
        from .ordinal_statistics import scientific_metrics
        protocol=self._get(c,"prospective_protocols",protocol_id)
        predictions=[(r[0],self._get(c,"prospective_predictions",r[0])) for r in c.execute("SELECT id FROM prospective_predictions")]
        predictions=[(k,p) for k,p in predictions if p["protocol"]==protocol_id]
        if len(predictions)!=protocol["target_n"]:
            raise ValueError("Preregistered cohort not fully enrolled")
        rows=[]; probs=[]; labels=[]
        for key,p in predictions:
            outcome=self._get(c,"prospective_outcomes",key)
            sub=outcome["submission"]
            current=c.execute("SELECT * FROM submissions WHERE card_uid=?",(p["card_uid"],)).fetchone()
            if not current or dict(current)!=sub:
                raise ValueError("Verified outcome changed; prospective evidence invalid")
            rows.append(p)
            probs.append([p["prediction"]["probabilities"][str(g)] for g in range(1,11)])
            labels.append(sub["grade"])
        snapshot=self._get_snapshot(c,protocol["snapshot"])
        p=np.array(probs); y=np.array(labels)
        train=[r["psa_grade"] for r in snapshot if r["partition"]=="train"]
        if not train: raise ValueError("Missing training baseline")
        baseline=np.bincount(train,minlength=11)[1:]/len(train)
        metrics=scientific_metrics(p,y,baseline,rows)
        metrics.update(n=len(rows),mean_absolute_error=float(np.mean(np.abs(p.argmax(1)+1-y))),
                       per_grade=[dict(grade=g,n=int((y==g).sum())) for g in range(1,11)])
        report=dict(policy_version=protocol["policy"],metrics=metrics,
                    independent_registry_evidence=True,prospective_validation=True)
        return dict(report,protocol=protocol_id,version=protocol["version"],snapshot=protocol["snapshot"],
                    model_sha=protocol["model_sha"],release_gates=assess(report),production_authorized=False)

    def _get_snapshot(self,c,sid):
        row=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(sid,)).fetchone()
        if not row: raise ValueError("Missing development snapshot")
        value=json.loads(row["payload"])
        if digest(value)!=sid: raise ValueError("Snapshot integrity failure")
        return value
