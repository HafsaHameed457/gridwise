from gridwise.documents.embeddings import HashEmbedder, cosine_similarity


def test_embedding_is_deterministic_and_normalized() -> None:
    embedder = HashEmbedder(dimensions=64)

    first = embedder.embed_one("compressed air leaks")
    second = embedder.embed_one("compressed air leaks")

    assert first == second
    norm = sum(value * value for value in first) ** 0.5
    assert abs(norm - 1.0) < 1e-9


def test_related_text_is_closer_than_unrelated() -> None:
    embedder = HashEmbedder(dimensions=256)
    query = embedder.embed_one("compressed air leak detection")
    related = embedder.embed_one("detect compressed air leaks with ultrasonic sensors")
    unrelated = embedder.embed_one("solar photovoltaic tariff schedule")

    assert cosine_similarity(query, related) > cosine_similarity(query, unrelated)


def test_cosine_edge_cases() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0
