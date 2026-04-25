import streamlit as st
import os
import time
from dotenv import load_dotenv
import sympy as sp

load_dotenv()

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_groq import ChatGroq

# -------------------------------
# 🧠 QUERY CLASSIFIER
# -------------------------------
def classify_query(q):
    q = q.lower()
    if any(x in q for x in ["summarize", "summary", "overview"]):
        return "summary"
    elif any(x in q for x in ["explain", "why", "how"]):
        return "explanation"
    elif any(x in q for x in ["calculate", "+", "-", "*", "/", "%"]):
        return "math"
    return "fact"

# -------------------------------
# 🔁 MULTI QUERY EXPANSION
# -------------------------------
def expand_query(query):
    return [
        query,
        f"Explain: {query}",
        f"Detailed information about: {query}"
    ]

# -------------------------------
# 🧮 CALCULATOR TOOL
# -------------------------------
def calculator_tool(query):
    try:
        expr = query.replace("calculate", "").strip()
        result = sp.sympify(expr)
        return f"🧮 Result: {result}"
    except:
        return None

# -------------------------------
# 🤖 ROUTER
# -------------------------------
def route_query(query, db):
    q_type = classify_query(query)
    if q_type == "math":
        return "tool"
    elif db is not None:
        return "rag"
    else:
        return "llm"

# -------------------------------
# 🔍 RETRIEVAL (WITH SOURCE)
# -------------------------------
def retrieve(query, db):
    queries = expand_query(query)
    seen = set()
    results = []

    for q in queries:
        docs = db.similarity_search(q, k=2)
        for d in docs:
            if d.page_content not in seen:
                seen.add(d.page_content)
                results.append(d)

    return results[:5]

# -------------------------------
# 🧾 PROMPT
# -------------------------------
def build_prompt(query, context, history):
 if type == "summary":
    return f"""
You are an expert resume writer.

Task:
Generate a STRONG professional summary based ONLY on the given resume content.

Rules:
- Do NOT use generic phrases like "dedicated" or "hardworking"
- Be specific and impactful
- Highlight:
  - Key skills
  - Technologies
  - Experience
  - Unique strengths
- Keep it concise (4–5 lines max)
- Make it sound like a top candidate

Context:
{context}
"""

# -------------------------------
# 🤖 LLM
# -------------------------------
def get_llm():
    return ChatGroq(
        groq_api_key=os.getenv("GROQ_API_KEY"),
        model_name="llama-3.1-8b-instant",
        temperature=0.3
    )

# -------------------------------
# 📊 CONFIDENCE SCORE
# -------------------------------
def compute_confidence(answer, context):
    if not answer:
        return 0

    overlap = sum(1 for word in answer.split() if word in context)
    score = overlap / len(answer.split())

    return round(score * 100, 2)

# -------------------------------
# 🎨 UI
# -------------------------------
st.set_page_config(layout="wide")
st.title("🚀 Cognitive AI Workspace")

with st.sidebar:
    st.header("📂 Upload PDF")
    file = st.file_uploader("Upload", type="pdf")

    st.divider()
    st.header("📊 Debug Panel")
    show_debug = st.checkbox("Enable Debug Mode")

# Session state
if "db" not in st.session_state:
    st.session_state.db = None
if "messages" not in st.session_state:
    st.session_state.messages = []

# -------------------------------
# 📄 LOAD PDF
# -------------------------------
if file:
    with open("temp.pdf", "wb") as f:
        f.write(file.read())

    docs = PyPDFLoader("temp.pdf").load()
    docs = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50
    ).split_documents(docs)

    db = FAISS.from_documents(docs, HuggingFaceEmbeddings())
    st.session_state.db = db
    st.success("✅ Document LOADED")

# -------------------------------
# 💬 CHAT DISPLAY
# -------------------------------
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

query = st.chat_input("Ask anything...")

# -------------------------------
# ⚡ MAIN ENGINE
# -------------------------------
if query:
    start = time.time()

    st.session_state.messages.append({"role": "user", "content": query})

    route = route_query(query, st.session_state.db)
    answer = ""
    context = ""
    source_chunks = []

    # TOOL
    if route == "tool":
        answer = calculator_tool(query) or "❌ Could not calculate."

    else:
        if route == "rag":
            docs = retrieve(query, st.session_state.db)
            source_chunks = docs
            context = "\n\n".join([d.page_content for d in docs])

        llm = get_llm()
        prompt = build_prompt(query, context, st.session_state.messages)

        response = llm.invoke(prompt)
        answer = response.content

    # -------------------------------
    # 📊 CONFIDENCE
    # -------------------------------
    confidence = compute_confidence(answer, context)

    # -------------------------------
    # 🧠 FINAL OUTPUT
    # -------------------------------
    final_output = answer

    # Add confidence
    final_output += f"\n\n📊 Confidence: {confidence}%"

    # Explainable AI
    if source_chunks:
        final_output += "\n\n📄 Sources:\n"
        for i, doc in enumerate(source_chunks[:3]):
            final_output += f"\n--- Source {i+1} ---\n{doc.page_content[:200]}..."

    end = time.time()

    st.session_state.messages.append({"role": "assistant", "content": final_output})

    # DEBUG
    if show_debug:
        st.sidebar.write(f"🧠 Route: {route}")
        st.sidebar.write(f"⏱ Time: {round(end-start,2)}s")
        st.sidebar.write(f"📏 Length: {len(answer)}")

    st.rerun()