"""Personal Profile & Customization Service for HEVIKA AI.

Manages user display preferences, communication styles, learning preferences,
personalization switches, and full data export/wipe operations.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import PersonalProfile, ProfileUpdateRequest

logger = get_logger("hevika.services.profile")

DEFAULT_PROFILE = {
    "preferred_name": "User",
    "language": "en",
    "response_style": "concise",
    "communication_format": "bullet_points",
    "learning_preferences": "hands-on with practical examples",
    "frequently_used_apps": ["VS Code", "Notepad", "Chrome"],
    "work_study_preferences": "focus blocks with structured milestones",
    "project_context": "Developing HEVIKA Windows Desktop Assistant",
    "notification_preferences": {
        "task_reminders": True,
        "calendar_alerts": True,
        "daily_agenda": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "08:00",
    },
    "personalization_enabled": True,
    "memory_retrieval_enabled": True,
    "active_memory_categories": ["personal_facts", "preferences", "projects", "education"],
}


class PersonalProfileService:
    """Service for managing user profile fields, preferences, and privacy controls."""

    @staticmethod
    def _profile_row_id(owner_id: Optional[str]) -> str:
        resolved = (owner_id or "primary_user").strip() or "primary_user"
        return "primary" if resolved == "primary_user" else f"profile_{resolved}"

    @classmethod
    def get_profile(cls, owner_id: str = "primary_user") -> PersonalProfile:
        """Fetch the owner's personal profile or initialize with defaults."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        row_id = cls._profile_row_id(resolved_owner)
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT preferred_name, language, response_style, communication_format,
                       learning_preferences, frequently_used_apps_json, work_study_preferences,
                       project_context, notification_preferences_json, personalization_enabled,
                       memory_retrieval_enabled, active_memory_categories_json, updated_at
                FROM personal_profile
                WHERE id = ?
            """, (row_id,))
            row = cur.fetchone()
            if row:
                return cls._row_to_profile(row)

            return cls.reset_to_defaults(owner_id=resolved_owner)
        finally:
            conn.close()

    @classmethod
    def update_profile(cls, request: ProfileUpdateRequest, owner_id: str = "primary_user") -> PersonalProfile:
        """Update selected fields in the owner's personal profile."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        row_id = cls._profile_row_id(resolved_owner)
        current = cls.get_profile(owner_id=resolved_owner)

        new_name = request.preferred_name if request.preferred_name is not None else current.preferred_name
        new_lang = request.language if request.language is not None else current.language
        new_style = request.response_style if request.response_style is not None else current.response_style
        new_format = request.communication_format if request.communication_format is not None else current.communication_format
        new_learning = request.learning_preferences if request.learning_preferences is not None else current.learning_preferences
        new_apps = request.frequently_used_apps if request.frequently_used_apps is not None else current.frequently_used_apps
        new_work = request.work_study_preferences if request.work_study_preferences is not None else current.work_study_preferences
        new_project = request.project_context if request.project_context is not None else current.project_context
        new_notifs = request.notification_preferences if request.notification_preferences is not None else current.notification_preferences
        new_pers = request.personalization_enabled if request.personalization_enabled is not None else current.personalization_enabled
        new_mem_ret = request.memory_retrieval_enabled if request.memory_retrieval_enabled is not None else current.memory_retrieval_enabled
        new_cats = request.active_memory_categories if request.active_memory_categories is not None else current.active_memory_categories

        now = datetime.now(timezone.utc).isoformat()

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE personal_profile
                SET preferred_name = ?, language = ?, response_style = ?,
                    communication_format = ?, learning_preferences = ?,
                    frequently_used_apps_json = ?, work_study_preferences = ?,
                    project_context = ?, notification_preferences_json = ?,
                    personalization_enabled = ?, memory_retrieval_enabled = ?,
                    active_memory_categories_json = ?, updated_at = ?, owner_id = ?
                WHERE id = ?
            """, (
                new_name,
                new_lang,
                new_style,
                new_format,
                new_learning,
                json.dumps(new_apps),
                new_work,
                new_project,
                json.dumps(new_notifs),
                1 if new_pers else 0,
                1 if new_mem_ret else 0,
                json.dumps(new_cats),
                now,
                resolved_owner,
                row_id,
            ))
            conn.commit()
            logger.info("Personal profile updated successfully.")
            return cls.get_profile(owner_id=resolved_owner)
        finally:
            conn.close()

    @classmethod
    def reset_to_defaults(cls, owner_id: str = "primary_user") -> PersonalProfile:
        """Reset owner's profile fields to factory defaults."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        row_id = cls._profile_row_id(resolved_owner)
        now = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO personal_profile (
                    id, preferred_name, language, response_style, communication_format,
                    learning_preferences, frequently_used_apps_json, work_study_preferences,
                    project_context, notification_preferences_json, personalization_enabled,
                    memory_retrieval_enabled, active_memory_categories_json, updated_at, owner_id
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                ON CONFLICT (id) DO UPDATE SET
                    preferred_name = excluded.preferred_name,
                    language = excluded.language,
                    response_style = excluded.response_style,
                    communication_format = excluded.communication_format,
                    learning_preferences = excluded.learning_preferences,
                    frequently_used_apps_json = excluded.frequently_used_apps_json,
                    work_study_preferences = excluded.work_study_preferences,
                    project_context = excluded.project_context,
                    notification_preferences_json = excluded.notification_preferences_json,
                    personalization_enabled = excluded.personalization_enabled,
                    memory_retrieval_enabled = excluded.memory_retrieval_enabled,
                    active_memory_categories_json = excluded.active_memory_categories_json,
                    updated_at = excluded.updated_at,
                    owner_id = excluded.owner_id
            """, (
                row_id,
                DEFAULT_PROFILE["preferred_name"],
                DEFAULT_PROFILE["language"],
                DEFAULT_PROFILE["response_style"],
                DEFAULT_PROFILE["communication_format"],
                DEFAULT_PROFILE["learning_preferences"],
                json.dumps(DEFAULT_PROFILE["frequently_used_apps"]),
                DEFAULT_PROFILE["work_study_preferences"],
                DEFAULT_PROFILE["project_context"],
                json.dumps(DEFAULT_PROFILE["notification_preferences"]),
                1 if DEFAULT_PROFILE["personalization_enabled"] else 0,
                1 if DEFAULT_PROFILE["memory_retrieval_enabled"] else 0,
                json.dumps(DEFAULT_PROFILE["active_memory_categories"]),
                now,
                resolved_owner,
            ))
            conn.commit()
            logger.info("Personal profile reset to factory defaults.")
            return cls.get_profile(owner_id=resolved_owner)
        finally:
            conn.close()

    @classmethod
    def clear_selected_fields(cls, field_names: List[str], owner_id: str = "primary_user") -> PersonalProfile:
        """Clear specific optional fields in the owner's profile."""
        current = cls.get_profile(owner_id=owner_id)
        update_dict = {}

        if "learning_preferences" in field_names:
            update_dict["learning_preferences"] = ""
        if "work_study_preferences" in field_names:
            update_dict["work_study_preferences"] = ""
        if "project_context" in field_names:
            update_dict["project_context"] = ""
        if "frequently_used_apps" in field_names:
            update_dict["frequently_used_apps"] = []

        if update_dict:
            return cls.update_profile(ProfileUpdateRequest(**update_dict), owner_id=owner_id)
        return current

    @classmethod
    def export_all_personal_data(cls, owner_id: str = "primary_user") -> Dict[str, Any]:
        """Export all user personal intelligence data strictly scoped to owner_id."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        profile = cls.get_profile(owner_id=resolved_owner)
        conn = get_connection()
        try:
            cur = conn.cursor()

            cur.execute("SELECT * FROM personal_memories WHERE status != 'deleted' AND owner_id = ?", (resolved_owner,))
            memories = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT * FROM personal_tasks WHERE owner_id = ?", (resolved_owner,))
            tasks = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT * FROM calendar_events WHERE owner_id = ?", (resolved_owner,))
            events = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT * FROM scheduled_reminders WHERE owner_id = ?", (resolved_owner,))
            reminders = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT * FROM conversations WHERE owner_id = ? ORDER BY updated_at DESC", (resolved_owner,))
            conversations = [dict(r) for r in cur.fetchall()]

            return {
                "export_timestamp": datetime.now(timezone.utc).isoformat(),
                "profile": profile.model_dump(),
                "memories": memories,
                "tasks": tasks,
                "calendar_events": events,
                "scheduled_reminders": reminders,
                "conversations": conversations,
            }
        finally:
            conn.close()

    @classmethod
    def wipe_all_memories(cls, owner_id: str = "primary_user") -> int:
        """Permanently delete all personal memories strictly for owner_id."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM personal_memories WHERE owner_id = ?", (resolved_owner,))
            deleted_count = cur.rowcount
            conn.commit()
            logger.warning(f"User {resolved_owner} requested wipe of memories: {deleted_count} rows removed.")
            return deleted_count
        finally:
            conn.close()

    @staticmethod
    def _row_to_profile(row: Any) -> PersonalProfile:
        """Convert a SQLite Row into a PersonalProfile Pydantic model."""
        apps = ["VS Code", "Notepad", "Chrome"]
        notifs = DEFAULT_PROFILE["notification_preferences"]
        cats = DEFAULT_PROFILE["active_memory_categories"]

        try:
            if row["frequently_used_apps_json"]:
                apps = json.loads(row["frequently_used_apps_json"])
        except Exception:
            pass

        try:
            if row["notification_preferences_json"]:
                notifs = json.loads(row["notification_preferences_json"])
        except Exception:
            pass

        try:
            if row["active_memory_categories_json"]:
                cats = json.loads(row["active_memory_categories_json"])
        except Exception:
            pass

        return PersonalProfile(
            preferred_name=row["preferred_name"],
            language=row["language"],
            response_style=row["response_style"],
            communication_format=row["communication_format"],
            learning_preferences=row["learning_preferences"],
            frequently_used_apps=apps,
            work_study_preferences=row["work_study_preferences"],
            project_context=row["project_context"],
            notification_preferences=notifs,
            personalization_enabled=bool(row["personalization_enabled"]),
            memory_retrieval_enabled=bool(row["memory_retrieval_enabled"]),
            active_memory_categories=cats,
            updated_at=row["updated_at"],
        )
