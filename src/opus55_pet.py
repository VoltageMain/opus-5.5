import json
import math
import random
import re
import time
from typing import Any, List

from android.content import Context
from android.graphics import BitmapFactory
from android.graphics.drawable import GradientDrawable
from android.hardware import Sensor, SensorEventListener, SensorManager
from android.os import Handler, Looper
from android.util import Base64, TypedValue
from android.view import MotionEvent, View
from android.widget import FrameLayout, ImageView, TextView
from java import dynamic_proxy, jarray, jint
from org.telegram.messenger import ApplicationLoader, AndroidUtilities, MessagesController, NotificationCenter, UserObject
from org.telegram.ui import ChatActivity, LaunchActivity
from org.telegram.ui.ActionBar import Theme

from android_utils import R, log, run_on_ui_thread
from base_plugin import AppEvent, BasePlugin, HookResult, MenuItemData, MenuItemType
from client_utils import get_last_fragment, run_on_queue
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper
from ui.settings import Divider, Header, Selector, Switch, Text

try:
    from org.telegram.ui.Cells import ChatMessageCell
except Exception:
    ChatMessageCell = None

__id__ = "opus55_pet"
__name__ = "Claude Opus 5.5 Pet"
__description__ = (
    "Питомец Opus 5.5 для exteraGram: ходит по экрану, падает с гравитацией, "
    "стоит на пузырях сообщений и поле ввода, говорит и реагирует на сообщения. "
    "Перетаскивание, бросок и тряска телефона.\n\n"
    "Opus 5.5 pet for exteraGram: walks around, falls with gravity, stands on message bubbles "
    "and the input field, talks and reacts to messages. Drag, throw, and shake the phone.\n\n"
    "Настройки: размер, гравитация, прогулки, фразы, реакции Telegram, тряска, проверка обновлений.\n"
    "Settings: size, gravity, wandering, phrases, Telegram reactions, shake, update check."
)
__author__ = "@endware"
__version__ = "0.1.0"
__app_version__ = ">=13.1.1"
__min_version__ = ">=13.1.1"
__icon__ = "FloppatmotherSet/0"
__category__ = ["fun", "tools"]

SIZE_ITEMS = ["Маленький", "Средний", "Большой"]
SIZE_DP = [104.0, 156.0, 208.0]
FEET_RATIO = 0.965
WALK_SPEED = 42.0
GRAVITY_ACCEL = 2600.0
SHAKE_JERK = 14.0
SHAKE_HITS = 3
SHAKE_WINDOW = 0.9
UPDATE_REPO = "VoltageMain/opus-5.5"
UPDATE_API = "https://api.github.com/repos/VoltageMain/opus-5.5/releases?per_page=1"
UPDATE_PAGE = "https://github.com/VoltageMain/opus-5.5/releases/latest"
UPDATE_INTERVAL = 86400

MAX_KEYWORD_TEXT = 400
MAX_SCAN_MESSAGES = 10
MAX_CHAT_VISITS = 200

PHRASES = {
    "hello": ["Opus 5.5 на связи.", "Готов к работе.", "Контекст загружен."],
    "idle": [
        "Готов к задаче.",
        "Контекст собран.",
        "Проверяю логику…",
        "Можно я здесь поработаю?",
        "Люблю точные формулировки.",
        "Токены расходуются.",
        "Уточни детали — и погнали.",
        "Я бы начал с плана.",
        "Это интересный кейс.",
        "Продолжаем?",
        "Между запросами отдыхаю.",
        "Всё под контролем.",
        "Дай мне контекст.",
        "Хороший чат.",
    ],
    "mail": ["Новое сообщение в контексте.", "Входящее сообщение.", "Похоже, ждут ответа.", "Уведомление."],
    "sent": ["Ответ ушёл.", "Отправлено. Жду вводных.", "Принято и отправлено.", "Сообщение доставлено."],
    "essay": ["Большой запрос — принимаю.", "Много контекста. Разбираю.", "Это задача на подумать.", "Прочитал целиком."],
    "love": ["Приятно. Спасибо.", "Тёплые слова приняты.", "Записал в память."],
    "laugh": ["Ха. Неплохо.", "Оценено.", "Смешно."],
    "hi": ["Привет.", "Здравствуй.", "На связи."],
    "jump": ["Подъём.", "Прыжок.", "Вверх."],
    "land": ["Приземлился.", "Устойчиво.", "Мягкая посадка."],
    "attention": ["Внимание.", "На связи.", "Готов."],
    "tap": ["Да?", "Я здесь.", "Говори."],
    "drag": ["Меня перемещают.", "Куда курсор?", "Держи крепче."],
    "throw": ["Запуск.", "Лечу.", "Ускорение."],
    "shake": ["Тряска обнаружена.", "Калибровка сбита.", "Летим."],
    "chat_new": ["Новый диалог: {name}.", "Открыт чат: {name}.", "Что у {name}?"],
    "chat_again": ["Снова {name}.", "Продолжаем с {name}.", "Знакомый контекст."],
    "chat_self": ["Заметки. Полезно.", "Избранное. Сохраняю мысли.", "Личный контекст."],
}

KEYWORDS = (
    ("love", re.compile(r"❤|♥|💕|💖|😘|😍|🥰|\bлюблю\b|\bобнима\w*|\bцелую\b|\blove\b")),
    ("laugh", re.compile(r"(?:ха){2,}|(?:хе){2,}|(?:хи){2,}|\bлол\b|\blol\b|\bржу\w*|😂|🤣")),
    ("hi", re.compile(r"\b(?:привет\w*|здравствуй\w*|хай|салют|hello|hi|hey)\b")),
)

POSES_B64 = {}


class NewMessagesDelegate(dynamic_proxy(NotificationCenter.NotificationCenterDelegate)):
    def __init__(self, plugin):
        super().__init__()
        self.plugin = plugin

    def didReceivedNotification(self, id, account, args):
        plugin = self.plugin
        if plugin is None or plugin._delegate is not self:
            return
        try:
            plugin._on_notification(id, int(account), args)
        except Exception as e:
            log(f"[{__id__}] notification error: {e}")


class ShakeListener(dynamic_proxy(SensorEventListener)):
    def __init__(self, plugin):
        super().__init__()
        self.plugin = plugin

    def onSensorChanged(self, event):
        try:
            values = event.values
            self.plugin._on_accel(float(values[0]), float(values[1]), float(values[2]))
        except Exception as e:
            log(f"[{__id__}] sensor error: {e}")

    def onAccuracyChanged(self, sensor, accuracy):
        pass


