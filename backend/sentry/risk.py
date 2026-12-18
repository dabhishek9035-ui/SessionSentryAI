"""Scoring happens under the session lock, before the requested action runs."""

import hmac
import math
import pickle
from datetime import timedelta
from pathlib import Path

from psycopg2.extras import Json

from .db import audit, enqueue, one, rows
from .lifecycle import hold, settle

FEATURES = (
    "actions",
    "categories",
    "error_ratio",
    "elapsed",
    "changes",
    "new_browser",
    "new_export",
    "direct_export",
)
VERSION = "iforest-1"


def signature(key, payload):
    if len(key) < 32:
        raise ValueError("Missing model signing key")
    derived = hmac.digest(key.encode(), b"sentry-model-signing-v1", "sha256")
    return hmac.digest(derived, payload, "sha256")


class Detector:
    def __init__(self, path, key):
        self.artifact = None
        if path and Path(path).is_file():
            try:
                raw = Path(path).read_bytes()
                tag, payload = raw[:32], raw[32:]
                # Authenticate the exact bytes before deserializing a trusted local artifact.
                if not hmac.compare_digest(tag, signature(key, payload)):
                    return
                model = pickle.loads(payload)
                if model["version"] == VERSION and model["features"] == FEATURES:
                    self.artifact = model
                    self.bonus(dict.fromkeys(FEATURES, 0))
            except Exception:
                self.artifact = None

    def bonus(self, features):
        if not self.artifact:
            return 0, None
        from bisect import bisect_right

        try:
            score = -float(
                self.artifact["model"].score_samples([[features[name] for name in FEATURES]])[0]
            )
            reference = self.artifact["reference"]
            if not math.isfinite(score) or not reference:
                raise ValueError("Invalid score or calibration")
            percentile = bisect_right(reference, score) / len(reference)
            return (10 if percentile >= 0.99 else 5 if percentile >= 0.95 else 0), percentile
        except Exception:
            self.artifact = None
            return 0, None


def history(cur, uid):
    fixed = one(cur, "SELECT fixed_baseline FROM users WHERE id=%s", uid)["fixed_baseline"]
    if fixed:
        return fixed
    stats = one(
        cur,
        """
        WITH windows AS (
            SELECT s.id, s.browser, e.action,
                count(*) OVER (PARTITION BY s.id ORDER BY e.at
                    RANGE BETWEEN interval '60 seconds' PRECEDING AND CURRENT ROW) AS n
            FROM sessions s JOIN session_events e ON s.id=e.session_id
            WHERE s.user_id=%s AND s.trusted
        ), peaks AS (
            SELECT id,browser,max(n) AS peak,bool_or(action='export') AS exported
            FROM windows GROUP BY id,browser
        )
        SELECT count(*) AS samples,array_agg(DISTINCT browser) AS browsers,
               bool_or(exported) AS exported,
               percentile_disc(0.95) WITHIN GROUP (ORDER BY peak) AS p95 FROM peaks""",
        uid,
    )
    return dict(stats)


def extract(cur, session, now, action, network, baseline):
    sid = session["id"]
    recent = rows(
        cur,
        """SELECT action,status,host(network) AS network FROM session_events
                          WHERE session_id=%s AND at>=%s ORDER BY at,id""",
        sid,
        now - timedelta(seconds=60),
    )
    previous = one(
        cur,
        """SELECT host(network) AS network FROM session_events
                        WHERE session_id=%s AND at<%s ORDER BY at DESC,id DESC LIMIT 1""",
        sid,
        now - timedelta(seconds=60),
    )
    initial = previous["network"] if previous else session["network"].split("/")[0]
    networks = [initial] + [e["network"] for e in recent] + [network.split("/")[0]]
    learning = baseline["samples"] < 5
    direct = action == "export" and not one(
        cur,
        """SELECT 1 FROM session_events
            WHERE session_id=%s AND action='grades' AND status=200 LIMIT 1""",
        sid,
    )
    return dict(
        actions=len(recent) + 1,
        categories=len({e["action"] for e in recent} | {action}),
        error_ratio=sum(e["status"] >= 400 for e in recent) / max(len(recent), 1),
        elapsed=max(0, int((now - session["started_at"]).total_seconds())),
        changes=sum(a != b for a, b in zip(networks, networks[1:])),
        new_browser=int(not learning and session["browser"] not in baseline["browsers"]),
        new_export=int(not learning and action == "export" and not baseline["exported"]),
        direct_export=int(direct),
    )


