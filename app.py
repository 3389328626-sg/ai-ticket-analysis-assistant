from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from src.ticket_assistant.analysis import (
    build_summary,
    category_statistics,
    priority_statistics,
    top_issue_keywords,
    trend_statistics,
)
from src.ticket_assistant.api_settings import (
    ApiSettings,
    DEFAULT_API_SETTINGS,
    load_api_settings,
    save_api_settings,
    temporary_api_environment,
)
from src.ticket_assistant.config import BASE_DIR, OUTPUT_DIR
from src.ticket_assistant.pipeline import PipelineResult, run_pipeline
from src.ticket_assistant.run_history import (
    RunMetadata,
    create_run,
    list_runs,
    paths_for_run,
    read_metadata,
    save_uploaded_file,
    write_metadata,
)
from src.ticket_assistant.storage import TicketRepository


RUNS_ROOT = OUTPUT_DIR / "runs"
API_SETTINGS_PATH = BASE_DIR / "config" / "api_settings.json"
API_KEY_STATE = "deepseek_api_key"

COLUMN_LABELS = {
    "ticket_id": "工单号",
    "created_at": "创建时间",
    "category": "分类",
    "priority": "优先级",
    "channel": "渠道",
    "status": "状态",
    "employee": "员工",
    "issue_summary": "问题摘要",
    "issue_detail": "问题详情",
    "resolution": "解决方案",
    "resolved_at": "解决时间",
    "resolution_hours": "处理时长(小时)",
    "created_date": "创建日期",
    "created_month": "创建月份",
    "frequency": "频次",
    "faq_question": "FAQ 问题",
    "faq_answer": "FAQ 答案",
    "source": "来源",
    "cluster_name": "相似问题组",
    "representative_issues": "代表问题",
    "recommended_action": "建议处理方式",
    "insight_type": "洞察类型",
    "insight": "洞察内容",
}


def main() -> None:
    st.set_page_config(page_title="智能工单分析工作台", page_icon="chart", layout="wide")
    st.title("智能工单分析工作台")
    st.caption("上传工单文件，运行分析，查看结果，并保留每一次历史任务。")

    if API_KEY_STATE not in st.session_state:
        st.session_state[API_KEY_STATE] = ""
    if "selected_run_id" not in st.session_state:
        latest = first_successful_run()
        st.session_state.selected_run_id = latest.run_id if latest else ""

    tabs = st.tabs(["新建分析", "分析结果", "历史记录", "API 设置"])
    with tabs[0]:
        render_new_analysis()
    with tabs[1]:
        render_results()
    with tabs[2]:
        render_history()
    with tabs[3]:
        render_api_settings()


def render_new_analysis() -> None:
    st.subheader("新建分析")
    uploaded_file = st.file_uploader(
        "上传工单文件",
        type=["csv", "xlsx", "xls"],
        help="文件需要包含工单号、创建时间、分类、优先级等字段；中文表头会自动尝试映射。",
    )
    ai_mode = st.selectbox(
        "AI 分析模式",
        options=["offline", "auto", "llm"],
        index=0,
        format_func=lambda value: {
            "offline": "offline - 本地规则分析",
            "auto": "auto - 有 API Key 时调用 DeepSeek，否则本地分析",
            "llm": "llm - 优先调用 DeepSeek，失败后回退",
        }[value],
    )

    settings = load_api_settings(API_SETTINGS_PATH)
    if ai_mode in {"auto", "llm"} and not st.session_state.get(API_KEY_STATE, "").strip():
        st.warning("当前会话尚未填写 API Key，运行时会回退到本地分析。可在“API 设置”中填写。")

    run_clicked = st.button("开始分析", type="primary", disabled=uploaded_file is None)
    if not run_clicked:
        st.info("请选择 CSV 或 Excel 工单文件，然后点击开始分析。")
        return

    assert uploaded_file is not None
    run = create_run(RUNS_ROOT)
    input_path = save_uploaded_file(run.run_dir, uploaded_file.name, uploaded_file.getvalue())

    with st.spinner("正在清洗工单、生成统计结果和报告..."):
        try:
            with temporary_api_environment(
                api_key=st.session_state.get(API_KEY_STATE, ""),
                settings=settings,
            ):
                result = run_pipeline(
                    input_path=input_path,
                    db_path=run.db_path,
                    report_path=run.report_path,
                    faq_path=run.faq_path,
                    ai_mode=ai_mode,
                )
        except Exception as exc:
            metadata = RunMetadata(
                run_id=run.run_id,
                created_at=datetime.now().isoformat(timespec="seconds"),
                input_filename=uploaded_file.name,
                ai_mode=ai_mode,
                status="failed",
                ticket_count=0,
                ai_source="",
                ai_error="",
                error=str(exc),
            )
            write_metadata(run.metadata_path, metadata)
            st.error(f"分析失败：{exc}")
            st.warning("请检查文件格式、字段映射和必需字段后重新上传。")
            return

    metadata = metadata_from_result(run.run_id, uploaded_file.name, ai_mode, result)
    write_metadata(run.metadata_path, metadata)
    st.session_state.selected_run_id = run.run_id
    st.success("分析完成，已保存为新的历史任务。请打开“分析结果”查看图表和下载文件。")
    if result.ai_error:
        st.warning(f"AI 回退原因：{result.ai_error}")


