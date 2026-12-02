"""Windows Safe File Intelligence Service.

Provides path-sandboxed file discovery, extension filtering, safe file opening,
controlled folder creation, and document previewing with strict security boundaries.
"""

import datetime
import json
import os
from pathlib import Path
import re
import secrets
import time
from typing import Dict, List, Optional, Set, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.system_intelligence import (
    ActionStatusEnum,
    ApprovedDirectoryItem,
    FileItem,
    ReadDocumentResponse,
)

logger = get_logger("hevika.services.windows_file")

# Extensions permitted for safe preview
TEXT_PREVIEW_EXTENSIONS: Set[str] = {
    ".txt", ".md", ".json", ".csv", ".log", ".py", ".rs", ".ts", ".js",
    ".html", ".css", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".sql", ".pdf"
}

# Dangerous executable / script extensions prohibited from file opening
DANGEROUS_EXTENSIONS: Set[str] = {
    ".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsh",
    ".msi", ".scr", ".com", ".pif", ".jar", ".wsf", ".cpl", ".reg",
    ".lnk", ".url", ".hta", ".py", ".pyw", ".msc", ".chm", ".docm", ".xlsm", ".iso",
}

# Directory path fragments that MUST NEVER be accessed
DENIED_PATH_FRAGMENTS: List[str] = [
    r"windows\system32",
    r"windows\syswow64",
    r"windows\winsxs",
    r"program files",
    r"program files (x86)",
    r"appdata\local\google",
    r"appdata\local\microsoft",
    r"appdata\local\packages",
    r"appdata\roaming\microsoft",
    r"appdata\roaming\mozilla",
    r"google\chrome\user data",
    r"mozilla\firefox",
    r"microsoft\edge\user data",
    r"microsoft\credentials",
    r"microsoft\protect",
    r"microsoft\vault",
    r"\.git",
    r"\.env",
    r"\backend\logs",
    r"\backend\data\certs",
    r"\backend\data\backups",
    r"\voice_profiles",
    r"\default\login data",
    r"\default\cookies",
    r"\default\web data",
]

# Folders to skip during recursive searches to prevent unbounded scans
HEAVY_FOLDERS_TO_SKIP: Set[str] = {
    ".git", "node_modules", "appdata", "__pycache__", ".venv", "venv",
    "$recycle.bin", "system volume information", ".cargo", ".rustup",
    "dist", "target", "build", ".next", ".nuxt", "temp", "tmp"
}


