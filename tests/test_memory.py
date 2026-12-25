from app.core.database import Database
from app.core.memory import MemoryManager


def test_explicit_memory_is_saved_and_retrievable(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory = MemoryManager(db)

    saved = memory.try_save_explicit("Запомни: мой любимый проект — разработка персонального ИИ-ассистента Олег")

    assert saved is not None
    assert saved["category"] in {"projects", "preferences"}
    # Повторное открытие базы имитирует перезапуск приложения.
    reopened_db = Database(tmp_path / "oleg.sqlite3")
    reopened_memory = MemoryManager(reopened_db)
    matches = reopened_memory.search("Как называется мой любимый проект?", limit=3)
    assert matches
    assert "ИИ-ассистента Олег" in matches[0]["content"]
    assert "ИИ-ассистента Олег" in reopened_memory.context_for("Как называется мой любимый проект?")


def test_ordinary_message_is_not_automatically_saved(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory = MemoryManager(db)

    assert memory.try_save_explicit("Мне нравится разрабатывать приложения") is None
    assert db.list_memories() == []