def render_results() -> None:
    st.subheader("分析结果")
    metadata = selected_metadata()
    if metadata is None:
        st.info("还没有成功的分析任务。请先在“新建分析”上传工单并运行。")
        return
    if metadata.status != "success":
        st.error(f"该任务未成功：{metadata.error}")
        return

    run = paths_for_run(RUNS_ROOT / metadata.run_id)
    tickets = load_tickets_from_run(run.db_path)
    if tickets.empty:
        st.warning("这个任务没有可展示的工单数据。")
        return

    summary = build_summary(tickets)
    render_summary(summary, metadata)

    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.markdown("#### 分类分布")
        st.bar_chart(category_statistics(tickets), x="category", y="ticket_count")
        st.markdown("#### 月度趋势")
        trend = trend_statistics(tickets)
        if trend.empty:
            st.info("暂无趋势数据。")
        else:
            trend_pivot = trend.pivot_table(
                index="created_month",
                columns="category",
                values="ticket_count",
                fill_value=0,
                aggfunc="sum",
            )
            st.line_chart(trend_pivot)
    with chart_right:
        st.markdown("#### 优先级分布")
        st.bar_chart(priority_statistics(tickets), x="priority", y="ticket_count")
        st.markdown("#### 高频关键词")
        keywords = top_issue_keywords(tickets)
        if keywords.empty:
            st.info("暂无关键词数据。")
        else:
            st.bar_chart(keywords, x="keyword", y="count")

    st.divider()
    render_ticket_table(tickets)
    st.divider()
    render_faq(run.faq_path)
    st.divider()
    render_ai_outputs(run.report_path)
    st.divider()
    render_downloads(run.report_path, run.faq_path)


def render_history() -> None:
    st.subheader("历史记录")
    runs = list_runs(RUNS_ROOT)
    if not runs:
        st.info("暂无历史任务。")
        return

    history_df = pd.DataFrame([run.__dict__ for run in runs])
    st.dataframe(
        rename_columns(
            history_df[
                [
                    "run_id",
                    "created_at",
                    "input_filename",
                    "ai_mode",
                    "status",
                    "ticket_count",
                    "ai_source",
                    "error",
                ]
            ],
            {
                "run_id": "任务 ID",
                "created_at": "创建时间",
                "input_filename": "上传文件",
                "ai_mode": "AI 模式",
                "status": "状态",
                "ticket_count": "工单数",
                "ai_source": "AI 来源",
                "error": "错误信息",
            },
        ),
        use_container_width=True,
        hide_index=True,
    )

    selected = st.selectbox(
        "选择要打开的历史任务",
        options=[run.run_id for run in runs],
        format_func=lambda run_id: history_label(run_id, runs),
    )
    if st.button("打开所选任务"):
        st.session_state.selected_run_id = selected
        st.success("已选择该任务，请切换到“分析结果”查看。")