def evaluate(f, baseline, detector):
    rules = {}
    if f["new_browser"]:
        rules["new_browser"] = 15
    if f["changes"] >= 2:
        rules["network_changes"] = 20
    threshold = 30 if baseline["samples"] < 5 else max(20, baseline["p95"] + 1)
    if f["actions"] >= threshold:
        rules["burst"] = 30
    if f["new_export"]:
        rules["unusual_export"] = 25
    if f["direct_export"]:
        rules["direct_export"] = 10

    bonus, rank = detector.bonus(f)
    points = sum(rules.values())
    score = min(100, points + bonus)
    if points >= 90 and "burst" in rules and "unusual_export" in rules:
        decision = "critical"
    elif score >= 60 and len(rules) >= 2:
        decision = "challenge"
    elif score >= 30:
        decision = "warn"
    else:
        decision = "allow"
    return dict(
        decision=decision,
        score=score,
        rules=rules,
        rule_points=points,
        features=f,
        baseline=baseline,
        model_points=bonus,
        model_percentile=rank,
        model_version=VERSION if rank is not None else None,
        policy_version=1,
    )


def retry_allowed(cur, sid, now, action, evidence):
    incident = one(
        cur,
        """SELECT id,evidence FROM incidents WHERE session_id=%s
            AND outcome='approved' AND NOT retry_used AND resolved_at>%s
            ORDER BY resolved_at DESC LIMIT 1""",
        sid,
        now - timedelta(minutes=5),
    )
    if not incident:
        return False
    old = incident["evidence"]
    if old["resource"] != action or not set(evidence["rules"]) <= set(old["rules"]):
        return False
    cur.execute("UPDATE incidents SET retry_used=true WHERE id=%s", (incident["id"],))
    audit(cur, sid, now, "manual_retry")
    return True


def monitor(cur, session, now, action, network, detector):
    sid, uid = session["id"], session["user_id"]
    baseline = history(cur, uid)
    features = extract(cur, session, now, action, network, baseline)
    evidence = evaluate(features, baseline, detector)
    evidence["resource"] = action
    decision = evidence["decision"]
    if decision != "critical" and retry_allowed(cur, sid, now, action, evidence):
        decision = "allow"
    if decision == "warn" and one(
        cur,
        """SELECT 1 FROM incidents WHERE session_id=%s
        AND action='warn' AND at>%s AND evidence->'rules'=%s::jsonb LIMIT 1""",
        sid,
        now - timedelta(seconds=60),
        Json(evidence["rules"]),
    ):
        decision = "allow"

    status = {"challenge": 423, "critical": 401}.get(decision, 200)
    cur.execute(
        """INSERT INTO session_events(session_id,at,action,network,status,risk)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
        (sid, now, action, network, status, evidence["score"]),
    )
    cur.execute(
        "UPDATE sessions SET risk=%s,last_seen=%s WHERE id=%s", (evidence["score"], now, sid)
    )
    if decision != "allow":
        outcome = {"challenge": "sending", "critical": "critical", "warn": "warned"}[decision]
        iid = one(
            cur,
            """INSERT INTO incidents(session_id,at,score,evidence,action,outcome,resolved_at)
                  VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            sid,
            now,
            evidence["score"],
            Json(evidence),
            decision,
            outcome,
            None if decision == "challenge" else now,
        )["id"]
        if decision == "critical":
            settle(cur, session, now, "critical")
        elif decision == "challenge":
            hold(cur, session, iid, now)
        if decision in ("challenge", "critical"):
            enqueue(cur, uid, decision, now, iid)
    return status, evidence
