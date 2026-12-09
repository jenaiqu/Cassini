"""Scoped desktop job display and controls backed by the Quasar operations service."""
from datetime import datetime, timezone
from tkinter import messagebox, ttk

from skevro.widgets import AMBER, AQUA, GREEN, MUTED, ROSE, button, field, heading, rows, show, table, text_box

STATES = ("proposed", "awaiting_approval", "queued", "running")


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if value else "—"


class Jobs:
    def __init__(self, app, parent):
        self.app, self.scope = app, ""
        heading(parent, "Operations", "Scoped jobs, permission requests and audit history")
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 8))
        self.project = field(bar, "Project")
        self.summary = ttk.Label(parent, text="Enter a project or inspect the default scope.")
        self.summary.pack(anchor="w")
        split = ttk.Panedwindow(parent, orient="horizontal", style="Work.TPanedwindow")
        split.pack(fill="both", expand=True, pady=(7, 0))
        queue, inspector = ttk.Frame(split), ttk.Frame(split, padding=(10, 0))
        split.add(queue, weight=3)
        split.add(inspector, weight=2)
        self.tree = table(queue, [("cap", "Capability", 120), ("state", "State", 102),
                                 ("created", "Created (UTC)", 140)])
        self.inspectors = {}
        tabs = ttk.Notebook(inspector)
        tabs.pack(fill="both", expand=True)
        for label in ("Overview", "Attempts", "Audit"):
            view = ttk.Frame(tabs)
            tabs.add(view, text=label)
            self.inspectors[label] = text_box(view, height=6, framed=False)
        self.detail = self.inspectors["Overview"]
        for state, color in (("running", AQUA), ("completed", GREEN), ("failed", ROSE),
                             ("cancelled", MUTED), ("awaiting_approval", AMBER), ("recovery_required", AMBER)):
            self.tree.tag_configure(state, foreground=color)
        self.tree.bind("<<TreeviewSelect>>", self.inspect)
        button(bar, "Refresh", self.load)
        self.queue = button(bar, "Queue", lambda: self.action("queue"))
        self.cancel = button(bar, "Cancel job", lambda: self.action("cancel"))
        self.controls(None)

    def controls(self, state):
        self.queue.state(["!disabled" if state == "proposed" else "disabled"])
        self.cancel.state(["!disabled" if state in STATES else "disabled"])

    def load(self, selected=None, key=None):
        selected = self.project.get() if selected is None else selected

        def display(result):
            self.scope = selected
            worker = result["scheduler"]
            status = "Active" if worker["live"] else "Paused" if worker["paused"] else "Offline"
            self.summary.configure(text=f"Worker {status}  ·  {worker['profile']}  ·  {len(result['jobs'])} displayed jobs")
            rows(self.tree, [(job["id"], (job["cap"], job["state"], utc(job["created"])))
                             for job in result["jobs"]])
            for job in result["jobs"]:
                self.tree.item(job["id"], tags=(job["state"],))
            self.controls(None)
            for widget in self.inspectors.values():
                show(widget, "")
            show(self.detail, "Select a job for progress, authorization and audit. Owner approvals use Quasar CLI.")
            self.app.watch_events(result["scope"], result["owner"], result["events"])
            if key and self.tree.exists(key):
                self.tree.selection_set(key)
                self.tree.see(key)

        self.app.run("Read operations", lambda: self.app.core.operations(selected), display)

    def inspect(self, _event):
        self.controls(None)
        if not self.tree.selection():
            return
        key, scope = self.tree.selection()[0], self.scope

        def display(result):
            if self.tree.selection() == (key,) and self.scope == scope:
                self.controls(result["job"]["state"])
                detail = job_detail(result)
                for panel, record in (("Overview", {part: detail[part] for part in ("Timeline", "job", "authorization")}),
                                      ("Attempts", result["attempts"]), ("Audit", result["audit"])):
                    show(self.inspectors[panel], record)

        self.app.run("Inspect job", lambda: self.app.core.inspect_job(scope, key), display)

    def action(self, command):
        if not self.tree.selection():
            return
        key, scope = self.tree.selection()[0], self.scope
        verb = "Queue" if command == "queue" else "Cancel"
        if messagebox.askyesno(f"{verb} job", f"{verb} {key} in {scope or 'the default project'}?",
                               parent=self.app.root):
            self.app.run(f"{verb} job", lambda: self.app.core.job_control(scope, key, command),
                         lambda _: self.load(scope, key))


def job_detail(result: dict) -> dict:
    attempts, events = result["attempts"], result["audit"]
    last = max(attempts, key=lambda attempt: attempt["started"], default={})
    job = result["job"]
    terminal = next((event for event in events if event["kind"] == job["state"]), {})
    completed = last.get("finished") or (terminal.get("at") if job["state"] not in STATES else None)
    timeline = {"created_utc": utc(job["created"]), "latest_attempt_started_utc": utc(last.get("started")),
                "latest_attempt_or_job_finished_utc": utc(completed),
                "progress": last.get("disposition", job["state"]),
                "latest_audit_event": events[0]["kind"] if events else None}
    return {"Timeline": timeline, **result}
