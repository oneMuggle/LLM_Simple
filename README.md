# LLM_Simple — PyQt5 AI Agent 工具包

[![CI](https://github.com/oneMuggle/LLM_Simple/actions/workflows/ci.yml/badge.svg)](https://github.com/oneMuggle/LLM_Simple/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/oneMuggle/LLM_Simple)](https://github.com/oneMuggle/LLM_Simple/releases)

> **公开版说明**：本仓库是 LLM_Simple v3.0 的公开版本。原始项目中的内部网络端点和私有模型名已替换为占位符，请按"快速开始"配置你自己的 API endpoint 和 model。

基于 `LLM_long_text_NetV2.1` 演进而来，v3.0 升级为完整的 **PyQt5 桌面 AI Agent**，
支持工具调用、会话管理、工具市场、工具链可视化和多 Provider 切换。

## 核心特性

| 模块 | 说明 |
|------|------|
| **PyQt5 GUI** | 会话列表、对话显示、工具链侧边栏、确认弹窗 |
| **多 Provider** | DeepSeek / OpenAI / 自定义 endpoint，支持内网免 Key 模式 |
| **原生 requests** | 替换 openai 库，手动 SSE 流式解析，零额外依赖 |
| **工具系统** | 内置文件/Shell/网络工具 + 用户自注册 + 安全校验 |
| **工具市场** | 预置模板库（csv_reader, json_formatter, git_helper 等），可克隆安装 |
| **Skills 系统** | YAML frontmatter + markdown，支持三级优先级加载 |
| **Agent 循环** | 意图判断 → 任务拆解 → 工具匹配 → 工具链执行 + 状态跟踪 |
| **上下文管理** | MicroCompact 压缩 + 滑动窗口，防 token 溢出 |
| **质量中间件** | Action Nudge / Circuit Breaker / Micro-compaction |
| **历史记录** | 会话文件夹管理，支持上下文快照与接续工作 |

## 目录结构

```
LLM_Simple/
├── main.py                       ← ★ PyQt5 主程序入口
├── api/                          ← 核心 API 模块
│   ├── client.py                 ← DeepSeekClient (requests 原生, SSE 流式)
│   ├── config.py                 ← 多 Provider 配置 (支持免 Key 模式)
│   ├── types.py                  ← ChatResponse / ToolCall 类型定义
│   └── middleware/               ← 质量中间件
│       ├── prompt.py             ← System Prompt 构建
│       ├── nudge.py              ← Action Nudge (防只读死循环)
│       ├── circuit.py            ← Circuit Breaker (防重复死循环)
│       └── compact.py            ← Micro-compaction (上下文压缩)
├── agent/                        ← Agent 循环引擎
│   ├── context_manager.py        ← 上下文管理 + 滑动窗口 + MicroCompact
│   └── tool_chain_tracker.py     ← 工具链状态跟踪 (ToolChain / ToolStep)
├── tools/                        ← 工具系统
│   ├── __init__.py               ← 统一导出 (get_all_tools / execute_tool)
│   ├── registry.py               ← 工具注册表 (内置 + 用户工具)
│   ├── manager.py                ← 工具生命周期管理 + 安全校验
│   ├── marketplace.py            ← 工具市场 (浏览/克隆/安装)
│   ├── file_tools.py             ← 文件操作工具
│   ├── shell_tools.py            ← Shell 命令工具
│   └── web_tools.py              ← 网络请求工具
├── marketplace/                  ← 预置工具模板库
│   ├── data_processing/          ← csv_reader / json_formatter
│   ├── dev_tools/                ← git_helper
│   ├── text_utils/               ← text_diff
│   └── web_utils/                ← image_downloader / url_shortener
├── gui/                          ← PyQt5 界面组件
│   ├── chat_display.py           ← 对话显示区域
│   ├── history_manager.py        ← 会话文件夹 + 上下文快照 + 压缩
│   ├── session_widget.py         ← 会话列表 UI
│   ├── tool_chain_widget.py      ← 工具链执行侧边栏
│   └── confirm_dialogs.py        ← 工具确认/修改弹窗
├── skills/                       ← Skills 系统
│   ├── loader.py                 ← 多源加载 (builtin / user / project)
│   ├── frontmatter.py            ← YAML frontmatter 解析
│   └── tool.py                   ← SkillTool 封装
├── prompts/                      ← System Prompt
│   └── system_prompt.py          ← 意图判断 + 任务拆解 + 工具匹配
├── history/                      ← 会话历史存储
├── examples/                     ← 使用示例 (6 个)
├── testAPI/                      ← API 测试脚本
├── tests/                        ← 单元测试 (10 个)
└── README.md
```

## 快速开始

### 环境要求

- Python 3.10+
- PyQt5

```bash
pip install pyqt5 requests pyyaml
```

### 启动 GUI

```bash
python main.py
```

首次运行会引导配置 API Key 和 Provider。支持以下模式：

- **DeepSeek**: 需要 API Key，默认 `https://api.deepseek.com`
- **OpenAI**: 需要 API Key，默认 `https://api.openai.com/v1`
- **自定义**: 任意 OpenAI 兼容 endpoint
- **内网免 Key**: 设为空 Key，直连内网服务

### API 配置

配置保存在项目根目录的 `config.json`：

```json
{
  "active_profile": "deepseek",
  "profiles": {
    "deepseek": {
      "name": "DeepSeek",
      "api_key": "sk-...",
      "base_url": "https://api.deepseek.com",
      "model": "deepseek-v4-flash"
    },
    "openai": {
      "name": "OpenAI",
      "api_key": "sk-...",
      "base_url": "https://api.openai.com/v1",
      "model": "gpt-4o"
    }
  }
}
```

### 作为库使用

```python
from api import DeepSeekClient
from api.middleware import build_tool_prompt, NudgeGuard, CircuitBreaker, MicroCompactor

client = DeepSeekClient()

# 简单对话
response = await client.chat([{"role": "user", "content": "Hello!"}])

# 带中间件的工具循环
response = await client.run_with_tools(
    messages, tools, handler,
    nudge=NudgeGuard(),
    breaker=CircuitBreaker(),
    compactor=MicroCompactor(),
)
```

## 功能详解

### Agent 工作流

```
用户输入 → System Prompt (意图判断)
         → 任务拆解 (子任务列表)
         → 工具匹配 (从 registry 匹配)
         → 工具链执行 (ToolChainTracker 跟踪)
         → 结果汇总 → 输出
```

每一步都有状态跟踪，工具链侧边栏实时显示执行进度。

### 工具系统

```python
from tools import get_all_tools, execute_tool, register_tool

# 获取所有可用工具
tools = get_all_tools(workspace=".")

# 执行工具
result = execute_tool("read_file", {"file_path": "README.md"})

# 注册自定义工具
register_tool(my_definition, my_executor)

# 卸载工具
unregister_tool("my_tool")
```

### Skills 系统

Skills 是带 YAML frontmatter 的可复用 prompt 模板，支持三级加载（优先级：后者覆盖前者）：

1. `skills/builtin/` — 应用内置
2. `skills/user/` — 用户级别
3. `.claude/skills/` — 项目级别

```python
from skills import SkillLoader

loader = SkillLoader()
loader.load_all()
prompt = loader.invoke("code-review", file="src/app.py")
```

## 运行测试

```bash
cd tests
python run_tests.py
```

## 版本演进

| 版本 | 说明 |
|------|------|
| v1.0 (LLM_long_text_NetV2.1) | 原始项目，PyQt5 GUI + openai 库 |
| v2.0 (LLM_Simple 初版) | 精简版，CLI only，纯 DeepSeek API |
| **v3.0 (当前)** | PyQt5 GUI 回归，requests 替代 openai，工具市场 + Skills + 工具链可视化 |
