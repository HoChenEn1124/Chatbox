import sys
import json
import uuid
import time
import ctypes
import threading
import urllib.request
import requests
import keyboard
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QTextBrowser, QLineEdit, QLabel, QInputDialog,
    QPushButton, QSystemTrayIcon, QMenu, QStyle, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QEvent
from PyQt6.QtGui import QAction

# ==========================================
# Paste your Firebase Realtime Database URL here (no trailing slash)
FIREBASE_URL = "__FIREBASE_URL_PLACEHOLDER__"
# ==========================================


class ChatSignals(QObject):
    wake_chat = pyqtSignal()
    new_message = pyqtSignal(dict)


class LoLOverlayChat(QWidget):
    def __init__(self, nickname: str, room_id: str, session_id: str):
        super().__init__()
        self.nickname = nickname
        self.room_id = room_id
        self.session_id = session_id

        self.db_endpoint = f"{FIREBASE_URL}/rooms/{self.room_id}/messages.json"
        self.stream_endpoint = f'{self.db_endpoint}?orderBy="$key"&limitToLast=1'
        self.presence_root = f"{FIREBASE_URL}/rooms/{self.room_id}/presence.json"
        self.presence_endpoint = f"{FIREBASE_URL}/rooms/{self.room_id}/presence/{self.nickname}.json"

        self.http_session = requests.Session()

        self.is_typing_mode = False
        self.known_msg_ids = set()
        self.known_online_users = {self.nickname}
        self.drag_pos = None

        self.signals = ChatSignals()
        self.signals.wake_chat.connect(self.enter_typing_mode)
        self.signals.new_message.connect(self.append_single_message)

        self.init_ui()
        self.init_tray_icon()
        self.set_click_through(True)

        self.fade_timer = QTimer(self)
        self.fade_timer.setSingleShot(True)
        self.fade_timer.timeout.connect(self.hide_chat_display)

        keyboard.on_press_key("enter", self.on_global_enter, suppress=False)
        self.installEventFilter(self)

        self.running = True
        self.stream_ready = threading.Event()
        threading.Thread(target=self.stream_firebase, daemon=True).start()
        threading.Thread(target=self.heartbeat_presence, daemon=True).start()

        # Broadcast join notification right after stream initializes
        threading.Thread(target=self.announce_join, daemon=True).start()

    def init_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(25, screen.height() - 320, 440, 260)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(8, 8, 8, 8)
        self.layout.setSpacing(4)

        self.header_widget = QWidget()
        self.header_widget.setStyleSheet("""
            background-color: rgba(15, 23, 30, 225);
            border-top: 1px solid #785A28;
            border-left: 1px solid #785A28;
            border-right: 1px solid #785A28;
        """)
        header_layout = QHBoxLayout(self.header_widget)
        header_layout.setContentsMargins(6, 2, 4, 2)
        header_layout.setSpacing(4)

        self.header_bar = QLabel(f"#{self.room_id} | {self.nickname} (Drag to move / Type /quit to close)")
        self.header_bar.setStyleSheet("""
            border: none;
            background: transparent;
            color: #C8AA6E;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 11px;
            font-weight: bold;
        """)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setToolTip("Close Overlay Chat")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(160, 40, 40, 200);
                color: #FFFFFF;
                border: 1px solid #785A28;
                font-size: 11px;
                font-weight: bold;
                border-radius: 2px;
            }
            QPushButton:hover {
                background-color: rgba(220, 50, 50, 255);
            }
        """)
        self.close_btn.clicked.connect(self.quit_app)

        header_layout.addWidget(self.header_bar)
        header_layout.addStretch()
        header_layout.addWidget(self.close_btn)
        self.header_widget.hide()
        self.layout.addWidget(self.header_widget)

        self.chat_display = QTextBrowser()
        self.chat_display.setOpenExternalLinks(False)
        self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_display.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.set_display_style(active=False)
        self.layout.addWidget(self.chat_display)

        input_row = QHBoxLayout()
        self.prefix_label = QLabel("[All] ")
        self.prefix_label.setStyleSheet("""
            background-color: rgba(10, 15, 22, 225);
            color: #4DA6FF;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 13px;
            font-weight: bold;
            padding: 6px 2px 6px 8px;
            border-top: 1px solid #785A28;
            border-bottom: 1px solid #785A28;
            border-left: 1px solid #785A28;
        """)
        self.prefix_label.hide()

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Type message and press Enter (empty + Enter to exit)...")
        self.input_box.setStyleSheet("""
            background-color: rgba(10, 15, 22, 225);
            color: #F0E6D2;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 13px;
            padding: 6px 8px 6px 2px;
            border-top: 1px solid #785A28;
            border-bottom: 1px solid #785A28;
            border-right: 1px solid #785A28;
        """)
        self.input_box.returnPressed.connect(self.on_input_return_pressed)
        self.input_box.hide()

        input_row.addWidget(self.prefix_label)
        input_row.addWidget(self.input_box)
        self.layout.addLayout(input_row)

    def init_tray_icon(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(icon)
        self.tray_icon.setToolTip(f"In-Game Chat (#{self.room_id})")

        tray_menu = QMenu()
        open_action = QAction("Open Chat (Enter)", self)
        open_action.triggered.connect(self.enter_typing_mode)

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app)

        tray_menu.addAction(open_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

    def set_display_style(self, active: bool):
        if active:
            self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.chat_display.setStyleSheet("""
                QTextBrowser {
                    background-color: rgba(10, 16, 24, 195);
                    color: #F0E6D2;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    font-size: 13px;
                    border: 1px solid #785A28;
                    padding: 6px;
                }
                QScrollBar:vertical {
                    background: rgba(0, 0, 0, 80);
                    width: 6px;
                }
                QScrollBar::handle:vertical {
                    background: #785A28;
                    border-radius: 3px;
                }
            """)
        else:
            self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.chat_display.setStyleSheet("""
                QTextBrowser {
                    background-color: rgba(0, 0, 0, 0);
                    color: #F0E6D2;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    font-size: 13px;
                    border: none;
                    padding: 6px;
                }
            """)

    def set_click_through(self, enable: bool):
        hwnd = int(self.winId())
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020

        user32 = ctypes.windll.user32
        styles = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enable:
            styles |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            styles &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, styles)

    def ensure_topmost_no_activate(self):
        """Force overlay above game window without stealing keyboard focus when a message arrives"""
        hwnd = int(self.winId())
        HWND_TOPMOST = -1
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOACTIVATE = 0x0010
        SWP_SHOWWINDOW = 0x0040
        ctypes.windll.user32.SetWindowPos(
            hwnd, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
        )

    def force_focus_input(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        hwnd = int(self.winId())
        fg_hwnd = user32.GetForegroundWindow()
        cur_thread = kernel32.GetCurrentThreadId()
        fg_thread = user32.GetWindowThreadProcessId(fg_hwnd, None)

        if fg_thread and fg_thread != cur_thread:
            user32.AttachThreadInput(fg_thread, cur_thread, True)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
            user32.AttachThreadInput(fg_thread, cur_thread, False)
        else:
            user32.SetForegroundWindow(hwnd)

        self.activateWindow()
        self.raise_()
        self.input_box.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def on_global_enter(self, event):
        if not self.is_typing_mode:
            self.signals.wake_chat.emit()

    def on_input_return_pressed(self):
        if not self.is_typing_mode:
            return
        text = self.input_box.text().strip()
        if text.lower() in ("/quit", "/exit"):
            self.quit_app()
        elif text:
            self.send_message(text)
        else:
            self.exit_typing_mode()

    def enter_typing_mode(self):
        if self.is_typing_mode:
            return
        self.is_typing_mode = True
        self.fade_timer.stop()
        self.show()
        self.chat_display.show()
        self.header_widget.show()
        self.prefix_label.show()
        self.input_box.show()
        self.set_display_style(active=True)
        self.set_click_through(False)
        self.scroll_to_bottom()
        QTimer.singleShot(10, self.force_focus_input)

    def exit_typing_mode(self):
        if not self.is_typing_mode:
            return
        self.is_typing_mode = False
        self.header_widget.hide()
        self.prefix_label.hide()
        self.input_box.hide()
        self.input_box.clear()
        self.set_display_style(active=False)
        self.set_click_through(True)
        self.fade_timer.start(8000)

    def eventFilter(self, obj, event):
        if obj == self and event.type() == QEvent.Type.WindowDeactivate:
            if self.is_typing_mode:
                self.exit_typing_mode()
        return super().eventFilter(obj, event)

    def announce_join(self):
        """Wait until SSE stream skips old history, then broadcast join notice to room"""
        self.stream_ready.wait(timeout=3.0)
        msg_id = str(uuid.uuid4())
        payload = {
            "id": msg_id,
            "type": "system",
            "sender": self.nickname,
            "text": f"{self.nickname} joined the room.",
            "timestamp": datetime.now().strftime("%H:%M")
        }
        self.known_msg_ids.add(msg_id)
        self.signals.new_message.emit(payload)
        self._post_to_firebase(payload)

    def send_message(self, text: str):
        self.input_box.clear()
        msg_id = str(uuid.uuid4())
        payload = {
            "id": msg_id,
            "type": "chat",
            "sender": self.nickname,
            "text": text,
            "timestamp": datetime.now().strftime("%H:%M")
        }

        self.known_msg_ids.add(msg_id)
        self.append_single_message(payload)

        threading.Thread(
            target=self._post_to_firebase,
            args=(payload,),
            daemon=True
        ).start()
        self.input_box.setFocus()

    def _post_to_firebase(self, payload: dict):
        try:
            self.http_session.post(self.db_endpoint, json=payload, timeout=5)
        except Exception:
            pass

    def heartbeat_presence(self):
        """Update own heartbeat and detect unexpected disconnects (stale > 35s)"""
        while self.running:
            try:
                now = time.time()
                self.http_session.put(
                    self.presence_endpoint,
                    json={"session_id": self.session_id, "last_seen": now},
                    timeout=5
                )

                resp = self.http_session.get(self.presence_root, timeout=5)
                if resp.status_code == 200 and isinstance(resp.json(), dict):
                    online_data = resp.json()
                    active_now = set()
                    for user_name, info in online_data.items():
                        if isinstance(info, dict) and (now - info.get("last_seen", 0) < 35):
                            active_now.add(user_name)
                        else:
                            # Clean up stale presence entry and show local leave notice if tracked
                            try:
                                self.http_session.delete(
                                    f"{FIREBASE_URL}/rooms/{self.room_id}/presence/{user_name}.json",
                                    timeout=3
                                )
                            except Exception:
                                pass
                            if user_name in self.known_online_users and user_name != self.nickname:
                                self.signals.new_message.emit({
                                    "id": str(uuid.uuid4()),
                                    "type": "system",
                                    "sender": user_name,
                                    "text": f"{user_name} left the room.",
                                    "timestamp": datetime.now().strftime("%H:%M")
                                })
                    self.known_online_users = active_now | {self.nickname}
            except Exception:
                pass

            for _ in range(15):
                if not self.running:
                    break
                time.sleep(1)

    def stream_firebase(self):
        """Unbuffered line-by-line SSE stream reader for instant message delivery"""
        req = urllib.request.Request(
            self.stream_endpoint,
            headers={
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
                "Accept-Encoding": "identity"
            }
        )
        initial_skipped = False

        while self.running:
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    event_type = None
                    while self.running:
                        raw_bytes = resp.readline()
                        if not raw_bytes:
                            break
                        line = raw_bytes.decode("utf-8", errors="ignore").strip()
                        if not line:
                            continue

                        if line.startswith("event:"):
                            event_type = line[6:].strip()
                        elif line.startswith("data:"):
                            raw_data = line[5:].strip()
                            if event_type not in ("put", "patch"):
                                continue

                            if raw_data == "null":
                                initial_skipped = True
                                self.stream_ready.set()
                                continue

                            try:
                                parsed = json.loads(raw_data)
                                path = parsed.get("path", "")
                                data_obj = parsed.get("data")

                                # Only skip the very first snapshot when app launches
                                if not initial_skipped and path == "/":
                                    if isinstance(data_obj, dict):
                                        for fb_key, msg in data_obj.items():
                                            if isinstance(msg, dict):
                                                mid = msg.get("id") or fb_key
                                                self.known_msg_ids.add(mid)
                                    initial_skipped = True
                                    self.stream_ready.set()
                                    continue

                                initial_skipped = True
                                self.stream_ready.set()

                                if not isinstance(data_obj, dict):
                                    continue

                                # Emit each incoming message immediately one by one
                                if "text" in data_obj and "sender" in data_obj:
                                    mid = data_obj.get("id") or str(data_obj)
                                    if mid not in self.known_msg_ids:
                                        self.known_msg_ids.add(mid)
                                        self.track_presence_from_message(data_obj)
                                        self.signals.new_message.emit(data_obj)
                                else:
                                    for fb_key in sorted(data_obj.keys()):
                                        msg = data_obj[fb_key]
                                        if isinstance(msg, dict):
                                            mid = msg.get("id") or fb_key
                                            if mid not in self.known_msg_ids:
                                                self.known_msg_ids.add(mid)
                                                self.track_presence_from_message(msg)
                                                self.signals.new_message.emit(msg)
                            except Exception:
                                pass
            except Exception:
                initial_skipped = True
                self.stream_ready.set()
                time.sleep(0.5)

    def track_presence_from_message(self, msg: dict):
        sender = msg.get("sender")
        text = msg.get("text", "")
        if not sender:
            return
        if msg.get("type") == "system" and text.endswith("left the room."):
            self.known_online_users.discard(sender)
        else:
            self.known_online_users.add(sender)

    def append_single_message(self, msg: dict):
        # Force wake & repaint chat display whenever a new message arrives
        self.fade_timer.stop()
        self.show()
        self.chat_display.show()

        msg_type = msg.get("type", "chat")
        sender = msg.get("sender", "Unknown")
        text = msg.get("text", "")
        ts = msg.get("timestamp", "")

        if msg_type == "system":
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(0, 0, 0, 95); "
                f"padding: 2px 5px; border-radius: 3px;'>"
                f"<span style='color: #777777; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: #9E9E9E; font-style: italic;'>{text}</span>"
                f"</div>"
            )
        else:
            name_color = "#F0C850" if sender == self.nickname else "#4DA6FF"
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(0, 0, 0, 110); "
                f"padding: 2px 5px; border-radius: 3px;'>"
                f"<span style='color: #888888; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: {name_color}; font-weight: bold;'>{sender}: </span>"
                f"<span style='color: #FFFFFF;'>{text}</span>"
                f"</div>"
            )
        self.chat_display.append(html_line)
        self.scroll_to_bottom()

        if not self.is_typing_mode:
            self.set_click_through(True)
            self.ensure_topmost_no_activate()
            self.chat_display.repaint()
            self.update()
            self.fade_timer.start(8000)

    def scroll_to_bottom(self):
        scrollbar = self.chat_display.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def hide_chat_display(self):
        if not self.is_typing_mode:
            self.chat_display.hide()

    def quit_app(self):
        """Broadcast leave notice, remove presence entry, and exit cleanly"""
        self.running = False
        leave_payload = {
            "id": str(uuid.uuid4()),
            "type": "system",
            "sender": self.nickname,
            "text": f"{self.nickname} left the room.",
            "timestamp": datetime.now().strftime("%H:%M")
        }
        try:
            requests.post(self.db_endpoint, json=leave_payload, timeout=2)
        except Exception:
            pass
        try:
            requests.delete(self.presence_endpoint, timeout=2)
        except Exception:
            pass
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        QApplication.quit()

    def mousePressEvent(self, event):
        if self.is_typing_mode and event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.is_typing_mode and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None


def check_and_claim_nickname(room_id: str, nickname: str, session_id: str) -> tuple[bool, str]:
    invalid_chars = set('.#$[]/')
    if any(c in invalid_chars for c in nickname):
        return False, "Name cannot contain . # $ [ ] / characters. Please try again."

    presence_url = f"{FIREBASE_URL}/rooms/{room_id}/presence.json"
    try:
        resp = requests.get(presence_url, timeout=5)
        if resp.status_code == 200 and resp.json():
            online_users = resp.json()
            now = time.time()
            for existing_name, info in online_users.items():
                if existing_name.lower() == nickname.lower() and isinstance(info, dict):
                    last_seen = info.get("last_seen", 0)
                    if now - last_seen < 35:
                        return False, f"The name '{existing_name}' is already taken in room '{room_id}'.\nPlease choose a different display name."

        claim_url = f"{FIREBASE_URL}/rooms/{room_id}/presence/{nickname}.json"
        requests.put(claim_url, json={"session_id": session_id, "last_seen": time.time()}, timeout=5)
        return True, ""
    except Exception as e:
        return False, f"Failed to connect to server. Please check your internet connection.\n({e})"


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    while True:
        room_id, ok_room = QInputDialog.getText(
            None, "In-Game Chat Setup (1/2)", "Enter Room ID (share the same ID with friends):", text=""
        )
        if not ok_room:
            sys.exit(0)
        room_id = room_id.strip()
        if room_id:
            break
        QMessageBox.warning(None, "Invalid Room ID", "Room ID cannot be empty.")

    session_id = str(uuid.uuid4())

    while True:
        nickname, ok_name = QInputDialog.getText(
            None, "In-Game Chat Setup (2/2)", f"Room '{room_id}' — Enter your display name:", text=""
        )
        if not ok_name:
            sys.exit(0)

        nickname = nickname.strip()
        if not nickname:
            QMessageBox.warning(None, "Invalid Name", "Display name cannot be empty.")
            continue

        is_available, err_msg = check_and_claim_nickname(room_id, nickname, session_id)
        if is_available:
            break
        else:
            QMessageBox.warning(None, "Name Unavailable", err_msg)

    overlay = LoLOverlayChat(nickname, room_id, session_id)
    overlay.show()
    sys.exit(app.exec())