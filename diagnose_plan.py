
import os
import json
import sqlite3
from pathlib import Path

target = "0024e569-a41f-4afa-8e7e-97da885872d3"
base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "OlegAssistant"

print("Каталог данных:", base)

for pattern in ("*.db", "*.sqlite", "*.sqlite3"):
    for db in base.rglob(pattern):
    print("\nБаза:", db)
    try:
        conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT task_id, checkpoint_key, checkpoint_json
            FROM task_checkpoints
            WHERE task_id = ? OR checkpoint_json LIKE ?
        """, (target, "%" + target + "%")).fetchall()

        for row in rows:
            print("\nTask ID:", row["task_id"])
            print("Checkpoint:", row["checkpoint_key"])
            data = json.loads(row["checkpoint_json"])

            def inspect(value):
                if isinstance(value, dict):
                    if "tool" in value:
                        args = value.get("arguments", {})
                        print("Инструмент:", value["tool"])
                        print("Путь:", repr(args.get("path")))
                    for item in value.values():
                        inspect(item)
                elif isinstance(value, list):
                    for item in value:
                        inspect(item)

            inspect(data)

        conn.close()
    except Exception as e:
        print("Ошибка:", repr(e))
