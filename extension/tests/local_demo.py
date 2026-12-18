"""Interactive, disposable demo. Run with python extension/tests/local_demo.py."""
import secrets
import socketserver
import sys
import tempfile
import threading
from pathlib import Path

from flask import Flask, Response, render_template_string, request
from psycopg2.extras import Json
from werkzeug.serving import make_server

backend = Path(__file__).resolve().parents[2] / "backend"
sys.path[:0] = [str(backend), str(backend / "tests")]
from cluster import cluster
from conftest import Inbox, Quiet
from sentry.api import PASSWORDS, create_app
from sentry.train import train
from sentry.worker import run

ORIGIN = "http://127.0.0.1:5000"
STYLE = """
body{font:16px/1.5 system-ui;background:#f4f6fa;color:#17213c;margin:6vh auto;padding:0 20px;max-width:640px}
section{background:white;border:1px solid #dde2ee;padding:22px;border-radius:16px;margin:15px 0}
a,button{color:#304fce;font-weight:600}button{cursor:pointer;padding:10px;border:1px solid #ccd5e9;border-radius:9px;background:white}
h1{letter-spacing:-.04em}h3{margin:0}small{color:#53607a}p{overflow-wrap:anywhere}output{display:block;margin-top:18px}
"""
MAIL = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Test inbox · SessionSentry</title><style>{{style|safe}}</style>
<small>SESSIONSENTRY / LOCAL DEMO</small><h1>Test inbox</h1>
<p>Local messages only. <a href="/">Refresh inbox</a> after triggering a challenge.</p>
{% for m,body,link in messages %}
<section><small>{{m['To']}} · {{m['Date'] or 'Test message'}}</small>
<h3>{{m['Subject']}}</h3><p>{{body}}</p>
{% if link %}<a href="{{link}}" target="_blank" rel="noreferrer">Review activity →</a>{% endif %}</section>
{% else %}<section>No messages yet.</section>{% endfor %}"""
SCENARIOS = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scenarios · SessionSentry</title><style>{{style|safe}}</style>
<small>SESSIONSENTRY / LOCAL DEMO</small><h1>Test a risk scenario</h1>
<p>Start with a fresh <a href="/" target="_blank">portal sign-in</a> for each run.
Use the password <b>Demo-Portal-2026</b> for these disposable accounts.</p>
<section><h3>student@example.test</h3>
<p>Chrome is familiar. A direct export is unusual. A burst before the export pauses access for email review.</p>
<button data-run="low">Low risk</button> <button data-run="warn">Warning</button>
<button data-run="hold">Email challenge</button></section>
<section><h3>critical@example.test</h3><p>Chrome is unfamiliar. Simulate two network changes, a request burst and a direct export. This will sign out this session immediately.</p>
<button data-run="critical">Critical block</button></section>
<output role="status"></output><script src="/demo-actions.js"></script>"""
ACTIONS = """
const output=document.querySelector("output");
const buttons=document.querySelectorAll("button");
for(const button of buttons)button.onclick=async()=>{
 buttons.forEach(b=>b.disabled=true);
 try{
  const scenario=button.dataset.run,critical=scenario==="critical";
  const status=await fetch("/api/session/status").then(r=>r.json());
  const email=(critical?"critical":"student")+"@example.test";
  if(status.email!==email){output.textContent="Sign in to the portal as "+email+" first. Finish any open review.";return}
  const n=critical||scenario==="hold"?20:1;
  for(let i=0;i<n;i++){
   output.textContent="Sending action "+(i+1)+" of "+n+"…";
   const action=scenario==="low"?"profile":i===n-1?"export":"courses";
   const body=critical?{demo_network:i<10?"A":i<19?"B":"C"}:{};
   const response=await fetch("/api/portal/"+action,{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":status.csrf},body:JSON.stringify(body)});
   const result=await response.json();
   if(!response.ok){output.textContent=result.error==="critical_block"?"Critical block. Sign in again to review the incident.":response.status===423?"Access paused. Refresh the test inbox now.":result.error;return}
   output.textContent="Action completed. Risk score "+result.score+" / 100. Check the extension dashboard.";
  }
 }catch{output.textContent="Could not reach the demo."}
 finally{buttons.forEach(b=>b.disabled=false)}
};
"""


def demo(url, folder, smtp):
    key = secrets.token_hex(32)
    model = Path(folder) / "model.sentrymodel"
    train(model, key)
    app = create_app(dict(LOCAL_DEMO=True, DATABASE_URL=url, SECRET_KEY=key, MODEL_PATH=model,
                          PORTAL_ORIGIN=ORIGIN, REVIEW_URL=ORIGIN+"/review", SMTP_TLS=False,
                          SMTP_HOST="127.0.0.1", SMTP_PORT=smtp.server_address[1], SMTP_USER=None,
                          MAIL_FROM="demo@example.test", EXTENSION_ORIGIN=None,
                          TRUSTED_HOSTS=["127.0.0.1"]))
    db = app.extensions["database"]
    db.migrate()
    with db.transaction() as cur:
        now = db.now(cur)
        for name, family in (("student","Chrome"),("critical","Firefox")):
            cur.execute("""INSERT INTO users(email,password_hash,created_at,verified_at,fixed_baseline)
                           VALUES (%s,%s,%s,%s,%s)""",
                        (name+"@example.test",PASSWORDS.hash("Demo-Portal-2026"),now,now,
                         Json(dict(samples=8,browsers=[family],exported=False,p95=6))))

    @app.get("/scenarios")
    def scenarios():
        return render_template_string(SCENARIOS, style=STYLE)

    @app.get("/demo-actions.js")
    def actions():
        return Response(ACTIONS, mimetype="application/javascript")

    inbox = Flask("test_inbox")
    inbox.config["TRUSTED_HOSTS"] = ["127.0.0.1"]

    @inbox.get("/")
    def messages():
        items = []
        for msg in reversed(smtp.messages):
            body, _, link = msg.get_content().partition(ORIGIN+"/review#code=")
            items.append((msg,body,ORIGIN+"/review#code="+link.strip() if link else None))
        return render_template_string(MAIL, style=STYLE, messages=items)

    def protect(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'"
        )
        return response

    inbox.after_request(protect)
    app.after_request_funcs[None].insert(0,lambda response: protect(response) if
        request.endpoint=="scenarios" else response)
    smtp.messages, smtp.fail = [], False
    servers = [smtp, make_server("127.0.0.1",8025,inbox,request_handler=Quiet),
               make_server("127.0.0.1",5000,app,threaded=True,request_handler=Quiet)]
    for server in servers:
        threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        print("Demo running at "+ORIGIN+" and inbox at http://127.0.0.1:8025",flush=True)
        run(db,app.config)
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
        db.pool.closeall()


if __name__ == "__main__":
    with cluster() as pg, tempfile.TemporaryDirectory() as temp, socketserver.TCPServer(
        ("127.0.0.1",0),Inbox
    ) as inbox:
        demo(pg,temp,inbox)
