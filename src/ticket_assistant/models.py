from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TicketRecord:
    ticket_id: str
    created_at: str
    category: str
    priority: str
    channel: str
    status: str
    employee: str
    issue_summary: str
    issue_detail: str
    resolution: str
    resolved_at: str

