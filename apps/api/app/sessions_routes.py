"""Tenant-isolated persistent chat and War Room session APIs."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_writer
from app.db import get_db

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.get("")
def list_sessions(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    chats = (
        db.execute(
            text("""SELECT s.id,s.title,s.model,s.mode,s.created_at,s.updated_at,
        (SELECT count(*) FROM chat_messages m WHERE m.session_id=s.id) AS message_count
        FROM chat_sessions s WHERE s.tenant_id=:tenant AND s.user_id=:user"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    runs = (
        db.execute(
            text("""SELECT id,task AS title,model,status,created_at,updated_at,
        'war_room' AS mode FROM nexus_agent_runs
        WHERE tenant_id=:tenant AND user_id=:user"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    items = [{**dict(row), "id": str(row["id"]), "kind": "chat"} for row in chats]
    items.extend({**dict(row), "id": str(row["id"]), "kind": "war_room"} for row in runs)
    return sorted(items, key=lambda item: item["updated_at"], reverse=True)[:100]


@router.get("/{session_id}")
def get_session(
    session_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    row = (
        db.execute(
            text("""SELECT id,title,model,mode,created_at,updated_at
        FROM chat_sessions WHERE id=:id AND tenant_id=:tenant AND user_id=:user"""),
            {"id": session_id, "tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is not None:
        messages = (
            db.execute(
                text("""SELECT id,role,content,images,model,created_at FROM chat_messages
            WHERE session_id=:id AND tenant_id=:tenant AND user_id=:user ORDER BY created_at"""),
                {"id": session_id, "tenant": access.tenant_id, "user": access.user_id},
            )
            .mappings()
            .all()
        )
        return {
            "id": str(row["id"]),
            "kind": "chat",
            **{k: v for k, v in dict(row).items() if k != "id"},
            "messages": [{**dict(m), "id": str(m["id"])} for m in messages],
        }
    run = (
        db.execute(
            text("""SELECT id,task,model,status,phases,final_output,revision_count,created_at,updated_at
        FROM nexus_agent_runs WHERE id=:id AND tenant_id=:tenant AND user_id=:user"""),
            {"id": session_id, "tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return {**dict(run), "id": str(run["id"]), "kind": "war_room"}


@router.delete("/{session_id}", status_code=204)
def delete_session(
    session_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    require_writer(access)
    deleted = db.execute(
        text("""DELETE FROM chat_sessions WHERE id=:id AND tenant_id=:tenant
        AND user_id=:user RETURNING id"""),
        {"id": session_id, "tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if deleted is None:
        deleted = db.execute(
            text("""DELETE FROM nexus_agent_runs WHERE id=:id AND tenant_id=:tenant
            AND user_id=:user RETURNING id"""),
            {"id": session_id, "tenant": access.tenant_id, "user": access.user_id},
        ).scalar_one_or_none()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Session not found")
    db.commit()
