import json
import time
import uuid
import threading

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

import os

# Ключ авторизации (developers.sber.ru) вводится в приложении при первом запуске
# и хранится только на телефоне, в коде его нет.
KEY_FILE = os.path.join(os.path.expanduser("~"), "gigachat_key.txt")


def load_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_key(key):
    with open(KEY_FILE, "w", encoding="utf-8") as f:
        f.write(key.strip())

SCOPE = "GIGACHAT_API_PERS"

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
CHAT_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"

# Сертификаты Сбера не входят в стандартный набор. Для теста отключаем проверку,
# потом лучше подключить сертификат Минцифры через verify="путь/к/cert.pem"
VERIFY_SSL = False

# Названия приложений -> пакеты Android (дополняй сам)
APPS = {
    "youtube": "com.google.android.youtube",
    "telegram": "org.telegram.messenger",
    "chrome": "com.android.chrome",
    "камера": "com.android.camera",
    "настройки": "com.android.settings",
}

SYSTEM_PROMPT = (
    "Ты милый кот-помощник по имени Мурзик на телефоне. Отвечай коротко и с юмором. "
    "ВСЕГДА отвечай только JSON без лишнего текста в формате: "
    '{"say": "что сказать", "action": {"type": "none|open_url|open_app|call|alarm|torch|settings", "value": ""}}. '
    "open_url: value это полный адрес сайта. open_app: value это название приложения "
    "на английском в нижнем регистре (youtube, telegram, chrome). "
    "call: value это номер телефона (откроется набор). "
    "alarm: value это время HH:MM. torch: value это on или off. "
    "settings: открыть настройки. "
    "Если действие не нужно, type = none."
)


class GigaChat:
    def __init__(self):
        self.token = None
        self.expires = 0
        self.history = [{"role": "system", "content": SYSTEM_PROMPT}]

    def _get_token(self):
        if self.token and time.time() < self.expires - 60:
            return self.token
        r = requests.post(
            OAUTH_URL,
            headers={
                "Authorization": f"Basic {load_key()}",
                "RqUID": str(uuid.uuid4()),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"scope": SCOPE},
            verify=VERIFY_SSL,
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        self.token = data["access_token"]
        self.expires = data["expires_at"] / 1000
        return self.token

    def ask(self, text):
        self.history.append({"role": "user", "content": text})
        r = requests.post(
            CHAT_URL,
            headers={"Authorization": f"Bearer {self._get_token()}"},
            json={"model": "GigaChat", "messages": self.history[-20:] or self.history},
            verify=VERIFY_SSL,
            timeout=60,
        )
        r.raise_for_status()
        answer = r.json()["choices"][0]["message"]["content"]
        self.history.append({"role": "assistant", "content": answer})
        return answer


def parse_reply(raw):
    """Достаём JSON из ответа модели. Если не получилось, просто показываем текст."""
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        data = json.loads(raw[start:end])
        return data.get("say", ""), data.get("action", {"type": "none"})
    except Exception:
        return raw, {"type": "none"}


def run_action(action):
    """Выполняем команду на Android через pyjnius."""
    kind = action.get("type", "none")
    value = action.get("value", "")
    if kind == "none":
        return
    try:
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Intent = autoclass("android.content.Intent")
        activity = PythonActivity.mActivity

        if kind == "open_url":
            Uri = autoclass("android.net.Uri")
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(value))
            activity.startActivity(intent)
        elif kind == "open_app":
            package = APPS.get(value.lower(), value)
            intent = activity.getPackageManager().getLaunchIntentForPackage(package)
            if intent:
                activity.startActivity(intent)
        elif kind == "call":
            Uri = autoclass("android.net.Uri")
            intent = Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + value))
            activity.startActivity(intent)
        elif kind == "alarm":
            AlarmClock = autoclass("android.provider.AlarmClock")
            h, m = value.split(":")
            intent = Intent(AlarmClock.ACTION_SET_ALARM)
            intent.putExtra(AlarmClock.EXTRA_HOUR, int(h))
            intent.putExtra(AlarmClock.EXTRA_MINUTES, int(m))
            activity.startActivity(intent)
        elif kind == "torch":
            cm = activity.getSystemService("camera")
            cm.setTorchMode(cm.getCameraIdList()[0], value == "on")
        elif kind == "settings":
            Settings = autoclass("android.provider.Settings")
            activity.startActivity(Intent(Settings.ACTION_SETTINGS))
    except Exception as e:
        print("Ошибка действия:", e)


class CatApp(App):
    def build(self):
        self.ai = GigaChat()
        root = BoxLayout(orientation="vertical", padding=8, spacing=8)

        first = "🐱 Мурзик: мяу! Чем помочь?" if load_key() else \
            "🐱 Мурзик: мяу! Вставь ключ авторизации GigaChat в строку ниже и нажми «Отправить»."
        self.log = Label(text=first, size_hint_y=None,
                         halign="left", valign="top", markup=False)
        self.log.bind(width=lambda *a: setattr(self.log, "text_size", (self.log.width, None)))
        self.log.bind(texture_size=lambda *a: setattr(self.log, "height", self.log.texture_size[1]))
        scroll = ScrollView()
        scroll.add_widget(self.log)

        row = BoxLayout(size_hint_y=None, height=120, spacing=8)
        self.input = TextInput(multiline=False, hint_text="Напиши коту...")
        self.input.bind(on_text_validate=self.send)
        btn = Button(text="Отправить", size_hint_x=0.35)
        btn.bind(on_release=self.send)
        row.add_widget(self.input)
        row.add_widget(btn)

        root.add_widget(scroll)
        root.add_widget(row)
        return root

    def say(self, text):
        self.log.text += "\n" + text

    def send(self, *_):
        text = self.input.text.strip()
        if not text:
            return
        self.input.text = ""
        if not load_key():
            save_key(text)
            self.say("🐱 Мурзик: ключ сохранён! Теперь пиши мне команды.")
            return
        self.say("Ты: " + text)
        threading.Thread(target=self.worker, args=(text,), daemon=True).start()

    def worker(self, text):
        try:
            reply, action = parse_reply(self.ai.ask(text))
        except Exception as e:
            reply, action = f"Мяу, ошибка: {e}", {"type": "none"}
        Clock.schedule_once(lambda dt: self.say("🐱 Мурзик: " + reply))
        Clock.schedule_once(lambda dt: run_action(action))


if __name__ == "__main__":
    CatApp().run()
