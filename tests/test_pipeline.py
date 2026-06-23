from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.ticket_assistant.ai_analysis import _records_for_llm
from src.ticket_assistant.data_processing import clean_tickets, load_tickets
from src.ticket_assistant.pipeline import run_pipeline


class PipelineTest(unittest.TestCase):
    def run_pipeline_in_temp(self, input_path: Path, ai_mode: str = "auto"):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        temp_path = Path(temp_dir.name)
        db_path = temp_path / "tickets.db"
        report_path = temp_path / "report.xlsx"
        faq_path = temp_path / "faq.csv"
        result = run_pipeline(input_path, db_path, report_path, faq_path, ai_mode=ai_mode)
        return result, report_path, faq_path

    def test_pipeline_generates_outputs(self) -> None:
        input_path = Path("data/tickets_sample.csv")
        result, report_path, faq_path = self.run_pipeline_in_temp(input_path, ai_mode="offline")

        self.assertEqual(result.summary["ticket_count"], 12)
        self.assertEqual(result.summary["top_category"], "Software")
        self.assertTrue(report_path.exists())
        self.assertTrue(faq_path.exists())

    def test_clean_tickets_accepts_chinese_column_aliases(self) -> None:
        df = clean_tickets(
            __import__("pandas").DataFrame(
                [
                    {
                        "工单编号": "CN-1",
                        "创建时间": "2026-06-01 09:00:00",
                        "问题分类": "邮箱",
                        "优先级": "高",
                        "提交渠道": "门户",
                        "处理状态": "已关闭",
                        "员工姓名": "张伟",
                        "问题描述": "邮箱无法收取邮件",
                        "问题详情": "Outlook 一直同步失败",
                        "处理结果": "重建 Outlook 配置文件后恢复",
                        "解决时间": "2026-06-01 10:00:00",
                    }
                ]
            )
        )

        self.assertEqual(df.iloc[0]["ticket_id"], "CN-1")
        self.assertEqual(df.iloc[0]["category"], "邮箱")
        self.assertEqual(df.iloc[0]["issue_summary"], "邮箱无法收取邮件")
        self.assertEqual(df.iloc[0]["resolution"], "重建 Outlook 配置文件后恢复")

    def test_clean_tickets_fuzzy_matches_nearby_chinese_column_names(self) -> None:
        df = clean_tickets(
            __import__("pandas").DataFrame(
                [
                    {
                        "工单号": "CN-2",
                        "提交日期时间": "2026-06-02 09:00:00",
                        "邮箱问题类型": "Email",
                        "紧急程度": "High",
                        "来源渠道": "电话",
                        "当前状态": "Closed",
                        "申请人": "李娜",
                        "故障摘要": "邮件发送失败",
                        "故障详细说明": "发送给外部客户时被退信",
                        "解决办法": "释放邮件网关拦截记录",
                        "关闭时间": "2026-06-02 10:30:00",
                    }
                ]
            )
        )

        self.assertEqual(df.iloc[0]["ticket_id"], "CN-2")
        self.assertEqual(df.iloc[0]["category"], "Email")
        self.assertEqual(df.iloc[0]["channel"], "电话")
        self.assertEqual(df.iloc[0]["issue_detail"], "发送给外部客户时被退信")

    def test_load_tickets_accepts_utf8_csv_with_chinese_headers(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        input_path = Path(temp_dir.name) / "中文表头工单.csv"
        __import__("pandas").DataFrame(
            [
                {
                    "工单编号": "CN-3",
                    "创建时间": "2026-06-03 09:00:00",
                    "问题分类": "邮箱",
                    "优先级": "高",
                    "提交渠道": "门户",
                    "处理状态": "已关闭",
                    "员工姓名": "王强",
                    "问题描述": "邮箱无法登录",
                    "问题详情": "网页邮箱提示认证失败",
                    "处理结果": "重置密码并重新登录",
                    "解决时间": "2026-06-03 09:45:00",
                }
            ]
        ).to_csv(input_path, index=False, encoding="utf-8-sig")

        df = load_tickets(str(input_path))

        self.assertEqual(df.iloc[0]["ticket_id"], "CN-3")
        self.assertEqual(df.iloc[0]["category"], "邮箱")
        self.assertEqual(df.iloc[0]["priority"], "High")
        self.assertEqual(df.iloc[0]["status"], "Closed")
        self.assertEqual(df.iloc[0]["issue_summary"], "邮箱无法登录")

    def test_chinese_offline_analysis_generates_keywords_clusters_and_faq(self) -> None:
        input_path = Path("data/tickets_chinese_sample.csv")
        with patch.dict(os.environ, {}, clear=True):
            result, report_path, faq_path = self.run_pipeline_in_temp(input_path)

        self.assertEqual(result.ai_source, "offline")
        self.assertTrue(report_path.exists())
        self.assertTrue(faq_path.exists())
        self.assertFalse(result.issue_clusters.empty)
        self.assertFalse(result.enhanced_faq.empty)
        self.assertTrue(
            result.issue_clusters["cluster_name"].str.contains("VPN", regex=False).any()
        )
        self.assertTrue(
            result.enhanced_faq["faq_question"].str.contains("如何处理", regex=False).any()
        )
        self.assertFalse(
            result.enhanced_faq["faq_question"].str.contains("How to handle", regex=False).any()
        )

    @patch("src.ticket_assistant.ai_analysis.OpenAI", create=True)
    def test_llm_result_is_used_when_deepseek_returns_valid_json(self, mock_openai: MagicMock) -> None:
        mock_client = mock_openai.return_value
        mock_response = MagicMock()
        mock_response.choices[0].message.content = """
        {
          "ai_insights": [
            {"insight_type": "top_issue", "insight": "VPN 问题最集中"}
          ],
          "issue_clusters": [
            {
              "cluster_name": "VPN 连接失败",
              "category": "VPN",
              "frequency": 3,
              "representative_issues": ["VPN 连不上", "VPN 登录失败"],
              "recommended_action": "重置 VPN 配置并检查认证日志"
            }
          ],
          "enhanced_faq": [
            {
              "category": "VPN",
              "frequency": 3,
              "faq_question": "如何处理 VPN 连接失败？",
              "faq_answer": "重置 VPN 配置并检查认证日志。",
              "source": "llm"
            }
          ]
        }
        """
        mock_client.chat.completions.create.return_value = mock_response

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"}):
            result, _, _ = self.run_pipeline_in_temp(
                Path("data/tickets_chinese_sample.csv"),
                ai_mode="llm",
            )

        self.assertEqual(result.ai_source, "llm")
        self.assertEqual(result.enhanced_faq.iloc[0]["source"], "llm")
        self.assertEqual(result.issue_clusters.iloc[0]["cluster_name"], "VPN 连接失败")

    @patch("src.ticket_assistant.ai_analysis.OpenAI", create=True)
    def test_llm_failure_falls_back_to_offline_analysis(self, mock_openai: MagicMock) -> None:
        mock_client = mock_openai.return_value
        mock_client.chat.completions.create.side_effect = RuntimeError("network failed")

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"}):
            result, _, _ = self.run_pipeline_in_temp(
                Path("data/tickets_chinese_sample.csv"),
                ai_mode="llm",
            )

        self.assertEqual(result.ai_source, "offline")
        self.assertIn("network failed", result.ai_error)
        self.assertFalse(result.enhanced_faq.empty)

    def test_llm_payload_excludes_employee_identity(self) -> None:
        result, _, _ = self.run_pipeline_in_temp(
            Path("data/tickets_chinese_sample.csv"),
            ai_mode="offline",
        )
        payload = _records_for_llm(result.cleaned_tickets)

        self.assertIn("issue_summary", payload[0])
        self.assertNotIn("employee", payload[0])


if __name__ == "__main__":
    unittest.main()
