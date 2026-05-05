# AI CLI Framework Issue Tracker

| # | 问题 | 状态 | 备注 |
|---|------|------|------|
| 1 | 底部固定输入框（输入区域不应被输出覆盖） | ✅ 已解决 | 引入 Textual TUI，`dock: bottom` 固定底部 |
| 2 | 用户消息右对齐显示（`你：XXX`） | ✅ 已解决 | 用 `self.console.width` 动态计算空格偏移 |
| 3 | 启动后光标自动聚焦底部输入框 | ✅ 已解决 | `on_mount` 中调用 `self.input_bar.focus()` |
| 4 | 右侧用户消息位置不对（换行到左边） | ✅ 已解决 | 改用 `self.console.width` 替代 `self.size.width` |
| 5 | `/agent on` 程序崩溃退出 | ✅ 已解决 | `build_context` 中工具函数未正确映射，新增 `tool_functions` 字典 |
| 6 | 对话区域未自适应终端宽度 | ✅ 已解决 | 移除 `ChatLog.min_width=80` |
| 7 | 对话区域左右间距太贴边 | ✅ 已解决 | `_write_user` 右侧留 4 字符间距，`_write` 左侧加 2 字符缩进 |
| 8 | TUI 窗口四周有白边，未撑满终端 | ⏸️ 延后 | CSS + DEFAULT_CSS + 运行时 inline styles 三层覆盖均无效，疑似 Textual 框架或终端模拟器底层原因，暂搁置 |
| 9 | 助手（Assistant）会话宽度太窄，未自适应终端宽度 | ✅ 已解决 | RichLog 设 `min_width=1`，流式输出加 `soft_wrap=True` 避免每批 token 换行 |
| 10 | Header 右上角黑色实心圈（key bindings 指示器） | ✅ 已解决 | 
| 11 | 输入框上方和右侧间距过大 | ✅ 已解决 | `#input-container` padding 从 `1 2` 改为 `0 2`，min-height 从 3 改为 2，Input height 设为 1，`#chat-log` 加 padding `0 2` |
| 12 | Agent mode 状态提示行占用对话空间 | ✅ 已解决 | Header 下方新增 Agent 栏（黑底橙字，居左），固定显示状态及切换提示 |
| 13 | Agent 工具调用历史不持久化 | ✅ 已解决 | **修复**: Agent 新增 `last_messages` 属性保存完整消息历史（含 tool_calls/tool_call_id）。cli.py 和 tui.py 的 `_save_conversation` 方法现在遍历 `agent.last_messages` 保存所有 tool 交互消息。Session.add_message 通过 **kwargs 传递 tool_calls/tool_call_id |
| 14 | TUI 默认模式下 Agent 工具调用无过程反馈 | ✅ 已解决 | **修复**: Agent 新增 `show_tool_calls` 参数（默认 True），独立于 `verbose` 控制工具调用状态 token 产出。TUI 流式输出改为每 20 字符批量写入 ChatLog，工具调用信息实时可见 |
| 15 | `cli.py` 与 `tui.py` 的 API key 获取逻辑不一致 | ✅ 已解决 | **修复**: `cli.py/main` 新增 `os.environ.get("OPENAI_API_KEY", "")` 兜底逻辑，与 `tui.py/build_context` 行为一致 |
| 16 | Config 单例模式导致无法重新加载配置 | ✅ 已解决 | **修复**: Config 新增 `reload(config_path=None)` 方法，支持重新从文件加载配置，可选替换配置路径 |
| 17 | `_tool_functions` 不在 AppContext dataclass 字段中 | ✅ 已解决 | **修复**: AppContext dataclass 新增 `_tool_functions: dict = field(default_factory=dict)` 声明字段 |
| 18 | `file_read` offset 实现对大文件低效 | ✅ 已解决 | **修复**: 用 `itertools.islice` 替代逐行 `readline()` 循环，O(1) skip 替代 O(n) skip |
| 19 | `#input-container` CSS height 与已解决问题 #11 矛盾 | ✅ 已解决 | **核实**: 当前 `tui.tcss` 中 `#input-container` 已为 `height: auto`，问题实际已在早期解决 |
| 20 | 缺少任何单元测试 | ✅ 已解决 | **修复**: 新增 `tests/` 目录，pytest 配置，5 个测试模块共 40+ 测试用例覆盖 config、agent、session、shortcuts、tools 核心模块。`pyproject.toml` 添加 `[tool.pytest.ini_options]` 配置 |
| 21 | `Agent.__init__` 参数 `tool_registry` 名实不符 | ✅ 已解决 | **修复**: `cli.py` 和 `tui.py` 现在通过 `Agent(tool_registry=...)` 正确传入预构建的 ToolRegistry；`agent.tools is not None` 检查替代 `or ToolRegistry()` 确保空 Registry 也能正确传递 |
| 22 | `display.py` 中 `display_streaming` 不会刷新 | ✅ 已解决 | **修复**: `display_streaming` 新增 `console.file.flush()` 调用，确保流式输出实时刷新 |
| 23 | 欢迎横幅 box-drawing 边框右边不对齐 | ✅ 已解决 | RichLog 中 ║═╗ 等字符渲染宽度不稳定，去掉边框改为纯文字，最后整个横幅删除，底部改为版本栏 `AI CLI Framework v1.0` |
| 24 | 会话区无法直接鼠标选文字（需按 Shift） | ⏸️ 延后 | Textual 框架层面限制：应用模式下鼠标事件全被 Textual 拦截，仅 Shift+拖动 进入选取模式。`can_focus=False` 无效 |
| 25 | `ctrl+shift+c` 复制功能 Footer 点击崩溃 | ✅ 已解决 | 直接移除该功能 |
| 26 | 命令面板中新增 Help 入口 | ✅ 已解决 | `HelpProvider` 通过 `COMMANDS` 注册，`ctrl+p` 面板中显示 "Help — show all commands"，点击把 `/agent` 等全部命令解释写到对话区 |
| 27 | 去掉 Footer 导致 palette 消失 | ✅ 已解决 | Footer 是 palette 的载体不能去掉，改为底部 `#bottom-bar` 容器同时容纳版本栏和 Footer |
| 28 | 输入 `/` 无法弹出命令补全列表 | ✅ 已解决 | `CommandAutocomplete` 使用 `styles.display` 控制显示/隐藏，重写 `render()` 方法避免布局循环崩溃 |
| 29 | 命令补全列表回车直接执行而非填入输入框 | ✅ 已解决 | `CommandInput._on_key` 中将 `enter` 键加入 `ac_nav_keys`，与 Tab 行为一致（选中到输入框） |
| 30 | 异常日志未记录到文件 | ✅ 已解决 | 新增 `utils/logger.py` 模块，日志写入 `~/.ai_cli_logs/ai_cli.log`，添加 `sys.excepthook` 全局异常捕获 |
| 31 | 助手回复宽度不足 | ✅ 已解决 | `#chat-log` padding 从 `0 2` 改为 `0 4`，增加内容区域宽度 |
| 32 | 对话区域布局 | ✅ 已解决 | 用户消息和 AI 回复统一居左输出，宽度满屏 |
| 33 | AI 回复宽度只有一半 | ✅ 已解决 | 流式输出时每 10 个 token 调用一次 `write` 导致回复被拆成多行短行，改为累积所有 token 后一次性写入 |
| 34 | 用户输入和 AI 回复视觉区分 | ✅ 已解决 | 用户输入用 `grey11` 深灰背景，AI 回复用 `grey19` 浅灰背景，加 emoji 区分 |
| 35 | `cli.py` 与 `tui.py` 的 `setup_tools` 函数完全重复 | ✅ 已解决 | **附带修复**: 提取公共逻辑到 `tools/loader.py` 的 `load_builtin_tools()`，消除代码重复 |

## 图例

- ✅ 已解决
- 🔴 高优先级（功能缺陷 / 数据丢失）
- 🟡 中优先级（不一致 / 设计隐患）
- 🔵 低优先级（优化 / 代码质量）
- 🔍 排查中
- ⚠️ 未解决
- ⏸️ 延后
