#!/usr/bin/env python3
"""
One-time migration: move old flat-file chat histories into the new
session-based folder system.

Old format:  history/chat_20260727_143753.json  (flat JSON array in root)
New format:  history/<session_name>/chat_*.json  (inside session folder)

Run once:
    python migrate_history.py

Safe to re-run — skips already-migrated files.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

# Project root
PROJECT_ROOT = Path(__file__).resolve().parent
HISTORY_ROOT = PROJECT_ROOT / "history"
BACKUP_DIR = HISTORY_ROOT / "_legacy_backup"


def first_user_message(messages: list[dict]) -> str:
    """Extract the first user message truncated to a reasonable session name."""
    for msg in messages:
        if msg.get("role") == "user":
            content = str(msg.get("content", "")).strip()
            # Remove Windows and Unix file paths
            import re
            content = re.sub(r'[A-Za-z]:[\\/][^\s]*', '', content)  # C:\..., E:\...
            content = re.sub(r'(?:^|\s)/[^\s]*/', ' ', content)     # /mnt/.../dir/
            content = re.sub(r'\s+', ' ', content).strip()
            # Take first meaningful line
            lines = [l for l in content.split('\n') if l.strip()]
            content = lines[0] if lines else content
            if len(content) > 60:
                content = content[:57] + "..."
            return content if content else "imported_chat"
    return "imported_chat"


def sanitize_name(name: str) -> str:
    """Sanitize for folder name (mirrors HistoryManager._sanitize_name)."""
    import re
    name = name.strip().lower()
    name = re.sub(r'[^\w\-]', '_', name)
    name = re.sub(r'_+', '_', name)
    return name.strip('_') or "untitled"


def migrate():
    """Main migration logic."""
    HISTORY_ROOT.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    # Find old flat-file chats (in root, not in subdirectories)
    old_files = sorted(
        [f for f in HISTORY_ROOT.glob("chat_*.json")
         if f.parent == HISTORY_ROOT],
        key=lambda p: p.stat().st_mtime,
    )

    if not old_files:
        print("No old-format chat files found in history/ root. Nothing to migrate.")
        return

    # Load index
    index_path = HISTORY_ROOT / "_index.json"
    index = {}
    if index_path.exists():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    sessions = index.setdefault("sessions", {})

    migrated = 0

    for old_file in old_files:
        filename = old_file.name
        print(f"\n📄 Processing: {filename}")

        # Read old chat
        try:
            messages = json.loads(old_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            print(f"   ⚠ Skipping: read error ({e})")
            continue

        if not isinstance(messages, list) or not messages:
            print(f"   ⚠ Skipping: empty or invalid format")
            continue

        # Derive session name from first user message
        first_msg = first_user_message(messages)
        session_key = sanitize_name(first_msg)

        # Avoid collision — append number if needed
        base_key = session_key
        counter = 2
        while session_key in sessions:
            session_key = f"{base_key}_{counter}"
            counter += 1

        # Create session folder
        session_dir = HISTORY_ROOT / session_key
        session_dir.mkdir(parents=True, exist_ok=True)

        # Write chat file into session folder
        new_chat_path = session_dir / filename
        new_chat_path.write_text(
            json.dumps(messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Derive timestamps from filename (format: chat_YYYYMMDD_HHMMSS.json)
        ts_str = filename.replace("chat_", "").replace(".json", "")
        try:
            dt = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
            created = dt.isoformat()
        except ValueError:
            created = datetime.now().isoformat()

        # Estimate tokens
        total_chars = sum(
            len(str(m.get("content", ""))) for m in messages
        )
        est_tokens = max(1, round(total_chars / 4.0))

        # Update index
        sessions[session_key] = {
            "name": session_key,
            "display_name": first_msg[:80],
            "created": created,
            "last_active": created,
            "workspace": str(PROJECT_ROOT),
            "message_count": len(messages),
            "estimated_tokens": est_tokens,
            "chat_files": [filename],
        }

        # Save session metadata
        meta = {
            "session_name": session_key,
            "created": created,
            "last_active": created,
            "workspace": str(PROJECT_ROOT),
            "description": f"Imported from legacy flat-file: {filename}",
            "tags": ["legacy", "imported"],
        }
        (session_dir / "session_meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Move old file to backup
        shutil.move(str(old_file), str(BACKUP_DIR / filename))
        print(f"   ✅ → session '{session_key}' ({len(messages)} msgs, ~{est_tokens} tokens)")

        migrated += 1

    # Set first migrated session as active if no active session
    if sessions and not index.get("active_session"):
        first_session = list(sessions.keys())[0]
        index["active_session"] = first_session
        index["active_chat"] = sessions[first_session].get("chat_files", [""])[0]

    # Save index
    index_path.write_text(
        json.dumps(index, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"\n{'='*50}")
    print(f"Migration complete! {migrated} files migrated → history/")
    print(f"Old files backed up to history/_legacy_backup/")
    print(f"Restart the GUI to see imported sessions in the sidebar.")


if __name__ == "__main__":
    migrate()
