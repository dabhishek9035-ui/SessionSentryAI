from datetime import timedelta

from flask import g, jsonify, request

from .db import one, rows


def reports(app, authenticated):
    def page(sql, *args):
        limit = min(100, max(1, request.args.get("limit", 25, type=int)))
        offset = max(0, request.args.get("offset", 0, type=int))
        return jsonify(items=rows(g.cur, sql + " LIMIT %s OFFSET %s", *args, limit, offset))

    @app.get("/api/sessions")
    @authenticated
    def sessions():
        return page(
            """SELECT id,browser,started_at,last_seen,expires_at,state,reason,ended_at,
                      risk,id=%s AS current_session FROM sessions
                      WHERE user_id=%s ORDER BY started_at DESC,id""",
            g.session["id"],
            g.session["user_id"],
        )

    @app.get("/api/events")
    @authenticated
    def events():
        return page(
            """SELECT e.id,e.session_id,e.at,e.action,e.status,e.risk
                       FROM session_events e JOIN sessions s ON s.id=e.session_id
                       WHERE s.user_id=%s ORDER BY e.at DESC,e.id DESC""",
            g.session["user_id"],
        )

    @app.get("/api/incidents")
    @authenticated
    def incidents():
        return page(
            """SELECT i.*,f.label FROM incidents i JOIN sessions s ON s.id=i.session_id
                    LEFT JOIN alert_feedback f ON f.incident_id=i.id WHERE s.user_id=%s
                    AND (%s='' OR i.outcome=%s) ORDER BY i.at DESC,i.id""",
            g.session["user_id"],
            request.args.get("outcome", ""),
            request.args.get("outcome", ""),
        )

    @app.get("/api/incidents/<uuid:iid>")
    @authenticated
    def details(iid):
        incident = one(
            g.cur,
            """SELECT i.*,f.label,f.updated_at,c.sent_at,c.deadline,c.decided_at,
                       j.status AS mail_status FROM incidents i JOIN sessions s ON s.id=i.session_id
                       LEFT JOIN alert_feedback f ON f.incident_id=i.id
                       LEFT JOIN challenges c ON c.incident_id=i.id
                       LEFT JOIN mail_jobs j ON j.incident_id=i.id
                       WHERE s.user_id=%s AND i.id=%s""",
            g.session["user_id"],
            str(iid),
        )
        if not incident:
            return jsonify(error="not_found"), 404
        incident["timeline"] = rows(
            g.cur,
            """SELECT at,event FROM audit_events
                                      WHERE session_id=%s ORDER BY id""",
            incident["session_id"],
        )
        return jsonify(incident)

    @app.put("/api/incidents/<uuid:iid>/feedback")
    @authenticated
    def feedback(iid):
        label = g.body.get("label")
        if label not in ("false_positive", "unrecognized", "unsure"):
            return jsonify(error="invalid_label"), 400
        result = one(
            g.cur,
            """INSERT INTO alert_feedback(incident_id,owner_id,label,updated_at)
                     SELECT i.id,s.user_id,%s,%s FROM incidents i JOIN sessions s ON s.id=i.session_id
                     WHERE s.user_id=%s AND i.id=%s AND i.resolved_at IS NOT NULL
                     ON CONFLICT(incident_id) DO UPDATE SET label=excluded.label,
                     updated_at=excluded.updated_at RETURNING label,updated_at""",
            label,
            g.now,
            g.session["user_id"],
            str(iid),
        )
        return jsonify(result) if result else (jsonify(error="not_found"), 404)

    @app.get("/api/summary")
    @authenticated
    def summary():
        interval = request.args.get("range", "24h")
        if interval not in ("24h", "7d"):
            return jsonify(error="invalid_range"), 400
        since = g.now - timedelta(days=7 if interval == "7d" else 1)
        uid = g.session["user_id"]
        counts = one(
            g.cur,
            """SELECT count(*) FILTER (WHERE state='active' AND expires_at>%s)
                     AS active_sessions FROM sessions WHERE user_id=%s""",
            g.now,
            uid,
        )
        counts.update(
            one(
                g.cur,
                """SELECT count(*) AS portal_actions FROM session_events e
                          JOIN sessions s ON s.id=e.session_id WHERE s.user_id=%s AND e.at>=%s""",
                uid,
                since,
            )
        )
        counts.update(
            one(
                g.cur,
                """SELECT count(*) FILTER (WHERE action='challenge') AS challenges
                     FROM incidents i JOIN sessions s ON s.id=i.session_id
                     WHERE s.user_id=%s AND i.at>=%s""",
                uid,
                since,
            )
        )
        blocked = rows(
            g.cur,
            """SELECT i.outcome,count(DISTINCT s.id) AS total,
                        count(f.label) AS reviewed,
                        count(*) FILTER (WHERE f.label='false_positive') AS false_positives
                        FROM incidents i JOIN sessions s ON s.id=i.session_id
                        LEFT JOIN alert_feedback f ON f.incident_id=i.id
                        WHERE s.user_id=%s AND i.resolved_at>=%s
                        AND i.outcome IN ('critical','denied','timeout','email_unavailable')
                        GROUP BY i.outcome""",
            uid,
            since,
        )
        counts["by_reason"] = {r["outcome"]: r["total"] for r in blocked}
        counts["blocked"] = sum(counts["by_reason"].values())
        reviewed = sum(r["reviewed"] for r in blocked)
        fp = sum(r["false_positives"] for r in blocked)
        counts.update(
            reviewed=reviewed,
            unreviewed=counts["blocked"] - reviewed,
            false_positives=fp,
            reported_share=fp / reviewed if reviewed else None,
        )
        counts["trend"] = rows(
            g.cur,
            """SELECT date_trunc('hour',e.at) AS hour,
                        max(e.risk) AS peak,count(*) AS actions FROM session_events e
                        JOIN sessions s ON s.id=e.session_id WHERE s.user_id=%s AND e.at>=%s
                        GROUP BY hour ORDER BY hour""",
            uid,
            since,
        )
        return jsonify(counts)
