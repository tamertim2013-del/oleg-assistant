from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.core.database import Database


def test_concurrent_agent_task_payload_updates_do_not_lose_keys(tmp_path):
    db = Database(tmp_path / "payload-concurrency.sqlite")
    task_id = db.create_agent_task("Concurrent payload test")

    def run_batch(write):
        workers = 12
        barrier = Barrier(workers)

        def update(index):
            barrier.wait(timeout=5)
            key = f"{write}_{index}"
            if write == "save":
                db.save_agent_task_payload(task_id, key, index)
            else:
                db.merge_agent_task_payload(task_id, {key: index})

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(update, index) for index in range(workers)]
            for future in futures:
                future.result(timeout=10)

    run_batch("save")
    run_batch("merge")

    payload = db.get_agent_task_payload(task_id)
    assert all(payload.get(f"save_{index}") == index for index in range(12))
    assert all(payload.get(f"merge_{index}") == index for index in range(12))
