import ctypes
import locale
import logging
import pathlib

import yaml

DEFAULT = 'en'

def detect():
    """Pick a language code from the Windows UI language."""
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        name = locale.windows_locale.get(langid, '')      # e.g. 'zh_TW'
    except Exception:
        name = locale.getdefaultlocale()[0] or ''
    return name.split('_')[0].lower() or DEFAULT          # 'zh_TW' -> 'zh'

class I18n:
    def __init__(self, folder, lang='auto'):
        self.strings = {}
        for f in pathlib.Path(folder).glob('*.yml'):
            try:
                with open(f, encoding='utf-8') as fp:
                    self.strings[f.stem.lower()] = yaml.safe_load(fp) or {}
            except Exception as e:
                logging.error(f'cannot load {f}: {e}')

        lang = detect() if lang == 'auto' else str(lang).lower()
        lang = lang.split('-')[0].split('_')[0]           # 'zh-TW' / 'zh_TW' -> 'zh'
        self.lang = lang if lang in self.strings else DEFAULT

    def t(self, key, **kw):
        text = (self.strings.get(self.lang, {}).get(key)
                or self.strings.get(DEFAULT, {}).get(key)
                or key)
        try:
            return text.format(**kw)
        except (KeyError, IndexError):
            return text                       # bad placeholder in a yml file: show the raw text
