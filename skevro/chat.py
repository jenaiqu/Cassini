"""Conversation controls over the existing Core adapter."""
import json
import tkinter as tk
from tkinter import simpledialog, ttk

from cassini.config import ConfigError
from cassini.inference_diagnostics import reply_hint
from skevro.composer import Composer
from skevro.history import browse, recent
from skevro.inspector import core_panes
from skevro.transcript import Transcript
from skevro.widgets import button


def core(app, parent):
    area, inspector = core_panes(app, parent)
    bar = ttk.Frame(area)
    bar.pack(fill="x", pady=(0, 7))
    history = tk.StringVar(master=parent, value=app.conversation or "")
    conversations = []
    transcript = Transcript(area)
    def display(items):
        transcript.reset(items)
        inspector.show_conversation(app.conversation)

    def refresh():
        def loaded(result):
            items, model = result
            conversations[:] = reversed(items)
            inspector.model(model)
            history.set(app.conversation or "")
            recent(app.recent_host, conversations, app.conversation, select)
        app.run("Load conversations", lambda: (app.core.conversations(), _chat_model(app)), loaded, quiet=True)

    def choose(*, restoring=False):
        if app.pending is not None:
            history.set(app.conversation or "")
            return
        app.conversation = history.get() or None
        composer.switch(app.conversation)
        if app.conversation:
            _open_history(app, app.conversation, transcript, display, refresh, restoring)
        else:
            transcript.empty("Start a conversation below.")
            inspector.show_conversation(None)

    def select(key):
        history.set(key)
        choose()

    _history_controls(app, bar, conversations, select, display, transcript)
    composer = Composer(app, area, transcript, history, refresh, inspector, _reply_detail)
    transcript.empty("Loading conversation…" if app.conversation else "Start a conversation below.")
    _restore_history(app, history, choose, refresh)


def _history_controls(app, bar, conversations, select, display, transcript):
    def load_earlier():
        if key := app.conversation:
            app.run("Load a wider history window", lambda: app.core.turns(key, limit=100),
                    lambda items: (display(items), transcript.view.yview_moveto(0)), quiet=True)

    button(bar, "New chat", lambda: select(""), style="Primary.TButton")
    button(bar, "History", lambda: browse(app, conversations, select), style="Quiet.TButton")
    button(bar, "More turns", load_earlier, style="Quiet.TButton")
    _conversation_controls(app, bar, transcript)


def _restore_history(app, history, choose, refresh):
    if app.closing:
        return
    if app.pending is not None:
        app.after(70, _restore_history, app, history, choose, refresh)
    elif history.get():
        app.console.append("Diagnostics", "RUNNING  Restoring saved conversation")
        choose(restoring=True)
    else:
        refresh()


def _chat_model(app):
    try:
        return app.core.chat_model()
    except ConfigError:
        return {"runtime": "Check model configuration in Systems"}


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
    button(bar, "Find", find, style="Quiet.TButton")
    app.root.bind("<Control-f>", lambda _: find())
    button(bar, "Latest", transcript.latest, "right", style="Quiet.TButton")


def _reply_detail(app, result):
    answer = (result.get("response") or {}).get("text")
    error = result.get("error")
    actions = {"no_free_target": "Connect a model in Systems to use Core.",
               "targets_exhausted": "Model unavailable. Check your model in Systems.",
               "provider_failed": "The model server rejected the request.",
               "cancelled": "Generation cancelled. Partial output was discarded."}
    diagnostic = result.get("inference_diagnostics", {})
    if error or result["persistence_error"] or result["ledger_errors"]:
        app.console.append("Diagnostics", json.dumps(diagnostic))
    detail = answer or reply_hint(diagnostic) or actions.get(error, f"Inference ended with {error or 'no response'}.")
    if (result.get("response") or {}).get("finish_reason") == "length":
        detail += "\n\n[The model reached its output limit.]"
    if result["persistence_error"] or result["ledger_errors"]:
        detail += "\nOne or more records could not be saved."
    return detail


def _open_history(app, key, transcript, display, refresh, restoring):
    def opened(items):
        display(items)
        if restoring:
            text = "READY  Saved conversation restored" if items else "READY  Saved conversation is empty"
            app.console.append("Diagnostics", text)
        refresh()

    def failed(message):
        if restoring:
            app.console.append("Diagnostics", "FAILED  Saved conversation restoration. Re-open it from History.")
        transcript.empty("Could not open the conversation. Re-select it from the conversation list.")
        refresh()

    app.run("Open conversation", lambda: app.core.turns(key), opened, quiet=True, failure=failed)
