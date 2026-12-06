def test_search_returns_cited_chunks(rag):
    hits = rag.search("umbral de puntualidad retraso", k=3)
    assert hits
    assert hits[0].cite()


def test_irrelevant_query_returns_nothing(rag):
    assert rag.search("receta de paella valenciana", k=3) == []


def test_index_not_empty(rag):
    assert len(rag.chunks) >= 5
