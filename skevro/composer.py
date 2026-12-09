"""The prompt editor and ephemeral view of genuine streamed output."""
from tkinter import ttk

from skevro import drafts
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
        self.frame = ttk.Frame(parent)
        self.frame.pack(fill="x", pady=(9, 0))
        ttk.Label(self.frame, text="Message", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        self.prompt = ttk.Entry(self.frame)
        self.prompt.pack(side="left", fill="x", expand=True, padx=(0, 7))
        button(self.frame, "Send", self.send)
        self.stop = button(self.frame, "Stop", self.cancel)
        self.stop.state(["disabled"])
        if app.preferences["remember_draft"] and (saved := drafts.restore(self.draft_path)):
            if saved[0] == self.draft_key:
                self.prompt.insert(0, saved[1])
            else:
                self.drafts[saved[0]] = saved[1]
        app.save_editor = self.save
        self.prompt.bind("<Return>", lambda _: self.send())
        app.root.bind("<Control-l>", lambda _: self.prompt.focus_set() if app.space == "Core" else None)

    @property
    def draft_path(self):
        return self.app.core.data / "skevro-draft.dat"

    def save(self):
        if not self.app.preferences["remember_draft"]:
            return
        key, text = self.draft_key, self.prompt.get()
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
        if text := self.prompt.get():
            if len(text) <= 8192:
                self.drafts[self.draft_key] = text
            if len(self.drafts) > 40:
                self.drafts.pop(next(iter(self.drafts)))
        self.prompt.delete(0, "end")
        self.prompt.insert(0, self.drafts.pop(key, ""))
        self.draft_key = key

    def send(self):
        message = self.prompt.get().strip()
        if not message:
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
            self.prompt.delete(0, "end")
            self.inspector.note("Generating…")
            self.app.after(50, self.pump)

    def pump(self):
        if self.stream is None:
            return
        if self.stream.enabled.is_set() and not self.stream.stopped.is_set():
            self.stop.state(["!disabled"])
        if text := self.stream.take():
            self.preview.pack(fill="x", before=self.frame, pady=(5, 0))
            append_text(self.preview_body, text, limit=16000)
        self.app.after(50, self.pump)

    def cancel(self):
        self.stop.state(["disabled"])
        self.stream.stop()
        self.inspector.note("Stopping generation…")

    def finish(self):
        self.stream = None
        self.stop.state(["disabled"])
        self.preview.pack_forget()
        show(self.preview_body, "")

    def received(self, message, result):
        self.finish()
        self.history.set(self.app.conversation)
        self.save()
        self.transcript.add("You", message)
        self.transcript.add("Quasar", self.reply_detail(self.app, result))
        self.transcript.emphasize(self.app)
        self.inspector.show_conversation(self.app.conversation)
        self.inspector.report(result)
        if result["error"] == "cancelled":
            self.inspector.note("Generation cancelled")
        self.refresh()

    def failed(self, message, error):
        self.finish()
        if not self.prompt.get():
            self.prompt.insert(0, message)
        self.app.status.configure(text="Message could not be sent", style="Error.Status.TLabel")
        self.inspector.note("Request failed")
        self.app.alert(error)
