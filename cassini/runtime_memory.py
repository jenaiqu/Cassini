from time import perf_counter

from cassini.brain_contracts import BLOCK_HEADER, Brain


def recall_context(brain: Brain, query: str, project: str | None, budget: int) -> tuple[str, float]:
    if budget <= len(BLOCK_HEADER):
        return "", 0.0
    start = perf_counter()
    block = brain.context_block(query, project=project, max_chars=budget)
    return block, (perf_counter() - start) * 1000
