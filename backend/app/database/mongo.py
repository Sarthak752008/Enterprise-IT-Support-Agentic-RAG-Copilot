"""Optional MongoDB adapter for mirroring audit events & reporting system status."""

from typing import Any

from app.core.config import get_settings


def get_mongo_status() -> dict[str, Any]:
    """Check optional MONGODB_URI configuration and connectivity cleanly."""
    settings = get_settings()
    if not settings.mongodb_uri.strip():
        return {"configured": False, "status": "not_configured", "database": settings.mongodb_db_name}
    try:
        from pymongo import MongoClient  # type: ignore[import-not-found]

        client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)
        client.admin.command("ping")
        client.close()
        return {"configured": True, "status": "connected", "database": settings.mongodb_db_name}
    except Exception as exc:
        return {
            "configured": True,
            "status": f"unreachable ({type(exc).__name__})",
            "database": settings.mongodb_db_name,
        }


def mirror_audit_event_to_mongo(event_payload: dict[str, Any]) -> None:
    """Best-effort mirror of audit events to MongoDB when MONGODB_URI is configured."""
    settings = get_settings()
    if not settings.mongodb_uri.strip():
        return
    try:
        from pymongo import MongoClient  # type: ignore[import-not-found]

        client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1000)
        db = client[settings.mongodb_db_name]
        db["audit_events"].insert_one(dict(event_payload))
        client.close()
    except Exception:
        return
