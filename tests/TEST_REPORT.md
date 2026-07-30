# LLM_Simple v3.0 — 测试报告

> 测试日期: 2026-07-30  
> 测试范围: L0 单元测试 + L1 集成测试  
> 测试框架: 自研 pytest-free runner (`tests/run_tests.py`)

---

## 一、测试概览

| 指标 | 数值 |
|------|------|
| 测试模块 | 9 |
| 测试总数 | **135** |
| 通过 | **135** (100%) |
| 失败 | 0 |
| 执行耗时 | 6.4s |

```
  test_config               14 ✅
  test_context_manager      13 ✅
  test_tool_manager         16 ✅
  test_marketplace          15 ✅
  test_tool_registry        12 ✅
  test_tool_chain_tracker   13 ✅
  test_api_client           22 ✅
  test_history_manager      20 ✅
  test_integration          10 ✅
─────────────────────────────────
  TOTAL                    135 ✅
```

---

## 二、逐模块测试详情

### 2.1 API 配置 (`test_config.py`) — 14 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestConfig | test_default_api_key_is_empty | internal-proxy mode 下默认 key 为 EMPTY |
| | test_default_model_is_deepseek_v4 | 默认模型为 DeepSeek V4 系列 |
| | test_default_temperature | 默认温度 = 0.3 |
| | test_default_timeout | 默认超时 = 180s |
| | test_internal_mode_is_default | 默认运行模式为 internal-proxy mode |
| | test_endpoint_profiles_exist | 4 个预设端点均存在 |
| | test_internal_endpoint_no_key | internal proxy endpoint key=EMPTY，使用 internal proxy URL |
| | test_deepseek_endpoint_url | DeepSeek 公网端点 URL 正确 |
| | test_openai_endpoint_url | OpenAI 端点 URL 正确 |
| | test_get_model_config_known | 已知模型返回完整配置 |
| | test_get_model_config_unknown_fallback | 未知模型返回 fallback 结构 |
| | test_internal_network_mode | is_internal_mode() = True |
| TestConfigEnvOverride | test_env_api_key_override | 环境变量覆盖 API Key |
| | test_env_base_url_override | 环境变量覆盖 Base URL |

### 2.2 上下文压缩 (`test_context_manager.py`) — 13 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestTokenEstimation | test_empty_messages | 空消息 → 0 tokens |
| | test_single_message | 单条消息 token 估算 > 0 |
| | test_system_and_user | 多条消息累计估算 |
| | test_rough_estimate_helper | 辅助函数：空字符串=0，长文本>短文本 |
| TestMicroCompact | test_short_content_not_compacted | 短内容不被截断 |
| | test_long_read_output_truncated | read_file 输出: 保留行号+截断标记 |
| | test_long_directory_output_truncated | list_directory 输出: 头尾保留 |
| | test_error_aware_truncation_keeps_errors | run_python 错误输出: 错误行保留 |
| | test_generic_truncation | 超长通用输出: 前后各半 |
| TestShouldCompact | test_below_threshold_no_compact | 低于阈值不触发压缩 |
| | test_above_threshold_should_compact | 超出阈值触发压缩 |
| TestSlidingWindow | test_keeps_system_prompt | system prompt 在压缩后保留 |
| | test_recent_messages_kept | 最近消息在压缩后保留 |

### 2.3 工具管理 (`test_tool_manager.py`) — 16 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestToolValidator | test_valid_tool_passes | 合法工具通过 AST 校验 |
| | test_eval_rejected | `eval()` 被拒绝 |
| | test_exec_rejected | `exec()` 被拒绝 |
| | test_compile_rejected | `compile()` 被拒绝 |
| | test_os_import_rejected | `import os` 被拒绝 |
| | test_subprocess_rejected | `subprocess.run()` 被拒绝 |
| | test_syntax_error_rejected | 语法错误被拒绝 |
| | test_allowed_imports_pass | json/csv/re/pathlib 等合法导入通过 |
| TestToolManager | test_create_valid_tool | 创建合法工具成功 |
| | test_create_tool_with_forbidden_code | 含危险代码的工具创建失败 |
| | test_scan_user_tools | 扫描用户工具目录 |
| | test_load_tool | 加载工具并执行 |
| | test_load_nonexistent_tool | 加载不存在的工具返回 None |
| | test_pending_confirmation | 待确认→确认状态流转 |
| | test_tool_limit | 达到 30 上限后创建失败 |
| | test_unregister | 取消注册用户工具 |

