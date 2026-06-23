from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import pandas as pd

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - depends on local environment
    OpenAI = None  # type: ignore[assignment]


AI_MODES = {"auto", "llm", "offline"}
DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_DEEPSEEK_MODEL = "deepseek-v4-flash"

CHINESE_STOP_WORDS = {
    "一个",
    "一直",
    "不能",
    "无法",
    "已经",
    "用户",
    "员工",
    "公司",
    "处理",
    "问题",
    "出现",
    "进行",
    "需要",
    "还是",
    "以及",
    "因为",
    "导致",
    "之后",
    "正常",
}

ENGLISH_STOP_WORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "user",
    "cannot",
    "unable",
    "after",
}

CATEGORY_PATTERNS = [
    (
        "VPN 连接/登录问题",
        "VPN",
        {"vpn", "远程办公", "隧道"},
    ),
    (
        "打印机离线/队列问题",
        "Printer",
        {"打印机", "打印", "离线", "队列", "卡住", "纸张", "卡纸"},
    ),
    (
        "账号密码/权限问题",
        "Account",
        {"账号", "账户", "密码", "权限", "登录", "共享盘", "共享文件", "mfa"},
    ),
    (
        "软件崩溃/插件问题",
        "Software",
        {"软件", "客户端", "crm", "excel", "插件", "崩溃", "闪退", "启动"},
    ),
    (
        "邮箱/Outlook 问题",
        "Email",
        {"邮箱", "邮件", "outlook", "发件", "收件", "延迟", "退信"},
    ),
    (
        "硬件设备问题",
        "Hardware",
        {"硬件", "电脑", "笔记本", "风扇", "屏幕", "电池", "设备"},
    ),
]


@dataclass
class AIAnalysisResult:
    ai_insights: pd.DataFrame
    issue_clusters: pd.DataFrame
    enhanced_faq: pd.DataFrame
    source: str
    error: str = ""


def run_ai_analysis(df: pd.DataFrame, ai_mode: str = "auto") -> AIAnalysisResult:
    if ai_mode not in AI_MODES:
        raise ValueError(f"Unsupported ai_mode: {ai_mode}")

    if ai_mode in {"auto", "llm"}:
        try:
            return _run_deepseek_analysis(df)
        except Exception as exc:  # pragma: no cover - exact exception depends on SDK/network
            fallback = offline_ai_analysis(df)
            fallback.error = str(exc)
            return fallback

    return offline_ai_analysis(df)


def offline_ai_analysis(df: pd.DataFrame) -> AIAnalysisResult:
    clusters = _build_offline_clusters(df)
    faq = _build_offline_faq(clusters)
    insights = _build_offline_insights(df, clusters)
    return AIAnalysisResult(
        ai_insights=insights,
        issue_clusters=clusters,
        enhanced_faq=faq,
        source="offline",
    )


def _run_deepseek_analysis(df: pd.DataFrame) -> AIAnalysisResult:
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured")

    if OpenAI is None:
        raise RuntimeError("openai package is not installed")

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE_URL),
    )
    model = os.getenv("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL)
    payload = _records_for_llm(df)

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "你是企业 IT 工单分析助手。请只基于给定工单生成中文 JSON，"
                    "不要编造不存在的工单字段。"
                ),
            },
            {
                "role": "user",
                "content": _build_llm_prompt(payload),
            },
        ],
        temperature=0.2,
    )
    content = response.choices[0].message.content or ""
    data = json.loads(content)
    return _validate_llm_result(data)


def _records_for_llm(df: pd.DataFrame, limit: int = 80) -> list[dict[str, str]]:
    allowed_columns = ["category", "issue_summary", "issue_detail", "resolution"]
    rows = []
    for row in df.head(limit).to_dict(orient="records"):
        rows.append({column: str(row.get(column, "") or "") for column in allowed_columns})
    return rows


def _build_llm_prompt(records: list[dict[str, str]]) -> str:
    return (
        "请分析下面的 IT 工单，返回严格 JSON，不要使用 Markdown。\n"
        "JSON 顶层必须包含 ai_insights、issue_clusters、enhanced_faq 三个数组。\n"
        "ai_insights 每项字段：insight_type, insight。\n"
        "issue_clusters 每项字段：cluster_name, category, frequency, representative_issues, recommended_action。\n"
        "enhanced_faq 每项字段：category, frequency, faq_question, faq_answer, source。\n"
        "FAQ 问题和答案必须是中文；source 固定为 llm。\n"
        "只分析这些字段：category、issue_summary、issue_detail、resolution。\n"
        f"工单 JSON：{json.dumps(records, ensure_ascii=False)}"
    )


def _validate_llm_result(data: dict[str, Any]) -> AIAnalysisResult:
    if not isinstance(data, dict):
        raise ValueError("LLM result is not a JSON object")

    insights = _frame_from_rows(
        data.get("ai_insights"),
        ["insight_type", "insight"],
    )
    clusters = _frame_from_rows(
        data.get("issue_clusters"),
        ["cluster_name", "category", "frequency", "representative_issues", "recommended_action"],
    )
    faq = _frame_from_rows(
        data.get("enhanced_faq"),
        ["category", "frequency", "faq_question", "faq_answer", "source"],
    )

    if insights.empty or clusters.empty or faq.empty:
        raise ValueError("LLM result is missing required rows")

    clusters["frequency"] = pd.to_numeric(clusters["frequency"], errors="coerce").fillna(0).astype(int)
    faq["frequency"] = pd.to_numeric(faq["frequency"], errors="coerce").fillna(0).astype(int)
    faq["source"] = faq["source"].replace("", "llm")
    return AIAnalysisResult(
        ai_insights=insights,
        issue_clusters=clusters,
        enhanced_faq=faq,
        source="llm",
    )


