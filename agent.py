"""
学习 Agent - 简化版
直接使用工具，无包装层
111
"""

from typing import Optional
from llama_index.core.tools import FunctionTool
from llama_index.core.agent.workflow import ReActAgent
from llama_index.llms.openai import OpenAI

# 导入配置和模块
from config import API_KEY, BASE_URL, LLM_MODEL, AGENT_SYSTEM_PROMPT
from knowledge_base import get_index, get_query_engine
from learning_planner import get_learning_planner
import habitica_tools


# ============================================================================
# 知识图谱工具
# ============================================================================

def query_knowledge_graph(question: str) -> str:
    """查询知识图谱"""
    query_engine = get_query_engine()  # 使用单例，只创建一次
    response = query_engine.query(question)
    return str(response)


def get_graph_statistics() -> str:
    """获取图谱统计"""
    try:
        index = get_index()
        store = index.property_graph_store

        # 尝试获取统计信息
        # 方法1: 直接访问 underlying graph
        if hasattr(store, 'graph'):
            graph = store.graph
            if hasattr(graph, 'nodes'):
                num_nodes = len(graph.nodes)
                num_edges = len(graph.edges) if hasattr(graph, 'edges') else 0
                return f"📊 知识图谱: {num_nodes} 个节点, {num_edges} 条关系"

        # 方法2: 从存储中获取
        if hasattr(store, '_graph'):
            graph = store._graph

            num_nodes = len(graph.nodes) if hasattr(graph, 'nodes') else 0
            num_edges = len(graph.edges) if hasattr(graph, 'edges') else 0
            return f"📊 知识图谱: {num_nodes} 个节点, {num_edges} 条关系"

        return "📊 知识图谱已连接，但无法获取详细统计信息"

    except Exception as e:
        return f"❌ 获取统计信息失败: {str(e)}"


def list_knowledge_topics(limit: int = 20) -> str:
    """
    列出知识图谱中的主要主题节点

    Args:
        limit: 最多返回多少个主题

    Returns:
        主要主题列表
    """
    try:
        import json
        from pathlib import Path
        from config import KG_STORAGE_DIR

        # 直接读取 property_graph_store.json
        kg_file = KG_STORAGE_DIR / "property_graph_store.json"
        if not kg_file.exists():
            return "❌ 知识图谱文件不存在"

        # 尝试多种编码方式
        data = None
        for encoding in ['utf-8', 'gbk', 'utf-16', 'latin-1']:
            try:
                with open(kg_file, 'r', encoding=encoding) as f:
                    data = json.load(f)
                break
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue

        if data is None:
            return "❌ 无法读取知识图谱文件（编码问题）"

        nodes = data.get("nodes", {})

        # 按连接数排序
        nodes_with_connections = []
        for node_id, node_info in nodes.items():
            if isinstance(node_info, dict):
                name = node_info.get('name', node_id)
                entity_type = node_info.get('entity_type', 'unknown')

                # 计算连接数（从 edges 中统计）
                connections = 0
                # 简单估算：检查节点有多少关系属性
                for key in node_info.keys():
                    if key not in ['name', 'entity_type', 'id']:
                        connections += 1

                nodes_with_connections.append((name, max(connections, 1), entity_type))

        # 按连接数排序
        nodes_with_connections.sort(key=lambda x: x[1], reverse=True)
        top_nodes = nodes_with_connections[:limit]

        if not top_nodes:
            return "📚 知识图谱中没有节点"

        # 格式化输出
        result = [f"📚 知识图谱中的主要主题（前 {len(top_nodes)} 个）：\n"]
        for i, (name, connections, entity_type) in enumerate(top_nodes, 1):
            type_emoji = {"concept": "💡", "theorem": "📐", "definition": "📖", "example": "📝", "unknown": "🔹"}.get(entity_type, "🔹")
            result.append(f"{i}. {type_emoji} **{name}** ({entity_type})")

        return "\n".join(result)

    except Exception as e:
        return f"❌ 获取主题列表失败: {str(e)}"


# ============================================================================
# 学习规划工具
# ============================================================================

def create_learning_plan(
    learning_goal: str,
    max_tasks: int = 10,
    create_habitica_tasks: bool = False
) -> str:
    """将学习目标拆分为可执行的任务列表"""
    planner = get_learning_planner()

    # 查询知识图谱获取背景（使用单例 query_engine）
    query_engine = get_query_engine()
    context = query_engine.query(f"与'{learning_goal}'相关的前置知识")

    # 生成任务列表
    tasks = planner.create_learning_plan(
        learning_goal=learning_goal,
        context=context,
        max_tasks=max_tasks
    )

    if not tasks:
        return "❌ 无法生成学习计划"

    # 格式化输出
    result = [f"📚 已为 '{learning_goal}' 生成 {len(tasks)} 个学习任务:\n"]

    for i, task in enumerate(tasks, 1):
        priority_emoji = {0.1: "🟢", 1: "🔵", 1.5: "🟡", 2: "🔴"}.get(task['priority'], "")
        result.append(f"{i}. {priority_emoji} {task['title']}")
        result.append(f"   {task['notes']}\n")

    # 创建 Habitica 任务
    if create_habitica_tasks:
        result.append("\n🎯 创建 Habitica 任务中...")
        for task in tasks:
            try:
                result.append(habitica_tools.create_task(
                    title=task['title'],
                    notes=task['notes'],
                    task_type=task['type'],
                    priority=task['priority'],
                    difficulty=task['difficulty']
                ))
            except Exception as e:
                result.append(f"❌ 创建失败: {e}")

    return "\n".join(result)


# ============================================================================
# Agent 创建
# ============================================================================

def create_learning_agent():
    """创建学习 Agent"""
    llm = OpenAI(
        model=LLM_MODEL,
        api_key=API_KEY,
        api_base=BASE_URL,
        temperature=0.1
    )

    # 直接使用 habitica_tools 中的函数作为工具
    tools = [
        # 知识图谱
        FunctionTool.from_defaults(fn=query_knowledge_graph),
        FunctionTool.from_defaults(fn=get_graph_statistics),
        FunctionTool.from_defaults(fn=list_knowledge_topics),

        # 学习规划
        FunctionTool.from_defaults(fn=create_learning_plan),

        # Habitica（直接使用原始函数）
        FunctionTool.from_defaults(fn=habitica_tools.create_task),
        FunctionTool.from_defaults(fn=habitica_tools.get_tasks),
        FunctionTool.from_defaults(fn=habitica_tools.get_user_info),
        FunctionTool.from_defaults(fn=habitica_tools.complete_task),
    ]

    agent = ReActAgent(
        name="learning_assistant",
        llm=llm,
        tools=tools,
        system_prompt=AGENT_SYSTEM_PROMPT,
        verbose=True,
        # 早期停止机制：如果工具调用太多，直接生成回复
        early_stopping_method="generate"
    )

    return agent


# ============================================================================
# 全局实例
# ============================================================================

_agent_instance = None

def get_agent():
    """获取 Agent 单例"""
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = create_learning_agent()
    return _agent_instance