### 2.4 工具市场 (`test_marketplace.py`) — 15 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestMarketplace | test_list_categories | 至少 3 个分类 |
| | test_list_all_tools | 至少 5 个预置工具 |
| | test_list_by_category | 按分类过滤正确 |
| | test_search_by_name | csv → csv_reader |
| | test_search_by_description | image → image_downloader |
| | test_search_no_match | 无匹配返回空 |
| | test_get_tool_detail | 获取工具详情含分类信息 |
| | test_get_tool_detail_nonexistent | 不存在工具返回 None |
| | test_get_tool_code | 获取工具源码含 TOOL_DEFINITION |
| | test_get_tool_code_nonexistent | 不存在源码返回 None |
| TestMarketplaceInstall | test_install_tool | 安装到用户目录成功 |
| | test_install_already_exists | 重复安装返回冲突提示 |
| | test_install_nonexistent_tool | 安装不存在工具失败 |
| | test_get_agent_tool_definitions | 提供 browse + install 工具定义 |
| TestToolEntry | test_default_values | ToolEntry 默认值正确 |

### 2.5 工具注册 (`test_tool_registry.py`) — 12 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestBuiltinTools | test_builtin_tools_exist | 9 个内置工具全部存在 |
| | test_get_all_tools_includes_builtin | get_all_tools 包含内置工具 |
| | test_list_tool_names | 工具名列表包含内置工具 |
| | test_execute_unknown_tool | 执行未知工具返回 Error |
| | test_workspace_injection | workspace 路径正确注入工具描述 |
| TestDynamicRegistration | test_register_new_tool | 注册新工具成功 |
| | test_execute_registered_tool | 注册后立即执行成功 |
| | test_register_duplicate_fails | 同名注册被拒绝 |
| | test_unregister_tool | 取消注册后不再可执行 |
| | test_cannot_unregister_builtin | 内置工具不可卸载 |
| | test_user_tool_overrides_builtin_execution | 用户工具优先执行 |
| | test_get_all_tools_includes_user_tools | get_all_tools 包含用户工具 |

### 2.6 工具链跟踪 (`test_tool_chain_tracker.py`) — 13 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestToolChainTracker | test_create_chain | 创建链返回 chain_1 |
| | test_create_chain_with_planned_steps | 预规划步骤正确创建 |
| | test_start_step | 步骤状态→RUNNING，参数保留 |
| | test_complete_step | 步骤状态→DONE，摘要截断 |
| | test_complete_step_error | 步骤状态→ERROR，错误信息保留 |
| | test_skip_step | 步骤状态→SKIPPED |
| | test_progress_calculation | 进度: 3/4=75%→4/4=100% |
| | test_get_active_chains | 活跃链正确筛选 |
| | test_summary | 执行前后摘要文本正确 |
| | test_clear | 清空后无链 |
| | test_auto_track | 自动创建链并累积步骤 |
| | test_on_tool_done | 执行结束→状态 DONE |
| | test_on_tool_done_error | 错误结果→状态 ERROR |

### 2.7 API 客户端 (`test_api_client.py`) — 22 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestClientInit | test_default_init | 默认参数正确 |
| | test_custom_init | 自定义参数覆盖 |
| | test_endpoint_url_concat | URL 拼接 /chat/completions |
| | test_endpoint_url_already_has_v1 | /v1 末尾正确处理 |
| | test_build_headers | Authorization + Content-Type |
| TestPayloadBuilding | test_basic_payload | 基本请求体结构 |
| | test_payload_with_tools | tools + tool_choice 注入 |
| | test_payload_streaming | stream=True |
| | test_payload_with_reasoning_effort | reasoning_effort 注入 |
| TestResponseParsing | test_parse_simple_response | content + usage 解析 |
| | test_parse_response_with_tool_calls | tool_calls 数组解析 |
| | test_parse_response_with_reasoning | reasoning_content 提取 |
| | test_parse_invalid_tool_args | 非法 JSON → 空 dict fallback |
| | test_parse_empty_content | content 为空 → "" |
| TestRetryLogic | test_4xx_not_retried | 400 不重试 (1 次调用) |
| | test_5xx_is_retried | 503 重试 3 次 |
| TestSSEParsing | test_stream_yields_content | 流式 content 逐块 yield |
| | test_stream_yields_reasoning | reasoning 以 [REASONING] 前缀 yield |
| | test_stream_handles_empty_lines | 空行和 SSE 注释跳过 |
| | test_stream_handles_json_error | 无效 JSON 行跳过 |
| TestSessionManagement | test_lazy_session_creation | session 延迟创建 |
| | test_close_cleans_up | close() 清理 session |

