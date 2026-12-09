"""Model onboarding and system diagnostics using the desktop Core adapter."""
import os
import shutil
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

from skevro.update_panel import UpdatePanel
from skevro.widgets import button, heading, show, text_box


class Systems:
    def __init__(self, app, parent):
        self.app = app
        app.systems = self
        heading(parent, "Systems", "Local models, diagnostics and display preferences")
        self.tabs = tabs = ttk.Notebook(parent)
        tabs.pack(fill="both", expand=True)
        for name, build in (("Model setup", self._models), ("Diagnostics", self._diagnostics),
                            ("Preferences", self._preferences), ("Updates", lambda page: UpdatePanel(app, page))):
            page = ttk.Frame(tabs, padding=12)
            tabs.add(page, text=name)
            build(page)

    def _models(self, parent):
        ttk.Label(parent, text="Local inference", style="Section.TLabel").pack(anchor="w")
        self.instructions = ttk.Label(parent, wraplength=500, style="Muted.TLabel", text=(
            "Choose a runtime, find a model on this computer, then run a test."))
        self.instructions.pack(anchor="w", pady=(0, 8))
        controls = ttk.Frame(parent)
        controls.pack(fill="x", pady=(0, 8))
        self.runtime = ttk.Combobox(controls, values=("ollama", "llama.cpp"), state="readonly", width=12)
        self.runtime.set("ollama")
        self.runtime.pack(side="left", padx=(0, 7))
        self.selected = ttk.Combobox(controls, values=(), state="readonly", width=24)
        self.selected.pack(side="left", fill="x", expand=True, padx=(0, 7))
        self.runtime.bind("<<ComboboxSelected>>", lambda _: self._reset_models())
        button(controls, "Discover", self.discover, style="Primary.TButton")
        button(controls, "Use model", self.connect)
        button(controls, "Test", self.test)
        details = ttk.Frame(parent)
        details.pack(fill="x", pady=(0, 7))
        button(details, "Refresh status", self.status)
        button(details, "Disconnect", self.disconnect)
        button(details, "Register GGUF", self.register)
        button(details, "Skip / finish setup", self.finish)
        button(details, "Get Ollama", self.install_help)
        ttk.Separator(parent).pack(fill="x", pady=(4, 7))
        self.result = text_box(parent, framed=False, technical=False)
        show(self.result, "Model setup is optional. Discovery uses the runtime’s default local address.")

    def install_help(self):
        if not webbrowser.open("https://ollama.com/download/windows"):
            show(self.result, "Open ollama.com/download/windows in your browser to get the official installer.")

    def _reset_models(self):
        self.selected.set("")
        self.selected.configure(values=())

    def discover(self):
        runtime = self.runtime.get()

        def complete(result):
            if self.runtime.get() != runtime:
                return
            choices = result["models"]
            self.selected.configure(values=choices)
            self.selected.set(choices[0] if choices else "")
            show(self.result, "Available models\n\n" + "\n".join(choices) if choices else (
                "The runtime is reachable. Install a model in that runtime, then run discovery again."))
        def unavailable(message):
            if self.runtime.get() != runtime:
                return
            self._reset_models()
            if runtime == "ollama":
                local = os.environ.get("LOCALAPPDATA")
                installed = shutil.which("ollama") is not None or bool(
                    os.name == "nt" and local and (Path(local) / "Programs" / "Ollama" / "ollama.exe").is_file())
                hint = ("Open Ollama from the Start menu, then retry discovery." if installed and os.name == "nt"
                        else "If Ollama is installed, open it. Otherwise choose Get Ollama.")
                show(self.result, f"{message}\n\n{hint}")
            else:
                show(self.result, f"{message}\n\nOpen your approved llama.cpp server on its default local port.")
        self.app.run("Discover installed models", lambda: self.app.core.model("discover", runtime=runtime, url=None),
                     complete, failure=unavailable)

    def connect(self):
        model, runtime = self.selected.get(), self.runtime.get()
        if not model:
            show(self.result, "Discover models, then choose one from the list.")
            return
        self.app.run("Select primary model", lambda: self.app.core.model(
            "connect", runtime=runtime, url=None, model=model, gguf=None), lambda result: show(self.result, result))

    def test(self):
        self.app.run("Test selected model", lambda: self.app.core.model(
            "test", prompt="Reply with the word ready."), lambda result: show(self.result, result))

    def status(self):
        def display(result):
            selected = result.get("primary")
            if selected:
                if selected["runtime"] != self.runtime.get():
                    self.runtime.set(selected["runtime"])
                    self._reset_models()
                current = tuple(self.selected.cget("values"))
                if selected["model"] not in current:
                    self.selected.configure(values=(*current, selected["model"]))
                self.selected.set(selected["model"])
            show(self.result, model_report(result))
            self.app.model_notice.configure(text=availability(result))

        self.app.run("Read model status", lambda: self.app.core.model("status"), display)

    def disconnect(self):
        self.app.run("Disconnect primary model", lambda: self.app.core.model("disconnect"),
                     lambda result: show(self.result, result))

    def register(self):
        path = filedialog.askopenfilename(parent=self.app.root, title="Select an existing GGUF model",
                                          filetypes=[("GGUF model", "*.gguf")])
        if path:
            self.app.run("Register GGUF", lambda: self.app.core.model("register", file=Path(path), checksum=False),
                         lambda result: show(self.result, result))

    def finish(self):
        self.app.preferences["onboarded"] = True
        self.app.save()
        self.app.navigate("Core")

    def _diagnostics(self, parent):
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x")
        button(toolbar, "Inspect Core", lambda: self.app.run(
            "Run diagnostics", self.app.core.diagnostics, lambda result: show(output, result)))
        button(toolbar, "Sample resources", lambda: self.app.run(
            "Sample local resources", self.app.core.resources, lambda result: show(output, resource_text(result))))
        output = text_box(parent)
        show(output, "Inspect Core or sample the resources reported by this computer.")

    def _preferences(self, parent):
        for key, label in (("compact", "Compact controls"), ("reduced", "Reduce motion"),
                           ("remember_draft", "Remember unsent input on this device"),
                           ("full_intro", "Play the full archer intro at launch")):
            variable = tk.BooleanVar(value=self.app.preferences[key])

            def changed(name=key, flag=variable):
                if name == "remember_draft" and not flag.get():
                    try:
                        (self.app.core.data / "skevro-draft.dat").unlink(missing_ok=True)
                    except OSError:
                        flag.set(True)
                        self.app.alert("Could not remove the saved draft.")
                        return
                self.app.set_preference(name, flag.get())

            ttk.Checkbutton(parent, text=label, variable=variable, command=changed).pack(anchor="w", pady=4)
        ttk.Label(parent, text="Workspace, console tab and console height are restored on launch.",
                  style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=12)


