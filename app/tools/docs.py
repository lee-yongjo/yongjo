from .. import store


async def search_documents(query: str, top_k: int = 5) -> str:
    hits = await store.search(query, top_k=max(1, min(int(top_k), 20)))
    if not hits:
        return "no matching passages; the knowledge base may be empty"
    return "\n\n".join(
        f"[{hit.document_name} #{hit.ordinal} score={hit.score:.3f}]\n{hit.text}" for hit in hits
    )


async def list_documents() -> str:
    docs = store.list_documents()
    if not docs:
        return "no documents uploaded yet"
    return "\n".join(
        f"#{d['id']} {d['name']} ({d['kind']}, {d['chunks']} chunks) path={d['path']}" for d in docs
    )