class WindowsFileService:
    """Safe, sandboxed file intelligence service."""

    @classmethod
    def get_permission_status(cls, permission_key: str = "file_search") -> bool:
        """Check permission in SQLite system_permissions table."""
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
    def list_approved_directories(cls) -> List[ApprovedDirectoryItem]:
        """Fetch all user-approved directories from database."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            rows = cursor.execute(
                "SELECT id, path, label, is_default, added_at FROM approved_directories ORDER BY is_default DESC, label ASC"
            ).fetchall()
            items = []
            for r in rows:
                try:
                    p = Path(r["path"])
                    if p.exists() and p.is_dir():
                        items.append(
                            ApprovedDirectoryItem(
                                id=r["id"],
                                path=str(p.resolve()),
                                label=r["label"],
                                is_default=bool(r["is_default"]),
                                added_at=r["added_at"],
                            )
                        )
                except (PermissionError, OSError) as e:
                    logger.debug(f"Approved directory {r.get('path')} inaccessible: {e}")
                    continue
            return items
        finally:
            conn.close()

    @classmethod
    def canonicalize_and_validate_path(
        cls, target_path: str, must_exist: bool = True
    ) -> Tuple[bool, Optional[Path], str]:
        """Strict path validation:

        1. Canonicalizes path resolving any .. or relative components.
        2. Rejects system and browser credential paths.
        3. Enforces that resolved path is strictly within an approved directory.
        4. Detects and rejects symlink / junction traversal outside approved directories.
        """
        if not target_path or not target_path.strip():
            return False, None, "Invalid path: empty path specified."

        try:
            raw_path = Path(target_path.strip()).expanduser()
            # Resolve to canonical absolute path
            canonical_path = raw_path.resolve()
        except Exception as e:
            return False, None, f"Path canonicalization error: {e}"

        path_str_lower = str(canonical_path).lower()

        # 1. Denied system & credential directories check
        for denied in DENIED_PATH_FRAGMENTS:
            if denied in path_str_lower:
                logger.warning(f"Security block: access denied to protected location: {canonical_path}")
                return False, None, "Access denied: Target path enters a protected Windows system or credential folder."

        # 2. Approved directories boundary check
        approved_dirs = cls.list_approved_directories()
        approved_paths = [Path(d.path).resolve() for d in approved_dirs]

        if not approved_paths:
            return False, None, "Security configuration error: No approved directories configured."

        is_inside_approved = False
        matching_parent = None
        for app_dir in approved_paths:
            try:
                if canonical_path == app_dir or canonical_path.is_relative_to(app_dir):
                    is_inside_approved = True
                    matching_parent = app_dir
                    break
            except Exception:
                continue

        if not is_inside_approved:
            logger.warning(f"Security violation: path {canonical_path} is outside approved directories: {approved_paths}")
            return False, None, "Access denied: Target path is outside your approved HEVIKA directories."

        # 3. Symlink / Junction Traversal Protection (checks target or nearest existing parent when creating folders)
        try:
            probe_path = canonical_path
            while not probe_path.exists() and probe_path.parent != probe_path:
                probe_path = probe_path.parent
            if probe_path.exists():
                real_path = Path(os.path.realpath(str(probe_path)))
                if not any(real_path == app_dir or real_path.is_relative_to(app_dir) for app_dir in approved_paths):
                    logger.warning(f"Security violation: symlink or junction points outside approved sandbox: {real_path}")
                    return False, None, "Security violation: Target is a symbolic link or junction pointing outside approved directories."

            if must_exist and not canonical_path.exists():
                return False, None, f"File or folder '{canonical_path.name}' does not exist."
        except (PermissionError, OSError) as e:
            logger.warning(f"Security block: access denied by operating system for {canonical_path}: {e}")
            return False, None, f"Access denied: Operating system permission restriction ({e.strerror or str(e)})."

        return True, canonical_path, "Valid"

    @classmethod
    def search_files(
        cls,
        query: str = "",
        extension: Optional[str] = None,
        directory_id: Optional[str] = None,
        max_results: int = 50,
        max_depth: int = 4,
    ) -> List[FileItem]:
        """Search files within approved directories with extension filtering and bounded recursion."""
        if not cls.get_permission_status("file_search"):
            logger.warning("File search rejected: 'file_search' permission disabled.")
            return []

        approved = cls.list_approved_directories()
        if directory_id:
            targets = [d for d in approved if d.id == directory_id]
        else:
            targets = approved

        clean_query = query.strip().lower()
        clean_ext = extension.strip().lower() if extension else None
        if clean_ext and not clean_ext.startswith("."):
            clean_ext = f".{clean_ext}"

        results: List[FileItem] = []
        max_results = min(max(1, max_results), 100)
        start_time = time.time()
        max_search_duration = 3.5  # Max 3.5 seconds to guarantee zero UI latency

        for dir_item in targets:
            if len(results) >= max_results:
                break
            if time.time() - start_time > max_search_duration:
                logger.debug("File search bounded time limit reached.")
                break

            root_path = Path(dir_item.path)
            if not root_path.exists() or not root_path.is_dir():
                continue

            try:
                cls._traverse_directory(
                    current_path=root_path,
                    current_depth=0,
                    max_depth=max_depth,
                    query=clean_query,
                    ext=clean_ext,
                    results=results,
                    max_results=max_results,
                    start_time=start_time,
                    max_duration=max_search_duration,
                )
            except Exception as e:
                logger.debug(f"Search traversal error on {root_path}: {e}")

        # Sort by modification time descending
        results.sort(key=lambda x: x.modified_at, reverse=True)
        return results[:max_results]

    @classmethod
    def _traverse_directory(
        cls,
        current_path: Path,
        current_depth: int,
        max_depth: int,
        query: str,
        ext: Optional[str],
        results: List[FileItem],
        max_results: int,
        start_time: float,
        max_duration: float,
    ) -> None:
        """Helper to scan directories with depth limits and heavy directory exclusion."""
        if current_depth > max_depth or len(results) >= max_results:
            return
        if time.time() - start_time > max_duration:
            return

        try:
            with os.scandir(str(current_path)) as scanner:
                for entry in scanner:
                    if len(results) >= max_results or time.time() - start_time > max_duration:
                        break

                    name_lower = entry.name.lower()

                    # Skip hidden and heavy directories
                    if entry.name.startswith(".") or name_lower in HEAVY_FOLDERS_TO_SKIP:
                        continue

                    try:
                        # Prevent symlink traversal outside sandbox
                        if entry.is_symlink():
                            continue

                        if entry.is_dir(follow_symlinks=False):
                            # Recurse into subdirectories
                            cls._traverse_directory(
                                current_path=Path(entry.path),
                                current_depth=current_depth + 1,
                                max_depth=max_depth,
                                query=query,
                                ext=ext,
                                results=results,
                                max_results=max_results,
                                start_time=start_time,
                                max_duration=max_duration,
                            )
                        elif entry.is_file(follow_symlinks=False):
                            entry_ext = Path(entry.name).suffix.lower()

                            # Extension match check
                            if ext and entry_ext != ext:
                                continue

                            # Query match check (substring)
                            if query and query not in name_lower:
                                continue

                            stat = entry.stat(follow_symlinks=False)
                            size_bytes = stat.st_size
                            mtime = datetime.datetime.fromtimestamp(
                                stat.st_mtime, tz=datetime.timezone.utc
                            ).isoformat()

                            results.append(
                                FileItem(
                                    name=entry.name,
                                    path=str(Path(entry.path).resolve()),
                                    extension=entry_ext,
                                    size_bytes=size_bytes,
                                    size_formatted=cls._format_file_size(size_bytes),
                                    modified_at=mtime,
                                    is_directory=False,
                                )
                            )
                    except Exception:
                        continue
        except Exception:
            pass

    @classmethod
    def open_file_in_default_app(cls, file_path: str) -> Tuple[bool, str]:
        """Safely open a user document in its default Windows application."""
        valid, canonical, err = cls.canonicalize_and_validate_path(file_path, must_exist=True)
        if not valid or not canonical:
            cls._record_audit_log("open_file", {"path": file_path}, ActionStatusEnum.REJECTED, error=err)
            return False, err

        ext = canonical.suffix.lower()
        if ext in DANGEROUS_EXTENSIONS:
            msg = f"Security rejection: Opening executable or script formats ({ext}) is prohibited."
            cls._record_audit_log("open_file", {"path": str(canonical)}, ActionStatusEnum.REJECTED, error=msg)
            return False, msg

        try:
            logger.info(f"Opening user file in Windows default application: {canonical}")
            os.startfile(str(canonical))
            msg = f"Opened '{canonical.name}' in your default application."
            cls._record_audit_log(
                "open_file",
                {"path": str(canonical), "filename": canonical.name},
                ActionStatusEnum.EXECUTED,
                result={"success": True, "message": msg},
            )
            return True, msg
        except Exception as e:
            err_msg = f"Failed to open '{canonical.name}': {e}"
            logger.error(err_msg)
            cls._record_audit_log("open_file", {"path": str(canonical)}, ActionStatusEnum.FAILED, error=err_msg)
            return False, err_msg

    @classmethod
    def create_folder(
        cls, folder_name: str, parent_directory_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """Create a new subdirectory inside an approved parent directory."""
        if not cls.get_permission_status("file_create"):
            msg = "Action rejected: 'file_create' permission is disabled in settings."
            cls._record_audit_log("create_folder", {"name": folder_name}, ActionStatusEnum.REJECTED, error=msg)
            return False, msg

        clean_name = folder_name.strip()
        # Validate folder name
        if not clean_name or len(clean_name) > 64:
            return False, "Folder name must be between 1 and 64 characters."

        if re.search(r'[\\/:*?"<>|]', clean_name):
            return False, 'Folder name contains illegal Windows filename characters (\\ / : * ? " < > |).'

        approved = cls.list_approved_directories()
        target_dir = None
        if parent_directory_id:
            target_dir = next((d for d in approved if d.id == parent_directory_id), None)

        if not target_dir:
            # Default to Documents
            target_dir = next((d for d in approved if d.id == "documents"), approved[0] if approved else None)

        if not target_dir:
            return False, "No valid approved directory found to create folder."

        new_folder_path = Path(target_dir.path) / clean_name

        # Validate canonical destination is strictly inside parent
        valid, canonical, err = cls.canonicalize_and_validate_path(str(new_folder_path), must_exist=False)
        if not valid or not canonical:
            return False, err

        try:
            if canonical.exists():
                return False, f"A folder named '{clean_name}' already exists in {target_dir.label}."
        except (PermissionError, OSError) as e:
            return False, f"Access denied: Cannot access parent directory ({e.strerror or str(e)})."

        try:
            canonical.mkdir(parents=False, exist_ok=False)
            msg = f"Created folder '{clean_name}' in {target_dir.label}."
            cls._record_audit_log(
                "create_folder",
                {"path": str(canonical), "folder_name": clean_name},
                ActionStatusEnum.EXECUTED,
                result={"success": True, "message": msg},
                is_confirmed=True,
            )
            return True, msg
        except Exception as e:
            err_msg = f"Failed to create folder: {e}"
            logger.error(err_msg)
            cls._record_audit_log("create_folder", {"folder_name": clean_name}, ActionStatusEnum.FAILED, error=err_msg)
            return False, err_msg

    @classmethod
    def read_document_preview(cls, file_path: str, max_chars: int = 50000) -> ReadDocumentResponse:
        """Safely read text or preview supported document formats up to max_chars."""
        valid, canonical, err = cls.canonicalize_and_validate_path(file_path, must_exist=True)
        if not valid or not canonical:
            raise ValueError(err)

        ext = canonical.suffix.lower()
        if ext not in TEXT_PREVIEW_EXTENSIONS:
            raise ValueError(f"File format '{ext}' is not supported for text preview.")

        size_bytes = canonical.stat().st_size
        content = ""
        is_truncated = False

        try:
            if ext == ".pdf":
                # Basic ASCII/text stream extraction for PDF preview
                content = cls._extract_text_from_pdf(canonical, max_chars)
            else:
                with open(canonical, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(max_chars + 1)

            if len(content) > max_chars:
                content = content[:max_chars]
                is_truncated = True

            return ReadDocumentResponse(
                file_name=canonical.name,
                file_path=str(canonical),
                extension=ext,
                size_bytes=size_bytes,
                content=content,
                is_truncated=is_truncated,
                total_characters=len(content),
            )
        except Exception as e:
            raise RuntimeError(f"Failed to read file: {e}")

    @classmethod
    def _extract_text_from_pdf(cls, pdf_path: Path, max_chars: int) -> str:
        """Lightweight zero-dependency text extractor for PDF documents."""
        text_parts = []
        try:
            with open(pdf_path, "rb") as f:
                raw = f.read(1024 * 512)  # Read first 512 KB
                # Find plain text in PDF streams: matches (text) Tj or [(text)] TJ
                matches = re.findall(rb"\(([^\(\)]{2,})\)\s*Tj", raw)
                for m in matches:
                    try:
                        decoded = m.decode("latin1", errors="ignore").strip()
                        if len(decoded) > 1 and re.search(r"[a-zA-Z0-9]", decoded):
                            text_parts.append(decoded)
                            if sum(len(p) for p in text_parts) > max_chars:
                                break
                    except Exception:
                        continue
        except Exception:
            pass

        if text_parts:
            return " ".join(text_parts)
        return f"[PDF Document: {pdf_path.name} (Preview text extraction produced no plain text tokens)]"

    @classmethod
    def _format_file_size(cls, size_bytes: int) -> str:
        """Convert bytes to human-readable string."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{round(size_bytes / 1024, 1)} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{round(size_bytes / (1024 * 1024), 1)} MB"
        else:
            return f"{round(size_bytes / (1024 * 1024 * 1024), 2)} GB"

    @classmethod
    def _record_audit_log(
        cls,
        action_type: str,
        parameters: dict,
        status: ActionStatusEnum,
        result: Optional[dict] = None,
        error: Optional[str] = None,
        is_confirmed: bool = False,
    ) -> None:
        """Persist action audit trail to SQLite."""
        action_id = f"act_{secrets.token_hex(8)}"
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO action_audit_log 
                (id, action_type, parameters_json, status, result_json, error_details, requires_confirmation, is_confirmed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    action_id,
                    action_type,
                    json.dumps(parameters),
                    status.value,
                    json.dumps(result) if result else None,
                    error,
                    0,
                    1 if is_confirmed else 0,
                    now,
                ),
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Audit log error: {e}")
        finally:
            conn.close()