class PetTouchListener(dynamic_proxy(View.OnTouchListener)):
    def __init__(self, plugin):
        super().__init__()
        self.plugin = plugin

    def onTouch(self, view, event):
        try:
            return self.plugin._on_touch(event)
        except Exception as e:
            log(f"[{__id__}] touch error: {e}")
            return False


class Opus55PetPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self._handler = None
        self._tick_r = None
        self._running = False
        self._paused = False
        self._unloaded = False
        self._cfg = {}

        self._decor = None
        self._pet = None
        self._bubble = None
        self._delegate = None
        self._accounts = []
        self._chat_dialog = 0
        self._chat_visits = {}

        self._pose_cache = {}
        self._pose_key = None
        self._w = 1
        self._h = 1
        self._feet = 1.0

        self._reset_state()

    def on_plugin_load(self):
        self._reload_cfg()
        self._handler = Handler(Looper.getMainLooper())
        self._tick_r = R(self._tick)
        self.add_menu_item(
            MenuItemData(
                menu_type=MenuItemType.DRAWER_MENU,
                text="Питомец Opus 5.5",
                on_click=self._on_menu_toggle,
                item_id="opus55_toggle",
                icon="msg_emoji_cat",
            )
        )
        self.add_on_send_message_hook()
        self._delegate = NewMessagesDelegate(self)
        run_on_ui_thread(self._add_observers)
        run_on_ui_thread(lambda: self._start(greet=True))
        if self._cfg.get("update_check", False):
            run_on_ui_thread(lambda: self._check_updates(False), 5000)

    def on_plugin_unload(self):
        self._unloaded = True
        self._running = False
        if self._handler is not None and self._tick_r is not None:
            self._handler.removeCallbacks(self._tick_r)
        delegate = self._delegate
        self._delegate = None
        accounts = self._accounts
        self._accounts = []
        run_on_ui_thread(lambda: self._remove_observers(delegate, accounts))
        run_on_ui_thread(self._stop_sensor)
        run_on_ui_thread(self._detach_views)
        self._pose_cache.clear()

    def on_app_event(self, event_type):
        if event_type == AppEvent.PAUSE:
            self._paused = True
            if self._handler is not None and self._tick_r is not None:
                self._handler.removeCallbacks(self._tick_r)
            run_on_ui_thread(self._stop_sensor)
        elif event_type == AppEvent.RESUME:
            self._paused = False
            self._reload_cfg()
            run_on_ui_thread(lambda: self._start(greet=False))

    def on_send_message_hook(self, account, params):
        try:
            text = getattr(params, "message", None)
            length = len(str(text)) if text is not None else 0
            run_on_ui_thread(lambda: self._on_sent(length))
        except Exception as e:
            log(f"[{__id__}] send hook error: {e}")
        return HookResult()

    def _add_observers(self):
        delegate = self._delegate
        if delegate is None or self._unloaded:
            return
        for account in range(16):
            try:
                NotificationCenter.getInstance(account).addObserver(
                    delegate, NotificationCenter.didReceiveNewMessages
                )
                self._accounts.append(account)
            except Exception:
                break

    def _remove_observers(self, delegate, accounts):
        if delegate is None:
            return
        for account in accounts:
            try:
                NotificationCenter.getInstance(account).removeObserver(
                    delegate, NotificationCenter.didReceiveNewMessages
                )
            except Exception as e:
                log(f"[{__id__}] remove observer error: {e}")

    def _reload_cfg(self):
        self._cfg = {
            "show": bool(self.get_setting("show", True)),
            "size": int(self.get_setting("size", 1) or 0),
            "gravity": bool(self.get_setting("gravity", True)),
            "wander": bool(self.get_setting("wander", True)),
            "phrases": bool(self.get_setting("phrases", True)),
            "tg_events": bool(self.get_setting("tg_events", True)),
            "shake": bool(self.get_setting("shake", True)),
            "update_check": bool(self.get_setting("update_check", False)),
        }

    def _on_cfg_change(self, key, value):
        self._cfg[key] = value
        if key == "show":
            run_on_ui_thread(lambda: self._apply_show(bool(value)))
        elif key == "size":
            run_on_ui_thread(self._rebuild_sprites)
        elif key == "shake":
            run_on_ui_thread(self._start_sensor if value else self._stop_sensor)
        elif key == "update_check" and value:
            run_on_ui_thread(lambda: self._check_updates(True))

    def _on_menu_toggle(self, context=None):
        show = not self._cfg.get("show", True)
        self._cfg["show"] = show
        self.set_setting("show", show)
        run_on_ui_thread(lambda: self._apply_show(show))

    def _apply_show(self, show):
        if show:
            self._start(greet=True)
        else:
            self._running = False
            if self._handler is not None:
                self._handler.removeCallbacks(self._tick_r)
            self._stop_sensor()
            self._detach_views()

    def _on_ui(self, fn):
        try:
            if Looper.myLooper() == Looper.getMainLooper():
                fn()
                return
        except Exception:
            pass
        run_on_ui_thread(fn)

    def _start(self, greet):
        if self._unloaded or self._paused or not self._cfg.get("show", True):
            return
        if greet:
            self._greet_pending = True
        try:
            self._ensure_attached()
        except Exception as e:
            log(f"[{__id__}] attach error: {e}")
        if self._pet is None:
            run_on_ui_thread(lambda: self._start(greet), 700)
            return
        self._running = True
        self._last_tick = time.monotonic()
        self._start_sensor()
        self._schedule(16)

    def _current_activity(self):
        activity = None
        try:
            activity = LaunchActivity.instance
        except Exception:
            activity = None
        if activity is None:
            try:
                fragment = get_last_fragment()
                activity = fragment.getParentActivity() if fragment is not None else None
            except Exception:
                activity = None
        return activity

    def _ensure_attached(self):
        activity = self._current_activity()
        if activity is None or activity.isFinishing():
            return
        decor = activity.getWindow().getDecorView()
        if (
            self._pet is not None
            and self._decor is not None
            and self._pet.getParent() is not None
            and self._decor.equals(decor)
        ):
            return
        self._detach_views()
        self._decor = decor
        self._build_views(activity)

    def _build_views(self, context):
        self._update_metrics()
        pet = ImageView(context)
        pet.setScaleType(ImageView.ScaleType.FIT_XY)
        pet.setClickable(True)
        pet.setFocusable(False)
        pet.setOnTouchListener(PetTouchListener(self))
        self._decor.addView(pet, FrameLayout.LayoutParams(self._w, self._h))
        self._pet = pet
        self._pose_key = None

        bubble = TextView(context)
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.0)
        bubble.setMaxWidth(AndroidUtilities.dp(220))
        bubble.setPadding(AndroidUtilities.dp(10), AndroidUtilities.dp(6), AndroidUtilities.dp(10), AndroidUtilities.dp(6))
        try:
            bubble.setTypeface(AndroidUtilities.bold())
        except Exception:
            pass
        bubble.setVisibility(View.GONE)
        self._decor.addView(bubble, FrameLayout.LayoutParams(-2, -2))
        self._bubble = bubble
        self._bubble_visible = False
        self._pos_ready = False

    def _detach_views(self):
        self._hide_bubble()
        self._remove_view(self._bubble)
        self._remove_view(self._pet)
        self._pet = None
        self._bubble = None
        self._decor = None
        self._platform = None
        self._platforms = []
        self._pose_key = None

    def _remove_view(self, view):
        if view is None:
            return
        try:
            view.animate().cancel()
        except Exception:
            pass
        try:
            parent = view.getParent()
            if parent is not None:
                parent.removeView(view)
        except Exception:
            pass

    def _update_metrics(self):
        idx = clamp(int(self._cfg.get("size", 1)), 0, len(SIZE_DP) - 1)
        self._w = max(2, AndroidUtilities.dp(SIZE_DP[idx]))
        self._h = self._w
        self._feet = self._h * FEET_RATIO

    def _rebuild_sprites(self):
        old_feet = self._feet
        self._update_metrics()
        if self._pet is None:
            return
        self._y += old_feet - self._feet
        lp = self._pet.getLayoutParams()
        lp.width = self._w
        lp.height = self._h
        self._pet.setLayoutParams(lp)
        self._pose_key = None
        self._schedule(16)

    def _pose(self, key):
        bmp = self._pose_cache.get(key)
        if bmp is not None:
            return bmp
        data = POSES_B64.get(key) or POSES_B64.get("idle_stand")
        if not data:
            return None
        try:
            raw = Base64.decode(data, Base64.DEFAULT)
            bmp = BitmapFactory.decodeByteArray(raw, 0, len(raw))
        except Exception as e:
            log(f"[{__id__}] bitmap error: {e}")
            return None
        if bmp is not None:
            self._pose_cache[key] = bmp
        return bmp

    def _set_pose(self, key):
        if key == self._pose_key:
            return
        bmp = self._pose(key)
        if bmp is None:
            return
        try:
            self._pet.setImageBitmap(bmp)
            self._pose_key = key
        except Exception as e:
            log(f"[{__id__}] set bitmap error: {e}")

    def _reset_state(self):
        now = time.monotonic()
        self._state = "idle"
        self._x = 0.0
        self._y = 0.0
        self._vx = 0.0
        self._vy = 0.0
        self._pos_ready = False
        self._last_tick = now
        self._next_action = now + 4.0
        self._next_blink = now + 2.0
        self._blink_until = 0.0
        self._fidget_until = 0.0
        self._fidget_pose = "idle_look"
        self._look = 0
        self._expr = None
        self._expr_until = 0.0
        self._expr_start = 0.0
        self._land_pose = None
        self._land_until = 0.0
        self._hop_active = False
        self._hop_off = 0.0
        self._hop_vy = 0.0
        self._walk_target = 0.0
        self._bubble_visible = False
        self._bubble_fade_in = False
        self._bubble_until = 0.0
        self._bubble_gen = 0
        self._last_phrase = None
        self._bounds_cache = None
        self._bounds_time = 0.0
        self._attach_check = 0.0
        self._greet_pending = False
        self._next_msg_react = 0.0
        self._next_sent_react = 0.0
        self._next_chat_comment = now + 8.0
        self._platform = None
        self._platforms = []
        self._platform_scan = 0.0
        self._platform_moving = False
        self._platform_span = None
        self._touch = None
        self._last_tap = 0.0
        self._sensor_manager = None
        self._sensor_listener = None
        self._accel_prev = None
        self._shake_hits = []
        self._shake_pending = 0.0
        self._update_checking = False

    def _schedule(self, delay):
        if self._handler is None or self._tick_r is None:
            return
        self._handler.removeCallbacks(self._tick_r)
        self._handler.postDelayed(self._tick_r, int(delay))

    def _tick(self):
        if not self._running or self._paused:
            return
        try:
            self._step()
        except Exception as e:
            log(f"[{__id__}] tick error: {e}")
        if self._running and not self._paused:
            self._schedule(self._next_delay())

    def _next_delay(self):
        if self._pet is None:
            return 1000
        if (
            self._state in ("fly", "walk", "press", "drag")
            or self._hop_active
            or self._bubble_fade_in
            or self._platform_moving
        ):
            return 16
        return 80

    def _dp(self, value):
        return float(AndroidUtilities.dp(value))

    def _bounds(self, now):
        if self._bounds_cache is not None and now - self._bounds_time < 0.4:
            return self._bounds_cache
        decor = self._decor
        width = decor.getWidth()
        height = decor.getHeight()
        top_inset = AndroidUtilities.statusBarHeight
        bottom_inset = AndroidUtilities.navigationBarHeight
        try:
            insets = decor.getRootWindowInsets()
            if insets is not None:
                top_inset = insets.getSystemWindowInsetTop()
                bottom_inset = insets.getSystemWindowInsetBottom()
        except Exception:
            pass
        self._bounds_cache = (
            0.0,
            float(max(0, width - self._w)),
            float(top_inset),
            float(max(top_inset, height - bottom_inset - self._feet)),
            width,
            height,
        )
        self._bounds_time = now
        return self._bounds_cache

    def _step(self):
        now = time.monotonic()
        dt = clamp(now - self._last_tick, 0.0, 0.05)
        self._last_tick = now

        if now >= self._attach_check:
            self._attach_check = now + 1.0
            self._ensure_attached()
            if self._pet is not None and self._pos_ready:
                self._poll_chat(now)
        if self._pet is None or self._decor is None:
            return
        if self._decor.getWidth() <= 0:
            return

        min_x, max_x, min_y, max_y, width, height = self._bounds(now)
        if not self._pos_ready:
            self._restore_position(min_x, max_x, min_y, max_y)
            self._pos_ready = True
            if self._greet_pending:
                self._greet_pending = False
                self._hop(self._dp(320))
                self._say("hello")

        gravity = bool(self._cfg.get("gravity", True))
        if self._shake_pending and self._state not in ("press", "drag"):
            self._apply_shake(now, gravity)
        if self._state in ("press", "drag"):
            pass
        elif self._state == "fly":
            self._step_fly(dt, now, gravity, min_x, max_x, min_y, max_y)
        elif self._state in ("idle", "walk"):
            self._step_ground(dt, now, gravity, min_x, max_x, min_y, max_y)

        if self._hop_active:
            self._hop_off += self._hop_vy * dt
            self._hop_vy += self._dp(GRAVITY_ACCEL) * dt
            if self._hop_off >= 0.0:
                self._hop_off = 0.0
                self._hop_vy = 0.0
                self._hop_active = False

        self._render(now)
        self._update_bubble(now, width, min_y)

    def _step_ground(self, dt, now, gravity, min_x, max_x, min_y, max_y):
        if self._state != "walk":
            self._x = clamp(self._x, min_x, max_x)

        self._platform_moving = False
        if gravity:
            if self._platform is not None:
                if not self._follow_platform(min_y, max_y):
                    self._fall(self._dp(WALK_SPEED) * self._look if self._state == "walk" else 0.0)
                    return
            elif self._y < max_y - 0.5 and not self._hop_active:
                self._fall(0.0)
                return
            else:
                self._y = min(self._y, max_y)
        else:
            self._y = clamp(self._y, min_y, max_y)

        if self._state == "walk":
            direction = 1 if self._walk_target > self._x else -1
            self._look = direction
            self._x += direction * self._dp(WALK_SPEED) * dt
            reached = (direction > 0 and self._x >= self._walk_target) or (
                direction < 0 and self._x <= self._walk_target
            )
            hit_edge = (direction < 0 and self._x <= min_x) or (direction > 0 and self._x >= max_x)
            if reached or hit_edge:
                self._x = clamp(self._x, min_x, max_x)
                self._state = "idle"
                self._next_action = now + random.uniform(2.5, 6.0)
                self._save_position()
            return

        if now >= self._next_blink:
            self._blink_until = now + 0.13
            self._next_blink = now + (0.35 if random.random() < 0.15 else random.uniform(2.0, 5.5))

        if now < self._next_action or self._hop_active:
            return
        self._next_action = now + random.uniform(3.5, 9.0)

        if not self._cfg.get("wander", True):
            if random.random() < 0.6:
                self._look = random.choice((-1, 0, 1))
            return

        roll = random.random()
        if roll < 0.45:
            distance = random.uniform(self._dp(40), self._dp(160)) * random.choice((-1, 1))
            target = clamp(self._x + distance, min_x, max_x)
            if abs(target - self._x) > self._dp(12):
                self._walk_target = target
                self._state = "walk"
        elif roll < 0.65:
            self._look = random.choice((-1, 0, 1))
            self._fidget_pose = random.choice(("idle_look", "idle_signature"))
            self._fidget_until = now + 1.6
        elif roll < 0.87:
            self._say("idle")
        else:
            self._hop(self._dp(280))
            self._say("jump")

    def _fall(self, vx):
        self._state = "fly"
        self._platform = None
        self._platforms = []
        self._platform_scan = 0.0
        self._vx = vx
        self._vy = 0.0

    def _feet_on(self, x0, x1):
        feet0 = self._x + self._w * 0.18
        feet1 = self._x + self._w * 0.82
        return min(feet1, x1) - max(feet0, x0) >= self._w * 0.12

    def _platform_rect(self, view, kind, dloc=None):
        try:
            if view is None or not view.isAttachedToWindow() or view.getVisibility() != View.VISIBLE:
                return None
            if dloc is None:
                dloc = jarray(jint)([0, 0])
                self._decor.getLocationInWindow(dloc)
            loc = jarray(jint)([0, 0])
            view.getLocationInWindow(loc)
            x = float(loc[0] - dloc[0])
            y = float(loc[1] - dloc[1])
            if kind == "msg":
                left = view.getBackgroundDrawableLeft()
                right = view.getBackgroundDrawableRight()
                top = view.getBackgroundDrawableTop()
                if right - left < self._dp(40):
                    return None
                return (x + left, x + right, y + top)
            return (x, x + view.getWidth(), y)
        except Exception:
            return None

    def _scan_platforms(self, min_y, max_y):
        result = []
        try:
            fragment = get_last_fragment()
            if fragment is None or not isinstance(fragment, ChatActivity):
                return result
            dloc = jarray(jint)([0, 0])
            self._decor.getLocationInWindow(dloc)
            views = []
            enter = fragment.getChatActivityEnterView()
            if enter is not None:
                views.append((enter, "input"))
            listing = fragment.getChatListView()
            if listing is not None and ChatMessageCell is not None:
                for i in range(listing.getChildCount()):
                    child = listing.getChildAt(i)
                    if child is not None and isinstance(child, ChatMessageCell):
                        views.append((child, "msg"))
            lowest = min_y + self._feet - self._dp(10)
            highest = max_y + self._feet
            for view, kind in views:
                rect = self._platform_rect(view, kind, dloc)
                if rect is None:
                    continue
                x0, x1, top = rect
                if x1 - x0 >= self._w * 0.6 and lowest <= top <= highest:
                    result.append((view, kind, x0, x1, top))
        except Exception as e:
            log(f"[{__id__}] platform scan error: {e}")
        return result

    def _follow_platform(self, min_y, max_y):
        view, kind = self._platform
        rect = self._platform_rect(view, kind)
        if rect is None:
            return False
        x0, x1, top = rect
        if not self._feet_on(x0, x1):
            return False
        y = top - self._feet
        if y < min_y - self._dp(10) or y > max_y:
            return False
        self._platform_moving = abs(y - self._y) > 0.5
        self._platform_span = (x0, x1)
        self._y = y
        return True

    def _platform_landing(self, now, old_y, min_y, max_y):
        if now >= self._platform_scan:
            self._platform_scan = now + 0.25
            self._platforms = self._scan_platforms(min_y, max_y)
        prev_bottom = old_y + self._feet
        new_bottom = self._y + self._feet
        best = None
        for item in self._platforms:
            top = item[4]
            if prev_bottom <= top + 1 and new_bottom >= top and self._feet_on(item[2], item[3]):
                if best is None or top < best[4]:
                    best = item
        if best is None:
            return None
        view, kind, x0, x1, top = best
        speed = self._vy
        self._y = top - self._feet
        self._platform_span = (x0, x1)
        self._land(now, (view, kind), speed)
        return speed

    def _step_fly(self, dt, now, gravity, min_x, max_x, min_y, max_y):
        old_y = self._y
        self._x += self._vx * dt
        self._y += self._vy * dt
        if gravity:
            self._vy += self._dp(GRAVITY_ACCEL) * dt
            self._vx *= math.exp(-0.35 * dt)
        else:
            friction = math.exp(-2.0 * dt)
            self._vx *= friction
            self._vy *= friction

        impact = 0.0
        if self._x < min_x:
            self._x = min_x
            impact = max(impact, abs(self._vx))
            self._vx = abs(self._vx) * 0.55
        elif self._x > max_x:
            self._x = max_x
            impact = max(impact, abs(self._vx))
            self._vx = -abs(self._vx) * 0.55

        landed = None
        if gravity and self._vy > 0 and self._y > old_y:
            landed = self._platform_landing(now, old_y, min_y, max_y)
        if landed is not None:
            impact = max(impact, landed)
        elif self._y < min_y:
            self._y = min_y
            impact = max(impact, abs(self._vy))
            self._vy = abs(self._vy) * 0.45
        elif self._y > max_y:
            self._y = max_y
            impact = max(impact, abs(self._vy))
            if gravity:
                self._land(now, None, impact)
            else:
                self._vy = -abs(self._vy) * 0.45
                self._vx *= 0.75

        if impact > self._dp(1600):
            self._set_expr("error", 1.3)
            self._say("land")
        elif impact > self._dp(700):
            self._set_expr("attention", 0.5)

    def _land(self, now, platform=None, speed=0.0):
        self._state = "idle"
        self._vx = 0.0
        self._vy = 0.0
        self._platform = platform
        self._platforms = []
        if speed > self._dp(1600):
            self._land_pose = "land_hard"
            self._land_until = now + 0.65
        elif speed > self._dp(700):
            self._land_pose = "land_flop"
            self._land_until = now + 0.45
        else:
            self._land_pose = None
        self._next_action = now + random.uniform(2.0, 5.0)
        self._save_position()

    def _compose_pose(self, now):
        if self._state == "fly":
            return "fall"
        if self._state in ("press", "drag"):
            if self._state == "drag" and abs(self._vx) > self._dp(60):
                return "drag_swing_l" if self._vx > 0 else "drag_swing_r"
            return "drag_hang"
        if self._hop_active:
            return "jump_air"
        if self._state == "walk":
            seq = (1, 2, 3, 2)
            idx = seq[int(now * 7) % 4]
            return ("walk_l_" if self._look < 0 else "walk_r_") + str(idx)
        if now < self._land_until and self._land_pose:
            return self._land_pose
        if now < self._expr_until and self._expr:
            if self._expr == "attention":
                return "attention_1" if int(now * 3) % 2 else "attention_2"
            if self._expr == "celebrate":
                return "celebrate_1" if int(now * 2) % 2 else "celebrate_2"
            if self._expr == "thinking":
                return "thinking_1" if int(now * 1.5) % 2 else "thinking_2"
            if self._expr == "grateful":
                return "grateful"
            if self._expr == "error":
                frames = ("error_1", "error_2", "error_3")
                return frames[min(2, int((now - self._expr_start) * 2))]
        if now < self._blink_until:
            return "idle_blink"
        if now < self._fidget_until:
            return self._fidget_pose
        return "idle_stand"

    def _render(self, now):
        self._set_pose(self._compose_pose(now))
        self._pet.setTranslationX(float(self._x))
        self._pet.setTranslationY(float(self._y + self._hop_off))
        rotation = 0.0
        if self._state == "fly":
            rotation = clamp(self._vx / self._dp(70), -25.0, 25.0)
        elif self._state in ("press", "drag"):
            rotation = clamp(self._vx / self._dp(100), -18.0, 18.0)
        elif self._hop_active:
            rotation = clamp(self._hop_vy / self._dp(900), -10.0, 10.0)
        self._pet.setRotation(float(rotation))

    def _restore_position(self, min_x, max_x, min_y, max_y):
        fx = self.get_setting("pos_x", None)
        fy = self.get_setting("pos_y", None)
        try:
            fx = float(fx) / 1000.0
            fy = float(fy) / 1000.0
        except Exception:
            fx, fy = 0.78, 0.35
        self._x = min_x + (max_x - min_x) * clamp(fx, 0.0, 1.0)
        self._y = min_y + (max_y - min_y) * clamp(fy, 0.0, 1.0)

    def _save_position(self):
        if self._bounds_cache is None:
            return
        min_x, max_x, min_y, max_y = self._bounds_cache[:4]
        fx = (self._x - min_x) / max(1.0, max_x - min_x)
        fy = (self._y - min_y) / max(1.0, max_y - min_y)
        try:
            self.set_setting("pos_x", int(clamp(fx, 0.0, 1.0) * 1000))
            self.set_setting("pos_y", int(clamp(fy, 0.0, 1.0) * 1000))
        except Exception as e:
            log(f"[{__id__}] save position error: {e}")

    def _recenter(self, view=None):
        if not self._cfg.get("show", True):
            self._cfg["show"] = True
            self.set_setting("show", True)
            self._start(greet=True)
        if self._decor is None or not self._pos_ready:
            return
        min_x, max_x, min_y, max_y = self._bounds(time.monotonic())[:4]
        self._x = (min_x + max_x) / 2.0
        self._y = max_y
        self._platform = None
        self._state = "idle"
        self._vx = 0.0
        self._vy = 0.0
        self._hop_off = 0.0
        self._hop_active = False
        self._next_action = time.monotonic() + 2.0
        self._schedule(16)

    def _on_touch(self, event):
        action = event.getActionMasked()
        rx = float(event.getRawX())
        ry = float(event.getRawY())
        now = time.monotonic()

        if action == MotionEvent.ACTION_DOWN:
            self._touch = {
                "x0": rx,
                "y0": ry,
                "t0": now,
                "ox": rx - self._x,
                "oy": ry - self._y,
                "hist": [(now, rx, ry)],
                "vx": 0.0,
                "vy": 0.0,
            }
            self._hop_active = False
            self._hop_off = 0.0
            self._hop_vy = 0.0
            self._vx = 0.0
            self._vy = 0.0
            self._platform = None
            self._state = "press"
            self._schedule(0)
            return True

        touch = self._touch
        if touch is None:
            return False

        if action == MotionEvent.ACTION_MOVE:
            hist = touch["hist"]
            hist.append((now, rx, ry))
            while len(hist) > 2 and now - hist[0][0] > 0.1:
                hist.pop(0)
            if self._state == "press":
                if math.hypot(rx - touch["x0"], ry - touch["y0"]) > self._dp(8):
                    self._state = "drag"
                    self._haptic(3)
                    if random.random() < 0.3:
                        self._say("drag")
            if self._state == "drag":
                width = self._decor.getWidth() if self._decor is not None else 0
                height = self._decor.getHeight() if self._decor is not None else 0
                self._x = clamp(rx - touch["ox"], -self._w * 0.3, width - self._w * 0.7)
                self._y = clamp(ry - touch["oy"], 0.0, height - self._h * 0.4)
                t0, x0, y0 = hist[0]
                if now - t0 > 0.005:
                    touch["vx"] = (rx - x0) / (now - t0)
                    touch["vy"] = (ry - y0) / (now - t0)
                    self._vx = touch["vx"]
                    self._vy = touch["vy"]
            return True

        if action in (MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL):
            self._touch = None
            state = self._state
            if state == "drag":
                self._release_drag(now, touch, action == MotionEvent.ACTION_CANCEL)
            elif state == "press":
                self._state = "idle"
                if action == MotionEvent.ACTION_UP:
                    self._tap(now)
            self._schedule(0)
            return True
        return True

    def _release_drag(self, now, touch, cancelled):
        vx = touch.get("vx", 0.0)
        vy = touch.get("vy", 0.0)
        if cancelled:
            vx = 0.0
            vy = 0.0
        limit = self._dp(6000)
        vx = clamp(vx, -limit, limit)
        vy = clamp(vy, -limit, limit)
        speed = math.hypot(vx, vy)
        if not self._cfg.get("gravity", True) and speed < self._dp(300):
            self._state = "idle"
            self._vx = 0.0
            self._vy = 0.0
            self._next_action = now + random.uniform(2.0, 5.0)
        else:
            self._state = "fly"
            self._platform = None
            self._vx = vx
            self._vy = vy
            if speed > self._dp(2500):
                self._say("throw")
        self._schedule(0)

    def _tap(self, now):
        if now - self._last_tap < 0.32:
            self._last_tap = 0.0
            self._hop(self._dp(520))
            self._set_expr("attention", 0.8)
            self._haptic(0)
            self._say("jump")
            return
        self._last_tap = now
        self._hop(self._dp(280))
        self._set_expr("attention", 0.45)
        self._haptic(3)
        if random.random() < 0.4:
            self._say("tap")

    def _haptic(self, kind):
        if self._pet is None:
            return
        try:
            self._pet.performHapticFeedback(kind)
        except Exception:
            pass

    def _start_sensor(self):
        if (
            self._sensor_listener is not None
            or not self._running
            or self._paused
            or self._unloaded
            or not self._cfg.get("shake", True)
            or self._pet is None
        ):
            return
        try:
            manager = self._pet.getContext().getSystemService(Context.SENSOR_SERVICE)
            sensor = manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) if manager is not None else None
            if sensor is None:
                return
            listener = ShakeListener(self)
            if manager.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_UI):
                self._sensor_manager = manager
                self._sensor_listener = listener
                self._accel_prev = None
                self._shake_hits = []
        except Exception as e:
            log(f"[{__id__}] sensor start error: {e}")

    def _stop_sensor(self):
        manager = self._sensor_manager
        listener = self._sensor_listener
        self._sensor_manager = None
        self._sensor_listener = None
        self._accel_prev = None
        self._shake_hits = []
        self._shake_pending = 0.0
        if manager is None or listener is None:
            return
        try:
            manager.unregisterListener(listener)
        except Exception as e:
            log(f"[{__id__}] sensor stop error: {e}")

    def _on_accel(self, ax, ay, az):
        if not self._running or self._paused or self._pet is None:
            return
        now = time.monotonic()
        prev = self._accel_prev
        self._accel_prev = (ax, ay, az)
        if prev is None or self._state in ("press", "drag"):
            return
        jerk = math.sqrt((ax - prev[0]) ** 2 + (ay - prev[1]) ** 2 + (az - prev[2]) ** 2)
        if jerk > SHAKE_JERK:
            hits = [t for t in self._shake_hits if now - t < SHAKE_WINDOW]
            hits.append(now)
            if len(hits) >= SHAKE_HITS:
                hits = []
                self._shake_pending = max(self._shake_pending, jerk)
                self._schedule(0)
            self._shake_hits = hits

    def _apply_shake(self, now, gravity):
        power = min(self._shake_pending, 40.0)
        self._shake_pending = 0.0
        self._platform = None
        self._platforms = []
        self._platform_scan = 0.0
        self._hop_active = False
        self._hop_off = 0.0
        self._hop_vy = 0.0
        self._state = "fly"
        speed = self._dp(900 + power * 55)
        angle = random.uniform(0.0, math.pi * 2.0)
        self._vx = math.cos(angle) * speed
        self._vy = -abs(math.sin(angle) * speed) - (self._dp(700) if gravity else 0.0)
        self._set_expr("attention", 1.0)
        self._haptic(1)
        self._say("shake")

    def _set_expr(self, expr, duration):
        now = time.monotonic()
        self._expr = expr
        self._expr_start = now
        self._expr_until = now + duration

    def _hop(self, strength):
        if self._state not in ("idle", "walk"):
            return
        self._hop_active = True
        self._hop_vy = -float(strength)
        if self._hop_off > 0:
            self._hop_off = 0.0

    def _notify(self, message):
        try:
            BulletinHelper.show_info(str(message))
        except Exception as e:
            log(f"[{__id__}] bulletin error: {e}")

    def _say(self, category, force=False, name=None):
        if self._bubble is None or (not force and not self._cfg.get("phrases", True)):
            return
        phrases = PHRASES.get(category, [category])
        if name is None:
            phrases = [p for p in phrases if "{name}" not in p] or phrases
        options = [p for p in phrases if p != self._last_phrase] or phrases
        text = random.choice(options)
        if "{name}" in text:
            text = text.replace("{name}", name or "")
        self._last_phrase = text
        now = time.monotonic()
        try:
            bg = GradientDrawable()
            bg.setCornerRadius(float(AndroidUtilities.dp(12)))
            bg.setColor(Theme.getColor(Theme.key_windowBackgroundWhite))
            bg.setStroke(max(1, AndroidUtilities.dp(1)), Theme.getColor(Theme.key_divider))
            self._bubble.setBackground(bg)
            self._bubble.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
            try:
                self._bubble.setElevation(float(AndroidUtilities.dp(2)))
            except Exception:
                pass
            self._bubble.animate().cancel()
            self._bubble.setText(text)
            self._bubble.setAlpha(0.0)
            self._bubble.setVisibility(View.VISIBLE)
            self._bubble_gen += 1
            self._bubble_visible = True
            self._bubble_fade_in = True
            self._bubble_until = now + 2.0 + len(text) * 0.05
        except Exception as e:
            log(f"[{__id__}] bubble error: {e}")

    def _hide_bubble(self):
        if self._bubble is None or not self._bubble_visible:
            return
        self._bubble_visible = False
        self._bubble_fade_in = False
        self._bubble_gen += 1
        gen = self._bubble_gen
        bubble = self._bubble

        def _gone():
            if gen == self._bubble_gen and bubble is not None:
                bubble.setVisibility(View.GONE)

        anim = bubble.animate().alpha(0.0).setDuration(180)
        anim.withEndAction(R(_gone))
        anim.start()

    def _update_bubble(self, now, width, min_y):
        if self._bubble is None or not self._bubble_visible:
            return
        if now >= self._bubble_until:
            self._hide_bubble()
            return
        bw = self._bubble.getWidth()
        bh = self._bubble.getHeight()
        if bw <= 0:
            return
        margin = self._dp(4)
        bx = clamp(self._x + self._w / 2.0 - bw / 2.0, margin, width - bw - margin)
        by = self._y + self._hop_off + self._h * 0.15 - bh - margin
        if by < min_y:
            by = self._y + self._hop_off + self._h + margin
        self._bubble.setTranslationX(float(bx))
        self._bubble.setTranslationY(float(by))
        if self._bubble_fade_in:
            self._bubble_fade_in = False
            self._bubble.animate().alpha(1.0).setDuration(150).start()

    def _can_react(self):
        return (
            self._running
            and not self._paused
            and self._pet is not None
            and self._pos_ready
            and self._cfg.get("tg_events", True)
            and self._state in ("idle", "walk")
        )

    def _wake_for_event(self):
        now = time.monotonic()
        self._next_action = max(self._next_action, now + 2.0)

    def _poll_chat(self, now):
        fragment = None
        dialog_id = 0
        try:
            fragment = get_last_fragment()
            if fragment is not None and isinstance(fragment, ChatActivity):
                dialog_id = int(fragment.getDialogId())
        except Exception:
            dialog_id = 0
        if dialog_id == self._chat_dialog:
            return
        self._chat_dialog = dialog_id
        if not dialog_id or not self._cfg.get("tg_events", True):
            return
        visits = self._chat_visits.pop(dialog_id, 0) + 1
        self._chat_visits[dialog_id] = visits
        if len(self._chat_visits) > MAX_CHAT_VISITS:
            self._chat_visits.pop(next(iter(self._chat_visits)))
        if now < self._next_chat_comment or self._state not in ("idle", "walk") or random.random() > 0.4:
            return
        self._next_chat_comment = now + 25.0
        is_self, name = self._chat_name(fragment)
        if is_self:
            self._say("chat_self")
        elif visits > 1:
            self._say("chat_again", name=name)
        else:
            self._say("chat_new", name=name)

    def _chat_name(self, fragment):
        name = None
        try:
            user = fragment.getCurrentUser()
            if user is not None:
                if UserObject.isUserSelf(user):
                    return True, None
                name = UserObject.getFirstName(user)
            else:
                chat = fragment.getCurrentChat()
                if chat is not None:
                    name = chat.title
        except Exception:
            name = None
        name = str(name).strip() if name else ""
        if len(name) > 20:
            name = name[:19].rstrip() + "…"
        return False, (name or None)

    def _on_notification(self, id, account, args):
        if id != NotificationCenter.didReceiveNewMessages or not self._can_react():
            return
        if args is None or len(args) < 2:
            return
        if len(args) > 2 and bool(args[2]):
            return
        if len(args) > 3 and args[3] is not None and int(args[3]) != 0:
            return
        dialog_id = int(args[0])
        messages = args[1]
        texts = []
        incoming = False
        for i in range(min(int(messages.size()), MAX_SCAN_MESSAGES)):
            message = messages.get(i)
            if message is None or message.isOut():
                continue
            incoming = True
            owner = message.messageOwner
            text = owner.message if owner is not None else None
            if text:
                texts.append(str(text)[:MAX_KEYWORD_TEXT].lower())
        if not incoming:
            return
        in_chat = dialog_id == self._chat_dialog
        if not in_chat:
            try:
                if MessagesController.getInstance(account).isDialogMuted(dialog_id, 0):
                    return
            except Exception:
                pass
        self._react_incoming(self._match_keyword(texts), in_chat)

    def _match_keyword(self, texts):
        for mood, pattern in KEYWORDS:
            for text in texts:
                if pattern.search(text):
                    return mood
        return None

    def _react_incoming(self, mood, in_chat):
        now = time.monotonic()
        if mood is None and in_chat:
            return
        if now < self._next_msg_react:
            return
        self._next_msg_react = now + (3.0 if mood else 6.0)
        self._wake_for_event()
        if mood == "love":
            self._set_expr("grateful", 2.2)
            self._hop(self._dp(260))
            self._say("love")
        elif mood == "laugh":
            self._set_expr("celebrate", 1.6)
            self._hop(self._dp(300))
            self._say("laugh")
        elif mood == "hi":
            self._set_expr("attention", 1.8)
            self._hop(self._dp(220))
            self._say("hi")
        else:
            self._set_expr("attention", 1.2)
            self._say("mail")
        self._next_action = max(self._next_action, now + 2.5)
        self._schedule(0)

    def _on_sent(self, length):
        if not self._can_react():
            return
        now = time.monotonic()
        if now < self._next_sent_react:
            return
        self._next_sent_react = now + 1.5
        self._wake_for_event()
        self._set_expr("celebrate", 1.0)
        self._hop(self._dp(220))
        if length > 300:
            self._say("essay")
        elif random.random() < 0.3:
            self._say("sent")
        self._next_action = max(self._next_action, now + 2.5)
        self._schedule(0)


    def _check_updates(self, manual=False):
        if self._unloaded or self._update_checking:
            return
        if not manual and not self._cfg.get("update_check", False):
            return
        now = int(time.time())
        if not manual:
            try:
                last = int(self.get_setting("last_update_check", 0) or 0)
            except Exception:
                last = 0
            if last and now - last < UPDATE_INTERVAL:
                return
        self._update_checking = True
        if manual:
            self._notify("Проверяю обновления…")
        try:
            run_on_queue(lambda: self._update_worker(manual))
        except Exception as e:
            self._update_checking = False
            log(f"[{__id__}] update queue error: {e}")
            if manual:
                self._notify("Не удалось проверить обновления.")

    def _update_worker(self, manual):
        tag = ""
        page = UPDATE_PAGE
        try:
            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": "opus55-pet-plugin",
            }
            try:
                import requests
                response = requests.get(UPDATE_API, headers=headers, timeout=10)
                if response.status_code != 200:
                    raise RuntimeError("HTTP %s" % response.status_code)
                data = response.json()
            except ImportError:
                import urllib.request
                request = urllib.request.Request(UPDATE_API, headers=headers)
                with urllib.request.urlopen(request, timeout=10) as response:
                    data = json.loads(response.read().decode("utf-8"))
            if isinstance(data, list):
                release = data[0] if data else {}
            elif isinstance(data, dict):
                release = data
            else:
                release = {}
            tag = str(release.get("tag_name") or "")
            page = str(release.get("html_url") or UPDATE_PAGE)
        except Exception as e:
            log(f"[{__id__}] update check error: {e}")
            self._update_checking = False
            if manual and not self._unloaded:
                run_on_ui_thread(lambda: self._notify("Не удалось проверить обновления."))
            return

        self._update_checking = False
        if self._unloaded:
            return
        if not manual:
            try:
                self.set_setting("last_update_check", int(time.time()))
            except Exception:
                pass
        if not tag:
            if manual:
                run_on_ui_thread(lambda: self._notify("Обновлений не найдено."))
            return
        if self._version_tuple(tag) > self._version_tuple(__version__):
            run_on_ui_thread(lambda: self._show_update(tag, page))
        elif manual:
            run_on_ui_thread(lambda: self._notify("Обновлений нет. Установлена v" + __version__ + "."))

    def _version_tuple(self, value):
        text = str(value or "").strip().lower()
        if text.startswith("v"):
            text = text[1:]
        numbers = []
        for part in re.split(r"[^0-9]+", text):
            if part:
                numbers.append(int(part))
            if len(numbers) >= 3:
                break
        while len(numbers) < 3:
            numbers.append(0)
        return tuple(numbers[:3])

    def _show_update(self, tag, page):
        if self._unloaded:
            return
        activity = None
        try:
            fragment = get_last_fragment()
            activity = fragment.getParentActivity() if fragment is not None else None
        except Exception:
            activity = None
        if activity is None:
            self._notify("Доступно обновление " + str(tag) + ".")
            return
        try:
            builder = AlertDialogBuilder(activity)
            builder.set_title("Доступно обновление")
            builder.set_message(
                "Установлена v" + __version__ + ", доступна " + str(tag) + ".\n\n"
                "Открыть страницу релиза?"
            )

            def _open(dialog, which):
                dialog.dismiss()
                self._open_url(page)

            builder.set_positive_button("Открыть", _open)
            builder.set_negative_button("Позже", lambda dialog, which: dialog.dismiss())
            builder.show()
        except Exception as e:
            log(f"[{__id__}] update dialog error: {e}")
            self._notify("Доступно обновление " + str(tag) + ".")

    def _open_url(self, url):
        try:
            from android.content import Intent
            from android.net import Uri
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(str(url)))
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            ApplicationLoader.applicationContext.startActivity(intent)
        except Exception as e:
            log(f"[{__id__}] open url error: {e}")

    def create_settings(self) -> List[Any]:
        return [
            Header(text="Питомец"),
            Switch(
                key="show",
                text="Показывать питомца",
                default=True,
                subtext="Также переключается пунктом в боковом меню",
                icon="msg_emoji_cat",
                on_change=lambda v: self._on_cfg_change("show", v),
            ),
            Selector(
                key="size",
                text="Размер",
                default=1,
                items=SIZE_ITEMS,
                icon="msg_photo_settings",
                on_change=lambda v: self._on_cfg_change("size", v),
            ),
            Header(text="Поведение"),
            Switch(
                key="gravity",
                text="Гравитация",
                default=True,
                subtext="Падает вниз и стоит на пузырях сообщений и поле ввода",
                icon="msg_download",
                on_change=lambda v: self._on_cfg_change("gravity", v),
            ),
            Switch(
                key="wander",
                text="Гуляет сам",
                default=True,
                subtext="Ходит по экрану, иногда прыгает и смотрит по сторонам",
                icon="msg_location",
                on_change=lambda v: self._on_cfg_change("wander", v),
            ),
            Switch(
                key="phrases",
                text="Разговаривает",
                default=True,
                subtext="Иногда показывает реплики в облачке",
                icon="msg_discussion",
                on_change=lambda v: self._on_cfg_change("phrases", v),
            ),
            Switch(
                key="tg_events",
                text="Реагирует на Telegram",
                default=True,
                subtext="Новые сообщения, твои ответы, «привет», «люблю» и «ахаха»",
                icon="msg_notifications",
                on_change=lambda v: self._on_cfg_change("tg_events", v),
            ),
            Switch(
                key="shake",
                text="Чувствует тряску",
                default=True,
                subtext="Потряси телефон — питомец подпрыгнет и полетит",
                icon="msg_photo_rotate",
                on_change=lambda v: self._on_cfg_change("shake", v),
            ),
            Header(text="Обновления"),
            Switch(
                key="update_check",
                text="Проверять обновления",
                default=False,
                subtext="Раз в сутки проверять релизы на GitHub. Автоустановки нет.",
                icon="msg_download",
                on_change=lambda v: self._on_cfg_change("update_check", v),
            ),
            Text(
                text="Проверить сейчас",
                icon="msg_retry",
                on_click=lambda _view=None: run_on_ui_thread(lambda: self._check_updates(True)),
            ),
            Divider(),
            Text(
                text="Позвать в центр",
                icon="msg_retry",
                accent=True,
                on_click=lambda _view=None: run_on_ui_thread(self._recenter),
            ),
            Divider(
                text="Плагин работает локально и не отправляет данные."
            ),
        ]


def clamp(value, lo, hi):
    return max(lo, min(hi, value))
