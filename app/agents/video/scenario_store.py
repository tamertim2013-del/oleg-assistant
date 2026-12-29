from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption, TopicAnalysis, TopicScenarioPlan

_PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")
_SCHEMA_VERSION = 1


class ScenarioPlanStore:
    """Atomic, append-only JSON persistence for versioned scenario plans."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _project_dir(self, project_id: str) -> Path:
        if not isinstance(project_id, str) or not _PROJECT_ID.fullmatch(project_id):
            raise ValueError("project_id must be a 3-64 character lowercase slug")
        path = (self.root / project_id).resolve()
        try:
            path.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("project path escapes scenario store") from exc
        return path

    @staticmethod
    def _plan_to_dict(plan: TopicScenarioPlan) -> dict[str, Any]:
        if not isinstance(plan, TopicScenarioPlan):
            raise TypeError("plan must be a TopicScenarioPlan")
        return {
            "analysis": asdict(plan.analysis),
            "options": [asdict(option) for option in plan.options],
            "selected_option_index": plan.selected_option_index,
        }

    @staticmethod
    def _plan_from_dict(data: dict[str, Any]) -> TopicScenarioPlan:
        try:
            analysis = TopicAnalysis(**data["analysis"])
            options = []
            for raw in data["options"]:
                scenes = tuple(
                    SceneSpec(
                        **{
                            **scene,
                            "color_palette": tuple(scene.get("color_palette", ())),
                            "sound_effects": tuple(scene.get("sound_effects", ())),
                        }
                    )
                    for scene in raw.get("scenes", ())
                )
                options.append(
                    ScenarioOption(
                        **{
                            **raw,
                            "key_points": tuple(raw.get("key_points", ())),
                            "scenes": scenes,
                        }
                    )
                )
            return TopicScenarioPlan(
                analysis=analysis,
                options=tuple(options),
                selected_option_index=data.get("selected_option_index"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("stored scenario plan is invalid or incompatible") from exc

    @staticmethod
    def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()

    def _read_revision(self, path: Path, project_id: str, revision: int) -> TopicScenarioPlan:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("schema_version") != _SCHEMA_VERSION:
                raise ValueError("unsupported scenario plan schema version")
            if payload.get("project_id") != project_id or payload.get("revision") != revision:
                raise ValueError("scenario plan revision metadata mismatch")
            return self._plan_from_dict(payload["plan"])
        except (OSError, json.JSONDecodeError, AttributeError, KeyError, TypeError) as exc:
            raise ValueError(f"could not read scenario plan revision {revision}") from exc

    def save(
        self,
        project_id: str,
        plan: TopicScenarioPlan,
        *,
        expected_revision: int | None = None,
    ) -> int:
        """Append a revision; optional optimistic concurrency prevents lost updates."""
        project_dir = self._project_dir(project_id)
        head_path = project_dir / "head.json"
        with self._lock:
            current_revision = 0
            if head_path.exists():
                try:
                    head = json.loads(head_path.read_text(encoding="utf-8"))
                    if head.get("schema_version") != _SCHEMA_VERSION:
                        raise ValueError("unsupported scenario plan schema version")
                    current_revision = int(head["revision"])
                except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                    raise ValueError("scenario plan head record is corrupt") from exc
            if expected_revision is not None and expected_revision != current_revision:
                raise RuntimeError(
                    f"scenario plan revision conflict: expected {expected_revision}, current {current_revision}"
                )
            revision = current_revision + 1
            payload = {
                "schema_version": _SCHEMA_VERSION,
                "project_id": project_id,
                "revision": revision,
                "plan": self._plan_to_dict(plan),
            }
            revision_path = project_dir / "revisions" / f"{revision:06d}.json"
            self._atomic_json(revision_path, payload)
            self._atomic_json(
                head_path,
                {"schema_version": _SCHEMA_VERSION, "revision": revision},
            )
            return revision

    def load(self, project_id: str, revision: int | None = None) -> TopicScenarioPlan:
        project_dir = self._project_dir(project_id)
        if revision is None:
            head_path = project_dir / "head.json"
            try:
                head = json.loads(head_path.read_text(encoding="utf-8"))
                if head.get("schema_version") != _SCHEMA_VERSION:
                    raise ValueError("unsupported scenario plan schema version")
                revision = int(head["revision"])
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise ValueError("scenario plan does not have a readable head revision") from exc
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise ValueError("revision must be a positive integer")
        return self._read_revision(
            project_dir / "revisions" / f"{revision:06d}.json",
            project_id,
            revision,
        )

    def current_revision(self, project_id: str) -> int:
        """Return the committed head revision, ignoring any orphan revision files."""
        head_path = self._project_dir(project_id) / "head.json"
        try:
            head = json.loads(head_path.read_text(encoding="utf-8"))
            if head.get("schema_version") != _SCHEMA_VERSION:
                raise ValueError("unsupported scenario plan schema version")
            revision = head["revision"]
            if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
                raise ValueError("invalid scenario plan head revision")
            return revision
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("scenario plan does not have a readable head revision") from exc

    def list_revisions(self, project_id: str) -> tuple[int, ...]:
        revisions_dir = self._project_dir(project_id) / "revisions"
        if not revisions_dir.exists():
            return ()
        revisions = []
        for path in revisions_dir.glob("[0-9][0-9][0-9][0-9][0-9][0-9].json"):
            try:
                revisions.append(int(path.stem))
            except ValueError:
                continue
        return tuple(sorted(revisions))


class ScenarioPlanSession:
    """Application service for create/select/revise operations with persisted revisions."""

    def __init__(self, store: ScenarioPlanStore) -> None:
        if not isinstance(store, ScenarioPlanStore):
            raise TypeError("store must be a ScenarioPlanStore")
        self.store = store

    def create(self, project_id: str, theme: str, planner: Any) -> tuple[TopicScenarioPlan, int]:
        from app.agents.video.planning import create_topic_scenario_plan

        plan = create_topic_scenario_plan(theme, planner)
        revision = self.store.save(project_id, plan, expected_revision=0)
        return plan, revision

    def load(self, project_id: str) -> tuple[TopicScenarioPlan, int]:
        revision = self.store.current_revision(project_id)
        return self.store.load(project_id, revision=revision), revision

    def select(self, project_id: str, option_index: int) -> tuple[TopicScenarioPlan, int]:
        from app.agents.video.planning import select_scenario_option

        plan, revision = self.load(project_id)
        updated = select_scenario_option(plan, option_index)
        next_revision = self.store.save(
            project_id, updated, expected_revision=revision
        )
        return updated, next_revision

    def revise(
        self,
        project_id: str,
        option_index: int,
        revised_option: ScenarioOption,
    ) -> tuple[TopicScenarioPlan, int]:
        from app.agents.video.planning import revise_scenario_option

        plan, revision = self.load(project_id)
        updated = revise_scenario_option(plan, option_index, revised_option)
        next_revision = self.store.save(
            project_id, updated, expected_revision=revision
        )
        return updated, next_revision
