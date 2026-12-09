"""Cancelable, frame-bounded motion for native Tk widgets."""
from time import monotonic


class Motion:
    def __init__(self, schedule, reduced):
        self.schedule = schedule
        self.reduced = reduced
        self.generation = 0

    def cancel(self):
        self.generation += 1

    def play(self, milliseconds, draw, complete=lambda: None):
        self.cancel()
        current = self.generation
        started = monotonic()

        def frame():
            if current != self.generation:
                return
            progress = 1.0 if self.reduced() else min(1.0, (monotonic()-started)*1000 / milliseconds)
            draw(progress)
            if progress < 1:
                self.schedule(16, frame)
            else:
                complete()

        frame()
