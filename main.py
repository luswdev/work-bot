import logging
import asyncio
import pathlib
from datetime import datetime, time, timedelta

from helper import logger, config, outlook, gmail, bot, i18n, tray
from helper.status import Status, State

# ---- schedule (hour, minute) ----
RESET_AT = (6, 0)               # back to "wait new time"
SEARCH_START = (10, 30)         # first mail search
SEARCH_END = (11, 0)            # stop retrying
RETRY_SECONDS = 60

# ---- work rules ----
EARLIEST_START = time(8, 0)     # clock-in before this counts as 08:00
WORK_HOURS = 9

def at(day, hm):
    """datetime on the same day as `day` at (hour, minute)."""
    return day.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)

def next_at(now, hm):
    """Next occurrence of (hour, minute): today if still ahead, else tomorrow."""
    t = at(now, hm)
    return t if t > now else t + timedelta(days=1)

def calc_end_time(clock_in):
    """'HH:MM:SS' -> the moment the work day ends."""
    today = datetime.now().date()
    start = datetime.combine(today, datetime.strptime(clock_in, '%H:%M:%S').time())
    earliest = datetime.combine(today, EARLIEST_START)
    return max(start, earliest) + timedelta(hours=WORK_HOURS)

async def sleep_until(when):
    await asyncio.sleep(max(0, (when - datetime.now()).total_seconds()))

class main:
    # ------------------------------------------------------------ setup
    def __init__(self):
        self.base_path = pathlib.Path(__file__).parent.resolve()
        self.configs = config.config(f'{self.base_path}/config.yml')
        self.logger = logger.init_logging(self.configs.get('logger', 'type'))

        self.target = self.configs.get('target', 'mail')
        self.admin = self.configs.get('telegram', 'admin')
        self.tgbot = bot.bot(self.configs.get('telegram', 'token'))
        self.outlook = outlook.outlook(self.configs.get('outlook', 'keyword'))
        self.gmail = gmail.gmail(self.configs.get('gmail', 'keyword'),
                                 f'{self.base_path}/credentials.json',
                                 f'{self.base_path}/token.json')

        self.t = i18n.I18n(f'{self.base_path}/i18n', self._language()).t
        self.status = Status(self.t)

    def _language(self):
        try:
            return self.configs.get('app', 'language')
        except Exception:
            return 'auto'                       # key missing in config.yml

    # -------------------------------------------------------- lifecycle
    async def start(self):
        loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()

        await self.tgbot.start()
        self.tray = tray.Tray(
            f'{self.base_path}/suitcase.png',
            self.t,
            self.status.text,
            # pystray thread -> asyncio loop, must be thread-safe
            lambda: loop.call_soon_threadsafe(self.stop_event.set),
        )
        self.tray.start()
        logging.info('work-bot started')

        tasks = [asyncio.create_task(self._guard(self.ticker())),
                 asyncio.create_task(self._guard(self.scheduler()))]

        await self.stop_event.wait()            # until tray Quit

        for task in tasks:
            task.cancel()
        await self.tgbot.stop()
        self.tray.stop()

    @staticmethod
    async def _guard(coro):
        """Log a crash instead of letting a background task die silently."""
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.exception('background task crashed')

    # ------------------------------------------------------------ loops
    async def ticker(self):
        """Every second: refresh the tray, announce when the countdown ends."""
        while True:
            if self.status.is_finished():
                self.status.state = State.DONE
                await self.notify()
            self.tray.refresh(self.status.text())
            await asyncio.sleep(1)

    async def scheduler(self):
        # started mid-day -> catch up right away
        if datetime.now().hour >= RESET_AT[0] and self.status.state is State.WAIT:
            await self.search_window()

        while True:
            now = datetime.now()
            reset_time = next_at(now, RESET_AT)
            search_time = next_at(now, SEARCH_START)
            self.status.next_fetch = search_time

            if reset_time < search_time:
                logging.info(f'next reset at {reset_time}')
                await sleep_until(reset_time)
                self.status.reset()
            else:
                logging.info(f'next search at {search_time}')
                await sleep_until(search_time)
                await self.search_window()

    # ----------------------------------------------------------- search
    async def search_window(self):
        """Search now; retry every minute until SEARCH_END."""
        now = datetime.now()
        if now < at(now, SEARCH_START):
            return                              # window not open yet

        while datetime.now() < at(now, SEARCH_END):
            if await self.fetch_clock_in():
                return
            self.status.next_fetch = datetime.now() + timedelta(seconds=RETRY_SECONDS)
            logging.info(f'not found, retry in {RETRY_SECONDS}s')
            await asyncio.sleep(RETRY_SECONDS)

        if self.status.state is not State.COUNTDOWN:
            self.status.state = State.NOT_FOUND
            logging.info('no clock in time today')

    async def fetch_clock_in(self):
        """One mail search. Returns True when a clock-in time was found."""
        logging.info('start searching...')
        today = datetime.now().strftime('%Y/%m/%d')

        searcher = self.gmail if self.target == 'gmail' else self.outlook
        clock_in = await asyncio.to_thread(searcher.search, today)   # blocking -> thread
        if not clock_in:
            return False

        logging.info(f'{today} {clock_in}')
        self.status.start_countdown(clock_in, calc_end_time(clock_in))
        await self.tgbot.send(self.admin, f'{today} {clock_in}')
        return True

    # ----------------------------------------------------------- notify
    async def notify(self):
        await self.tgbot.send(self.admin, self.t('notify'))

if __name__ == '__main__':
    asyncio.run(main().start())
