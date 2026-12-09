"""Operator workspaces over real Quasar conversation and inspection calls."""
import json
import tkinter as tk
from datetime import datetime, timezone
from tkinter import simpledialog, ttk

from cassini.inference_diagnostics import reply_hint
from cassini.knowledge_types import KINDS

from skevro.inspector import core_panes
from skevro.transcript import Transcript
from skevro.widgets import BLACK, LINE, MONO, MUTED, WHITE, button, field, heading, rows, show, table, text_box


def core(app, parent):
    area, inspector = core_panes(app, parent)
    bar = ttk.Frame(area)
    bar.pack(fill="x", pady=(0, 7))
    history = ttk.Combobox(bar, state="readonly", width=28)
    history.pack(side="left", padx=(0, 7))
    transcript = Transcript(area)
    _conversation_controls(app, bar, transcript)

    def display(items):
        transcript.reset(items)
        inspector.show_conversation(app.conversation)

    def refresh():
        def loaded(result):
            items, model = result
            inspector.model(model)
            history.configure(values=[item["id"] for item in reversed(items)])
            history.set(app.conversation or "")
        app.run("Load conversations", lambda: (app.core.conversations(), app.core.chat_model()), loaded, quiet=True)

    def choose(_event=None):
        if app.pending is not None:
            history.set(app.conversation or "")
            return
        app.conversation = history.get() or None
        if app.conversation:
            key = app.conversation
            app.run("Open conversation", lambda: app.core.turns(key),
                    lambda items: (display(items), refresh()), quiet=True)
        else:
            transcript.empty("Start a conversation below.")
            inspector.show_conversation(None)

    button(bar, "New conversation", lambda: (history.set(""), choose()))
    _composer(app, area, transcript, history, refresh, inspector)
    history.bind("<<ComboboxSelected>>", choose)
    history.set(app.conversation or "")
    transcript.empty("Loading conversation…" if app.conversation else "Start a conversation below.")
    _restore_history(app, history, choose, refresh)


def _restore_history(app, history, choose, refresh):
    if app.closing:
        return
    if app.pending is not None:
        app.after(70, _restore_history, app, history, choose, refresh)
    elif history.get():
        choose()
    else:
        refresh()


def _conversation_controls(app, bar, transcript):
    view = transcript.view

    def find():
        if app.space != "Core":
            return
        needle = simpledialog.askstring("Find in conversation", "Find text in the visible conversation:",
                                        parent=app.root)
        if needle:
            start = "sel.last" if view.tag_ranges("sel") else "1.0"
            at = view.search(needle, start, nocase=True) or view.search(needle, "1.0", nocase=True)
            if at:
                view.tag_remove("sel", "1.0", "end")
                view.tag_add("sel", at, f"{at}+{len(needle)}c")
                view.see(at)
                view.focus_set()
            else:
                app.status.configure(text="No matching text in this conversation.")
    button(bar, "Find", find)
    app.root.bind("<Control-f>", lambda _: find())
    button(bar, "Latest", transcript.latest)


def _transcript(items):
    return "\n\n".join(f"YOU\n{item['request']}\n\nQUASAR\n{item['reply'] or '[' + item['status'] + ']'}"
                       for item in items)


def _composer(app, parent, transcript, history, refresh, inspector):
    composer = ttk.Frame(parent)
    composer.pack(fill="x", pady=(9, 0))
    ttk.Label(composer, text="Message", style="Muted.TLabel").pack(side="left", padx=(0, 8))
    prompt = ttk.Entry(composer)
    prompt.pack(side="left", fill="x", expand=True, padx=(0, 7))

    def send():
        message = prompt.get().strip()
        if not message:
            return
        conversation = app.conversation

        def retain(result):
            app.conversation = result["conversation_id"]

        def response(result):
            history.set(app.conversation)
            detail = _reply_detail(app, result)
            transcript.add("You", message)
            transcript.add("Quasar", detail)
            inspector.show_conversation(app.conversation)
            inspector.report(result)
            refresh()

        def failed(error):
            if not prompt.get():
                prompt.insert(0, message)
            app.status.configure(text="Message could not be sent")
            inspector.note("Request failed")
            app.alert(error)

        if app.run("Send message", lambda: app.core.send(message, conversation), response,
                   retain=retain, failure=failed):
            prompt.delete(0, "end")
            inspector.note("Generating…")

    button(composer, "Send", send)
    prompt.bind("<Return>", lambda _: send())
    app.root.bind("<Control-l>", lambda _: prompt.focus_set() if app.space == "Core" else None)


