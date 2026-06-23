# AI 智能工单分析助手

一个面向企业 IT 技术支持场景的工单分析工具。项目支持上传 CSV/Excel 工单数据，完成数据清洗、统计分析、FAQ 知识库生成和 Excel 报表导出，并提供命令行与 Streamlit 可视化工作台两种使用方式。

## 项目亮点

- 支持中英文工单样例，覆盖 VPN、账号、邮箱、打印机、软件、硬件等常见 IT 支持问题。
- 自动完成字段清洗、时间处理、类别标准化、去重和处理时长计算。
- 输出分类、优先级、趋势、高频关键词、相似问题和 FAQ 分析结果。
- 支持 `offline` 本地规则分析，也支持通过 DeepSeek API 增强洞察生成。
- 提供 Streamlit 工作台，可上传数据、查看结果、管理历史分析任务和配置 API 参数。
- API Key 只保存在当前会话中，不写入本地配置文件。

## 项目结构

```text
app.py                         # Streamlit 可视化工作台
main.py                        # 命令行入口
config/api_settings.json       # 非敏感 API 配置
data/                          # 示例工单数据
src/ticket_assistant/          # 核心业务代码
tests/                         # 自动化测试
```

运行后会生成本地结果文件，例如 `output/` 下的 Excel 报表、FAQ 文件和历史任务记录，以及 `db/` 下的 SQLite 数据库。这些运行产物已通过 `.gitignore` 排除，不建议提交到公开仓库。

## 快速开始

1. 创建并激活虚拟环境：

```bash
python -m venv .venv
.venv\Scripts\activate
```

2. 安装依赖：

```bash
pip install -r requirements.txt
```

3. 运行命令行分析：

```bash
python main.py --input data/tickets_chinese_sample.csv --ai-mode offline
```

4. 启动可视化工作台：

```bash
streamlit run app.py
```

## AI 分析模式

项目支持三种分析模式：

- `auto`：默认模式，有可用 DeepSeek 配置时调用大模型；无 Key 或调用失败时自动降级到本地规则分析。
- `llm`：优先调用 DeepSeek；大模型不可用时仍降级，保证主流程可运行。
- `offline`：只使用本地中文分词、相似问题归类和规则 FAQ，不调用外部 API。

如需启用 DeepSeek，可设置环境变量：

```bash
set DEEPSEEK_API_KEY=your_api_key
set DEEPSEEK_BASE_URL=https://api.deepseek.com
set DEEPSEEK_MODEL=deepseek-v4-flash
```

配置后运行：

```bash
python main.py --input data/tickets_chinese_sample.csv --ai-mode auto
```

## 输入字段

输入文件需要包含以下字段：

`ticket_id`, `created_at`, `category`, `priority`, `channel`, `status`, `employee`, `issue_summary`, `issue_detail`, `resolution`, `resolved_at`

中文字段别名也可在清洗流程中识别，详见测试用例。

## 输出结果

默认输出包括：

- `output/ticket_analysis_report.xlsx`：多 Sheet Excel 分析报表。
- `output/faq_knowledge_base.csv`：FAQ 知识库 CSV。
- `db/tickets.db`：本地 SQLite 演示数据库。
- `output/runs/`：Streamlit 工作台生成的历史任务记录。

## 隐私说明

调用 DeepSeek 时，只发送 `category`、`issue_summary`、`issue_detail`、`resolution` 等问题分析所需字段，不发送 `employee` 等身份字段。工作台中的 API Key 仅保存在 Streamlit 当前会话中，不会写入 `config/api_settings.json`。

## 测试

```bash
python -m unittest discover tests
```
