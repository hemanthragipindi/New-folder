"""Windows Native Toast Notification Service.

Handles dispatching native Windows desktop toast notifications, managing notification
history in SQLite, read/unread status tracking, and privacy-first listener capability checks.
"""

import datetime
import html
import json
import os
import subprocess
import time
from typing import List, Optional, Tuple
import uuid

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.system_intelligence import (
    NotificationItem,
    NotificationTypeEnum,
    SystemNotificationListenerStatus,
)

logger = get_logger("hevika.services.windows_notification")


class WindowsNotificationService:
    """Service for managing native Windows toast notifications and persistent history."""

    @classmethod
    def get_permission_status(cls, permission_key: str = "notifications_send") -> bool:
        """Check if notification dispatch or reading is authorized in system settings."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT is_enabled FROM system_permissions WHERE permission_key = ?",
                (permission_key,),
            ).fetchone()
            if row:
                return bool(row["is_enabled"])
            return True
        finally:
            conn.close()

    @classmethod
    def send_notification(
        cls,
        title: str,
        message: str,
        notification_type: NotificationTypeEnum = NotificationTypeEnum.INFO,
        source: str = "HEVIKA",
        metadata: Optional[dict] = None,
    ) -> Tuple[bool, str, NotificationItem]:
        """Send a native Windows toast notification and record it in persistent SQLite history."""
        # 1. Enforce user permission
        if not cls.get_permission_status("notifications_send"):
            msg = "Action rejected: Desktop notification permission ('notifications_send') is disabled in settings."
            logger.warning(msg)
            # Create a rejected item representation
            rejected_item = NotificationItem(
                id=f"notif_{uuid.uuid4().hex[:12]}",
                title=title,
                message=message,
                source=source,
                type=notification_type,
                is_read=False,
                created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
            return False, msg, rejected_item

        clean_title = title.strip()[:120]
        clean_msg = message.strip()[:1000]
        notif_id = f"notif_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        meta_json = json.dumps(metadata) if metadata else None

        # 2. Persist to SQLite
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO notifications (id, title, message, source, type, is_read, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (notif_id, clean_title, clean_msg, source, notification_type.value, now_iso, meta_json),
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to persist notification to SQLite: {e}")
        finally:
            conn.close()

        item = NotificationItem(
            id=notif_id,
            title=clean_title,
            message=clean_msg,
            source=source,
            type=notification_type,
            is_read=False,
            created_at=now_iso,
            metadata_json=meta_json,
        )

        # 3. Dispatch native Windows toast (graceful, non-blocking)
        toast_success, toast_err = cls._dispatch_native_windows_toast(clean_title, clean_msg)
        if not toast_success:
            logger.warning(f"Native toast display had limitation: {toast_err}. Recorded in Notification Center.")
            return True, f"Notification recorded (Windows toast display note: {toast_err})", item

        return True, "Notification sent and displayed successfully.", item

    @classmethod
    def _dispatch_native_windows_toast(cls, title: str, message: str) -> Tuple[bool, str]:
        """Display Windows toast notification using static PowerShell and env-var text (zero string interpolation)."""
        try:
            safe_title = html.escape(title)
            safe_msg = html.escape(message)

            # Completely static PowerShell script reads title/body via environment variables, preventing any $() injection
            ps_script = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
                "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                "$nodes = $template.GetElementsByTagName('text');"
                "$nodes.Item(0).AppendChild($template.CreateTextNode($env:HEVIKA_TOAST_TITLE)) | Out-Null;"
                "$nodes.Item(1).AppendChild($template.CreateTextNode($env:HEVIKA_TOAST_BODY)) | Out-Null;"
                "$toast = [Windows.UI.Notifications.ToastNotification]::new($template);"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('HEVIKA AI').Show($toast);"
            )

            proc_env = os.environ.copy()
            proc_env["HEVIKA_TOAST_TITLE"] = safe_title
            proc_env["HEVIKA_TOAST_BODY"] = safe_msg

            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                env=proc_env,
                capture_output=True,
                text=True,
                timeout=2.5,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
            )
            if proc.returncode == 0:
                return True, "Success"
            return False, f"PowerShell returned code {proc.returncode}"
        except subprocess.TimeoutExpired:
            return False, "Toast process timed out after 2.5s"
        except Exception as e:
            return False, str(e)

    @classmethod
    def list_notifications(cls, limit: int = 50, unread_only: bool = False) -> List[NotificationItem]:
        """Fetch notification history from SQLite ordered by creation time descending."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            query = "SELECT id, title, message, source, type, is_read, created_at, metadata_json FROM notifications"
            params = []
            if unread_only:
                query += " WHERE is_read = 0"
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(min(max(1, limit), 200))

            rows = cursor.execute(query, params).fetchall()
            return [
                NotificationItem(
                    id=r["id"],
                    title=r["title"],
                    message=r["message"],
                    source=r["source"],
                    type=NotificationTypeEnum(r["type"]) if r["type"] in NotificationTypeEnum._value2member_map_ else NotificationTypeEnum.INFO,
                    is_read=bool(r["is_read"]),
                    created_at=r["created_at"],
                    metadata_json=r["metadata_json"],
                )
                for r in rows
            ]
        finally:
            conn.close()

    @classmethod
    def mark_as_read(cls, notification_id: str) -> bool:
        """Mark a specific notification as read."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,))
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()

    @classmethod
    def mark_all_as_read(cls) -> int:
        """Mark all notifications as read."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    @classmethod
    def clear_notification(cls, notification_id: str) -> bool:
        """Delete a notification from history."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM notifications WHERE id = ?", (notification_id,))
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()

    @classmethod
    def clear_all_notifications(cls) -> int:
        """Clear all notification history from database."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM notifications")
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    @classmethod
    def check_listener_status(cls) -> SystemNotificationListenerStatus:
        """Check status of Windows external notification reading capability."""
        is_authorized = cls.get_permission_status("notifications_read")
        return SystemNotificationListenerStatus(
            is_supported=True,
            is_authorized=is_authorized,
            status_message=(
                "Windows UserNotificationListener is supported by Windows 10/11. "
                "External notification monitoring is currently ENABLED by user opt-in."
                if is_authorized
                else "External notification inspection is strictly DISABLED by default to protect privacy. Enable in Permissions settings if required."
            ),
            last_polled_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