def render_api_settings() -> None:
    st.subheader("API 设置")
    settings = load_api_settings(API_SETTINGS_PATH)

    st.markdown("#### DeepSeek 配置")
    api_key = st.text_input(
        "DeepSeek API Key",
        value=st.session_state.get(API_KEY_STATE, ""),
        type="password",
        help="只保存在当前页面会话中，不会写入本地文件。",
    )
    base_url = st.text_input("Base URL", value=settings.base_url)
    model = st.text_input("Model", value=settings.model)

    button_left, button_right = st.columns([1, 1])
    if button_left.button("保存 Base URL 和 Model", type="primary"):
        cleaned_settings = ApiSettings(
            base_url=base_url.strip() or DEFAULT_API_SETTINGS.base_url,
            model=model.strip() or DEFAULT_API_SETTINGS.model,
        )
        try:
            save_api_settings(API_SETTINGS_PATH, cleaned_settings)
            st.success("配置已保存。API Key 未写入本地文件。")
        except OSError as exc:
            st.error(f"保存配置失败：{exc}")

    if button_right.button("清除当前会话 API Key"):
        st.session_state[API_KEY_STATE] = ""
        st.success("当前会话 API Key 已清除。")

    st.session_state[API_KEY_STATE] = api_key
    effective_settings = ApiSettings(
        base_url=base_url.strip() or DEFAULT_API_SETTINGS.base_url,
        model=model.strip() or DEFAULT_API_SETTINGS.model,
    )

    st.markdown("#### 当前状态")
    if st.session_state.get(API_KEY_STATE, "").strip():
        st.success("API Key 已在当前会话中配置。")
    else:
        st.warning("尚未填写 API Key，auto/llm 会回退到本地分析。")
    st.write(f"当前 Base URL：`{effective_settings.base_url}`")
    st.write(f"当前 Model：`{effective_settings.model}`")
    st.caption(f"非敏感配置保存位置：{API_SETTINGS_PATH}")

    st.markdown(
        """
#### 使用说明

- 如果只使用 `offline` 模式，不需要填写 API Key。
- 如果使用 `auto` 或 `llm`，请先填写 API Key。
- API Key 只存在当前浏览器会话，刷新或重启后可能需要重新输入。
- Base URL 和 Model 会保存到本地配置文件，方便下次继续使用。
- 上传文件支持常见中文表头，例如“工单编号”“创建时间”“问题描述”“解决办法”等。
"""
    )


def metadata_from_result(
    run_id: str,
    input_filename: str,
    ai_mode: str,
    result: PipelineResult,
) -> RunMetadata:
    return RunMetadata(
        run_id=run_id,
        created_at=datetime.now().isoformat(timespec="seconds"),
        input_filename=input_filename,
        ai_mode=ai_mode,
        status="success",
        ticket_count=int(result.summary.get("ticket_count", 0) or 0),
        ai_source=result.ai_source,
        ai_error=result.ai_error,
        error="",
    )


def first_successful_run() -> RunMetadata | None:
    for run in list_runs(RUNS_ROOT):
        if run.status == "success":
            return run
    return None


def selected_metadata() -> RunMetadata | None:
    selected_run_id = st.session_state.get("selected_run_id", "")
    if selected_run_id:
        metadata_path = RUNS_ROOT / selected_run_id / "run_metadata.json"
        if metadata_path.exists():
            return read_metadata(metadata_path)
    return first_successful_run()


def load_tickets_from_run(db_path: Path) -> pd.DataFrame:
    if not db_path.exists():
        return pd.DataFrame()
    return TicketRepository(db_path).fetch_all()


def render_summary(summary: dict[str, float | int | str], metadata: RunMetadata) -> None:
    st.caption(
        f"当前任务：{metadata.run_id} · 文件：{metadata.input_filename} · "
        f"AI 来源：{metadata.ai_source or '无'}"
    )
    if metadata.ai_error:
        st.warning(f"AI 回退原因：{metadata.ai_error}")

    columns = st.columns(5)
    metric_items = [
        ("总工单数", summary.get("ticket_count", 0)),
        ("分类数", summary.get("category_count", 0)),
        ("平均处理时长", f"{summary.get('avg_resolution_hours', 0)} 小时"),
        ("高优先级", summary.get("high_priority_count", 0)),
        ("最高频分类", summary.get("top_category", "N/A")),
    ]
    for column, (label, value) in zip(columns, metric_items):
        column.metric(label, value)


