"""
ALOA V3 — Safe Non-Destructive Local-to-Supabase Data Migration Script

Migrates legacy user-namespaced local JSON/Markdown artifacts into Supabase
PostgreSQL using the owner's verified Supabase session token (enforcing RLS).
Never deletes local files and skips existing cloud records to prevent overwrites.

Usage:
  python scripts/migrate_local_data.py --email user@example.com --dry-run
  python scripts/migrate_local_data.py --email user@example.com --apply
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import uuid

import requests
from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.auth import (
    AuthenticatedUser,
    get_supabase_publishable_key,
    get_supabase_url,
    safe_user_namespace,
)
from backend.supabase_db import SupabaseDB, SupabaseDBError, normalize_resume_slug

load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
load_dotenv(os.path.join(PROJECT_ROOT, "frontend", ".env.local"), override=False)


def sign_in_with_password(supabase_url: str, publishable_key: str, email: str, password: str) -> AuthenticatedUser:
    resp = requests.post(
        f"{supabase_url}/auth/v1/token?grant_type=password",
        headers={"apikey": publishable_key, "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=15,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Supabase sign-in failed ({resp.status_code}): {resp.text}")
    payload = resp.json()
    user_obj = payload.get("user") or {}
    return AuthenticatedUser(
        user_id=str(user_obj["id"]),
        email=str(user_obj.get("email") or email),
        role=str(user_obj.get("role") or "authenticated"),
        access_token=str(payload["access_token"]),
    )


def migrate_user_data(user: AuthenticatedUser, apply: bool = False) -> dict:
    db = SupabaseDB()
    ns = safe_user_namespace(user.user_id)
    summary = {"notes": 0, "resumes": 0, "radar": 0, "skipped": 0}

    # 1. Migrate legacy YouTube Notes
    notes_dir = os.path.join(PROJECT_ROOT, "backend", "outputs", "youtube_notes", ns)
    hist_path = os.path.join(notes_dir, "history.json")
    if os.path.isfile(hist_path):
        with open(hist_path, "r", encoding="utf-8") as f:
            entries = json.load(f) or []
        existing_notes = db.list_youtube_notes(user, limit=50, offset=0) if apply else []
        existing_keys = {(n.get("video_id"), n.get("pdf_filename")) for n in existing_notes}

        for entry in entries:
            md_file = entry.get("md_file") or ""
            md_path = os.path.join(notes_dir, os.path.basename(md_file)) if md_file else ""
            md_text = ""
            if md_path and os.path.isfile(md_path):
                with open(md_path, "r", encoding="utf-8") as mf:
                    md_text = mf.read()
            url = str(entry.get("url") or "")
            vid_match = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{6,})", url)
            vid_id = vid_match.group(1) if vid_match else str(entry.get("id") or "legacy")
            pdf_name = str(entry.get("pdf_filename") or entry.get("pdf_file") or f"{vid_id}.pdf")
            if (vid_id, pdf_name) in existing_keys:
                summary["skipped"] += 1
                continue
            if apply and md_text:
                db.create_youtube_note(
                    user,
                    video_id=vid_id,
                    video_url=url or f"https://youtu.be/{vid_id}",
                    title=str(entry.get("title") or "Migrated Lecture Notes"),
                    notes_markdown=md_text,
                    preferences={"migrated": True},
                    word_count=int(entry.get("word_count") or len(md_text.split())),
                    pdf_filename=pdf_name,
                    note_id=str(uuid.uuid4()),
                )
            summary["notes"] += 1

    # 2. Migrate legacy Resume Engine JSON profiles
    resumes_dir = os.path.join(PROJECT_ROOT, "features", "feature_9", "profiles", ns)
    if os.path.isdir(resumes_dir):
        existing_resumes = db.list_resumes(user, limit=100, offset=0) if apply else []
        existing_slugs = {r.get("slug") for r in existing_resumes}
        for fname in sorted(os.listdir(resumes_dir)):
            if not fname.endswith(".json") or fname == "passwd.json":
                continue
            fpath = os.path.join(resumes_dir, fname)
            with open(fpath, "r", encoding="utf-8") as rf:
                prof = json.load(rf)
            slug, _ = normalize_resume_slug(prof, fname)
            if slug in existing_slugs:
                summary["skipped"] += 1
                continue
            if apply:
                db.upsert_resume(user, profile=prof, filename=fname)
            summary["resumes"] += 1

    # 3. Migrate legacy ALOA Radar watchlist (only when cloud row does not exist yet)
    wl_path = os.path.join(PROJECT_ROOT, "features", "feature_10", "cache", "users", ns, "watchlist.json")
    if os.path.isfile(wl_path):
        existing_pref = db.get_radar_preferences(user) if apply else None
        if existing_pref is not None:
            summary["skipped"] += 1
        else:
            with open(wl_path, "r", encoding="utf-8") as wf:
                wl = json.load(wf)
            if apply:
                db.upsert_radar_preferences(user, wl)
            summary["radar"] += 1

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely migrate local ALOA V3 user files to Supabase.")
    parser.add_argument("--email", required=True, help="Target ALOA V3 Supabase account email")
    parser.add_argument("--apply", action="store_true", help="Write records to Supabase (default: dry-run)")
    args = parser.parse_args()

    supabase_url = get_supabase_url()
    publishable_key = get_supabase_publishable_key()
    if not supabase_url or not publishable_key:
        print("Missing SUPABASE_URL or SUPABASE_PUBLISHABLE_KEY in environment.", file=sys.stderr)
        return 1

    password = getpass.getpass(f"Password for {args.email}: ")
    user = sign_in_with_password(supabase_url, publishable_key, args.email, password)
    try:
        result = migrate_user_data(user, apply=args.apply)
    except SupabaseDBError as err:
        print(f"Migration aborted due to database error: {err.detail}", file=sys.stderr)
        return 1

    mode = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{mode}] User {user.user_id}: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