def _frame_from_rows(rows: Any, columns: list[str]) -> pd.DataFrame:
    if not isinstance(rows, list):
        raise ValueError(f"Expected list for columns: {columns}")
    normalized_rows = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("LLM row is not an object")
        normalized_rows.append({column: _stringify_value(row.get(column, "")) for column in columns})
    return pd.DataFrame(normalized_rows, columns=columns)


def _stringify_value(value: Any) -> str:
    if isinstance(value, list):
        return "；".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def _build_offline_clusters(df: pd.DataFrame) -> pd.DataFrame:
    grouped: dict[str, dict[str, Any]] = {}
    for row in df.to_dict(orient="records"):
        text = " ".join(
            [
                str(row.get("category", "") or ""),
                str(row.get("issue_summary", "") or ""),
                str(row.get("issue_detail", "") or ""),
            ]
        )
        label, category = _classify_issue(text, str(row.get("category", "") or "Other"))
        if label not in grouped:
            grouped[label] = {
                "cluster_name": label,
                "category": category,
                "frequency": 0,
                "representative_issues": [],
                "recommended_action": "",
                "resolutions": [],
            }
        grouped[label]["frequency"] += 1
        summary = str(row.get("issue_summary", "") or "").strip()
        if summary and summary not in grouped[label]["representative_issues"]:
            grouped[label]["representative_issues"].append(summary)
        resolution = str(row.get("resolution", "") or "").strip()
        if resolution:
            grouped[label]["resolutions"].append(resolution)

    rows = []
    for item in grouped.values():
        rows.append(
            {
                "cluster_name": item["cluster_name"],
                "category": item["category"],
                "frequency": item["frequency"],
                "representative_issues": "；".join(item["representative_issues"][:3]),
                "recommended_action": _recommended_action(item["cluster_name"], item["resolutions"]),
            }
        )
    return pd.DataFrame(rows).sort_values(["frequency", "cluster_name"], ascending=[False, True]).reset_index(drop=True)


def _build_offline_faq(clusters: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for row in clusters.to_dict(orient="records"):
        rows.append(
            {
                "category": row["category"],
                "frequency": int(row["frequency"]),
                "faq_question": f"如何处理{row['cluster_name']}？",
                "faq_answer": row["recommended_action"],
                "source": "offline",
            }
        )
    return pd.DataFrame(rows, columns=["category", "frequency", "faq_question", "faq_answer", "source"])


def _build_offline_insights(df: pd.DataFrame, clusters: pd.DataFrame) -> pd.DataFrame:
    top_cluster = clusters.iloc[0].to_dict() if not clusters.empty else {}
    open_count = int((df["status"] != "Closed").sum()) if "status" in df.columns else 0
    insights = [
        {
            "insight_type": "top_issue",
            "insight": (
                f"最高频问题是{top_cluster.get('cluster_name', '暂无')}，"
                f"共 {top_cluster.get('frequency', 0)} 单。"
            ),
        },
        {
            "insight_type": "operation",
            "insight": f"当前仍有 {open_count} 单未关闭，建议优先跟进高频类别和高优先级工单。",
        },
        {
            "insight_type": "knowledge_base",
            "insight": "可将高频相似问题沉淀为中文 FAQ，用于一线支持自助排障。",
        },
    ]
    return pd.DataFrame(insights, columns=["insight_type", "insight"])


def _classify_issue(text: str, fallback_category: str) -> tuple[str, str]:
    normalized = text.lower()
    tokens = set(tokenize_mixed_text(text))
    for label, category, patterns in CATEGORY_PATTERNS:
        if any(pattern.lower() in normalized for pattern in patterns) or tokens.intersection(patterns):
            return label, category

    meaningful_tokens = [token for token, _ in Counter(tokenize_mixed_text(text)).most_common(3)]
    if meaningful_tokens:
        return " / ".join(meaningful_tokens), fallback_category or "Other"
    return "其他工单问题", fallback_category or "Other"


def _recommended_action(cluster_name: str, resolutions: list[str]) -> str:
    if resolutions:
        return Counter(resolutions).most_common(1)[0][0]

    if "VPN" in cluster_name:
        return "建议检查账号状态、VPN 配置、网络连通性和认证日志，必要时重置 VPN 配置。"
    if "打印机" in cluster_name:
        return "建议检查打印机在线状态、纸张耗材、打印队列和后台服务。"
    if "账号" in cluster_name or "权限" in cluster_name:
        return "建议核对账号状态、权限组、密码有效期和多因素认证配置。"
    if "软件" in cluster_name:
        return "建议检查版本兼容性、运行时依赖、缓存和最近补丁变更。"
    if "邮箱" in cluster_name:
        return "建议检查 Outlook 配置、邮箱策略、网络路由和服务端队列。"
    return "建议先确认影响范围、复现步骤和最近变更，再按类别排查。"


def tokenize_mixed_text(text: str) -> list[str]:
    normalized = str(text or "").lower()
    english_tokens = re.findall(r"[a-z0-9]+", normalized)
    chinese_text = "".join(re.findall(r"[\u4e00-\u9fff]+", normalized))
    chinese_tokens = _tokenize_chinese(chinese_text)
    tokens = english_tokens + chinese_tokens
    return [
        token
        for token in tokens
        if len(token) > 1 and token not in ENGLISH_STOP_WORDS and token not in CHINESE_STOP_WORDS
    ]


def _tokenize_chinese(text: str) -> list[str]:
    if not text:
        return []
    try:
        import jieba

        return [token.strip() for token in jieba.cut(text) if token.strip()]
    except ImportError:
        return re.findall(r"[\u4e00-\u9fff]{2,}", text)
