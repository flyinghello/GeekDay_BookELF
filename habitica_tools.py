"""
Habitica 工具 - 学习 Agent 专用版本
简化的任务管理功能
"""

import os
from typing import Optional
import httpx
from llama_index.core.tools import FunctionTool

# ============================================================================
# 配置
# ============================================================================

HABITICA_API_BASE = "https://habitica.com/api/v3"
HABITICA_USER_ID = os.getenv("HABITICA_USER_ID", "7e10a547-4645-45cc-8f82-12e3e90d7411")
HABITICA_API_TOKEN = os.getenv("HABITICA_API_TOKEN", "b2445e3a-f22a-45f8-987b-9d85c92b62a8")

HEADERS = {
    "x-api-user": HABITICA_USER_ID,
    "x-api-key": HABITICA_API_TOKEN,
    "x-client": f"{HABITICA_USER_ID}-learning-agent",
    "Content-Type": "application/json",
}


# ============================================================================
# 工具函数
# ============================================================================

def create_task(
    title: str,
    notes: str = "",
    task_type: str = "todo",
    priority: float = 1,
    difficulty: float = 1
) -> str:
    """
    创建 Habitica 学习任务

    Args:
        title: 任务标题
        notes: 任务说明
        task_type: 任务类型 (todo/daily/habit)
        priority: 优先级 (0.1=低, 1=中, 1.5=高, 2=紧急)
        difficulty: 难度 (0.1=简单, 1=中等, 1.5=困难, 2=极难)

    Returns:
        创建结果的确认消息
    """
    payload = {
        "type": task_type,
        "text": title,
        "notes": notes,
        "priority": priority,
        "difficulty": difficulty,
    }

    resp = httpx.post(f"{HABITICA_API_BASE}/tasks/user", headers=HEADERS, json=payload).json()
    task = resp["data"]

    type_names = {"todo": "待办", "daily": "每日任务", "habit": "习惯", "reward": "奖励"}
    return f"✅ 已创建{type_names.get(task_type, task_type)}: {task['text']} (ID: {task['id']})"


def get_tasks(task_type: Optional[str] = None) -> str:
    """
    获取 Habitica 任务列表

    Args:
        task_type: 任务类型 (todos/dailies/habits)，不指定则获取全部

    Returns:
        格式化的任务列表
    """
    endpoint = f"/tasks/user?type={task_type}" if task_type else "/tasks/user"
    resp = httpx.get(f"{HABITICA_API_BASE}{endpoint}", headers=HEADERS).json()
    tasks = resp["data"]

    if not tasks:
        return f"没有{task_type or ''}任务"

    type_names = {"todos": "待办", "dailies": "每日任务", "habits": "习惯"}
    result = [f"📋 {type_names.get(task_type, '全部')}任务:"]

    for task in tasks[:10]:  # 最多显示 10 个
        status = "✅" if task.get("completed") else "⬜"
        text = task['text'][:40] + "..." if len(task['text']) > 40 else task['text']
        result.append(f"  {status} {text}")

    return "\n".join(result)


def get_user_info() -> str:
    """获取用户档案信息"""
    resp = httpx.get(f"{HABITICA_API_BASE}/user", headers=HEADERS).json()
    data = resp["data"]
    s = data["stats"]

    return f"""
👤 用户档案
━━━━━━━━━━━━━━━━━━━━
用户名: {data['profile']['name']}
等级: {s.get('lvl', 1)}
血量: {s.get('hp', 50):.1f} / 50
经验: {s.get('exp', 0)}
金币: {s.get('gp', 0):.2f}
"""


def complete_task(task_title: str) -> str:
    """
    完成任务（根据标题匹配）

    Args:
        task_title: 任务标题（支持模糊匹配）

    Returns:
        完成任务的确认消息
    """
    # 先获取任务列表
    resp = httpx.get(f"{HABITICA_API_BASE}/tasks/user", headers=HEADERS).json()
    tasks = resp["data"]

    # 查找匹配的任务
    for task in tasks:
        if task_title.lower() in task["text"].lower():
            task_id = task["id"]
            # 完成任务
            resp = httpx.post(f"{HABITICA_API_BASE}/tasks/{task_id}/score/up", headers=HEADERS).json()
            r = resp["data"]
            return f"✅ 已完成任务: {task['text']} (获得经验: +{r.get('exp', 0)})"

    return f"❌ 未找到任务: {task_title}"


# ============================================================================
# 导出为 LlamaIndex 工具
# ============================================================================

def get_all_tools() -> list[FunctionTool]:
    """获取所有 Habitica 工具"""
    return [
        FunctionTool.from_defaults(fn=create_task),
        FunctionTool.from_defaults(fn=get_tasks),
        FunctionTool.from_defaults(fn=get_user_info),
        FunctionTool.from_defaults(fn=complete_task),
    ]
