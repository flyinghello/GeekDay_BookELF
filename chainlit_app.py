"""
学习 Agent - Chainlit 交互界面
"""

import chainlit as cl
from agent import get_agent

# ============================================================================
# 会话开始时初始化
# ============================================================================

@cl.on_chat_start
async def start():
    """对话开始时加载 Agent"""
    agent = get_agent()
    cl.user_session.set("agent", agent)

    # 发送欢迎消息
    await cl.Message(content="""
# 🎓 欢迎使用学习 Agent！

我可以帮你：
- 📚 **查询知识** - 询问数学、算法等概念
- 📋 **制定计划** - 拆分学习目标为可执行任务
- ✅ **管理任务** - 在 Habitica 中创建和完成任务

## 示例提问：
- "什么是群？"
- "帮我制定学习特征值的计划"
- "查看我的待办任务"
- "我完成了线性代数复习"

## 开始你的学习之旅吧！
""").send()

    # 显示知识图谱统计
    try:
        from knowledge_base import get_index
        index = get_index()
        await cl.Message(content="📚 知识图谱已连接，可以开始查询了！").send()
    except Exception as e:
        await cl.Message(content=f"⚠️ 知识图谱连接失败: {e}").send()


# ============================================================================
# 处理用户消息
# ============================================================================

@cl.on_message
async def main(message: cl.Message):
    """处理用户消息"""
    user_input = message.content

    # 获取 Agent
    agent = cl.user_session.get("agent")

    # 控制台输出用户问题
    print(f"\n{'='*60}")
    print(f"👤 用户: {user_input}")
    print(f"{'='*60}\n")

    # 创建一个空消息，用于流式输出
    msg = cl.Message(content="")
    await msg.send()

    try:
        from llama_index.core.agent.workflow import AgentStream, ToolCall, ToolCallResult, AgentOutput

        # 使用流式输出
        full_response = ""

        # 调用 Agent，不 await，获取 handler
        handler = agent.run(
            user_msg=user_input,
            max_iterations=30,
            early_stopping_method="generate"
        )

        # 流式处理事件
        async for event in handler.stream_events():
            if isinstance(event, AgentStream):
                # 流式内容输出到控制台（不加额外格式）
                print(event.delta, end="", flush=True)

            elif isinstance(event, ToolCall):
                # 工具调用信息输出到控制台
                print(f"\n🔧 调用工具: {event.tool_name}")

            elif isinstance(event, ToolCallResult):
                # 工具调用结果输出到控制台
                result = str(event)
                if len(result) > 200:
                    result = result[:200] + "..."
                print(f"✅ 工具返回: {result}\n")

            elif isinstance(event, AgentOutput):
                # 最终回复 - 提取 Answer 部分显示给用户
                full_output = str(event.response)

                # ReActAgent 输出格式: "Thought: ... \n Answer: ..."
                # 只提取 Answer: 之后的内容
                if "Answer:" in full_output:
                    # 找到 "Answer:" 之后的内容
                    answer_part = full_output.split("Answer:")[-1].strip()
                    final_answer = answer_part
                else:
                    # 如果没有 "Answer:"，尝试其他分隔符
                    if "\n\n" in full_output:
                        # 通常是最后一行是答案
                        final_answer = full_output.split("\n\n")[-1].strip()
                    else:
                        final_answer = full_output

                msg.content = final_answer
                await msg.update()
                full_response = final_answer
                # Agent 回复完成后，输出换行
                print()  # 换行

        # 分隔线（不重复显示 Agent 内容）
        print(f"{'='*60}\n")

    except Exception as e:
        error_msg = f"❌ 处理出错: {e}"
        print(f"\n❌ 错误: {e}\n")
        await cl.Message(content=error_msg).send()


# ============================================================================
# 用户设置
# ============================================================================

@cl.on_settings_update
async def setup_agent(settings):
    """当用户更新设置时重新初始化"""
    # 这里可以添加动态配置逻辑
    pass


# ============================================================================
# 启动信息
# ============================================================================

if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════╗
║           🎓 学习 Agent - Chainlit 界面                  ║
║                                                            ║
║  启动命令:                                                 ║
║    chainlit run chainlit_app.py -w                        ║
║                                                            ║
║  访问地址:                                                 ║
║    http://localhost:8000                                  ║
║                                                            ║
╚══════════════════════════════════════════════════════════╝
""")