def _reply_detail(app, result):
    answer = (result.get("response") or {}).get("text")
    error = result.get("error")
    actions = {"no_free_target": "Connect a model in Systems to use Core.",
               "targets_exhausted": "Model unavailable. Check your model in Systems.",
               "provider_failed": "The model server rejected the request."}
    diagnostic = result.get("inference_diagnostics", {})
    if error or result["persistence_error"] or result["ledger_errors"]:
        app.console.append("Diagnostics", json.dumps(diagnostic))
    detail = answer or reply_hint(diagnostic) or actions.get(error, f"Inference ended with {error or 'no response'}.")
    if (result.get("response") or {}).get("finish_reason") == "length":
        detail += "\n\n[The model reached its output limit.]"
    if result["persistence_error"] or result["ledger_errors"]:
        detail += "\nOne or more records could not be saved."
    return detail


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M")


def operations(app, parent):
    heading(parent, "Operations", "Scoped jobs, permission requests and audit history")
    bar = ttk.Frame(parent)
    bar.pack(fill="x", pady=(0, 8))
    project = field(bar, "Project")
    summary = ttk.Label(parent, text="Enter a project or inspect the default scope.")
    summary.pack(anchor="w")
    tree = table(parent, [("cap", "Capability", 165), ("state", "State", 125),
                          ("created", "Created (UTC)", 140), ("id", "Job ID", 200)])
    details = text_box(parent, height=7)
    scope = [""]

    def load():
        selected = project.get()

        def display(result):
            scope[0] = selected
            worker = result["scheduler"]
            worker_state = "Active" if worker["live"] else "Paused" if worker["paused"] else "Offline"
            summary.configure(text=f"Worker {worker_state}  ·  {worker['profile']}  ·  {len(result['jobs'])} displayed jobs")
            rows(tree, [(job["id"], (job["cap"], job["state"], utc(job["created"]), job["id"])) for job in result["jobs"]])
            show(details, "Select a job to inspect permissions, attempts and audit.")
            app.watch_events(result["scope"], result["owner"], result["events"])
        app.run("Read operations", lambda: app.core.operations(selected), display)

    def inspect(_event):
        if tree.selection():
            key = tree.selection()[0]
            app.run("Inspect job", lambda: app.core.inspect_job(scope[0], key), lambda data: show(details, data))

    tree.bind("<<TreeviewSelect>>", inspect)
    button(bar, "Refresh", load)
    ttk.Label(bar, text="Owner approvals remain in Quasar CLI.", style="Muted.TLabel").pack(side="left", padx=10)


def projects(app, parent):
    heading(parent, "Projects", "Mission progress, checkpoints, decisions and research")
    bar = ttk.Frame(parent)
    bar.pack(fill="x", pady=(0, 8))
    project = field(bar, "Project")
    research_id = field(bar, "Research ID", 23)
    tree = table(parent, [("purpose", "Mission", 330), ("state", "State", 100), ("id", "ID", 240)])
    details = text_box(parent, height=9)
    scope = [""]

    def load():
        selected = project.get()

        def display(result):
            scope[0] = selected
            rows(tree, [(row["id"], (row["purpose"], row["state"], row["id"])) for row in result["missions"]])
            show(details, {"decisions": result["decisions"]})
        app.run("Read project", lambda: app.core.projects(selected), display)

    def inspect(_event):
        if tree.selection():
            key = tree.selection()[0]
            app.run("Inspect mission", lambda: app.core.inspect_mission(scope[0], key), lambda data: show(details, data))

    def research():
        project_value, key = project.get(), research_id.get()
        app.run("Read research", lambda: app.core.research(project_value, key), lambda data: show(details, data))

    button(bar, "Load project", load)
    button(bar, "Inspect research", research)
    tree.bind("<<TreeviewSelect>>", inspect)