### 2.8 历史管理器 (`test_history_manager.py`) — 20 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestSanitize | test_simple_name | My Project → my_project |
| | test_special_chars | 特殊字符替换为下划线 |
| | test_multiple_spaces | 重复分隔符合并 |
| | test_empty_name | 全特殊字符 → untitled |
| TestHistoryManager | test_creates_index_on_init | _index 内存初始化 + 首次保存持久化 |
| | test_create_session | 创建会话文件夹 |
| | test_list_sessions | 列出所有会话 |
| | test_switch_session | 会话切换成功 |
| | test_switch_nonexistent_session | 不存在会话切换返回 False |
| | test_rename_session | 重命名会话 |
| | test_delete_session | 删除会话 |
| | test_add_and_save_chat | 添加记录→保存→文件存在 |
| | test_load_chat | 加载聊天记录 |
| | test_chat_list_empty_for_new_session | 新会话聊天列表为空 |
| TestContextSnapshot | test_save_and_load_snapshot | 快照保存→加载完整字段 |
| | test_load_nonexistent_snapshot | 加载不存在快照返回 None |
| | test_build_resume_prompt | 快照→接续 prompt 含所有关键信息 |
| | test_build_resume_prompt_no_snapshot | 无快照→空字符串 |
| TestLegacyCompatibility | test_refresh_file_list | 旧格式文件可发现 |
| | test_load_legacy_history | 旧格式文件可加载 |

### 2.9 集成测试 (`test_integration.py`) — 10 tests

| 测试类 | 测试方法 | 说明 |
|--------|----------|------|
| TestToolCreationAndRegistration | test_full_tool_lifecycle | 创建→校验→加载→注册→执行→卸载 全流程 |
| | test_forbidden_tool_rejected | `import os` 工具在创建时被拒绝 |
| TestMarketplaceToRegistry | test_browse_install_use | 浏览→安装→加载→注册→解析CSV 全流程 |
| TestHistoryContextIntegration | test_save_load_with_compaction | 会话保存→加载→压缩 联动 |
| TestSystemPromptGeneration | test_enhanced_prompt_structure | System Prompt 含全部 7 个核心段 |
| | test_intent_classification | 5 种意图正确分类(中英文) |
| | test_resume_context_builder | 快照→接续上下文生成 |
| | test_resume_context_empty | 空快照→空字符串 |
| TestConfigClientIntegration | test_client_uses_config_defaults | Client 使用 Config 默认值 |
| | test_client_can_override_config | Client 可覆盖 Config 参数 |

---

## 三、未覆盖项目 (L2/L3)

### L2: 端到端测试 (需要 API 访问)

| 测试场景 | 预期验证 | 状态 |
|----------|----------|------|
| E2E-1 简单对话 | 同步 chat → 正确返回内容 | ⏳ 需 API |
| E2E-2 工具调用 | read_file → write_file → check_syntax | ⏳ 需 API |
| E2E-3 多轮工具循环 | read → edit → run → fix | ⏳ 需 API |
| E2E-4 工具市场交互 | browse → install → 工具可用 | ⏳ 需 API |
| E2E-5 流式响应 | chat_stream → 逐块 yield | ⏳ 需 API |

### L3: GUI 冒烟测试 (需要图形环境)

| 测试项 | 验证点 |
|--------|--------|
| 三栏布局 | SessionWidget + ChatView + ToolChainWidget 正常渲染 |
| 会话 CRUD | 创建/切换/重命名/删除 会话 |
| 消息流程 | 输入→Send→流式显示→完成 |
| 工具链侧边栏 | 工具执行时侧边栏实时更新 |
| Skill 调用 | /skill-name 正常触发 |
| 配置切换 | internal-proxy/external 模式切换保存 |

---

## 四、运行指令

```bash
# 全部单元 + 集成测试
cd LLM_Simple
python3 tests/run_tests.py

# 详细输出
python3 tests/run_tests.py -v

# 仅单元测试
python3 tests/run_tests.py --level unit

# 仅集成测试
python3 tests/run_tests.py --level integration

# 单个测试文件
python3 tests/run_tests.py --file test_api_client

# 端到端测试 (需要 API)
python3 tests/run_tests.py --level e2e
```

---

## 五、已知局限

| 项目 | 说明 |
|------|------|
| PyQt5 GUI | 无法在无图形环境的 CI 中测试，需手动验证 |
| 真实 HTTP | API Client 重试/流式测试使用 mock，真实网络行为需 E2E 验证 |
| API Key | 测试中不涉及真实 API 调用 (key=EMPTY)，internal proxy 可用性需单独确认 |
| 日志噪声 | 测试 setup 中清理用户工具时 `unregister_tool` 对内置工具输出 warning，属预期行为 |
