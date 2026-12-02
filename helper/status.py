from datetime import datetime
from enum import Enum

class State(Enum):
    WAIT = 'wait'
    COUNTDOWN = 'countdown'
    DONE = 'done'
    NOT_FOUND = 'not_found'

class Status:
    """Holds everything the tray displays, and turns it into text."""

    def __init__(self, t):
        self.t = t                      # i18n function
        self.next_fetch = None
        self.reset()

    def reset(self):
        self.state = State.WAIT
        self.clock_in = None
        self.end_time = None

    def start_countdown(self, clock_in, end_time):
        self.clock_in = clock_in
        self.end_time = end_time
        self.state = State.COUNTDOWN if end_time > datetime.now() else State.DONE

    def is_finished(self):
        return self.state is State.COUNTDOWN and datetime.now() >= self.end_time

    def text(self):
        if self.state is State.WAIT:
            return self.t('wait', time=self._fmt_next())
        if self.state is State.NOT_FOUND:
            return self.t('not_found')
        if self.state is State.DONE:
            return self.t('done')
        return self.t('remaining', countdown=self._fmt_countdown(),
                      time=self.clock_in or '--:--')

    def _fmt_countdown(self):
        seconds = max(0, int((self.end_time - datetime.now()).total_seconds()))
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        return f'{h:02}:{m:02}:{s:02}'

    def _fmt_next(self):
        if not self.next_fetch:
            return '--:--'
        if self.next_fetch.date() == datetime.now().date():
            return self.next_fetch.strftime('%H:%M')
        return self.next_fetch.strftime('%m/%d %H:%M')
