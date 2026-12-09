"""Optional right-hand Core inspector, populated from real local state."""
from tkinter import ttk

from skevro.widgets import button


class Inspector:
    def __init__(self, pane):
        self.panel = ttk.Frame(pane, style="Rail.TFrame", padding=(12, 10))
        self.section("Model")
        self.selection = self.label("No model status yet")
        self.section("Session")
        self.conversation = self.label("New conversation")
        self.section("Latest request")
        self.request = self.label("Idle")
        self.metrics = self.label("")

    def section(self, text):
        ttk.Label(self.panel, text=text, style="Rail.Heading.TLabel").pack(anchor="w", pady=(4, 0))

    def label(self, text):
        label = ttk.Label(self.panel, text=text, style="Rail.TLabel", wraplength=215, justify="left")
        label.pack(fill="x", pady=(3, 8))
        return label

    def model(self, model):
        selected = model.get("model")
        detail = (f"{selected}\n{model['runtime']} / {model['profile']}\nOutput budget {model['output_tokens']} tokens"
                  if selected else model["runtime"])
        self.selection.configure(text=detail)

    def show_conversation(self, key):
        self.conversation.configure(text=f"Conversation {key[:12]}" if key else "New conversation")

    def note(self, text):
        self.request.configure(text=text)
        self.metrics.configure(text="")

    def report(self, result):
        self.note("Request failed" if result["error"] else "Response received")
        response = result.get("response") or {}
        usage = response.get("usage")
        lines = []
        if usage:
            lines.extend((f"{usage['prompt_tokens']} prompt tokens", f"{usage['completion_tokens']} generated tokens"))
        if context := result.get("context"):
            lines.extend((f"{context['history_turns']} history turns",
                          f"{context['memory_chars']} memory characters",
                          f"{context['context_ms']:.0f} ms context preparation"))
        if lines:
            self.metrics.configure(text="\n".join(lines))


def core_panes(app, parent):
    bar = ttk.Frame(parent)
    bar.pack(fill="x", pady=(0, 7))
    ttk.Label(bar, text="Core", style="Title.TLabel").pack(side="left")
    pane = ttk.Panedwindow(parent, orient="horizontal", style="Work.TPanedwindow")
    pane.pack(fill="both", expand=True)
    area = ttk.Frame(pane, padding=(0, 0, 7, 0))
    pane.add(area, weight=4)
    inspector = Inspector(pane)
    button(bar, "Model settings", app.model_status, "right")

    def toggle():
        visible = str(inspector.panel) in pane.panes()
        if visible:
            pane.forget(inspector.panel)
        else:
            pane.add(inspector.panel, weight=1)
        app.preferences["inspector"] = not visible
        control.configure(text="Hide inspector" if not visible else "Show inspector")
        app.schedule_save()

    control = button(bar, "Show inspector", toggle, "right")
    if app.preferences["inspector"]:
        toggle()
    pane.bind("<Configure>", lambda event: fit_inspector(event.width, pane, inspector, app.preferences))
    return area, inspector


def fit_inspector(width, pane, inspector, preferences):
    if preferences["inspector"] and str(inspector.panel) in pane.panes() and width >= 420:
        position = pane.sashpos(0)
        low, high = max(250, width-235), width-140
        if position < low or position > high:
            pane.sashpos(0, min(high, max(low, position)))