def availability(result: dict) -> str:
    if result.get("legacy_configuration_error") or result["state"] == "configuration_error":
        return "Check model configuration"
    if result["state"] != "selected":
        return "Check model status"
    if result["connection"] != "reachable":
        return "Runtime unavailable · Retry"
    if not result["available"]:
        return "Selected model unavailable · Retry"
    return "Model listed · View status"


def resource_text(result: dict) -> str:
    labels = (("cpu_percent", "CPU use", "%"), ("available_memory", "Available memory", "GiB"),
              ("available_disk", "Available storage", "GiB"))
    lines = []
    for key, label, unit in labels:
        value = result.get(key)
        amount = ("Unavailable" if value is None else
                  f"{value / 1024**3:.2f} {unit}" if unit == "GiB" else f"{value:.1f}{unit}")
        lines.append(f"{label}   {amount}")
    if result.get("sampled_utc"):
        lines.insert(0, f"Snapshot  {result['sampled_utc']}  ·  on demand\n")
    if result.get("logical_processors") is not None:
        lines.append(f"Logical processors   {result['logical_processors']}")
    return "\n".join(lines)


def model_report(result: dict) -> str:
    primary = result.get("primary") or {}
    if not primary:
        return availability(result) if result.get("error") or result.get("legacy_configuration_error") else "No managed model selected."
    fields = [f"Model   {primary['model']}", f"Runtime   {primary['runtime']}",
              f"Profile   {primary['profile']}", f"Connection   {result.get('connection') or 'unknown'}"]
    for key, label in (("available", "Listed"), ("loaded", "Resident")):
        value = result.get(key)
        state = "Yes" if value is True else "No" if value is False else "Unknown"
        fields.append(f"{label}   {state}")
    if result.get("error"):
        fields.extend(("", result["error"]))
    return "\n".join(fields)
