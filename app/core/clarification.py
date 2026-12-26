from __future__ import annotations

import re
from typing import Any


class ClarificationEngine:
    """Conversation-backed clarification for writing requests."""

    QUESTION_PREFIX = "Уточнение по стилю материала:"
    STYLE_OPTIONS = {
        "1": "научно-популярный",
        "2": "аналитический",
        "3": "журналистский",
        "4": "публицистический",
        "5": "академический",
    }
    MATERIAL_RE = re.compile(
        r"(?:подготов(?:ь|ить)|напиш(?:и|ите|ать)|созда(?:й|ть)|состав(?:ь|ить)|"
        r"разработ(?:ай|ать)|сдел(?:ай|ать)|оформ(?:и|ить)).{0,100}"
        r"(?:стать[юи]|доклад|отч[её]т|эссе|письм[оа]|презентаци|публикаци|"
        r"\bпост\b|материал|обзор|инструкци|описани|сценари|рецензи)",
        re.IGNORECASE,
    )
    STYLE_RE = re.compile(
        r"научно[- ]популярн|аналитическ|журналистск|публицистическ|академическ|"
        r"делов(?:ой|ого|ым)?|официальн|неформальн|разговорн|художественн|"
        r"научн(?:ый|ого|ом)?|кратк(?:ий|о)|подробн(?:ый|о)|в стиле|тональност[ьи]",
        re.IGNORECASE,
    )
    CANCEL_RE = re.compile(r"^(?:отмена|отмени|не надо|не нужно|стоп|cancel)\b", re.IGNORECASE)

    @classmethod
    def inspect(cls, messages: list[dict[str, Any]]) -> dict[str, str] | None:
        turns = [
            item for item in messages
            if isinstance(item, dict) and item.get("role") in {"user", "assistant"}
        ]
        if not turns or turns[-1].get("role") != "user":
            return None
        latest = str(turns[-1].get("content") or "").strip()
        if not latest:
            return None

        if len(turns) >= 3 and turns[-2].get("role") == "assistant":
            previous = str(turns[-2].get("content") or "")
            if previous.startswith(cls.QUESTION_PREFIX):
                if cls.CANCEL_RE.search(latest):
                    return {"status": "cancelled"}
                original = next(
                    (str(item.get("content") or "").strip()
                     for item in reversed(turns[:-2]) if item.get("role") == "user"),
                    "",
                )
                if original:
                    choice = cls.STYLE_OPTIONS.get(latest, latest)
                    return {"status": "resolved", "goal": f"{original}\nВыбранный жанр/стиль: {choice}"}

        if cls.MATERIAL_RE.search(latest) and not cls.STYLE_RE.search(latest):
            return {
                "status": "question",
                "question": (
                    f"{cls.QUESTION_PREFIX}\n"
                    "Какой стиль выбрать?\n"
                    "1. Научно-популярный — доступно и с объяснениями.\n"
                    "2. Аналитический — аргументы, данные и выводы.\n"
                    "3. Журналистский — факты, источники и нейтральная подача.\n"
                    "4. Публицистический — выразительно, с авторской позицией.\n"
                    "5. Академический — строгая структура и научная терминология.\n"
                    "Ответь номером или предложи свой вариант. До уточнения работу не начинаю."
                ),
            }
        return None
