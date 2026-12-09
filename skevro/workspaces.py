"""Project and evidence browsers over the existing scoped Quasar services."""
from tkinter import ttk

from cassini.knowledge_types import KINDS

from skevro.record_inspector import RecordInspector, sequence, split_regions
from skevro.widgets import button, field, heading, rows, table


class Projects:
    def __init__(self, app, parent):
        self.app, self.scope, self.missions = app, "", []
        heading(parent, "Projects", "Mission goals, decisions and related work")
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        self.project = field(bar, "Project", 15)
        self.filter = field(bar, "Mission filter", 17)
        self.project.bind("<Return>", lambda _: self.load())
        self.filter.bind("<KeyRelease>", lambda _: self.populate())
        button(bar, "Load project", self.load, style="Primary.TButton")
        primary, detail = split_regions(parent)
        self.tree = table(primary, (("purpose", "Mission", 205), ("state", "State", 92)))
        self.tree.bind("<<TreeviewSelect>>", self.inspect)
        self.inspector = RecordInspector(detail, ("Overview", "Goals", "Activity"))
        self.inspector.display(Overview="Enter a project name to review its missions, jobs and evidence.")
        self.related = ttk.Frame(primary)
        self.related.pack(fill="x", pady=(6, 0))
        self.knowledge = button(self.related, "Related knowledge", self.open_knowledge)
        self.knowledge.state(["disabled"])
        research = ttk.Frame(primary)
        research.pack(fill="x", pady=(5, 0))
        self.research_id = field(research, "Research ID", 13)
        button(research, "Inspect", self.research)

    def load(self):
        scope = self.project.get().strip()
        if not scope:
            self.project.focus_set()
            self.app.status.configure(text="Enter a project name", style="Warning.Status.TLabel")
            return

        def display(result):
            self.scope, self.missions = scope, result["missions"]
            self.populate()
            self.knowledge.state(["!disabled"])
            self.inspector.display(Overview=project_summary(scope, result), Goals="Select a mission to inspect its goals.",
                                   Activity="Select a mission to inspect recorded checkpoints and events.")
        self.app.run("Read project", lambda: self.app.core.projects(scope, related=True), display)

    def populate(self):
        query = self.filter.get().strip().casefold()
        current = self.tree.selection()
        rows(self.tree, [(record["id"], (record["purpose"], record["state"])) for record in self.missions
                         if query in f"{record['purpose']} {record['state']}".casefold()])
        if current and self.tree.exists(current[0]):
            self.tree.selection_set(current[0])

    def inspect(self, _event):
        if not self.tree.selection():
            return
        key, scope = self.tree.selection()[0], self.scope

        def display(result):
            if self.tree.selection() != (key,) or self.scope != scope:
                return
            goals = sequence(result["progress"], goal_line, "No recorded objectives.")
            changes = sequence(result["audit"], change_line, "No recorded activity.")
            checkpoints = sequence(result["checkpoints"], checkpoint_line, "No checkpoints.")
            self.inspector.display(Overview=f"Mission {key}\n\nProject {scope}", Goals=goals,
                                   Activity=f"Checkpoints\n\n{checkpoints}\n\nAudit\n\n{changes}")

        self.app.run("Inspect mission", lambda: self.app.core.inspect_mission(scope, key), display)

    def research(self):
        scope, key = self.project.get().strip(), self.research_id.get().strip()
        if not (scope and key):
            self.research_id.focus_set()
            return

        def display(result):
            self.inspector.display(Overview="Research", Activity=result)
            self.inspector.tabs.select(2)
        self.app.run("Read research", lambda: self.app.core.research(scope, key), display)

    def open_knowledge(self):
        self.app.navigate("Knowledge")
        self.app.knowledge_workspace.open_project(self.scope)


