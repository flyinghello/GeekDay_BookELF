"""
数学教材知识图谱提取器 (Math KG Extractor)
基于 math_kg_prompt_draft.md 设计

整体流程（两阶段）：
  阶段 1：从教材目录（ToC）中提取 TOPIC 层级树
  阶段 2：对正文分块（chunk）调用 LLM，抽取实体与关系，构建 PropertyGraphIndex

典型使用方式：
  python math_kg_extractor.py --input ./data/textbook.pdf [--toc ./toc.txt]
"""

# ==========================================================
# 标准库依赖
# ==========================================================

import json
import os
import argparse
from pathlib import Path

# ==========================================================
# LlamaIndex 核心组件
# ==========================================================

from llama_index.core import (
    PromptTemplate,
    SimpleDirectoryReader,
    PropertyGraphIndex,
    Document,
    StorageContext,
    load_index_from_storage,
    VectorStoreIndex,
)

from llama_index.core.indices.property_graph import DynamicLLMPathExtractor

from llama_index.core.llms import (
    LLM,
)
from llama_index.llms.openai import OpenAI
from llama_index.embeddings.openai import OpenAIEmbedding



# ==========================================================
# 全局配置区
# ==========================================================

# --- API & 存储配置 ---
API_KEY = "sk-pWFSmz5137OpVu09n8CPq4AWQYZqJEkVZrF6GbzmgKfHlCm4"
BASE_URL = "https://www.yunqiaoai.top/v1"

PERSIST_DIR = "./graphrag_storage"          # 所有索引的根持久化目录
SUMMARY_PATH = os.path.join(PERSIST_DIR, "community_summaries.json")

# --- 初始化 LLM（统一注入到 Settings） ---
llm = OpenAI(
    model="gpt-4o-mini",
    api_key=API_KEY,
    api_base=BASE_URL,
    is_chat_model=True,
    temperature=0.1,   # 低温度：保证结构化输出稳定
)

# --- 初始化向量嵌入模型 ---
embed_model = OpenAIEmbedding(
    model="text-embedding-3-large",
    api_key=API_KEY,
    api_base=BASE_URL,
)

# ==========================================================
# Entity / Relation 类型定义（封闭集）
# ==========================================================
# ⚠️ 这些类型会被 prompt + extractor 同时强约束
#    改这里 ≈ 改整个 KG schema

ALLOWED_ENTITY_TYPES = [
    "TOPIC",          # 目录级主题（仅来自 ToC 阶段）
    "DEFINITION",     # 数学定义
    "THEOREM",        # 定理
    "PROPOSITION",    # 命题
    "COROLLARY",      # 推论
    "PROPERTY",       # 性质
    "EXAMPLE",        # 例题 / 示例
    "LEMMA",          # 引理
]

# NOTE:
# “CONCLUSION”不是实体类型，只是 prompt 中的逻辑概念，
# 实际会映射到 THEOREM / PROPOSITION / COROLLARY / LEMMA
ALLOWED_RELATION_TYPES = [
    # TOPIC 层级关系
    "CONTAINS",

    # Definition 相关
    "SUBTOPIC_OF",
    "EXTENDS",
    "REQUIRES",

    # Property 相关
    "DESCRIBES",
    "SUPPORTS",

    # 结论类内部关系
    "USES",
    "GENERALIZES",
    "FOLLOWS_FROM",

    # Example 相关
    "ILLUSTRATES",
]


# ═══════════════════════════════════════════════════════════
# Prompt：阶段 1（目录 → TOPIC 层级树）
# ═══════════════════════════════════════════════════════════

TOC_PROMPT = PromptTemplate("""\
You are a mathematics textbook analyzer.

Given the table of contents below, extract the hierarchy of mathematical
topics as a JSON tree.

-Rules-
- Each node has "name" (topic name) and "subtopics" (children list)
- Use the most descriptive name, not just chapter numbers
- Ignore page numbers and formatting artifacts

-Output Format-
JSON array:
[{{"name": "...", "subtopics": [{{"name": "...", "subtopics": []}}]}}]

-Table of Contents-
{toc_text}

-Output-
""")


