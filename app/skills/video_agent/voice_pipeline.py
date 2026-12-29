from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import uuid
import wave
from io import BytesIO
from pathlib import Path
from typing import Any


class VoicePipelineError(RuntimeError):
    pass


def _norm(value: str) -> str:
    return re.sub(r"[^\w]+", "", str(value).casefold(), flags=re.UNICODE)


def _seconds(value: Any, label: str, *, default: float, maximum: float = 10.0) -> float:
    if value is None:
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VoicePipelineError(f"{label} должен быть числом.")
    result = float(value)
    if not math.isfinite(result) or result < 0 or result > maximum:
        raise VoicePipelineError(f"{label} должен находиться в диапазоне от 0 до {maximum:g} секунд.")
    return result



def _clear_stale_voice_artifacts(project: Path) -> None:
    """Remove generated narration artifacts when a project no longer has narration."""
    audio_dir = project / "audio"
    if audio_dir.is_symlink():
        raise VoicePipelineError("Каталог audio не может быть символической ссылкой.")
    if not audio_dir.exists():
        return
    if not audio_dir.is_dir():
        raise VoicePipelineError("Путь audio должен быть каталогом.")
    for name in ("voice.wav", "words.json"):
        target = audio_dir / name
        if target.is_symlink():
            raise VoicePipelineError(f"Файл {name} не может быть символической ссылкой.")
        if target.exists():
            if not target.is_file():
                raise VoicePipelineError(f"Путь {name} должен быть обычным файлом.")
            try:
                target.unlink()
            except OSError as exc:
                raise VoicePipelineError(f"Не удалось удалить устаревший файл {name}: {exc}") from exc


def _atomic_write_wav(path: Path, pcm: bytes, sample_rate: int) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise VoicePipelineError("Путь выходного WAV не может проходить через символическую ссылку.")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as raw:
            with wave.open(raw, "wb") as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(sample_rate)
                writer.writeframes(pcm)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        raise VoicePipelineError(f"Не удалось атомарно сохранить WAV: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_write_text(path: Path, content: str) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise VoicePipelineError("Путь выходного файла не может проходить через символическую ссылку.")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        raise VoicePipelineError(f"Не удалось атомарно сохранить метаданные озвучки: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)
def _snapshot(models_dir: Path) -> Path:
    root = models_dir / "whisper" / "models--Systran--faster-whisper-small" / "snapshots"
    snapshots = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True) if root.is_dir() else []
    if not snapshots:
        raise VoicePipelineError(f"Не найдена локальная модель Whisper Small: {root}")
    return snapshots[0]


