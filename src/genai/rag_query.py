"""
Career Copilot - query the RAG Knowledge Base (import this in your code or notebook)

    from rag_query import retrieve, ask

    chunks = retrieve("free course to learn MLOps", kb_id="XXXXXXXXXX")
    answer = ask("What is the median salary for a junior data analyst in Egypt?", kb_id="XXXXXXXXXX")
    print(answer["answer"], answer["sources"])
"""

import boto3

REGION = "us-east-1"
MODEL_ID = "us.amazon.nova-lite-v1:0"

_agent_rt = boto3.client("bedrock-agent-runtime", region_name=REGION)
_runtime = boto3.client("bedrock-runtime", region_name=REGION)


def retrieve(query, kb_id, k=4):
    """Return the top-k chunks: [{'text', 'source', 'score'}]."""
    res = _agent_rt.retrieve(
        knowledgeBaseId=kb_id,
        retrievalQuery={"text": query},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": k}},
    )["retrievalResults"]
    return [
        {
            "text": r["content"]["text"],
            "source": r["location"]["s3Location"]["uri"].rsplit("/", 1)[-1],
            "score": r.get("score"),
        }
        for r in res
    ]


def ask(question, kb_id, k=4, model_id=MODEL_ID):
    """Simple RAG: retrieve chunks, then answer ONLY from them with Bedrock (Converse API)."""
    chunks = retrieve(question, kb_id, k)
    context = "\n---\n".join(f"[{c['source']}]\n{c['text']}" for c in chunks)
    resp = _runtime.converse(
        modelId=model_id,
        system=[{"text": "Answer only from the context. If the answer is not in the context, say you don't know."}],
        messages=[{"role": "user", "content": [{"text": f"Context:\n{context}\n\nQuestion: {question}"}]}],
        inferenceConfig={"maxTokens": 500, "temperature": 0.2},
    )
    answer = resp["output"]["message"]["content"][0]["text"]
    return {"answer": answer, "sources": sorted({c["source"] for c in chunks})}


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print('usage: python rag_query.py <KB_ID> "your question"')
        raise SystemExit(1)
    out = ask(sys.argv[2], sys.argv[1])
    print(out["answer"])
    print("sources:", out["sources"])