# ═══════════════════════════════════════════════════════════
# Prompt：阶段 2（正文 → 实体 & 关系）
# ═══════════════════════════════════════════════════════════

MATH_EXTRACT_PROMPT = PromptTemplate("""\
You are a mathematics knowledge graph builder specializing in
extracting structured information from textbook passages.

# ENTITY & RELATION TYPES (CLOSED SET)
Entity types (use ONLY these): {allowed_entity_types}
Relation types (use ONLY these): {allowed_relation_types}

Do NOT invent new entity types or relation types.
If a piece of information does not fit any listed type, skip it.

# BLOCK TYPE DETECTION
-Case A: Explicit Labels (advanced textbooks)-
If the passage begins with a label like "Definition", "Theorem",
"Proposition", "Corollary", "Lemma", "Example", or "Property":
- Use this label directly as the entity_type
- Entity name: "Label Number: main concept"
  e.g., "Definition 2.91: Orbit and Stabilizer"
- For EXAMPLE, name it to describe WHAT it illustrates/applies and HOW (e.g., "Example 2.92: Positive instance of Orbit", "Example 3.1: Counterexample to Theorem 3.4"). Do NOT just summarize the math setup.
- For THEOREM/PROPOSITION/COROLLARY/LEMMA: first check if the result has a well-known proper name (e.g., "First Isomorphism Theorem", "Correspondence Theorem", "Cayley's Theorem"). If yes, use it as the entity name: "Theorem 7.8: First Isomorphism Theorem". If no proper name exists, summarize the core claim concisely: "Proposition 7.6: Cosets form a basis of F/MF over R/M".

-Case B: No Explicit Labels (elementary textbooks)-
If the passage has NO explicit label, infer the block type
from its semantic content using these rules:
- Introduces a new term with "is defined as", "we call",
  "we define", or gives a formal condition → DEFINITION
- States a result that requires proof → THEOREM or PROPOSITION
- States a direct consequence of a preceding result → COROLLARY
- Describes an attribute of a defined object → PROPERTY
- Provides a worked-out instance or counter-instance → EXAMPLE
  (Name format for EXAMPLE: "Example: [Positive instance / Counterexample] of [Target Definition/Theorem]")
- States a helper result used inside a proof → LEMMA
- For conclusions (THEOREM/PROPOSITION/COROLLARY/LEMMA): if the result has a well-known proper name, use it (e.g., "Theorem: Bolzano-Weierstrass"). Otherwise, summarize the core claim concisely.
- Entity name: "Inferred Label: main concept"
  e.g., "Definition: Continuous Function"

# MATH NOTATION
- Entity names must be plain text, not LaTeX
  ✓ "orbit O(x)"    ✗ "$\\mathcal{{O}}(x)$"
- Include standard notation in parentheses when available
  Example: "stabilizer (G_x)"
- Preserve key formulas in the description field for context

# CROSS-REFERENCE DETECTION
- When the text references another numbered result
  (e.g., "by Theorem 3.4", "from Definition 2.1",
   "Cayley's theorem says"), extract a USES or REQUIRES
  relationship to that referenced entity
- Use the full reference as entity name:
  "Cayley's Theorem" or "Theorem 3.4"

# ADJACENCY CONTEXT
- If an Example immediately follows a Definition or Theorem
  in the same passage, extract an ILLUSTRATES relation
- If a Corollary follows a Theorem, extract FOLLOWS_FROM

# OUTPUT FORMAT
Extract up to {max_knowledge_triplets} triplets.

-Strict Rules-
- Output MUST be valid JSON only. No markdown, no code fences,
  no explanation, no commentary.
- If no confident triplet can be extracted, return: []
- Every object must contain exactly these 5 keys:
  head, head_type, relation, tail, tail_type
- head_type and tail_type MUST come from the Entity types list
- relation MUST come from the Relation types list

Format:
[{{"head": "", "head_type": "", "relation": "", "tail": "", "tail_type": ""}}]

# EXAMPLE
Text:
"Definition. If G acts on X and x ∈ X, then the orbit of x, denoted
by O(x), is the subset O(x) = {{gx : g ∈ G}} ⊆ X; the stabilizer
of x, denoted by G_x, is the subgroup G_x = {{g ∈ G : gx = x}} ≤ G.
Example 2.92. (i) Cayley's theorem says that G acts on itself by
translations. If a ∈ G, then the orbit O(a) = G. The stabilizer G_a
of a ∈ G is {{1}}."

Output:
[{{"head": "Definition: Orbit", "head_type": "DEFINITION",
   "relation": "SUBTOPIC_OF",
   "tail": "Group Actions", "tail_type": "TOPIC"}},
 {{"head": "Definition: Stabilizer", "head_type": "DEFINITION",
   "relation": "SUBTOPIC_OF",
   "tail": "Group Actions", "tail_type": "TOPIC"}},
 {{"head": "Definition: Stabilizer", "head_type": "DEFINITION",
   "relation": "REQUIRES",
   "tail": "Definition: Subgroup", "tail_type": "DEFINITION"}},
 {{"head": "Example 2.92: Positive instance of Orbit", "head_type": "EXAMPLE",
   "relation": "ILLUSTRATES",
   "tail": "Definition: Orbit", "tail_type": "DEFINITION"}},
 {{"head": "Example 2.92: Positive instance of Stabilizer", "head_type": "EXAMPLE",
   "relation": "ILLUSTRATES",
   "tail": "Definition: Stabilizer", "tail_type": "DEFINITION"}},
 {{"head": "Example 2.92: Positive instance of Cayley's Theorem", "head_type": "EXAMPLE",
   "relation": "ILLUSTRATES",
   "tail": "Cayley's Theorem", "tail_type": "THEOREM"}}]

# INPUT
Text: {text}
Output:
""")


