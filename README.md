# 学习 Agent (Learning Agent)

智能学习助手系统，集成知识图谱、任务规划和 Habitica 任务管理。

## 📁 项目结构

```
learning_agent/
├── README.md              # 项目说明
├── config.py              # 配置文件
├── knowledge_base.py       # 知识图谱加载
├── learning_planner.py     # 任务拆分引擎
├── agent.py               # 核心 Agent
├── chainlit_app.py         # Chainlit 界面
└── requirements.txt        # 依赖
```

## 🎯 功能

1. **知识图谱检索** - 从知识图谱中查询相关概念
2. **任务拆分** - 将复杂学习目标拆分为可执行的小任务
3. **学习计划** - 根据知识依赖关系生成学习计划
4. **Habitica 集成** - 自动创建和 Habitica 任务

## 🚀 运行

```bash
# 启动 Chainlit 界面
cd learning_agent
chainlit run chainlit_app.py -w
```

## 🔧 配置

在 `config.py` 中配置：
- 知识图谱路径
- API 密钥
- Habitica 凭证
