"""Turn text into vectors. Building and searching must use the same model."""

from functools import lru_cache

from config.companies import MODEL_NAME


@lru_cache(maxsize=1)  # load the model once, then reuse it
def get_model():
    # Imported here because it is slow, and most commands do not need it
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME)


def embed_query(text):
    """Return the vector of one text, as a list of numbers."""
    return get_model().encode(text, normalize_embeddings=True).tolist()