# ═══════════════════════════════════════════════════════════
# 阶段 1：目录概念提取
# ═══════════════════════════════════════════════════════════

def extract_toc_topics(llm: LLM, toc_text: str) -> list[dict]:
    """从目录文本中提取 TOPIC 层级树。"""
    print("📖 阶段 1：提取目录概念层级...")
    response = llm.complete(
        TOC_PROMPT.format(toc_text=toc_text)
    )

    # 尝试从响应中解析 JSON
    text = response.text.strip()
    # 去除可能的 markdown code fence
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text[: text.rfind("```")]
        text = text.strip()

    try:
        topics = json.loads(text)
        topic_count = _count_topics(topics)
        print(f"   ✅ 提取了 {topic_count} 个 TOPIC 节点")
        return topics
    except json.JSONDecodeError as e:
        print(f"   ⚠️  JSON 解析失败: {e}")
        print(f"   原始响应: {text[:300]}...")
        return []


def _count_topics(topics: list[dict]) -> int:
    """递归计算 TOPIC 节点数。"""
    count = 0
    for t in topics:
        count += 1
        if t.get("subtopics"):
            count += _count_topics(t["subtopics"])
    return count


def flatten_topics(topics: list[dict], parent: str | None = None) -> list[dict]:
    """
    将 TOPIC 层级树展平为三元组列表，用于注入 KG。
    生成 CONTAINS 关系。
    """
    triplets = []
    for t in topics:
        name = t["name"]
        if parent:
            triplets.append({
                "head": parent,
                "head_type": "TOPIC",
                "relation": "CONTAINS",
                "tail": name,
                "tail_type": "TOPIC",
            })
        if t.get("subtopics"):
            triplets.extend(flatten_topics(t["subtopics"], parent=name))
    return triplets


# ═══════════════════════════════════════════════════════════
# 阶段 2：正文知识图谱提取
# ═══════════════════════════════════════════════════════════

