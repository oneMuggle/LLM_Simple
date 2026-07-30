# LLM_Simple v3.0 测试方案

## 测试架构

```
tests/
├── README.md                    ← 本文件：测试方案说明
├── run_tests.py                 ← 统一测试入口
├── test_api_client.py           ← API 客户端单元测试
├── test_config.py               ← 配置系统测试
├── test_context_manager.py      ← 上下文压缩测试
├── test_history_manager.py      ← 历史/会话管理测试
├── test_tool_manager.py         ← 工具管理+安全校验测试
├── test_marketplace.py          ← 工具市场测试
├── test_tool_registry.py        ← 工具注册/动态加载测试
├── test_tool_chain_tracker.py   ← 工具链跟踪测试
├── test_integration.py          ← 跨模块集成测试
└── test_e2e.py                  ← 端到端测试 (需要 API)
```

## 测试层级

### L0: 单元测试 (无外部依赖, < 1s)
每个改造模块的核心逻辑独立验证，使用 mock/fake 替代外部依赖：

| 测试文件 | 覆盖模块 | 关键用例 |
|----------|----------|----------|
| `test_config.py` | `api/config.py` | 默认配置、internal-proxy/external 模式、环境变量覆盖 |
| `test_context_manager.py` | `agent/context_manager.py` | Token估算、三种截断策略、滑动窗口 |
| `test_tool_manager.py` | `tools/manager.py` | AST安全校验、工具创建/加载、禁止函数拒绝 |
| `test_marketplace.py` | `tools/marketplace.py` | 浏览/搜索/安装、索引解析 |
| `test_tool_registry.py` | `tools/registry.py` | 动态注册/卸载、冲突检测、工具列表 |
| `test_tool_chain_tracker.py` | `agent/tool_chain_tracker.py` | 链创建、步骤追踪、进度计算 |

### L1: 集成测试 (含文件系统/HTTP mock, < 5s)
跨模块交互验证：

| 测试文件 | 覆盖流程 | 关键用例 |
|----------|----------|----------|
| `test_api_client.py` | `api/client.py` | 同步请求构建、SSE解析、响应解析、重试逻辑 |
| `test_history_manager.py` | `gui/history_manager.py` | 会话CRUD、快照保存/加载、接续prompt生成 |
| `test_integration.py` | 跨模块 | 工具创建→注册→执行流程、市场→安装→使用流程、历史→压缩→接续流程 |

### L2: 端到端测试 (需要 API, ~30-120s)
使用真实 API (internal-proxy 或 external) 验证完整 Agent 工作流：

| 测试 | 场景 | 验证项 |
|------|------|--------|
| E2E-1 | 简单对话 | 同步chat → 流式响应 → 正确返回 |
| E2E-2 | 带工具调用 | chat → read_file → write_file → check_syntax |
| E2E-3 | 多轮工具循环 | read → edit → run → fix → 完成 |
| E2E-4 | 工具市场交互 | browse → install → 工具可用 |

### L3: GUI 冒烟测试 (手动)
PyQt5 GUI 基本功能确认：
- 三栏布局正常渲染
- 会话创建/切换/删除
- 消息发送/显示
- 工具链侧边栏更新

## 运行方式

```bash
# 全部单元+集成测试 (不需要 API)
cd LLM_Simple
python tests/run_tests.py

# 仅单元测试
python tests/run_tests.py --level unit

# 仅集成测试
python tests/run_tests.py --level integration

# 单个测试文件
python tests/run_tests.py --file test_api_client

# 端到端测试 (需要 API)
python tests/run_tests.py --level e2e

# 详细输出
python tests/run_tests.py -v
```

## 通过标准

| 层级 | 通过标准 |
|------|----------|
| L0 单元测试 | 100% 通过 (零容忍) |
| L1 集成测试 | 100% 通过 |
| L2 E2E 测试 | ≥ 80% 通过 (允许 API 临时不可用) |
| L3 GUI 测试 | 手动确认无异常 |