def project_summary(scope, result):
    jobs = sequence(result["jobs"], lambda row: f"{row['cap']}  ·  {row['state']}\n{row['id']}", "No recorded jobs.")
    records = sequence(result["knowledge"], lambda row: f"{row['kind']}\n{row['text']}", "No related records.")
    decisions = sequence(result["decisions"], decision_line, "No recorded decisions.")
    return f"{scope}\n\nJobs\n\n{jobs}\n\nKnowledge\n\n{records}\n\nDecisions\n\n{decisions}"


def decision_line(row):
    return f"{row.get('state', 'Decision')}\n{row.get('rationale', '')}".strip()


def goal_line(row):
    return f"{row['state'].replace('_', ' ').title()}  ·  revision {row['version'] or '—'}\n{row['rationale']}\n{row['id']}"


def change_line(row):
    return f"{row['kind']}  ·  {row['at']}" if "at" in row else str(row["kind"])


def checkpoint_line(row):
    return f"{row['id']}  ·  {row['at']}"


class Knowledge:
    def __init__(self, app, parent):
        self.app, self.scope = app, ""
        app.knowledge_workspace = self
        heading(parent, "Knowledge", "Search records and trace evidence to its source")
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        self.project = field(bar, "Project", 12)
        self.query = field(bar, "Search", 20)
        self.query.bind("<Return>", lambda _: self.search())
        self.kind = ttk.Combobox(bar, values=("All kinds", *KINDS), state="readonly", width=10)
        self.kind.current(0)
        self.kind.pack(side="left", padx=(0, 6))
        button(bar, "Find records", self.search, style="Primary.TButton")
        primary, detail = split_regions(parent)
        self.result_count = ttk.Label(primary, text="Search a local project or the default scope.", style="Muted.TLabel")
        self.result_count.pack(anchor="w", pady=(0, 5))
        self.tree = table(primary, (("kind", "Type", 65), ("text", "Record", 216)))
        self.tree.bind("<<TreeviewSelect>>", self.inspect)
        self.inspector = RecordInspector(detail, ("Record", "Source", "Relations"))
        self.inspector.display(Record="Select a result to read the record and its evidence.")

    def open_project(self, scope: str):
        self.project.delete(0, "end")
        self.project.insert(0, scope)
        self.query.delete(0, "end")
        self.kind.current(0)
        self.search()

    def search(self):
        words, selected = self.query.get(), self.project.get().strip()
        kind = self.kind.get() if self.kind.get() in KINDS else None

        def display(items):
            self.scope = selected
            self.result_count.configure(text=f"{len(items)} records  ·  {selected or 'Default scope'}")
            rows(self.tree, [(row["id"], (row["kind"].title(), " ".join(row["text"].split())[:130])) for row in items])
            self.inspector.display(Record="Select a record to read it." if items else "No matching records. Try a wider search.")
        self.app.run("Search knowledge", lambda: self.app.core.knowledge(words, selected, kind=kind), display)

    def inspect(self, _event):
        if not self.tree.selection():
            return
        key, scope = self.tree.selection()[0], self.scope

        def display(result):
            if self.tree.selection() != (key,) or self.scope != scope:
                return
            record = result["record"]
            origin = result["provenance"]
            source = origin["source"]
            provenance = f"{origin['origin'].title()}  ·  revision {origin['revision']}\n\n"
            provenance += f"{source['text']}\n\nRecord {source['id']}" if source else "No source snapshot recorded."
            edges = sequence(result["edges"], lambda edge: relation_line(key, edge), "No stored relationships.")
            self.inspector.display(Record=f"{record['kind'].title()}  ·  {record['status']}\n\n{record['text']}",
                                   Source=provenance, Relations=edges)
        self.app.run("Inspect evidence", lambda: self.app.core.inspect_knowledge(key, scope), display)


def relation_line(key, edge):
    outbound = edge["source"] == key
    peer = edge["target"] if outbound else edge["source"]
    return f"{edge['relation'].replace('_', ' ').title()}  ·  {'Outgoing' if outbound else 'Incoming'}\n{peer}"