def knowledge(app, parent):
    heading(parent, "Knowledge", "Search stored records and inspect recorded relationships")
    bar = ttk.Frame(parent)
    bar.pack(fill="x", pady=(0, 8))
    project = field(bar, "Project")
    query = field(bar, "Search", 20)
    kind = ttk.Combobox(bar, values=("All kinds", *KINDS), state="readonly", width=12)
    kind.set("All kinds")
    kind.pack(side="left", padx=(0, 7))
    split = ttk.Panedwindow(parent, orient="horizontal")
    split.pack(fill="both", expand=True)
    left, right = ttk.Frame(split), ttk.Frame(split)
    split.add(left, weight=1)
    split.add(right, weight=2)
    tree = table(left, [("kind", "Kind", 80), ("text", "Record", 260)])
    graph = _graph(right)
    details = text_box(right, height=8)
    scope = [""]

    def search():
        words, selected = query.get(), project.get()
        selected_kind = kind.get() if kind.get() in KINDS else None

        def display(items):
            scope[0] = selected
            rows(tree, [(row["id"], (row["kind"], row["text"][:130])) for row in items])
            graph.delete("all")
            show(details, f"{len(items)} records. Select one to inspect its provenance.")
        app.run("Search knowledge", lambda: app.core.knowledge(words, selected, kind=selected_kind), display)

    def inspect(_event):
        if tree.selection():
            key = tree.selection()[0]
            app.run("Inspect evidence", lambda: app.core.inspect_knowledge(key, scope[0]),
                    lambda value: draw_graph(graph, details, key, value))

    button(bar, "Find records", search)
    tree.bind("<<TreeviewSelect>>", inspect)


def _graph(right):
    graph = tk.Canvas(right, bg=BLACK, highlightbackground=LINE, highlightthickness=1, height=175)
    graph.pack(fill="x")
    graph.bind("<ButtonPress-1>", lambda event: graph.scan_mark(event.x, event.y))
    graph.bind("<B1-Motion>", lambda event: graph.scan_dragto(event.x, event.y, gain=1))
    def zoom(event, factor):
        graph.scale("all", graph.canvasx(event.x), graph.canvasy(event.y), factor, factor)
        graph.configure(scrollregion=graph.bbox("all"))

    graph.bind("<MouseWheel>", lambda event: zoom(event, 1.1 if event.delta > 0 else 0.91))
    graph.bind("<Button-4>", lambda event: zoom(event, 1.1))
    graph.bind("<Button-5>", lambda event: zoom(event, 0.91))
    return graph


def draw_graph(graph, details, key, result):
    graph.delete("all")
    graph.create_rectangle(20, 60, 150, 100, outline=WHITE, fill=BLACK)
    graph.create_text(85, 80, text=key[:12], fill=WHITE, font=MONO)
    for index, edge in enumerate(result["edges"]):
        peer = edge["target"] if edge["source"] == key else edge["source"]
        y = 28 + 34 * index
        graph.create_line(150, 80, 330, y, fill=MUTED)
        graph.create_text(188, y, text=edge["relation"], fill=MUTED, font=MONO, anchor="w")
        tag = f"edge-{index}"
        graph.create_rectangle(330, y-13, 460, y+13, outline=MUTED, fill=BLACK, tags=tag)
        graph.create_text(395, y, text=peer[:12], fill=WHITE, font=MONO, tags=tag)
        graph.tag_bind(tag, "<ButtonRelease-1>", lambda _, item=edge: show(details, item))
    graph.configure(scrollregion=graph.bbox("all"))
    show(details, result)
