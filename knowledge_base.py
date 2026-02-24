"""
知识图谱加载 - 简化版
直接加载 PropertyGraphIndex，无需复杂封装
"""

import sys
from llama_index.core import PropertyGraphIndex, StorageContext, Settings
from llama_index.llms.openai import OpenAI
from llama_index.embeddings.openai import OpenAIEmbedding
from config import API_KEY, BASE_URL, LLM_MODEL, EMBED_MODEL, KG_STORAGE_DIR

# ============================================================
# 加载知识图谱
# ============================================================

def load_kg_index() -> PropertyGraphIndex:
    """加载 PropertyGraphIndex"""
    # 初始化模型
    llm = OpenAI(
        model=LLM_MODEL,
        api_key=API_KEY,
        api_base=BASE_URL,
        temperature=0.1
    )
    embed_model = OpenAIEmbedding(
        model=EMBED_MODEL,
        api_key=API_KEY,
        api_base=BASE_URL
    )

    # 设置全局 Settings（这样 as_query_engine() 才能找到 LLM）
    Settings.llm = llm
    Settings.embed_model = embed_model

    # 加载索引
    storage_context = StorageContext.from_defaults(persist_dir=str(KG_STORAGE_DIR))
    index = PropertyGraphIndex.from_existing(
        property_graph_store=storage_context.property_graph_store,
        vector_store=storage_context.vector_store
    )

    return index


# ============================================================
# 全局实例（延迟加载）
# ============================================================

_index = None
_query_engine = None


def get_index() -> PropertyGraphIndex:
    """获取知识图谱索引（只加载一次）"""
    global _index, _query_engine
    if _index is None:
        _index = load_kg_index()
        # 同时创建 query_engine，避免重复创建
        _query_engine = _index.as_query_engine()
    return _index


def get_query_engine():
    """获取查询引擎（只创建一次）"""
    get_index()  # 确保 index 已加载
    return _query_engine