def build_kg_index(
    llm: LLM,
    documents: list[Document],
    toc_topics: list[dict] | None = None,
    max_triplets: int = 15,
) -> PropertyGraphIndex:
    """
    构建 PropertyGraphIndex：
    1. 使用 DynamicLLMPathExtractor 提取实体和关系
    2. 注入 ToC 阶段的 TOPIC 层级关系
    """
    print("\n📊 阶段 2：构建知识图谱索引...")

    # 创建 extractor
    extractor = DynamicLLMPathExtractor(
        llm=llm,
        extract_prompt=MATH_EXTRACT_PROMPT,
        max_triplets_per_chunk=max_triplets,
        allowed_entity_types=ALLOWED_ENTITY_TYPES,
        allowed_relation_types=ALLOWED_RELATION_TYPES,
    )

    # 构建 PropertyGraphIndex
    print("   🔨 提取实体和关系（逐 chunk 调用 LLM）...")
    index = PropertyGraphIndex.from_documents(
        documents,
        kg_extractors=[extractor],
        embed_model=Settings.embed_model,
        show_progress=True,
    )

    # 注入 ToC TOPIC 关系
    if toc_topics:
        topic_triplets = flatten_topics(toc_topics)
        print(f"   📎 注入 {len(topic_triplets)} 条 TOPIC 层级关系")
        pg_store = index.property_graph_store

        for triplet in topic_triplets:
            pg_store.add_triplet(
                triplet["head"],
                triplet["relation"],
                triplet["tail"],
                subject_type="TOPIC",
                object_type="TOPIC",
            )
        # PropertyGraphIndex 支持通过 graph_store 添加关系
        # 这些 TOPIC 关系作为背景知识增强图谱

    print("   ✅ 知识图谱构建完成！")
    return index


# ═══════════════════════════════════════════════════════════
# 图 & 向量检索（GraphRAG）
# ═══════════════════════════════════════════════════════════

# 图查询部分
from llama_index.core import PromptTemplate, Settings

def retrieve_graph_fixed(index, question, top_k=8):
    """
    检索图结构信息。
    PropertyGraphIndex 返回的是路径文本，我们将其提取为格式化的字符串。
    """
    # 使用包含语义和向量的混合图检索
    retriever = index.as_retriever(
        include_text=False,  # 我们只需要图，不需要关联的原文
        similarity_top_k=top_k,
    )

    nodes = retriever.retrieve(question)

    # 因为 PropertyGraphIndex 默认返回格式化后的 text，
    # 我们直接收集这些三元组描述
    triplets = []
    for r in nodes:
        # r.node.text 通常是 "A -> relation -> B"
        triplets.append(r.node.text)

    return triplets


def retrieve_rag_fixed(vector_index, question, top_k=5):
    """
    检索原始文本块 (Chunks)。
    适用于标准的 VectorStoreIndex。
    """
    # 1. 创建检索器
    vector_retriever = vector_index.as_retriever(similarity_top_k=top_k)

    # 2. 执行检索
    text_nodes = vector_retriever.retrieve(question)

    # 3. 格式化输出 (注意：这里要用 text_nodes 而不是 nodes)
    return [
        {
            "text": n.node.get_content(),  # 或者 n.node.text
            "score": n.score,
        }
        for n in text_nodes
    ]


# 优化后的 QA Prompt
QA_PROMPT = PromptTemplate("""
You are a mathematics knowledge assistant. Answer the question based on the provided Knowledge Graph (KG) and Text Passages.

[1] Knowledge Graph (Structured Logic):
{graph_info}

[2] Text Passages (Detailed Context):
{text_chunks}

Rules:
1. If the Knowledge Graph (KG) shows a relationship (e.g., Theorem A depends on Definition B), treat it as authoritative.
2. Use Text Passages to provide the specific formulas or explanatory details.
3. If the information is not in either source, state that you don't have enough information.
4. Keep the answer mathematically rigorous but accessible.

Question: {question}
Answer:
""")


