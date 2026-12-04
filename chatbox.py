import sys
import json
import uuid
import time
import random
import ctypes
import threading
import urllib.request
import requests
import keyboard
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QTextBrowser, QLineEdit, QLabel, QDialog,
    QPushButton, QSystemTrayIcon, QMenu, QStyle,
    QListWidget, QListWidgetItem, QFrame
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QEvent
from PyQt6.QtGui import QAction

# ==========================================
# Paste your Firebase Realtime Database URL here (no trailing slash)
FIREBASE_URL = "https://subnautica-chatbox-default-rtdb.asia-southeast1.firebasedatabase.app"
# ==========================================

SLASH_COMMANDS = [
    ("/dm", "/dm <who> <msg>", "Send private whisper to an online player"),
    ("/r", "/r <msg>", "Reply to the last player who whispered you"),
    ("/pin", "/pin <text>", "Pin a note at top of chat (/pin clear to remove)"),
    ("/who", "/who", "List all online players in this room"),
    ("/me", "/me <action>", "Send a third-person action emote"),
    ("/roll", "/roll [max]", "Roll a random number (default 1-100)"),
    ("/flip", "/flip", "Flip a coin (Heads or Tails)"),
    ("/ping", "/ping <msg>", "Send highlighted alert with sound to everyone"),
    ("/clear", "/clear", "Clear your local chat history"),
    ("/nick", "/nick <name>", "Change your display name"),
    ("/mute", "/mute <who>", "Mute or unmute a player locally"),
    ("/opacity", "/opacity <10-100>", "Set chat background opacity percentage"),
    ("/leave", "/leave", "Leave current room and return to setup screen"),
    ("/help", "/help", "Show detailed explanations for all commands"),
    ("/quit", "/quit", "Close and exit the application completely"),
]


class ModernDarkSetupDialog(QDialog):
    """Frameless Modern Dark Glass login card with minimize, close, Room ID, and Display Name"""
    def __init__(self, session_id: str, default_room: str = "", default_nick: str = ""):
        super().__init__()
        self.session_id = session_id
        self.room_id = ""
        self.nickname = ""
        self.drag_pos = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(360)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("glassCard")
        self.card.setStyleSheet("""
            QFrame#glassCard {
                background-color: rgba(20, 22, 26, 245);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 14px;
            }
            QLabel {
                color: #F4F4F5;
                font-family: 'Segoe UI', Arial, sans-serif;
                background: transparent;
                border: none;
            }
            QLineEdit {
                background-color: rgba(30, 33, 39, 235);
                color: #FFFFFF;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                padding: 9px 12px;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 8px;
            }
            QLineEdit:focus {
                border: 1px solid rgba(255, 255, 255, 0.45);
                background-color: rgba(36, 40, 47, 250);
            }
        """)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(20, 14, 20, 20)
        card_layout.setSpacing(10)

        # Top bar with title + Minimize & Close buttons
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 2)
        top_row.setSpacing(6)

        title_lbl = QLabel("In-Game Chat")
        title_lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #FFFFFF;")

        self.min_btn = QPushButton("—")
        self.min_btn.setFixedSize(24, 24)
        self.min_btn.setToolTip("Minimize")
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.06);
                color: #A1A1AA;
                border: none;
                border-radius: 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.14);
                color: #FFFFFF;
            }
        """)
        self.min_btn.clicked.connect(self.showMinimized)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setToolTip("Exit App")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.06);
                color: #A1A1AA;
                border: none;
                border-radius: 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(239, 68, 68, 0.85);
                color: #FFFFFF;
            }
        """)
        self.close_btn.clicked.connect(self.reject)

        top_row.addWidget(title_lbl)
        top_row.addStretch()
        top_row.addWidget(self.min_btn)
        top_row.addWidget(self.close_btn)
        card_layout.addLayout(top_row)

        # Room ID field
        lbl_room = QLabel("Room ID")
        lbl_room.setStyleSheet("font-size: 12px; color: #A1A1AA; font-weight: 500;")
        self.room_input = QLineEdit()
        self.room_input.setPlaceholderText("e.g. 123456")
        if default_room:
            self.room_input.setText(default_room)
        self.room_input.returnPressed.connect(self.on_room_enter)

        card_layout.addWidget(lbl_room)
        card_layout.addWidget(self.room_input)

        # Display Name field
        lbl_name = QLabel("Display Name")
        lbl_name.setStyleSheet("font-size: 12px; color: #A1A1AA; font-weight: 500;")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Your nickname")
        if default_nick:
            self.name_input.setText(default_nick)
        self.name_input.returnPressed.connect(self.on_submit)

        card_layout.addWidget(lbl_name)
        card_layout.addWidget(self.name_input)

        # Inline status / error message label
        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("font-size: 11px; color: #F87171;")
        self.status_lbl.hide()
        card_layout.addWidget(self.status_lbl)

        # Action buttons row
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 6, 0, 0)
        btn_row.setSpacing(10)

        self.join_btn = QPushButton("Join")
        self.join_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.join_btn.setFixedHeight(36)
        self.join_btn.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF;
                color: #09090B;
                border: none;
                border-radius: 8px;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #E4E4E7;
            }
            QPushButton:pressed {
                background-color: #D4D4D8;
            }
            QPushButton:disabled {
                background-color: rgba(255, 255, 255, 0.35);
                color: #18181B;
            }
        """)
        self.join_btn.clicked.connect(self.on_submit)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setFixedHeight(36)
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.06);
                color: #D4D4D8;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 8px;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.12);
                color: #FFFFFF;
            }
        """)
        self.cancel_btn.clicked.connect(self.reject)

        btn_row.addWidget(self.join_btn, 3)
        btn_row.addWidget(self.cancel_btn, 2)
        card_layout.addLayout(btn_row)

        outer.addWidget(self.card)
        self.room_input.setFocus()

    def on_room_enter(self):
        if self.room_input.text().strip():
            self.name_input.setFocus()

    def set_error(self, text: str):
        if text:
            self.status_lbl.setStyleSheet("font-size: 11px; color: #F87171;")
            self.status_lbl.setText(text)
            self.status_lbl.show()
        else:
            self.status_lbl.hide()

    def on_submit(self):
        rid = self.room_input.text().strip()
        nick = self.name_input.text().strip()

        if not rid:
            self.set_error("Please enter a Room ID.")
            self.room_input.setFocus()
            return
        if not nick:
            self.set_error("Please enter a Display Name.")
            self.name_input.setFocus()
            return

        self.join_btn.setEnabled(False)
        self.join_btn.setText("Joining...")
        self.status_lbl.setStyleSheet("font-size: 11px; color: #A1A1AA;")
        self.status_lbl.setText("Connecting to room...")
        self.status_lbl.show()
        QApplication.processEvents()

        ok, err_msg = check_and_claim_nickname(rid, nick, self.session_id)
        if ok:
            self.room_id = rid
            self.nickname = nick
            self.accept()
        else:
            self.join_btn.setEnabled(True)
            self.join_btn.setText("Join")
            self.set_error(err_msg.replace("\n", " "))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None


