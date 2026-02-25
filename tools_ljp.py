import os

from llama_index.core import StorageContext, load_index_from_storage

PERSIST_DIR = "./graphrag_storage"          # 所有索引的根持久化目录

def get_index():
    if os.path.exists(PERSIST_DIR) and os.listdir(PERSIST_DIR):
        print(f"✅ 检测到缓存，正在加载双索引...")

        # 加载向量索引
        storage_context_vector = StorageContext.from_defaults(
            persist_dir=os.path.join(PERSIST_DIR, "vector_index")
        )
        vector_index = load_index_from_storage(storage_context_vector)

        # 加载图谱索引
        storage_context_kg = StorageContext.from_defaults(
            persist_dir=os.path.join(PERSIST_DIR, "kg_index")
        )
        index = load_index_from_storage(storage_context_kg)

        print("🚀 双索引加载成功！")
    else:
        print(f"🏗️ 未检测到缓存，开始完整构建流程...")