def query_kg1(vector_index, index, question):
    """最终的 GraphRAG 查询主函数"""
    print(f"\n🔍 正在查询: {question}")

    # 1. 检索图信息（三元组字符串列表）
    graph_triplets = retrieve_graph_fixed(index, question)

    # 2. 检索原文 Chunk
    rag_chunks = retrieve_rag_fixed(vector_index, question)

    # 打印检索概览以便调试
    print(f"   📊 检索到 {len(graph_triplets)} 条图关系")
    print(f"   📄 检索到 {len(rag_chunks)} 个文本块")

    # 3. 组装并调用 LLM
    graph_info_str = "\n".join([f"- {t}" for t in graph_triplets]) if graph_triplets else "No graph data found."
    text_chunks_str = "\n\n".join([f"Source {i + 1}:\n{c['text']}" for i, c in enumerate(rag_chunks)])

    formatted_prompt = QA_PROMPT.format(
        question=question,
        graph_info=graph_info_str,
        text_chunks=text_chunks_str
    )

    response = Settings.llm.complete(formatted_prompt)

    return {
        "answer": response.text.strip(),
        "triplets": graph_triplets,
        "chunks": rag_chunks
    }


def query_kg(index: PropertyGraphIndex, question: str) -> str:
    """查询知识图谱：先展示检索到的 KG 节点，再给出 LLM 回答。"""

    # ── 1. 用 retriever 获取原始 KG 节点 ──
    retriever = index.as_retriever(
        include_text=False,
        similarity_top_k=5,
    )
    nodes = retriever.retrieve(question)

    if nodes:
        print("\n  📌 相关 KG 节点:")
        seen = set()
        for node in nodes:
            text = node.text.strip()
            if text and text not in seen:
                seen.add(text)
                # 每个 node.text 通常是 "entity_name -> relation -> entity_name" 的形式
                print(f"     • {text}")
    else:
        print("\n  📌 未检索到相关 KG 节点")

    # ── 2. 用 query engine 获取 LLM 回答 ──
    query_engine = index.as_query_engine(
        include_text=True,
        similarity_top_k=5,
    )

    response = query_engine.query(question)
    return str(response)


