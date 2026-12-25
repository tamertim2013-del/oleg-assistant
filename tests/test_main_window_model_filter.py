import inspect

from app.ui.main_window import MainWindow


def test_chat_model_filter_is_a_static_method():
    descriptor = inspect.getattr_static(MainWindow, "_is_chat_model")
    assert isinstance(descriptor, staticmethod)


def test_chat_model_filter_excludes_embeddings_and_rerankers():
    assert MainWindow._is_chat_model("qwen3.5:4b") is True
    assert MainWindow._is_chat_model("nomic-embed-text") is False
    assert MainWindow._is_chat_model("bge-reranker-v2") is False
