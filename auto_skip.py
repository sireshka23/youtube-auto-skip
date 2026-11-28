"""
YouTube Auto Skip.

Следит за экраном, находит кнопку «Пропустить» по картинке и нажимает её
настоящей мышью. Работает в фоне, управление через значок в трее
(рядом с часами): пауза, автозапуск вместе с Windows, выход.

Картинка кнопки уже встроена в программу и подбирается под любой размер
экрана. Если кнопку не находит, положи рядом с программой свои скриншоты
skip.png, skip2.png и т. д.
"""

import glob
import os
import sys
import threading
import time

import cv2
import numpy as np
import pyautogui

CHECK_INTERVAL = 1.0        # как часто искать кнопку, сек
COOLDOWN = 2.0              # пауза после клика, сек
THRESHOLD = 0.70            # порог совпадения (0.6 - 0.9), меньше = менее строго
SHRINK = 0.5                # во сколько раз уменьшаем скриншот для скорости
SCALES = np.geomspace(0.6, 2.4, 25)  # возможные размеры кнопки относительно шаблона

APP_NAME = "YouTubeAutoSkip"

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

try:  # координаты в реальных пикселях при масштабе Windows 125%, 150% и т. д.
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def bundled_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def load_templates():
    """Встроенный шаблон + пользовательские skip*.png рядом с программой."""
    paths = [bundled_path("skip_default.png")]
    paths += [p for p in sorted(glob.glob(os.path.join(app_dir(), "skip*.png")))
              if os.path.basename(p) != "skip_default.png"]
    templates = []
    for p in paths:
        try:  # imread не читает пути с русскими буквами, поэтому читаем байты сами
            img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        except Exception:
            img = None
        if img is not None:
            templates.append(img)
    return templates


def build_scaled(templates):
    """Заранее готовим шаблоны всех размеров, уже под уменьшенный скриншот."""
    out = []
    for t in templates:
        for s in SCALES:
            k = s * SHRINK
            w, h = int(t.shape[1] * k), int(t.shape[0] * k)
            if h < 8 or w < 20:
                continue
            out.append((k, cv2.resize(t, (w, h), interpolation=cv2.INTER_AREA)))
    return out


def find_button(gray_small, scaled, only=None):
    """Ищет кнопку. Возвращает ((x, y) центра в координатах уменьшенного снимка, индекс шаблона)
    или (None, None). only: список индексов шаблонов, если нужно проверить не все."""
    best_val, best_pos, best_idx = 0.0, None, None
    H, W = gray_small.shape
    indices = range(len(scaled)) if only is None else only
    for i in indices:
        _, tpl = scaled[i]
        h, w = tpl.shape
        if h >= H or w >= W:
            continue
        res = cv2.matchTemplate(gray_small, tpl, cv2.TM_CCOEFF_NORMED)
        _, val, _, loc = cv2.minMaxLoc(res)
        if val > best_val:
            best_val, best_pos, best_idx = val, (loc[0] + w // 2, loc[1] + h // 2), i
    if best_val >= THRESHOLD:
        return best_pos, best_idx
    return None, None


def grab_gray_small():
    shot = pyautogui.screenshot()
    arr = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2GRAY)
    return cv2.resize(arr, None, fx=SHRINK, fy=SHRINK, interpolation=cv2.INTER_AREA)


class Worker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.paused = False
        self.running = True
        self.scaled = build_scaled(load_templates())
        self.skipped = 0
        self.hint = None  # индекс шаблона, который сработал в прошлый раз
        self.cycle = 0

    def run(self):
        while self.running:
            if self.paused or not self.scaled:
                time.sleep(0.5)
                continue
            try:
                gray = grab_gray_small()
                self.cycle += 1
                pos, idx = None, None
                if self.hint is not None:  # быстрая проверка рядом с прошлым размером
                    near = range(max(0, self.hint - 2), min(len(self.scaled), self.hint + 3))
                    pos, idx = find_button(gray, self.scaled, list(near))
                if pos is None and (self.hint is None or self.cycle % 3 == 0):
                    pos, idx = find_button(gray, self.scaled)  # полный перебор размеров
                if pos:
                    self.hint = idx
                    x, y = int(pos[0] / SHRINK), int(pos[1] / SHRINK)
                    old = pyautogui.position()
                    pyautogui.click(x, y)
                    pyautogui.moveTo(old.x, old.y)
                    self.skipped += 1
                    time.sleep(COOLDOWN)
                    continue
            except Exception:
                pass
            time.sleep(CHECK_INTERVAL)


# ----- автозапуск (реестр Windows) -----

def _run_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except Exception:
        return False


def set_autostart(enable):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Run",
                        0, winreg.KEY_SET_VALUE) as k:
        if enable:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _run_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


# ----- значок в трее -----

def make_icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, 62, 62), fill=(220, 30, 30, 255))
    d.polygon([(24, 18), (24, 46), (46, 32)], fill=(255, 255, 255, 255))
    return img


def main():
    import pystray

    worker = Worker()
    worker.start()

    def toggle_pause(icon, item):
        worker.paused = not worker.paused

    def toggle_autostart(icon, item):
        try:
            set_autostart(not autostart_enabled())
        except Exception:
            pass

    def quit_app(icon, item):
        worker.running = False
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Пауза", toggle_pause, checked=lambda item: worker.paused),
        pystray.MenuItem("Запускать вместе с Windows", toggle_autostart,
                         checked=lambda item: autostart_enabled()),
        pystray.MenuItem("Выход", quit_app),
    )
    icon = pystray.Icon(APP_NAME, make_icon_image(), "YouTube Auto Skip", menu)
    icon.run()


if __name__ == "__main__":
    main()