def inspect_kg(index: PropertyGraphIndex, output_path: str | None = None):
    """导出全部 KG 实体和关系。"""
    print("\n🔎 图谱检视 (Inspect KG)\n")

    try:
        pg_store = index.property_graph_store
        graph = pg_store.graph

        # ── 实体 ──
        entities = []
        for node_id, node_data in graph.nodes.items():
            entity_type = node_data.get("type", node_data.get("label", "UNKNOWN"))
            entities.append({
                "name": str(node_id),
                "type": str(entity_type),
            })

        # 按 type 分组
        by_type: dict[str, list[str]] = {}
        for e in entities:
            by_type.setdefault(e["type"], []).append(e["name"])

        print(f"  📦 实体总数: {len(entities)}")
        print(f"  🏷️  类型分布:")
        for t, names in sorted(by_type.items(), key=lambda x: -len(x[1])):
            print(f"     [{t}] ({len(names)}个): {', '.join(names[:8])}{'...' if len(names) > 8 else ''}")

        # ── 关系 ──
        relations = []
        for src, tgt, edge_data in graph.edges:
            rel_type = edge_data.get("label", edge_data.get("type", "RELATED"))
            relations.append({
                "head": str(src),
                "relation": str(rel_type),
                "tail": str(tgt),
            })

        print(f"\n  🔗 关系总数: {len(relations)}")
        # 按 relation 分组
        by_rel: dict[str, int] = {}
        for r in relations:
            by_rel[r["relation"]] = by_rel.get(r["relation"], 0) + 1
        print(f"  🏷️  关系类型分布:")
        for rel, cnt in sorted(by_rel.items(), key=lambda x: -x[1]):
            print(f"     [{rel}] {cnt}条")

        # ── 导出 JSON ──
        if output_path:
            export = {"entities": entities, "relations": relations}
            Path(output_path).write_text(
                json.dumps(export, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"\n  💾 已导出到: {output_path}")

    except Exception as e:
        # 某些 graph store 的内部结构不同，用备选方式
        print(f"  ⚠️  无法直接访问图结构: {e}")
        print("  尝试通过 retriever 检索所有节点...")
        retriever = index.as_retriever(include_text=False, similarity_top_k=100)
        for query_term in ALLOWED_ENTITY_TYPES:
            nodes = retriever.retrieve(query_term)
            if nodes:
                print(f"\n  [{query_term}]:")
                for n in nodes[:10]:
                    print(f"     • {n.text.strip()[:120]}")


from neo4j import GraphDatabase
from llama_index.core.graph_stores.types import EntityNode, Relation

def import_typed_kg_to_neo4j(
    graph,
    neo4j_uri: str,
    neo4j_user: str,
    neo4j_password: str,
    clear_db: bool = True,
):
    """
    将 LlamaIndex PropertyGraph 中的 Entity / Relation
    以「完全 typed」方式导入 Neo4j。

    - Entity type → Neo4j Label
    - Relation type → Neo4j Relationship Type
    """

    driver = GraphDatabase.driver(
        neo4j_uri, auth=(neo4j_user, neo4j_password)
    )

    with driver.session() as session:

        # ─────────────────────────────────────
        # 0️⃣ 可选：清空数据库（仅限实验阶段）
        # ─────────────────────────────────────
        if clear_db:
            session.run("MATCH (n) DETACH DELETE n")

        # ─────────────────────────────────────
        # 1️⃣ 导入实体（EntityNode）
        # ─────────────────────────────────────
        for node in graph.nodes.values():

            # 只导入 EntityNode，跳过 ChunkNode 等
            if not isinstance(node, EntityNode):
                continue

            entity_type = node.label      # DEFINITION / THEOREM / TOPIC ...
            uid = node.id                 # 稳定唯一 ID
            name = node.name              # 人类可读名称

            # 额外属性（如果有）
            properties = node.properties or {}

            session.run(
                f"""
                MERGE (e:Entity:`{entity_type}` {{uid: $uid}})
                SET e.name = $name
                SET e += $props
                """,
                uid=uid,
                name=name,
                props=properties,
            )

        # ─────────────────────────────────────
        # 2️⃣ 导入关系（Relation）
        # ─────────────────────────────────────
        for rel in graph.relations.values():

            if not isinstance(rel, Relation):
                continue

            source_id = rel.source_id
            target_id = rel.target_id
            rel_type = rel.label          # USES / DEPENDS_ON / CONTAINS ...
            rel_props = rel.properties or {}

            session.run(
                f"""
                MATCH (s:Entity {{uid: $source}})
                MATCH (t:Entity {{uid: $target}})
                MERGE (s)-[r:`{rel_type}`]->(t)
                SET r += $props
                """,
                source=source_id,
                target=target_id,
                props=rel_props,
            )

    driver.close()

# ═══════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="数学教材知识图谱提取器"
    )
    parser.add_argument(
        "--input", "-i",
        type=str,
        default="./data",
        help="输入文件或目录路径（默认: ./data）",
    )
    parser.add_argument(
        "--toc",
        type=str,
        default=None,
        help="目录文本文件路径（.txt），如不提供则跳过阶段1",
    )
    parser.add_argument(
        "--max-triplets",
        type=int,
        default=15,
        help="每个 chunk 最大提取三元组数（默认: 15）",
    )
    parser.add_argument(
        "--query",
        type=str,
        nargs="*",
        default=None,
        help="构建完成后要查询的问题",
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="构建完成后导出全部 KG 实体和关系",
    )
    parser.add_argument(
        "--export",
        type=str,
        default=None,
        help="导出 KG 为 JSON 文件（需配合 --inspect 使用）",
    )
    args = parser.parse_args()


    # ── 初始化 ──
    print("=" * 60)
    print("  数学教材知识图谱提取器 (Math KG Extractor)")
    print("=" * 60)
    print(f"  Input:   {args.input}")
    print("=" * 60)

    Settings.llm = llm
    Settings.embed_model = embed_model
    Settings.chunk_size = 1024
    Settings.chunk_overlap = 100

    # --- 1. 判断索引是否存在 ---
    # 检查 PERSIST_DIR 目录是否存在且包含索引文件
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
        # ── 阶段 1：目录提取（可选） ──
        toc_topics = None
        if args.toc:
            toc_path = Path(args.toc)
            if toc_path.exists():
                toc_text = toc_path.read_text(encoding="utf-8")
                toc_topics = extract_toc_topics(llm, toc_text)
            else:
                print(f"⚠️  目录文件不存在: {args.toc}，跳过阶段1")

        # ── 加载文档 ──
        input_path = Path(args.input)
        if input_path.is_file():
            documents = SimpleDirectoryReader(
                input_files=[str(input_path)]
            ).load_data()
        else:
            documents = SimpleDirectoryReader(str(input_path)).load_data()
        print(f"\n📄 加载了 {len(documents)} 个文档")

        # ── 阶段 2：构建知识图谱 ──
        print("构建图索引")
        index = build_kg_index(
            llm=llm,
            documents=documents,
            toc_topics=toc_topics,
            max_triplets=args.max_triplets,
        )

        print("   🔹 构建向量索引 (确保基础检索)...")
        vector_index = VectorStoreIndex.from_documents(documents, show_progress=True)
        try:
            import_typed_kg_to_neo4j(
                graph=index.property_graph_store.graph,
                neo4j_uri="bolt://localhost:7687",
                neo4j_user="neo4j",
                neo4j_password="neo4j123",
                clear_db=True,  # 实验阶段 OK，生产阶段 False
            )
        except Exception as e:
            print(print(f"⚠️ Neo4j 同步失败: {e}"))

        # 定义子目录
        VECTOR_SAVE_PATH = os.path.join(PERSIST_DIR, "vector_index")
        KG_SAVE_PATH = os.path.join(PERSIST_DIR, "kg_index")

        # 分别持久化
        print(f"💾 正在保存双索引到 {PERSIST_DIR}...")

        # 保存向量索引
        vector_index.storage_context.persist(persist_dir=VECTOR_SAVE_PATH)
        # 保存图谱索引
        index.storage_context.persist(persist_dir=KG_SAVE_PATH)

        print("✅ 向量索引与图谱索引已分别存入子目录。")

    # ── 输出统计 ──
    if args.inspect:
        inspect_kg(index, output_path=args.export)
    else:
        # 即使不 inspect，打印简单的统计也是个好习惯
        try:
            pg_store = index.property_graph_store
            print(f"\n📈 当前图谱状态: 实体 {len(pg_store.graph.nodes)}, 关系 {len(pg_store.graph.edges)}")
        except:
            pass
    # ── 查询（可选） ──
    if args.query:
        print("\n🔍 查询知识图谱:\n")
        for q in args.query:
            print(f"Q: {q}")
            try:
                answer = query_kg1(vector_index, index, q)
                print(f"A: {answer}\n")
            except Exception as e:
                print(f"❌ 查询失败: {e}\n")
            print("-" * 60)
    elif not args.inspect:
        # 交互模式（仅在没有 --inspect 和 --query 时进入）
        print("\n💡 输入问题进行查询（输入 'quit' 退出）：\n")
        while True:
            try:
                question = input("Q: ").strip()
                if question.lower() in ("quit", "exit", "q"):
                    break
                if not question:
                    continue
                answer = query_kg1(vector_index, index, question)
                print(f"A: {answer}\n")
                print("-" * 60)
            except (KeyboardInterrupt, EOFError):
                break

    print("\n✅ 完成！")


if __name__ == "__main__":
    main()