class ChatLineEdit(QLineEdit):
    """Custom QLineEdit that intercepts Tab and Up/Down arrows before Qt focus traversal"""
    tab_pressed = pyqtSignal()
    nav_pressed = pyqtSignal(int)

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Tab:
                self.tab_pressed.emit()
                return True
            elif key == Qt.Key.Key_Up:
                self.nav_pressed.emit(-1)
                return True
            elif key == Qt.Key.Key_Down:
                self.nav_pressed.emit(1)
                return True
        return super().event(event)


class ChatSignals(QObject):
    wake_chat = pyqtSignal()
    new_message = pyqtSignal(dict)


class LoLOverlayChat(QWidget):
    # Emits (last_room_id, last_nickname) when user returns to setup screen
    returned_to_login = pyqtSignal(str, str)

    def __init__(self, nickname: str, room_id: str, session_id: str):
        super().__init__()
        self.nickname = nickname
        self.room_id = room_id
        self.session_id = session_id

        self.db_endpoint = f"{FIREBASE_URL}/rooms/{self.room_id}/messages.json"
        self.stream_endpoint = f'{self.db_endpoint}?orderBy="$key"&limitToLast=1'
        self.presence_root = f"{FIREBASE_URL}/rooms/{self.room_id}/presence.json"

        self.http_session = requests.Session()

        self.is_typing_mode = False
        self.known_msg_ids = set()
        self.known_online_users = {self.nickname}
        self.muted_users = set()
        self.last_whisper_from = None
        self.tab_player_index = 0
        self.opacity_pct = 85
        self.drag_pos = None

        # Sent message & command history (Up/Down arrow navigation)
        self.sent_history = []
        self.history_index = 0
        self.history_draft = ""
        self.suppress_popup = False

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
        threading.Thread(target=self.announce_join, daemon=True).start()

    @property
    def presence_endpoint(self) -> str:
        return f"{FIREBASE_URL}/rooms/{self.room_id}/presence/{self.nickname}.json"

    def init_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(25, screen.height() - 375, 460, 315)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(8, 8, 8, 8)
        self.layout.setSpacing(5)

        # Modern Dark Glass Header with Minimize & Leave (✕) buttons
        self.header_widget = QWidget()
        self.header_widget.setStyleSheet("""
            background-color: rgba(20, 22, 26, 235);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 8px;
        """)
        header_layout = QHBoxLayout(self.header_widget)
        header_layout.setContentsMargins(10, 4, 6, 4)
        header_layout.setSpacing(6)

        self.header_bar = QLabel(f"#{self.room_id}  ·  {self.nickname}")
        self.header_bar.setStyleSheet("""
            border: none;
            background: transparent;
            color: #E4E4E7;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 11px;
            font-weight: 600;
        """)

        self.min_btn = QPushButton("—")
        self.min_btn.setFixedSize(20, 20)
        self.min_btn.setToolTip("Collapse input bar")
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.07);
                color: #A1A1AA;
                border: none;
                font-size: 10px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.16);
                color: #FFFFFF;
            }
        """)
        self.min_btn.clicked.connect(self.exit_typing_mode)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setToolTip("Leave room & return to setup")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.07);
                color: #A1A1AA;
                border: none;
                font-size: 10px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: rgba(239, 68, 68, 0.85);
                color: #FFFFFF;
            }
        """)
        self.close_btn.clicked.connect(self.leave_to_login)

        header_layout.addWidget(self.header_bar)
        header_layout.addStretch()
        header_layout.addWidget(self.min_btn)
        header_layout.addWidget(self.close_btn)
        self.header_widget.hide()
        self.layout.addWidget(self.header_widget)

        # Pinned note banner (hidden until /pin is used)
        self.pin_banner = QLabel("")
        self.pin_banner.setWordWrap(True)
        self.pin_banner.setStyleSheet("""
            background-color: rgba(30, 33, 40, 230);
            color: #F4F4F5;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 12px;
            font-weight: 600;
            padding: 5px 10px;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 8px;
        """)
        self.pin_banner.hide()
        self.layout.addWidget(self.pin_banner)

        self.chat_display = QTextBrowser()
        self.chat_display.setOpenExternalLinks(False)
        self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_display.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_display.mouseDoubleClickEvent = self.on_chat_double_click
        self.set_display_style(active=False)
        self.layout.addWidget(self.chat_display)

        # Compact slash command autocomplete popup list
        self.cmd_popup = QListWidget()
        self.cmd_popup.setMaximumHeight(175)
        self.cmd_popup.setSpacing(0)
        self.cmd_popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cmd_popup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cmd_popup.setStyleSheet("""
            QListWidget {
                background-color: rgba(20, 22, 26, 245);
                color: #E4E4E7;
                font-family: 'Consolas', 'Segoe UI', monospace;
                font-size: 11px;
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 8px;
                padding: 3px;
            }
            QListWidget::item {
                padding: 1px 8px;
                margin: 0px;
                border-radius: 4px;
            }
            QListWidget::item:selected {
                background-color: rgba(255, 255, 255, 0.14);
                color: #FFFFFF;
                font-weight: bold;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 4px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 0.25);
                border-radius: 2px;
            }
        """)
        self.cmd_popup.itemClicked.connect(self.on_popup_item_clicked)
        self.cmd_popup.hide()
        self.layout.addWidget(self.cmd_popup)

        input_row = QHBoxLayout()
        input_row.setSpacing(0)

        # Dynamic mode indicator badge
        self.mode_badge = QLabel("")
        self.mode_badge.hide()

        self.input_box = ChatLineEdit()
        self.input_box.setPlaceholderText("Type message or / for commands (/help to view commands)...")
        self.input_box.setStyleSheet("""
            background-color: rgba(20, 22, 26, 235);
            color: #FFFFFF;
            font-family: 'Segoe UI', Arial, sans-serif;
            font-size: 13px;
            padding: 7px 10px;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 8px;
        """)
        self.input_box.returnPressed.connect(self.on_input_return_pressed)
        self.input_box.textChanged.connect(self.on_input_text_changed)
        self.input_box.tab_pressed.connect(self.on_tab_autocomplete)
        self.input_box.nav_pressed.connect(self.on_up_down_pressed)
        self.input_box.hide()

        input_row.addWidget(self.mode_badge)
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

        leave_action = QAction("Switch Room / Setup", self)
        leave_action.triggered.connect(self.leave_to_login)

        quit_action = QAction("Exit App", self)
        quit_action.triggered.connect(self.quit_app)

        tray_menu.addAction(open_action)
        tray_menu.addAction(leave_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

    def set_display_style(self, active: bool):
        if active:
            alpha = int(255 * (self.opacity_pct / 100.0))
            self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.chat_display.setStyleSheet(f"""
                QTextBrowser {{
                    background-color: rgba(18, 20, 24, {alpha});
                    color: #F4F4F5;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    font-size: 13px;
                    border: 1px solid rgba(255, 255, 255, 0.12);
                    border-radius: 10px;
                    padding: 6px;
                }}
                QScrollBar:vertical {{
                    background: transparent;
                    width: 5px;
                }}
                QScrollBar::handle:vertical {{
                    background: rgba(255, 255, 255, 0.25);
                    border-radius: 2px;
                }}
            """)
        else:
            self.chat_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.chat_display.setStyleSheet("""
                QTextBrowser {
                    background-color: rgba(0, 0, 0, 0);
                    color: #F4F4F5;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    font-size: 13px;
                    border: none;
                    padding: 6px;
                }
            """)

    def update_mode_badge(self, text: str):
        """Show contextual badge only when typing special commands like /dm, /ping, /me"""
        lower = text.lower()
        badge_text = ""
        badge_color = "#60A5FA"

        if lower.startswith(("/dm ", "/w ", "/whisper ")):
            parts = text.split(" ")
            target = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "..."
            badge_text = f"[To {target}] "
            badge_color = "#C084FC"
        elif lower.startswith("/r "):
            target = self.last_whisper_from or "..."
            badge_text = f"[Reply {target}] "
            badge_color = "#C084FC"
        elif lower.startswith(("/ping ", "/alert ")):
            badge_text = "[ALERT] "
            badge_color = "#F87171"
        elif lower.startswith("/me "):
            badge_text = "[Emote] "
            badge_color = "#38BDF8"

        if badge_text and self.is_typing_mode:
            self.mode_badge.setText(badge_text)
            self.mode_badge.setStyleSheet(f"""
                background-color: rgba(20, 22, 26, 235);
                color: {badge_color};
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                font-weight: bold;
                padding: 7px 2px 7px 10px;
                border-top: 1px solid rgba(255, 255, 255, 0.14);
                border-bottom: 1px solid rgba(255, 255, 255, 0.14);
                border-left: 1px solid rgba(255, 255, 255, 0.14);
                border-top-left-radius: 8px;
                border-bottom-left-radius: 8px;
            """)
            self.input_box.setStyleSheet("""
                background-color: rgba(20, 22, 26, 235);
                color: #FFFFFF;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                padding: 7px 10px 7px 2px;
                border-top: 1px solid rgba(255, 255, 255, 0.14);
                border-bottom: 1px solid rgba(255, 255, 255, 0.14);
                border-right: 1px solid rgba(255, 255, 255, 0.14);
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
            """)
            self.mode_badge.show()
        else:
            self.mode_badge.hide()
            self.input_box.setStyleSheet("""
                background-color: rgba(20, 22, 26, 235);
                color: #FFFFFF;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                padding: 7px 10px;
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 8px;
            """)

    def on_chat_double_click(self, event):
        if not self.is_typing_mode:
            return
        cursor = self.chat_display.cursorForPosition(event.pos())
        cursor.select(cursor.SelectionType.BlockUnderCursor)
        line_text = cursor.selectedText().strip()
        if line_text:
            if line_text.startswith("[") and "] " in line_text:
                line_text = line_text.split("] ", 1)[1]
            QApplication.clipboard().setText(line_text)
            self.show_local_notice(f"Copied: {line_text}", color="#4ADE80")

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
        if self.running and not self.is_typing_mode:
            self.signals.wake_chat.emit()

    # ==========================================
    # Slash Command Autocomplete & Up/Down History
    # ==========================================
    def on_input_text_changed(self, text: str):
        self.update_mode_badge(text)

        if self.suppress_popup or not text.startswith("/"):
            self.cmd_popup.hide()
            return

        if " " not in text:
            prefix = text.lower()
            self.cmd_popup.clear()
            for cmd, syntax, _ in SLASH_COMMANDS:
                if cmd.startswith(prefix):
                    item = QListWidgetItem(syntax)
                    item.setData(Qt.ItemDataRole.UserRole, cmd)
                    self.cmd_popup.addItem(item)

            if self.cmd_popup.count() > 0:
                self.cmd_popup.setCurrentRow(0)
                row_h = self.cmd_popup.sizeHintForRow(0)
                total_h = min(175, max(26, row_h * self.cmd_popup.count() + 8))
                self.cmd_popup.setFixedHeight(total_h)
                self.cmd_popup.show()
            else:
                self.cmd_popup.hide()
        else:
            self.cmd_popup.hide()

    def on_up_down_pressed(self, delta: int):
        if self.cmd_popup.isVisible() and self.cmd_popup.count() > 0:
            cur = self.cmd_popup.currentRow()
            nxt = (cur + delta) % self.cmd_popup.count()
            self.cmd_popup.setCurrentRow(nxt)
            return

        if not self.sent_history:
            return

        if delta == -1:
            if self.history_index == len(self.sent_history):
                self.history_draft = self.input_box.text()
            if self.history_index > 0:
                self.history_index -= 1
                self.set_input_from_history(self.sent_history[self.history_index])
        elif delta == 1:
            if self.history_index < len(self.sent_history):
                self.history_index += 1
                if self.history_index == len(self.sent_history):
                    self.set_input_from_history(self.history_draft)
                else:
                    self.set_input_from_history(self.sent_history[self.history_index])

    def set_input_from_history(self, text: str):
        self.suppress_popup = True
        self.cmd_popup.hide()
        self.input_box.setText(text)
        self.input_box.setCursorPosition(len(text))
        self.suppress_popup = False

    def on_popup_item_clicked(self, item: QListWidgetItem):
        cmd = item.data(Qt.ItemDataRole.UserRole)
        self.input_box.setText(cmd + " ")
        self.input_box.setFocus()
        self.cmd_popup.hide()

    def on_tab_autocomplete(self):
        text = self.input_box.text()
        if not text.startswith("/"):
            return

        if " " not in text:
            if self.cmd_popup.isVisible() and self.cmd_popup.currentItem():
                cmd = self.cmd_popup.currentItem().data(Qt.ItemDataRole.UserRole)
                self.input_box.setText(cmd + " ")
                self.cmd_popup.hide()
                self.tab_player_index = 0
            return

        parts = text.split(" ")
        cmd = parts[0].lower()
        if cmd in ("/dm", "/w", "/whisper", "/mute") and len(parts) == 2:
            partial = parts[1].lower()
            other_players = sorted(
                [u for u in self.known_online_users if u.lower() != self.nickname.lower()],
                key=lambda s: s.lower()
            )
            matches = [u for u in other_players if u.lower().startswith(partial)] if partial else other_players
            if matches:
                chosen = matches[self.tab_player_index % len(matches)]
                self.tab_player_index += 1
                self.input_box.setText(f"{parts[0]} {chosen} ")

    # ==========================================
    # Command Execution & Message Dispatch
    # ==========================================
    def on_input_return_pressed(self):
        if not self.is_typing_mode:
            return
        self.cmd_popup.hide()
        text = self.input_box.text().strip()
        if not text:
            self.exit_typing_mode()
            return

        if not self.sent_history or self.sent_history[-1] != text:
            self.sent_history.append(text)
            if len(self.sent_history) > 50:
                self.sent_history.pop(0)
        self.history_index = len(self.sent_history)
        self.history_draft = ""

        self.input_box.clear()
        if text.startswith("/"):
            self.handle_slash_command(text)
        else:
            self.send_chat_payload("chat", text)
        self.input_box.setFocus()

    def show_local_notice(self, text: str, color: str = "#93C5FD"):
        self.append_single_message({
            "id": str(uuid.uuid4()),
            "type": "local",
            "sender": "System",
            "text": text,
            "color": color,
            "timestamp": datetime.now().strftime("%H:%M")
        })

    def send_chat_payload(self, msg_type: str, text: str, target: str = None):
        msg_id = str(uuid.uuid4())
        payload = {
            "id": msg_id,
            "type": msg_type,
            "sender": self.nickname,
            "text": text,
            "timestamp": datetime.now().strftime("%H:%M")
        }
        if target:
            payload["target"] = target

        self.known_msg_ids.add(msg_id)
        self.append_single_message(payload)

        threading.Thread(
            target=self._post_to_firebase,
            args=(payload,),
            daemon=True
        ).start()

    def handle_slash_command(self, raw_text: str):
        parts = raw_text.split(" ", 2)
        cmd = parts[0].lower()

        if cmd in ("/quit", "/exit"):
            self.quit_app()

        elif cmd == "/leave":
            self.leave_to_login()

        elif cmd == "/help":
            lines = ["Available Commands (Tab to autocomplete, Up/Down for history, double-click line to copy):"]
            for _, syntax, desc in SLASH_COMMANDS:
                lines.append(f"  • <b>{syntax}</b> — {desc}")
            self.show_local_notice("<br>".join(lines), color="#E4E4E7")

        elif cmd == "/clear":
            self.chat_display.clear()
            self.show_local_notice("Chat history cleared.", color="#A1A1AA")

        elif cmd == "/pin":
            pin_parts = raw_text.split(" ", 1)
            if len(pin_parts) < 2 or not pin_parts[1].strip():
                self.show_local_notice("Usage: /pin <text> (or /pin clear)", color="#F87171")
                return
            content = pin_parts[1].strip()
            if content.lower() in ("clear", "off", "none"):
                self.send_chat_payload("pin", "")
            else:
                self.send_chat_payload("pin", content)

        elif cmd in ("/who", "/list"):
            users_sorted = sorted(self.known_online_users, key=lambda s: s.lower())
            self.show_local_notice(
                f"Online in #{self.room_id} ({len(users_sorted)}): {', '.join(users_sorted)}",
                color="#4ADE80"
            )

        elif cmd in ("/dm", "/w", "/whisper"):
            if len(parts) < 3 or not parts[2].strip():
                self.show_local_notice("Usage: /dm <who> <msg>", color="#F87171")
                return
            target_input = parts[1].strip()
            dm_text = parts[2].strip()

            matched_target = next(
                (u for u in self.known_online_users if u.lower() == target_input.lower()),
                target_input
            )
            if matched_target.lower() == self.nickname.lower():
                self.show_local_notice("You cannot whisper yourself.", color="#F87171")
                return
            if matched_target not in self.known_online_users:
                self.show_local_notice(f"Player '{target_input}' is not online in this room.", color="#F87171")
                return

            self.send_chat_payload("dm", dm_text, target=matched_target)

        elif cmd == "/r":
            if not self.last_whisper_from:
                self.show_local_notice("No recent whisper to reply to.", color="#F87171")
                return
            reply_parts = raw_text.split(" ", 1)
            if len(reply_parts) < 2 or not reply_parts[1].strip():
                self.show_local_notice("Usage: /r <msg>", color="#F87171")
                return
            self.send_chat_payload("dm", reply_parts[1].strip(), target=self.last_whisper_from)

        elif cmd == "/me":
            action_parts = raw_text.split(" ", 1)
            if len(action_parts) < 2 or not action_parts[1].strip():
                self.show_local_notice("Usage: /me <action>", color="#F87171")
                return
            self.send_chat_payload("emote", action_parts[1].strip())

        elif cmd == "/roll":
            max_val = 100
            if len(parts) >= 2 and parts[1].strip():
                try:
                    max_val = int(parts[1].strip())
                    if max_val < 2 or max_val > 1000000:
                        raise ValueError
                except ValueError:
                    self.show_local_notice("Usage: /roll [2 - 1000000]", color="#F87171")
                    return
            result = random.randint(1, max_val)
            self.send_chat_payload("system", f"🎲 {self.nickname} rolled {result} (1-{max_val}).")

        elif cmd in ("/flip", "/coin"):
            outcome = random.choice(["Heads", "Tails"])
            self.send_chat_payload("system", f"🪙 {self.nickname} flipped a coin: {outcome}!")

        elif cmd in ("/ping", "/alert"):
            alert_parts = raw_text.split(" ", 1)
            alert_msg = alert_parts[1].strip() if len(alert_parts) >= 2 and alert_parts[1].strip() else "Attention!"
            self.send_chat_payload("alert", alert_msg)

        elif cmd == "/mute":
            if len(parts) < 2 or not parts[1].strip():
                muted_str = ", ".join(sorted(self.muted_users)) if self.muted_users else "None"
                self.show_local_notice(f"Usage: /mute <who> | Currently muted: {muted_str}", color="#E4E4E7")
                return
            target = parts[1].strip()
            if target.lower() == self.nickname.lower():
                self.show_local_notice("You cannot mute yourself.", color="#F87171")
                return
            existing = next((m for m in self.muted_users if m.lower() == target.lower()), None)
            if existing:
                self.muted_users.remove(existing)
                self.show_local_notice(f"Unmuted '{existing}'.", color="#4ADE80")
            else:
                self.muted_users.add(target)
                self.show_local_notice(f"Muted '{target}' locally.", color="#FBBF24")

        elif cmd == "/opacity":
            if len(parts) < 2 or not parts[1].strip():
                self.show_local_notice(f"Usage: /opacity <10-100> (Current: {self.opacity_pct}%)", color="#E4E4E7")
                return
            try:
                val = int(parts[1].strip().replace("%", ""))
                if not (10 <= val <= 100):
                    raise ValueError
                self.opacity_pct = val
                self.set_display_style(active=self.is_typing_mode)
                self.show_local_notice(f"Background opacity set to {val}%.", color="#4ADE80")
            except ValueError:
                self.show_local_notice("Opacity must be a number between 10 and 100.", color="#F87171")

        elif cmd == "/nick":
            if len(parts) < 2 or not parts[1].strip():
                self.show_local_notice("Usage: /nick <name>", color="#F87171")
                return
            new_nick = parts[1].strip()
            threading.Thread(target=self.change_nickname_async, args=(new_nick,), daemon=True).start()

        else:
            self.show_local_notice(f"Unknown command '{cmd}'. Type /help to see all commands.", color="#F87171")

    def change_nickname_async(self, new_nick: str):
        if new_nick.lower() == self.nickname.lower():
            return
        ok, err = check_and_claim_nickname(self.room_id, new_nick, self.session_id)
        if not ok:
            self.signals.new_message.emit({
                "id": str(uuid.uuid4()),
                "type": "local",
                "sender": "System",
                "text": err.replace("\n", " "),
                "color": "#F87171",
                "timestamp": datetime.now().strftime("%H:%M")
            })
            return

        old_nick = self.nickname
        old_presence_url = f"{FIREBASE_URL}/rooms/{self.room_id}/presence/{old_nick}.json"
        try:
            self.http_session.delete(old_presence_url, timeout=3)
        except Exception:
            pass

        self.nickname = new_nick
        self.known_online_users.discard(old_nick)
        self.known_online_users.add(new_nick)
        self.header_bar.setText(f"#{self.room_id}  ·  {self.nickname}")

        msg_id = str(uuid.uuid4())
        payload = {
            "id": msg_id,
            "type": "system",
            "sender": self.nickname,
            "text": f"{old_nick} is now known as {new_nick}.",
            "timestamp": datetime.now().strftime("%H:%M")
        }
        self.known_msg_ids.add(msg_id)
        self.signals.new_message.emit(payload)
        self._post_to_firebase(payload)

    def enter_typing_mode(self):
        if not self.running or self.is_typing_mode:
            return
        self.is_typing_mode = True
        self.history_index = len(self.sent_history)
        self.history_draft = ""
        self.fade_timer.stop()
        self.show()
        self.chat_display.show()
        self.header_widget.show()
        if self.pin_banner.text():
            self.pin_banner.show()
        self.input_box.show()
        self.update_mode_badge(self.input_box.text())
        self.set_display_style(active=True)
        self.set_click_through(False)
        self.scroll_to_bottom()
        QTimer.singleShot(10, self.force_focus_input)

    def exit_typing_mode(self):
        if not self.is_typing_mode:
            return
        self.is_typing_mode = False
        self.cmd_popup.hide()
        self.header_widget.hide()
        self.pin_banner.hide()
        self.mode_badge.hide()
        self.input_box.hide()
        self.input_box.clear()
        self.history_index = len(self.sent_history)
        self.history_draft = ""
        self.set_display_style(active=False)
        self.set_click_through(True)
        self.fade_timer.start(8000)

    def eventFilter(self, obj, event):
        if obj == self and event.type() == QEvent.Type.WindowDeactivate:
            if self.is_typing_mode:
                self.exit_typing_mode()
        return super().eventFilter(obj, event)

    def announce_join(self):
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

    def _post_to_firebase(self, payload: dict):
        try:
            self.http_session.post(self.db_endpoint, json=payload, timeout=5)
        except Exception:
            pass

    def heartbeat_presence(self):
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
        if not self.running:
            return
        msg_type = msg.get("type", "chat")
        sender = msg.get("sender", "Unknown")
        text = msg.get("text", "")
        ts = msg.get("timestamp", "")
        target = msg.get("target", "")

        if msg_type == "pin":
            if text:
                self.pin_banner.setText(f"📌 [{sender}] {text}")
                if self.is_typing_mode:
                    self.pin_banner.show()
                text = f"📌 {sender} pinned: {text}"
            else:
                self.pin_banner.setText("")
                self.pin_banner.hide()
                text = f"📌 {sender} cleared the pinned note."
            msg_type = "system"

        if msg_type == "dm":
            is_sender = (sender.lower() == self.nickname.lower())
            is_target = (target.lower() == self.nickname.lower())
            if not (is_sender or is_target):
                return
            if is_target and not is_sender:
                self.last_whisper_from = sender

        if msg_type in ("chat", "dm", "emote", "alert") and sender.lower() != self.nickname.lower():
            if any(m.lower() == sender.lower() for m in self.muted_users):
                return

        self.fade_timer.stop()
        self.show()
        self.chat_display.show()

        if msg_type == "local":
            color = msg.get("color", "#93C5FD")
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(24, 27, 32, 175); "
                f"padding: 3px 7px; border-left: 2px solid {color}; border-radius: 4px;'>"
                f"<span style='color: {color}; font-size: 12px;'>{text}</span>"
                f"</div>"
            )
        elif msg_type == "system":
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(15, 17, 21, 115); "
                f"padding: 2px 6px; border-radius: 4px;'>"
                f"<span style='color: #71717A; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: #A1A1AA; font-style: italic;'>{text}</span>"
                f"</div>"
            )
        elif msg_type == "dm":
            label = f"[To {target}]" if sender.lower() == self.nickname.lower() else f"[Whisper from {sender}]"
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(38, 22, 48, 165); "
                f"padding: 2px 6px; border-left: 2px solid #C084FC; border-radius: 4px;'>"
                f"<span style='color: #A1A1AA; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: #C084FC; font-weight: bold;'>{label}: </span>"
                f"<span style='color: #F3E8FF;'>{text}</span>"
                f"</div>"
            )
        elif msg_type == "emote":
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(15, 17, 21, 120); "
                f"padding: 2px 6px; border-radius: 4px;'>"
                f"<span style='color: #71717A; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: #38BDF8; font-style: italic;'>* {sender} {text} *</span>"
                f"</div>"
            )
        elif msg_type == "alert":
            try:
                ctypes.windll.user32.MessageBeep(0x00000030)
            except Exception:
                pass
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(110, 25, 25, 195); "
                f"padding: 3px 7px; border: 1px solid #F87171; border-radius: 5px;'>"
                f"<span style='color: #FECACA; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: #F87171; font-weight: bold;'>[ALERT - {sender}]: </span>"
                f"<span style='color: #FFFFFF; font-weight: bold;'>{text}</span>"
                f"</div>"
            )
        else:
            name_color = "#FFFFFF" if sender == self.nickname else "#60A5FA"
            html_line = (
                f"<div style='margin-bottom: 3px; background-color: rgba(15, 17, 21, 130); "
                f"padding: 2px 6px; border-radius: 4px;'>"
                f"<span style='color: #71717A; font-size: 11px;'>[{ts}] </span>"
                f"<span style='color: {name_color}; font-weight: bold;'>{sender}: </span>"
                f"<span style='color: #F4F4F5;'>{text}</span>"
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

    def _cleanup_room_session(self):
        """Broadcast leave message, delete presence, and unhook listeners"""
        if not self.running:
            return
        self.running = False
        self.fade_timer.stop()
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

    def leave_to_login(self):
        """Leave current room and reopen the Room ID / Display Name setup card"""
        last_room = self.room_id
        last_nick = self.nickname
        self._cleanup_room_session()
        self.hide()
        self.close()
        self.returned_to_login.emit(last_room, last_nick)

    def quit_app(self):
        """Exit application completely"""
        self._cleanup_room_session()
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


class AppController:
    """Manages transitions between the ModernDarkSetupDialog and LoLOverlayChat"""
    def __init__(self):
        self.session_id = str(uuid.uuid4())
        self.overlay = None
        self.last_room = ""
        self.last_nick = ""

    def show_setup(self, default_room: str = "", default_nick: str = ""):
        dialog = ModernDarkSetupDialog(self.session_id, default_room, default_nick)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            QApplication.quit()
            return

        self.last_room = dialog.room_id
        self.last_nick = dialog.nickname
        self.overlay = LoLOverlayChat(dialog.nickname, dialog.room_id, self.session_id)
        self.overlay.returned_to_login.connect(self.on_returned_to_login)
        self.overlay.show()

    def on_returned_to_login(self, last_room: str, last_nick: str):
        if self.overlay is not None:
            self.overlay.deleteLater()
            self.overlay = None
        QTimer.singleShot(50, lambda: self.show_setup(last_room, last_nick))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    controller = AppController()
    controller.show_setup()
    sys.exit(app.exec())