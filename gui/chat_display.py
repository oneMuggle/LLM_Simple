from __future__ import annotations
"""
聊天消息显示类
"""

from PyQt5.QtGui import QTextCharFormat, QColor, QTextCursor
from PyQt5.QtWidgets import QTextEdit


# Inline config — no external dependency
COLORS = {
    "user_bg": QColor(173, 216, 230),
    "ai_bg": QColor(255, 182, 193),
    "user_text": QColor(0, 0, 0),
    "ai_text": QColor(0, 0, 0),
    "system_bg": QColor(240, 240, 240),
}


class ChatDisplay:
    @staticmethod
    def format_message(role, content, text_browser, images=None):
        """格式化并显示消息"""
        if not isinstance(text_browser, QTextEdit):
            return

        cursor = text_browser.textCursor()
        cursor.movePosition(QTextCursor.End)

        if role == "user":
            fmt = QTextCharFormat()
            fmt.setBackground(COLORS["user_bg"])
            fmt.setForeground(COLORS["user_text"])
            prefix = "You: "
        elif role == "assistant":
            fmt = QTextCharFormat()
            fmt.setBackground(COLORS["ai_bg"])
            fmt.setForeground(COLORS["ai_text"])
            prefix = "AI: "
        else:
            fmt = QTextCharFormat()
            fmt.setBackground(COLORS["system_bg"])
            prefix = "System: "
        
        cursor.insertText(prefix, fmt)
        cursor.insertText(content + "\n\n", fmt)

        if images and role == "user":
            img_fmt = QTextCharFormat()
            img_fmt.setForeground(QColor(100, 100, 100))
            cursor.insertText(f"[{len(images)} image(s) attached]\n", img_fmt)

        text_browser.setTextCursor(cursor)
        text_browser.ensureCursorVisible()
