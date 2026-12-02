import pystray
from PIL import Image as PILImage

class Tray:
    def __init__(self, image_path, t, get_status, on_quit):
        """
        image_path : path to the icon png
        t          : i18n function, t('title') / t('quit')
        get_status : function returning the current status text
        on_quit    : function called when the user clicks Quit
        """
        self.t = t
        self.get_status = get_status
        self.on_quit = on_quit

        menu = pystray.Menu(
            pystray.MenuItem(lambda item: self.t('title'), None, enabled=False),
            pystray.MenuItem(lambda item: self.menu_lines()[0], None, enabled=False),
            pystray.MenuItem(lambda item: self.menu_lines()[1] if len(self.menu_lines()) > 1 else '',
                            None, enabled=False,
                            visible=lambda item: len(self.menu_lines()) > 1),
            pystray.MenuItem(lambda item: self.t('quit'), self._on_quit),
        )
        self.icon = pystray.Icon('work-bot', PILImage.open(image_path),
                                 self.t('title'), menu)

    def menu_lines(self):
        return self.get_status().split('\n')

    def start(self):
        self.icon.run_detached()

    def stop(self):
        self.icon.stop()

    def refresh(self, text):
        """Update the hover label and rebuild the menu text."""
        self.icon.title = f'{text}'
        self.icon.update_menu()

    def _on_quit(self, icon, item):
        self.on_quit()                    # runs in the pystray thread
