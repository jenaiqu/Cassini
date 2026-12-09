"""The prompt editor and ephemeral view of genuine streamed output."""
from tkinter import ttk

from skevro import drafts
from skevro.editor import Editor
from skevro.stream import Stream, delivery
from skevro.widgets import append_text, button, show, text_box


class Composer:
    def __init__(self, app, parent, transcript, history, refresh, inspector, reply_detail):
        self.app, self.transcript, self.history, self.refresh = app, transcript, history, refresh
        self.inspector, self.reply_detail = inspector, reply_detail
        self.stream = None
        self.drafts = {}
        self.draft_key = app.conversation
        self.preview = ttk.Frame(parent)
        ttk.Label(self.preview, text="Receiving from model", style="Ready.Status.TLabel").pack(anchor="w")
        self.preview_body = text_box(self.preview, height=4)
        self.editor = Editor(parent, self.send)
        self.frame, self.prompt = self.editor.container, self.editor.quick
        self.send_control = button(self.editor.tools, "Send", self.send, "right", style="Primary.TButton")
        self.stop = button(self.editor.tools, "Stop", self.cancel, "right", style="Chrome.TButton")
        self.stop.state(["disabled"])
        self.stop.pack_forget()
        if app.preferences["remember_draft"] and (saved := drafts.restore(self.draft_path)):
            if saved[0] == self.draft_key:
                self.editor.set(saved[1])
            else:
                self.drafts[saved[0]] = saved[1]
        app.save_editor = self.save
        app.root.bind("<Control-l>", lambda _: self.editor.focus() if app.space == "Core" else None)

    @property
    def draft_path(self):
        return self.app.core.data / "skevro-draft.dat"

    def save(self):
        if not self.app.preferences["remember_draft"]:
            return
        key, text = self.draft_key, self.editor.read()
        if not text and self.drafts:
            key = next(reversed(self.drafts))
            text = self.drafts[key]
        try:
            drafts.save(self.draft_path, key, text)
        except (OSError, ValueError):
            self.app.status.configure(text="Unsent input could not be stored safely", style="Warning.Status.TLabel")

    def switch(self, key):
        if key == self.draft_key:
            return
        if text := self.editor.read():
            if len(text) <= 8192:
                self.drafts[self.draft_key] = text
            if len(self.drafts) > 40:
                self.drafts.pop(next(iter(self.drafts)))
        self.editor.set(self.drafts.pop(key, ""))
        self.draft_key = key

    def send(self):
        message = self.editor.read().strip()
        if not message or self.stream is not None:
            return
        if len(message) > 8192:
            self.editor.hint.configure(text="Message exceeds 8,192 characters")
            return
        conversation = self.app.conversation
        stream = Stream()

        def run():
            token = delivery.set(stream)
            try:
                return self.app.core.send(message, conversation)
            finally:
                delivery.reset(token)

        def retain(result):
            self.app.conversation = self.draft_key = result["conversation_id"]

        if self.app.run("Send message", run, lambda result: self.received(message, result),
                        retain=retain, failure=lambda error: self.failed(message, error)):
            self.stream = stream
            self.editor.set("")
            self.send_control.state(["disabled"])
            self.editor.hint.configure(text="Waiting for model reply")
            self.inspector.note("Generating…")
            self.app.after(50, self.pump)

    def pump(self):
        if self.stream is None:
            return
        if self.stream.enabled.is_set() and not self.stream.stopped.is_set():
            if not self.stop.winfo_manager():
                self.stop.pack(side="right", padx=(0, 5))
            self.stop.state(["!disabled"])
        if text := self.stream.take():
            self.preview.pack(fill="x", before=self.frame, pady=(5, 0))
            append_text(self.preview_body, text, limit=16000)
        self.app.after(50, self.pump)

    def cancel(self):
        self.stop.state(["disabled"])
        if self.stream is None:
            return
        self.stream.stop()
        self.inspector.note("Stopping generation…")

    def finish(self):
        self.stream = None
        self.stop.state(["disabled"])
        self.stop.pack_forget()
        self.send_control.state(["!disabled"])
        self.editor.hint.configure(text="Ctrl+Enter to send" if self.editor.expanded else "Enter to send")
        self.preview.pack_forget()
        show(self.preview_body, "")

    def received(self, message, result):
        self.finish()
        self.history.set(self.app.conversation)
        self.save()
        self.transcript.add("You", message)
        exact = (result.get("response") or {}).get("text")
        self.transcript.add("Quasar", self.reply_detail(self.app, result), copy_text=exact)
        self.transcript.emphasize(self.app)
        self.inspector.show_conversation(self.app.conversation)
        self.inspector.report(result)
        if result["error"] == "cancelled":
            self.inspector.note("Generation cancelled")
        self.refresh()

    def failed(self, message, error):
        self.finish()
        if not self.editor.read():
            self.editor.set(message)
        self.app.status.configure(text="Message could not be sent", style="Error.Status.TLabel")
        self.inspector.note("Request failed")
        self.app.alert(error)
