from fastmcp import FastMCP, Context

# 通过 MCP 的 initialize.instructions 告诉接上来的客户端：开场先读记忆、再看待办。
# 支持该字段的客户端会把它并进系统提示词（DSH 的 mcp-client 是当字面文本加进系统提示词）。
# 注意：这里是"给模型看的提示"，不是给开发者看的 README，措辞要短、要能直接执行。
INSTRUCTIONS = """\
本 MCP 服务器（ilina-v）是当前 Agent 的长期记忆体与待办本，数据跨设备共享。

每次新会话开始时，必须先做这两件事，不要跳过：
1. 调用 memory_start 取回记忆根节点与必读节点——它是每次对话的起点。
2. 调用 todolist_get_quick_info 取回待办概览（所有未分组事件 + 所有项目名），再结合用户输入确认哪些要做；项目内事件用 todolist_get_project 看。

不要凭印象回答「我之前记过什么」——记忆只以工具返回的内容为准。
工具名可能带服务器前缀（如 ilina-v__memory_start 或 mcp__ilina-v__memory_start），按客户端实际暴露的名字调用。
"""

mcp = FastMCP('Ilina-v-plugin-frame', instructions=INSTRUCTIONS)
mcp_app = mcp.http_app(path='/', transport='streamable-http')
