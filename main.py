import json
import os
import threading
import time
import uuid

import requests
import urllib3
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

urllib3.disable_warnings()

SCOPE = "GIGACHAT_API_PERS"
OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
CHAT_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"

# Сертификаты Сбера не входят в стандартный набор, поэтому проверка выключена.
# Позже можно подключить сертификат Минцифры: verify="путь/к/cert.pem"
VERIFY_SSL = False

# Названия приложений -> пакеты Android (дополняй сам)
APPS = {
    "youtube": "com.google.android.youtube",
    "telegram": "org.telegram.messenger",
    "chrome": "com.android.chrome",
    "camera": "com.android.camera",
    "settings": "com.android.settings",
}

SYSTEM_PROMPT = (
    "Ты милый кот-помощник по имени Мурзик на телефоне. Отвечай коротко и с юмором. "
    "ВСЕГДА отвечай только JSON без лишнего текста в формате: "
    '{"say": "что сказать", "action": {"type": "none", "value": ""}}. '
    "Допустимые type: none, open_url, open_app, call, alarm, torch, settings. "
    "open_url: value это полный адрес сайта. "
    "open_app: value это название приложения на английском в нижнем регистре "
    "(youtube, telegram, chrome). "
    "call: value это номер телефона (откроется набор). "
    "alarm: value это время HH:MM. torch: value это on или off. "
    "settings: открыть настройки. "
    "Если действие не нужно, type = none."
)


# ---------- хранение ключа ----------
def _key_path():
    try:
        base = App.get_running_app().user_data_dir
    except Exception:
        base = os.path.expanduser("~")
    return os.path.join(base, "gigachat_key.txt")


def load_key():
    try:
        with open(_key_path(), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_key(key):
    with open(_key_path(), "w", encoding="utf-8") as f:
        f.write(key.strip())


def delete_key():
    try:
        os.remove(_key_path())
    except OSError:
        pass


# ---------- GigaChat ----------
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
                "Authorization": "Basic " + load_key(),
                "RqUID": str(uuid.uuid4()),
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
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
        # системное сообщение всегда первое, дальше только последние 19
        messages = [self.history[0]] + self.history[1:][-19:]
        r = requests.post(
            CHAT_URL,
            headers={"Authorization": "Bearer " + self._get_token()},
            json={"model": "GigaChat", "messages": messages},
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
        return data.get("say", ""), data.get("action") or {"type": "none"}
    except Exception:
        return raw, {"type": "none"}


# ---------- управление телефоном ----------
def run_action(action):
    """Выполняем команду на Android. Возвращаем текст ошибки или None."""
    kind = action.get("type", "none")
    value = str(action.get("value", ""))
    if kind == "none":
        return None
    try:
        from jnius import autoclass, cast

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Intent = autoclass("android.content.Intent")
        activity = PythonActivity.mActivity

        if kind == "open_url":
            Uri = autoclass("android.net.Uri")
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(value)))

        elif kind == "open_app":
            package = APPS.get(value.lower(), value)
            intent = activity.getPackageManager().getLaunchIntentForPackage(package)
            if intent is None:
                return "Не нашёл приложение: " + value
            activity.startActivity(intent)

        elif kind == "call":
            Uri = autoclass("android.net.Uri")
            activity.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + value)))

        elif kind == "alarm":
            AlarmClock = autoclass("android.provider.AlarmClock")
            hour, minute = value.split(":")
            intent = Intent(AlarmClock.ACTION_SET_ALARM)
            intent.putExtra(AlarmClock.EXTRA_HOUR, int(hour))
            intent.putExtra(AlarmClock.EXTRA_MINUTES, int(minute))
            intent.putExtra(AlarmClock.EXTRA_SKIP_UI, True)
            activity.startActivity(intent)

        elif kind == "torch":
            cm = cast(
                "android.hardware.camera2.CameraManager",
                activity.getSystemService("camera"),
            )
            cm.setTorchMode(cm.getCameraIdList()[0], value == "on")

        elif kind == "settings":
            Settings = autoclass("android.provider.Settings")
            activity.startActivity(Intent(Settings.ACTION_SETTINGS))

        else:
            return "Не знаю такой команды: " + kind
    except Exception as e:
        return "Не получилось выполнить действие: " + str(e)
    return None


# ---------- интерфейс ----------
class CatApp(App):
    def build(self):
        self.ai = GigaChat()
        root = BoxLayout(orientation="vertical", padding=8, spacing=8)

        if load_key():
            first = "Мурзик: мяу! Чем помочь? (/ключ сбросит ключ GigaChat)"
        else:
            first = ("Мурзик: мяу! Вставь ключ авторизации GigaChat "
                     "в строку ниже и нажми «Отправить».")
        self.log = Label(text=first, size_hint_y=None, halign="left", valign="top")
        self.log.bind(width=lambda *a: setattr(self.log, "text_size", (self.log.width, None)))
        self.log.bind(texture_size=lambda *a: setattr(self.log, "height", self.log.texture_size[1]))
        self.scroll = ScrollView()
        self.scroll.add_widget(self.log)

        row = BoxLayout(size_hint_y=None, height=140, spacing=8)
        self.input = TextInput(multiline=False, hint_text="Напиши коту...")
        self.input.bind(on_text_validate=self.send)
        btn = Button(text="Отправить", size_hint_x=0.35)
        btn.bind(on_release=self.send)
        row.add_widget(self.input)
        row.add_widget(btn)

        root.add_widget(self.scroll)
        root.add_widget(row)
        return root

    def say(self, text):
        self.log.text += "\n" + text
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 0), 0.1)

    def send(self, *_):
        text = self.input.text.strip()
        if not text:
            return
        self.input.text = ""

        if text == "/ключ":
            delete_key()
            self.ai.token = None
            self.say("Мурзик: ключ удалён. Вставь новый ключ и нажми «Отправить».")
            return
        if not load_key():
            save_key(text)
            self.ai.token = None
            self.say("Мурзик: ключ сохранён! Теперь пиши мне команды.")
            return

        self.say("Ты: " + text)
        threading.Thread(target=self.worker, args=(text,), daemon=True).start()

    def worker(self, text):
        try:
            reply, action = parse_reply(self.ai.ask(text))
        except Exception as e:
            reply, action = "Мяу, ошибка: " + str(e), {"type": "none"}
            if "401" in str(e) or "400" in str(e):
                reply += "\nПохоже, ключ неверный. Напиши /ключ и вставь новый."
        Clock.schedule_once(lambda dt: self.say("Мурзик: " + reply))

        def do_action(dt):
            error = run_action(action)
            if error:
                self.say("Мурзик: " + error)

        Clock.schedule_once(do_action)


if __name__ == "__main__":
    CatApp().run()
