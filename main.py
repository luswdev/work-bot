import logging
import asyncio
import sys
import pathlib
from datetime import datetime, timedelta

import pystray
from PIL import Image as PILImage
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from PySide6.QtCore import QObject, Signal, QEvent, QTimer

from helper import logger, config, outlook, gmail, bot, qt

class TraySignals(QObject):
    show = Signal()
    quit = Signal()

class Hider(QObject):
    """Event filter: turns close (X) and minimize into 'hide to tray'."""
    def __init__(self, hide_cb):
        super().__init__()
        self.hide_cb = hide_cb
        self.allow_close = False

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Close and not self.allow_close:
            event.ignore()
            self.hide_cb()
            return True
        if event.type() == QEvent.WindowStateChange and obj.isMinimized():
            QTimer.singleShot(0, self.hide_cb)
        return False

class main:
    def __init__(self):
        self.base_path = pathlib.Path(__file__).parent.resolve()
        self.configs = config.config(f'{self.base_path}/config.yml')

        self.logger = logger.init_logging(self.configs.get('logger', 'type'))
        self.tgbot = bot.bot(self.configs.get('telegram', 'token'))
        self.admin = self.configs.get('telegram', 'admin')
        self.outlook = outlook.outlook(self.configs.get('outlook', 'keyword'))
        self.gmail = gmail.gmail(self.configs.get('gmail', 'keyword'), f'{self.base_path}/cerdentials.json', f'{self.base_path}/token.json')
        self.scheduler_loop = True
        self.target = self.configs.get('target', 'mail')

        self.countdown_text = '--:--:--'

    async def start(self):
        await self.tgbot.start()
        await self.scheduler()

    async def scheduler(self):
        while self.scheduler_loop:
            await self.job()
            if not self.scheduler_loop:
                break

            desired_time = datetime.now().replace(hour=10, minute=45, second=0, microsecond=0)  # every day 10:45 am
            sleep_duration = (desired_time - datetime.now()).total_seconds()

            if sleep_duration < 0:
                desired_time += timedelta(days = 1) # next day
                sleep_duration = (desired_time - datetime.now()).total_seconds()

            logging.info(f'next timer after {sleep_duration} seconds...')
            await asyncio.sleep(sleep_duration)

    async def stop(self, icon, item):
        self.scheduler_loop = False
        await self.tgbot.stop()
        self.app.closeAllWindows()
        icon.stop()

    async def job(self):
        logging.info('start searching...')

        today_date = datetime.now().strftime('%Y/%m/%d')
        if self.target == "gmail":
            tgt_time = self.gmail.search(today_date)
        elif self.target == "outlook":
            tgt_time = self.outlook.search(today_date)

        if tgt_time:
            logging.info(f"{today_date} {tgt_time}")
            await self.tgbot.send(self.admin, f"{today_date} {tgt_time}")
            self.show_app(tgt_time)
            if not self.scheduler_loop:        # user chose Quit
                await self.tgbot.stop()
                return
            await self.notify() # send after countdown (app closed)
        else:
            logging.info('no clock in time today')

    async def notify(self):
        await self.tgbot.send(self.admin, 'WORK OUT!!!!')

    def create_tray(self):
        image = PILImage.open(f'{self.base_path}/suitcase.png')
        menu = pystray.Menu(
            pystray.MenuItem(lambda item: f'Remaining: {self.countdown_text}', None, enabled=False),
            pystray.MenuItem('Show', lambda icon, item: self.signals.show.emit(), default=True),
            pystray.MenuItem('Quit', self.on_tray_quit),
        )
        return pystray.Icon('work-bot', image, 'work-bot', menu)

    # ---- tray callback (pystray thread) ----
    def on_tray_quit(self, icon, item):
        self.scheduler_loop = False
        self.signals.quit.emit()          # handled on the Qt main thread

    def on_tick(self, text):
        self.countdown_text = text
        self.icon.title = f'work-bot {text}'     # tooltip on hover
        self.icon.update_menu()                  # rebuild the menu text

    def on_finished(self):
        self.hider.allow_close = True            # let the close through the event filter
        self.window.close()

    # ---- Qt side (main thread) ----
    def hide_window(self):
        self.window.hide()
        self.icon.visible = True

    def restore_window(self):
        self.icon.visible = False
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def quit_app(self):
        self.hider.allow_close = True
        self.icon.stop()
        self.app.quit()

    def show_app(self, start_time):
        sys.argv = ['-platform', 'windows:darkmode=2']
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setStyle('Fusion')
        self.app.setWindowIcon(QIcon(f'{self.base_path}/suitcase.png'))
        self.app.setQuitOnLastWindowClosed(False)

        # create the tray once; it stays invisible until the window is hidden
        if not hasattr(self, 'icon'):
            self.signals = TraySignals()
            self.signals.show.connect(self.restore_window)
            self.signals.quit.connect(self.quit_app)
            self.icon = self.create_tray()
            self.icon.run_detached(setup=lambda icon: None)   # no auto-visible

        start_time = datetime.strptime(start_time, '%H:%M:%S').replace(
            year=datetime.now().year, month=datetime.now().month, day=datetime.now().day)
        if start_time < datetime.now().replace(hour=8, minute=0, second=0, microsecond=0):
            start_time = start_time.replace(hour=8, minute=0, second=0, microsecond=0)
        start_time += timedelta(hours=9)
        self.countdown_seconds = int((start_time - datetime.now()).total_seconds())

        self.window = qt.countdown_app(self.countdown_seconds, self.configs)
        self.window.ticked.connect(self.on_tick)
        self.window.finished.connect(self.on_finished)

        self.hider = Hider(self.hide_window)
        self.window.installEventFilter(self.hider)
        self.window.show()
        self.app.exec()

if __name__ == '__main__':
    mainer = main()
    asyncio.run(mainer.start())
