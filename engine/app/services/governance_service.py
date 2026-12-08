"""Governança Operacional BPO: Trava de Fechamento Mensal (Close Month) & Trilha de Auditoria."""

from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, ClosedMonth


def record_audit_log(
    db: Session,
    workspace_id: str,
    actor_email: str,
    action: str,
    target_type: str = "",
    target_id: str = "",
    details: dict[str, Any] | None = None,
    client_id: str | None = None,
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        workspace_id=workspace_id,
        client_id=client_id,
        actor_email=actor_email or "sistema",
        action=action,
        target_type=target_type,
        target_id=target_id,
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry


def get_month_lock_record(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
) -> ClosedMonth | None:
    return db.scalar(
        select(ClosedMonth).where(
            ClosedMonth.workspace_id == workspace_id,
            ClosedMonth.client_id == client_id,
            ClosedMonth.competence_month == competence_month,
        )
    )


def is_month_locked(db: Session, workspace_id: str, client_id: str, competence_month: str) -> bool:
    rec = get_month_lock_record(db, workspace_id, client_id, competence_month)
    return bool(rec and rec.is_locked)


def assert_month_unlocked(db: Session, workspace_id: str, client_id: str, competence_month: str) -> None:
    if is_month_locked(db, workspace_id, client_id, competence_month):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A competência {competence_month} está FECHADA e protegida contra edições. Reabra o mês caso precise alterar.",
        )


def set_month_lock(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
    lock: bool,
    actor_email: str,
    notes: str = "",
) -> ClosedMonth:
    rec = get_month_lock_record(db, workspace_id, client_id, competence_month)
    if not rec:
        rec = ClosedMonth(
            workspace_id=workspace_id,
            client_id=client_id,
            competence_month=competence_month,
            is_locked=lock,
            closed_by_email=actor_email,
            notes=notes,
        )
        db.add(rec)
    else:
        rec.is_locked = lock
        rec.closed_by_email = actor_email
        rec.notes = notes
    record_audit_log(
        db=db,
        workspace_id=workspace_id,
        client_id=client_id,
        actor_email=actor_email,
        action="month_locked" if lock else "month_reopened",
        target_type="competence_month",
        target_id=competence_month,
        details={"notes": notes},
    )
    db.commit()
    db.refresh(rec)
    return rec
