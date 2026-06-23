from __future__ import annotations

from typing import Iterable

import pandas as pd

from .models import TicketRecord


REQUIRED_COLUMNS = [
    "ticket_id",
    "created_at",
    "category",
    "priority",
    "channel",
    "status",
    "employee",
    "issue_summary",
    "issue_detail",
    "resolution",
    "resolved_at",
]

FIELD_ALIASES = {
    "ticket_id": ["ticket_id", "工单编号", "工单号", "工单id", "编号", "单号"],
    "created_at": ["created_at", "创建时间", "提交时间", "发起时间", "提交日期时间", "创建日期"],
    "category": ["category", "问题分类", "分类", "类型", "问题类型", "邮箱问题类型"],
    "priority": ["priority", "优先级", "紧急程度", "严重程度", "重要程度"],
    "channel": ["channel", "提交渠道", "来源渠道", "渠道", "来源", "提交方式"],
    "status": ["status", "处理状态", "当前状态", "状态", "工单状态"],
    "employee": ["employee", "员工姓名", "员工", "申请人", "提交人", "用户", "联系人"],
    "issue_summary": ["issue_summary", "问题摘要", "问题描述", "问题标题", "故障摘要", "标题"],
    "issue_detail": ["issue_detail", "问题详情", "故障详细说明", "详细说明", "详情", "故障描述"],
    "resolution": ["resolution", "处理结果", "解决方案", "解决办法", "处理方案", "回复内容"],
    "resolved_at": ["resolved_at", "解决时间", "关闭时间", "完成时间", "处理完成时间"],
}

PRIORITY_ALIASES = {
    "high": "High",
    "高": "High",
    "高级": "High",
    "紧急": "High",
    "高优先级": "High",
    "medium": "Medium",
    "中": "Medium",
    "中等": "Medium",
    "普通": "Medium",
    "一般": "Medium",
    "中优先级": "Medium",
    "low": "Low",
    "低": "Low",
    "低级": "Low",
    "低优先级": "Low",
}

STATUS_ALIASES = {
    "closed": "Closed",
    "已关闭": "Closed",
    "关闭": "Closed",
    "已解决": "Closed",
    "已完成": "Closed",
    "完成": "Closed",
    "open": "Open",
    "处理中": "Open",
    "进行中": "Open",
    "待处理": "Open",
    "未关闭": "Open",
    "新建": "Open",
    "打开": "Open",
}


def load_tickets(file_path: str) -> pd.DataFrame:
    suffix = file_path.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        df = pd.read_csv(file_path)
    elif suffix in {"xlsx", "xls"}:
        df = pd.read_excel(file_path)
    else:
        raise ValueError(f"Unsupported file type: {file_path}")
    return clean_tickets(df)


def clean_tickets(df: pd.DataFrame) -> pd.DataFrame:
    df = normalize_ticket_columns(df)
    missing_columns = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

    cleaned = df.copy()
    for column in REQUIRED_COLUMNS:
        cleaned[column] = cleaned[column].fillna("").astype(str).str.strip()

    cleaned["created_at"] = pd.to_datetime(cleaned["created_at"], errors="coerce")
    cleaned["resolved_at"] = pd.to_datetime(cleaned["resolved_at"], errors="coerce")
    cleaned = cleaned.dropna(subset=["created_at"])
    cleaned = cleaned.drop_duplicates(subset=["ticket_id"]).reset_index(drop=True)

    normalized_categories = {
        "network": "Network",
        "printer": "Printer",
        "account": "Account",
        "software": "Software",
        "hardware": "Hardware",
        "email": "Email",
        "vpn": "VPN",
    }
    cleaned["category"] = (
        cleaned["category"]
        .str.lower()
        .map(normalized_categories)
        .fillna(cleaned["category"].replace("", "Other"))
    )

    cleaned["priority"] = cleaned["priority"].map(_normalize_priority)
    cleaned["status"] = cleaned["status"].map(_normalize_status)
    cleaned["channel"] = cleaned["channel"].str.title().replace("", "Portal")

    cleaned["resolution_hours"] = (
        cleaned["resolved_at"] - cleaned["created_at"]
    ).dt.total_seconds() / 3600
    cleaned["resolution_hours"] = cleaned["resolution_hours"].fillna(0).round(2)
    cleaned["created_date"] = cleaned["created_at"].dt.date.astype(str)
    cleaned["created_month"] = cleaned["created_at"].dt.to_period("M").astype(str)

    return cleaned


def normalize_ticket_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = infer_column_mapping(df.columns)
    return df.rename(columns=rename_map)


def infer_column_mapping(columns: Iterable[str]) -> dict[str, str]:
    normalized_columns = {column: _normalize_column_name(column) for column in columns}
    mapped_targets: set[str] = set()
    rename_map: dict[str, str] = {}

    for target in REQUIRED_COLUMNS:
        for column, normalized in normalized_columns.items():
            if target in mapped_targets:
                break
            if normalized == _normalize_column_name(target):
                rename_map[column] = target
                mapped_targets.add(target)

    for target, aliases in FIELD_ALIASES.items():
        if target in mapped_targets:
            continue
        normalized_aliases = [_normalize_column_name(alias) for alias in aliases]
        for column, normalized in normalized_columns.items():
            if column in rename_map:
                continue
            if normalized in normalized_aliases:
                rename_map[column] = target
                mapped_targets.add(target)
                break

    for target, aliases in FIELD_ALIASES.items():
        if target in mapped_targets:
            continue
        normalized_aliases = [_normalize_column_name(alias) for alias in aliases]
        for column, normalized in normalized_columns.items():
            if column in rename_map:
                continue
            if any(alias and (alias in normalized or normalized in alias) for alias in normalized_aliases):
                rename_map[column] = target
                mapped_targets.add(target)
                break

    return rename_map


def _normalize_column_name(column: str) -> str:
    return "".join(str(column).strip().lower().replace("_", "").replace("-", "").split())


def _normalize_priority(value: str) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        return "Medium"
    return PRIORITY_ALIASES.get(normalized.lower(), PRIORITY_ALIASES.get(normalized, normalized.title()))


def _normalize_status(value: str) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        return "Open"
    return STATUS_ALIASES.get(normalized.lower(), STATUS_ALIASES.get(normalized, normalized.title()))


def dataframe_to_records(df: pd.DataFrame) -> Iterable[TicketRecord]:
    for row in df.to_dict(orient="records"):
        yield TicketRecord(
            ticket_id=row["ticket_id"],
            created_at=row["created_at"].isoformat(),
            category=row["category"],
            priority=row["priority"],
            channel=row["channel"],
            status=row["status"],
            employee=row["employee"],
            issue_summary=row["issue_summary"],
            issue_detail=row["issue_detail"],
            resolution=row["resolution"],
            resolved_at=row["resolved_at"].isoformat() if pd.notna(row["resolved_at"]) else "",
        )