def render_ticket_table(tickets: pd.DataFrame) -> None:
    st.markdown("#### 工单明细")
    filter_columns = st.columns(4)
    category = filter_columns[0].multiselect("分类", sorted(tickets["category"].dropna().unique()))
    priority = filter_columns[1].multiselect("优先级", sorted(tickets["priority"].dropna().unique()))
    status = filter_columns[2].multiselect("状态", sorted(tickets["status"].dropna().unique()))
    channel = filter_columns[3].multiselect("渠道", sorted(tickets["channel"].dropna().unique()))
    keyword = st.text_input("搜索问题摘要、详情或解决方案", placeholder="输入中文或英文关键词")

    filtered = tickets.copy()
    if category:
        filtered = filtered[filtered["category"].isin(category)]
    if priority:
        filtered = filtered[filtered["priority"].isin(priority)]
    if status:
        filtered = filtered[filtered["status"].isin(status)]
    if channel:
        filtered = filtered[filtered["channel"].isin(channel)]
    if keyword:
        text = (
            filtered["issue_summary"].fillna("")
            + " "
            + filtered["issue_detail"].fillna("")
            + " "
            + filtered["resolution"].fillna("")
        )
        filtered = filtered[text.str.contains(keyword, case=False, regex=False)]

    display_columns = [
        "ticket_id",
        "created_at",
        "category",
        "priority",
        "status",
        "channel",
        "issue_summary",
        "resolution",
        "resolution_hours",
    ]
    st.dataframe(
        rename_columns(filtered[display_columns], COLUMN_LABELS),
        use_container_width=True,
        hide_index=True,
    )


def render_faq(faq_path: Path) -> None:
    st.markdown("#### FAQ 知识库")
    if not faq_path.exists():
        st.info("该任务没有生成 FAQ 文件。")
        return
    faq = pd.read_csv(faq_path)
    if faq.empty:
        st.info("FAQ 文件为空。")
        return
    category = st.multiselect("FAQ 分类", sorted(faq["category"].dropna().unique()), key="faq_category")
    source = st.multiselect("FAQ 来源", sorted(faq["source"].dropna().unique()), key="faq_source")
    filtered = faq.copy()
    if category:
        filtered = filtered[filtered["category"].isin(category)]
    if source:
        filtered = filtered[filtered["source"].isin(source)]
    st.dataframe(rename_columns(filtered, COLUMN_LABELS), use_container_width=True, hide_index=True)


def render_ai_outputs(report_path: Path) -> None:
    st.markdown("#### AI 洞察")
    if not report_path.exists():
        st.info("该任务没有生成 Excel 报告。")
        return

    insights = read_excel_sheet(report_path, "AI Insights")
    clusters = read_excel_sheet(report_path, "Similar Issues")
    if insights.empty and clusters.empty:
        st.info("报告中没有 AI 洞察或相似问题数据。")
        return
    if not insights.empty:
        st.markdown("##### 洞察摘要")
        st.dataframe(rename_columns(insights, COLUMN_LABELS), use_container_width=True, hide_index=True)
    if not clusters.empty:
        st.markdown("##### 相似问题")
        st.dataframe(rename_columns(clusters, COLUMN_LABELS), use_container_width=True, hide_index=True)


def render_downloads(report_path: Path, faq_path: Path) -> None:
    st.markdown("#### 下载结果")
    left, right = st.columns(2)
    if report_path.exists():
        left.download_button(
            "下载 Excel 分析报告",
            data=report_path.read_bytes(),
            file_name=report_path.name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        left.info("Excel 报告不存在。")
    if faq_path.exists():
        right.download_button(
            "下载 FAQ 知识库 CSV",
            data=faq_path.read_bytes(),
            file_name=faq_path.name,
            mime="text/csv",
        )
    else:
        right.info("FAQ 文件不存在。")


def read_excel_sheet(report_path: Path, sheet_name: str) -> pd.DataFrame:
    try:
        return pd.read_excel(report_path, sheet_name=sheet_name)
    except Exception:
        return pd.DataFrame()


def rename_columns(df: pd.DataFrame, labels: dict[str, str]) -> pd.DataFrame:
    return df.rename(columns={column: labels.get(column, column) for column in df.columns})


def history_label(run_id: str, runs: list[RunMetadata]) -> str:
    run = next((item for item in runs if item.run_id == run_id), None)
    if run is None:
        return run_id
    return f"{run.created_at} · {run.input_filename} · {run.status}"


if __name__ == "__main__":
    main()
