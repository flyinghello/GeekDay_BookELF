# 📚 书本精灵 - 智能学习助手

基于 LlamaIndex 和知识图谱的智能学习助手，集成任务规划、Habitica 任务管理和流式对话。

## 📁 项目结构

```
learning_agent/
├── README.md              # 项目说明
├── config.py              # 配置文件（API、路径、系统提示）
├── knowledge_base.py       # 知识图谱加载（单例优化）
├── learning_planner.py     # 任务拆分引擎
├── agent.py               # 核心 Agent（ReActAgent）
├── chainlit_app.py         # Chainlit 流式对话界面
├── habitica_tools.py       # Habitica API 工具
└── requirements.txt        # 依赖列表
```

## 🎯 核心功能

### 1. 知识图谱检索
- **query_knowledge_graph** - 语义查询知识图谱
- **get_graph_statistics** - 获取图谱统计信息
- **list_knowledge_topics** - 列出主要主题节点

### 2. 学习规划
- **create_learning_plan** - 将学习目标拆分为可执行任务
- 自动识别前置知识
- 按依赖关系排序任务
- 设置合理的优先级和难度

### 3. Habitica 集成 （Agent Tool）
- **create_task** - 创建学习任务到 Habitica
- **get_tasks** - 获取任务列表
- **complete_task** - 完成任务（模糊匹配）
- **get_user_info** - 获取用户档案

### 4. 流式对话
- **多轮对话支持** - 维护对话历史
- **流式输出** - 逐字显示回复
- **推理过程分离** - 思考过程输出到控制台，前端只显示最终答案

## 🚀 快速开始

### 安装依赖
```bash
cd learning_agent
pip install -r requirements.txt
```

### 配置
编辑 `config.py`：
```python
# LLM API 配置
API_KEY = "your-api-key"
BASE_URL = "https://your-api-base.com/v1"
LLM_MODEL = "your-model-name"

# 知识图谱路径
KG_STORAGE_DIR = PROJECT_ROOT.parent / "kg_storage"

# Habitica 配置（可选）
HABITICA_USER_ID = "your-user-id"
HABITICA_API_TOKEN = "your-api-token"
```

### 启动
```bash
chainlit run chainlit_app.py -w
```

访问：http://localhost:8000

## 💡 使用示例

### 查询知识
```
用户: 什么是群？
Agent: 群是一个抽象代数结构...
```

### 制定学习计划
```
用户: 帮我制定学习特征值的计划
Agent: 已为 "学习特征值" 生成 5 个学习任务:
1. 🟢 理解矩阵的基本运算
2. 🟢 学习特征值和特征向量的定义
...
```

### 管理 Habitica 任务
```
用户: 查看我的待办任务
用户: 我完成了线性代数复习
```

## 🔧 技术架构

### Agent 类型
- **ReActAgent** - LlamaIndex 的反应式 Agent
- **工作流程**：思考 → 行动 → 观察 → 回答

### 性能优化
- **单例模式** - `query_engine` 只创建一次
- **延迟加载** - 知识图谱按需加载
- **编码兼容** - 自动检测文件编码

### 流式输出
- **控制台**：显示完整推理过程（Thought、Action、Observation）
- **前端**：只显示最终答案（Answer 部分）

## 📝 系统提示模板

当前的 `AGENT_SYSTEM_PROMPT` 包含：
- 知识图谱检索指南
- 任务拆分方法论
- 工具使用优先级
- 早期停止机制

可以参考 `MATH_TUTOR_PROMPT` 模板来升级为更专业的导师模式。

## 🛠️ 待优化

- [ ] 添加多轮对话历史支持
- [ ] 实现 Question/Learn 模式识别
- [ ] 添加半引导式教学风格
- [ ] 优化知识图谱检索结果展示
- [ ] 支持对话历史持久化

## 📄 License

MIT
