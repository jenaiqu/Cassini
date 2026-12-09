"""Conversation controls over the existing Core adapter."""
import json
from tkinter import simpledialog, ttk

from cassini.config import ConfigError
from cassini.inference_diagnostics import reply_hint
from skevro.inspector import core_panes
from skevro.transcript import Transcript
from skevro.widgets import button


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
        app.run("Load conversations", lambda: (app.core.conversations(), _chat_model(app)), loaded, quiet=True)

    def choose(_event=None, *, restoring=False):
        if app.pending is not None:
            history.set(app.conversation or "")
            return
        app.conversation = history.get() or None
        if app.conversation:
            key = app.conversation
            _open_history(app, key, transcript, display, refresh, restoring)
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
    button(bar, "Find", find)
    app.root.bind("<Control-f>", lambda _: find())
    button(bar, "Latest", transcript.latest)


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


def _open_history(app, key, transcript, display, refresh, restoring):
    def opened(items):
        display(items)
        if restoring:
            text = "READY  Saved conversation restored" if items else "READY  Saved conversation is empty"
            app.console.append("Diagnostics", text)
        refresh()

    def failed(message):
        if restoring:
            app.console.append("Diagnostics", f"FAILED  Saved conversation restoration: {message}")
        transcript.empty("Could not open the conversation. Re-select it from the conversation list.")
        refresh()

    app.run("Open conversation", lambda: app.core.turns(key), opened, quiet=True, failure=failed)