def build_voice(project: Path, models_dir: Path) -> dict[str, Any]:
    score_path = project / "score.json"
    if not score_path.is_file():
        raise VoicePipelineError("В проекте отсутствует score.json.")
    try:
        score = json.loads(score_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VoicePipelineError(f"Не удалось прочитать score.json: {exc}") from exc
    if not isinstance(score, dict):
        raise VoicePipelineError("score.json должен содержать JSON-объект.")
    lines = score.get("lines", [])
    if lines is None:
        lines = []
    if not isinstance(lines, list) or len(lines) > 1000:
        raise VoicePipelineError("lines должен быть списком не более чем из 1000 строк.")
    if not lines:
        _clear_stale_voice_artifacts(project)
        return {"success": True, "voice": None, "words": 0, "message": "В сценарии нет озвучиваемых строк."}

    lead = _seconds(score.get("lead"), "lead", default=0.12)
    tail = _seconds(score.get("tail"), "tail", default=0.6)
    rules = score.get("say", [])
    if rules is None:
        rules = []
    if not isinstance(rules, list) or len(rules) > 100:
        raise VoicePipelineError("say должен быть списком не более чем из 100 правил.")
    for pair in rules:
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(item, str) for item in pair):
            raise VoicePipelineError("Каждое правило say должно быть парой строк [регулярное выражение, замена].")
        if not pair[0] or len(pair[0]) > 256 or len(pair[1]) > 256:
            raise VoicePipelineError("Правило say содержит пустой или слишком длинный шаблон/замену.")
        try:
            re.compile(pair[0])
        except re.error as exc:
            raise VoicePipelineError(f"Некорректное регулярное выражение say: {exc}") from exc
    normalized_lines: list[tuple[str, float]] = []
    for line_index, line in enumerate(lines):
        if not isinstance(line, dict):
            raise VoicePipelineError(f"Строка {line_index + 1} должна быть JSON-объектом.")
        text = line.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise VoicePipelineError(f"Текст строки {line_index + 1} должен содержать от 1 до 2000 символов.")
        gap = _seconds(line.get("gap"), f"gap строки {line_index + 1}", default=0.2)
        normalized_lines.append((text.strip(), gap))

    voice_path = models_dir / "piper" / "ru_RU-dmitri-medium.onnx"
    if not voice_path.is_file() or not voice_path.with_suffix(".onnx.json").is_file():
        raise VoicePipelineError(f"Не найдена локальная модель Piper: {voice_path}")
    try:
        from piper_tts import PiperVoice
    except ImportError:
        try:
            from piper import PiperVoice
        except ImportError as exc:
            raise VoicePipelineError("В окружении видеомодуля не установлен Piper TTS.") from exc
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoicePipelineError("В окружении видеомодуля не установлен faster-whisper.") from exc

    snapshot = _snapshot(models_dir)
    voice = PiperVoice.load(str(voice_path))
    aligner = WhisperModel(str(snapshot), device="cpu", compute_type="int8")
    sample_rate = 22050
    pcm_parts: list[bytes] = []
    words: list[dict[str, Any]] = []
    frame_cursor = int(lead * sample_rate)
    pcm_parts.append(b"\x00\x00" * frame_cursor)

    audio_dir = project / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for line_index, (text, gap) in enumerate(normalized_lines):
        expected = [part for part in text.split() if _norm(part)]
        if not expected:
            raise VoicePipelineError(f"Строка {line_index + 1} не содержит слов.")
        spoken_text = text
        for pair in rules:
            spoken_text = re.sub(pair[0], pair[1], spoken_text)
        spoken_expected = [part for part in spoken_text.split() if _norm(part)]
        if len(spoken_expected) != len(expected):
            raise VoicePipelineError(f"Правило say в строке {line_index + 1} изменило число слов. Для Piper/Whisper допускаются только замены один-к-одному.")
        buffer = BytesIO()
        try:
            with wave.open(buffer, "wb") as writer:
                voice.synthesize_wav(spoken_text, writer)
        except Exception as exc:
            raise VoicePipelineError(f"Piper не смог озвучить строку {line_index + 1}: {exc}") from exc
        buffer.seek(0)
        with wave.open(buffer, "rb") as reader:
            channels, width, rate, frames = reader.getnchannels(), reader.getsampwidth(), reader.getframerate(), reader.readframes(reader.getnframes())
        if channels != 1 or width != 2 or rate != sample_rate or not frames:
            raise VoicePipelineError(f"Piper вернул неподдерживаемый или пустой WAV: {channels} канал(а), {width * 8} бит, {rate} Гц.")

        line_path = audio_dir / f".align-{line_index:03d}-{uuid.uuid4().hex}.wav"
        expected_norm = [_norm(word) for word in spoken_expected]
        try:
            with wave.open(str(line_path), "wb") as writer:
                writer.setnchannels(1); writer.setsampwidth(2); writer.setframerate(sample_rate); writer.writeframes(frames)

            def transcribe_words(initial_prompt: str | None = None):
                options = {
                    "language": "ru", "word_timestamps": True, "vad_filter": False,
                    "condition_on_previous_text": False, "beam_size": 5, "temperature": 0.0,
                }
                if initial_prompt is not None:
                    options["initial_prompt"] = initial_prompt
                segments, _ = aligner.transcribe(str(line_path), **options)
                segments = list(segments)
                aligned_words = [
                    word for segment in segments for word in (segment.words or []) if _norm(word.word)
                ]
                return segments, aligned_words

            segments, aligned = transcribe_words()
            actual = [_norm(word.word) for word in aligned]
            # Whisper can omit short Russian function words on the first pass.
            # Retry with the known synthesized line as recognition context, but
            # still require an exact token match and valid timestamps below.
            if len(actual) != len(expected_norm) or actual != expected_norm:
                segments, aligned = transcribe_words(initial_prompt=spoken_text)
                actual = [_norm(word.word) for word in aligned]
        finally:
            line_path.unlink(missing_ok=True)

        if len(actual) != len(expected_norm) or actual != expected_norm:
            transcript = " ".join(segment.text.strip() for segment in segments)
            raise VoicePipelineError(
                f"Не удалось точно совместить озвучку и текст в строке {line_index + 1}. "
                f"Ожидалось {expected_norm}, распознано {actual}. Распознано: {transcript!r}. "
                "Для надёжных субтитров напиши числа словами и избегай неоднозначных сокращений."
            )

        offset = frame_cursor / sample_rate
        line_duration = len(frames) / (sample_rate * 2)
        previous_end = 0.0
        for original, aligned_word in zip(expected, aligned):
            try:
                start, end = float(aligned_word.start), float(aligned_word.end)
            except (TypeError, ValueError, AttributeError) as exc:
                raise VoicePipelineError(f"Whisper вернул некорректные временные метки в строке {line_index + 1}.") from exc
            if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or start < previous_end - 0.02 or end > line_duration + 0.25:
                raise VoicePipelineError(f"Whisper вернул недопустимые или несогласованные временные метки в строке {line_index + 1}.")
            previous_end = end
            words.append({
                "w": original,
                "line": line_index,
                "start": round(offset + start, 3),
                "end": round(offset + end, 3),
            })
        gap_frames = int(gap * sample_rate)
        next_cursor = frame_cursor + len(frames) // 2 + gap_frames + int(tail * sample_rate)
        if next_cursor > 3600 * sample_rate:
            raise VoicePipelineError("Сгенерированная озвучка превышает допустимую длительность 60 минут.")
        pcm_parts.append(frames)
        frame_cursor += len(frames) // 2
        pcm_parts.append(b"\x00\x00" * gap_frames)
        frame_cursor += gap_frames

    tail_frames = int(tail * sample_rate)
    pcm_parts.append(b"\x00\x00" * tail_frames)
    frame_cursor += tail_frames
    audio_path = project / "audio" / "voice.wav"
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_wav(audio_path, b"".join(pcm_parts), sample_rate)

    from_fields = {key: score.get(key) for key in ("lines", "say", "lead", "tail", "voice")}
    metadata = {
        "duration": round(frame_cursor / sample_rate, 3),
        "voice": "piper/ru_RU-dmitri-medium",
        "audio": hashlib.sha256(audio_path.read_bytes()).hexdigest(),
        "from": from_fields,
        "words": words,
    }
    _atomic_write_text(audio_path.parent / "words.json", json.dumps(metadata, ensure_ascii=False, separators=(",", ":")))
    return {"success": True, "voice": metadata["voice"], "words": len(words), "duration": metadata["duration"], "audio_path": str(audio_path)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--models", required=True)
    args = parser.parse_args()
    try:
        result = build_voice(Path(args.project).resolve(), Path(args.models).resolve())
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
