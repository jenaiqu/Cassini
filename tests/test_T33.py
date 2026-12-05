from cassini.brain import SqliteBrain
from cassini.brain_contracts import BLOCK_HEADER


def test_pin_budget_preserves_later_short_lines_scope_and_recall(tmp_path):
    with SqliteBrain(tmp_path / "brain.db") as brain:
        brain.remember("Calibration  checklist", pinned=True)
        brain.remember("Calibration detail", project="atlas")
        brain.remember("Calibration forbidden", project="boreal", pinned=True)
        brain.remember("Calibration " + "huge " * 200, project="atlas", pinned=True)
        pinned = "- (note) Calibration checklist"
        limit = 2 * (len(BLOCK_HEADER) + 1 + len(pinned))
        assert brain.context_block("calibration", project="atlas", max_chars=limit) == (
            f"{BLOCK_HEADER}\n{pinned}\n- (note, atlas) Calibration detail"
        )


def test_dense_pins_do_not_materialize_every_memory_object(tmp_path, monkeypatch):
    with SqliteBrain(tmp_path / "brain.db") as brain:
        for index in range(100):
            brain.remember(f"Workshop calibration note number {index}", pinned=True)
        convert = SqliteBrain._row
        conversions = []

        def count(row):
            conversions.append(row[0])
            return convert(row)

        monkeypatch.setattr(SqliteBrain, "_row", staticmethod(count))
        block = brain.context_block("unmatchedphrase", max_chars=230)
        assert block == f"{BLOCK_HEADER}\n- (note) Workshop calibration note number 99"
        assert len(conversions) <= 1
