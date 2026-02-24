"""
学习规划器 - 任务拆分引擎
将复杂学习目标拆分为可执行的 Habitica 任务
"""

from llama_index.llms.openai import OpenAI
from config import API_KEY, BASE_URL, LLM_MODEL


class LearningPlanner:
    """学习规划器 - 拆分学习目标"""

    def __init__(self):
        """初始化规划器"""
        self.llm = OpenAI(
            model=LLM_MODEL,
            api_key=API_KEY,
            api_base=BASE_URL,
            temperature=0.1
        )

    def create_learning_plan(
        self,
        learning_goal: str,
        context: str = "",
        max_tasks: int = 10
    ) -> list[dict]:
        """
        将学习目标拆分为可执行的任务列表

        Args:
            learning_goal: 学习目标，如"掌握线性代数中的特征值概念"
            context: 额外上下文（如知识图谱检索结果）
            max_tasks: 最大任务数量

        Returns:
            任务列表，每个任务包含：
            - title: 任务标题
            - notes: 任务说明
            - priority: 优先级 (0.1, 1, 1.5, 2)
            - difficulty: 难度 (0.1, 1, 1.5, 2)
            - type: 任务类型 ('todo' 或 'daily')
        """
        prompt = f"""
你是学习规划专家。请将以下学习目标拆分为可执行的学习任务。

学习目标: {learning_goal}

{f"相关知识背景: {context}" if context else ""}

请按以下要求拆分任务:
1. 每个任务聚焦于一个具体概念
2. 每个任务可以在 1-2 小时内完成
3. 按学习顺序排列（先学前置知识）
4. 为每个任务设置合理的优先级和难度

返回格式（JSON数组）:
[
  {{
    "title": "任务标题",
    "notes": "详细说明（包含学习目标、重点、难点）",
    "priority": 1,  // 0.1=低, 1=中, 1.5=高, 2=紧急
    "difficulty": 1,  // 0.1=简单, 1=中等, 1.5=困难, 2=极难
    "type": "todo"     // todo=一次性任务, daily=每日复习任务
  }}
]

请生成最多 {max_tasks} 个任务。

只返回 JSON，不要有其他内容。
"""

        response = self.llm.complete(prompt)
        result_text = response.text.strip()

        # 解析 JSON
        import json
        try:
            # 去除可能的 markdown 标记
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()
            if result_text.endswith("```"):
                result_text = result_text.rsplit("```", 1)[0].strip()

            tasks = json.loads(result_text)

            # 验证和修正数据
            valid_tasks = []
            for task in tasks[:max_tasks]:
                valid_tasks.append({
                    "title": task.get("title", "学习任务"),
                    "notes": task.get("notes", ""),
                    "priority": task.get("priority", 1),
                    "difficulty": task.get("difficulty", 1),
                    "type": task.get("type", "todo")
                })

            return valid_tasks

        except json.JSONDecodeError as e:
            print(f"❌ JSON 解析失败: {e}")
            print(f"原始响应: {result_text[:500]}")
            return []

    def analyze_goal_complexity(self, learning_goal: str) -> dict:
        """
        分析学习目标的复杂度

        Args:
            learning_goal: 学习目标

        Returns:
            分析结果，包含：
            - complexity: 复杂度 (simple, medium, complex)
            - estimated_hours: 预估学习小时数
            - prerequisites: 可能的前置知识
        """
        prompt = f"""
分析以下学习目标的复杂度:

学习目标: {learning_goal}

请分析并返回 JSON:
{{
  "complexity": "simple|medium|complex",
  "estimated_hours": 数字（预估学习小时数）,
  "prerequisites": ["前置知识1", "前置知识2"],
  "suggested_approach": "学习建议"
}}

只返回 JSON，不要有其他内容。
"""

        response = self.llm.complete(prompt)
        result_text = response.text.strip()

        import json
        try:
            # 去除可能的 markdown 标记
            if result_text.startswith("```"):
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()
            if result_text.endswith("```"):
                result_text = result_text.rsplit("```", 1)[0].strip()

            return json.loads(result_text)

        except json.JSONDecodeError:
            # 返回默认值
            return {
                "complexity": "medium",
                "estimated_hours": 5,
                "prerequisites": [],
                "suggested_approach": "建议先学习基础概念，再做练习题"
            }


# ============================================================================
# 全局实例
# ============================================================================

_planner_instance = None

def get_learning_planner() -> LearningPlanner:
    """获取学习规划器单例"""
    global _planner_instance
    if _planner_instance is None:
        _planner_instance = LearningPlanner()
    return _planner_instance
