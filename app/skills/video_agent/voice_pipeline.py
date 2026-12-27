from __future__ import annotations

import argparse
import hashlib
import json
import re
import wave
from io import BytesIO
from pathlib import Path
from typing import Any


class VoicePipelineError(RuntimeError):
    pass


def _norm(value: str) -> str:
    return re.sub(r"[^\w]+", "", str(value).casefold(), flags=re.UNICODE)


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
    score = json.loads(score_path.read_text(encoding="utf-8-sig"))
    lines = score.get("lines") or []
    if not lines:
        return {"success": True, "voice": None, "words": 0, "message": "В сценарии нет озвучиваемых строк."}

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
    frame_cursor = int(float(score.get("lead", 0.12)) * sample_rate)
    pcm_parts.append(b"\x00\x00" * frame_cursor)

    for line_index, line in enumerate(lines):
        text = str(line.get("text") or "").strip()
        expected = [part for part in text.split() if _norm(part)]
        if not expected:
            raise VoicePipelineError(f"Строка {line_index + 1} не содержит слов.")
        spoken_text = text
        for pair in score.get("say") or []:
            if not isinstance(pair, list) or len(pair) != 2:
                raise VoicePipelineError("Каждое правило say должно быть парой [регулярное выражение, замена].")
            spoken_text = re.sub(str(pair[0]), str(pair[1]), spoken_text)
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
        if channels != 1 or width != 2 or rate != sample_rate:
            raise VoicePipelineError(f"Piper вернул неподдерживаемый WAV: {channels} канал(а), {width * 8} бит, {rate} Гц.")

        audio_dir = project / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        line_path = audio_dir / f".align-{line_index:03d}.wav"
        try:
            with wave.open(str(line_path), "wb") as writer:
                writer.setnchannels(1); writer.setsampwidth(2); writer.setframerate(sample_rate); writer.writeframes(frames)
            segments, _ = aligner.transcribe(
                str(line_path), language="ru", word_timestamps=True, vad_filter=False,
                condition_on_previous_text=False, beam_size=5, temperature=0.0,
            )
            segments = list(segments)
            aligned = [word for segment in segments for word in (segment.words or []) if _norm(word.word)]
        finally:
            line_path.unlink(missing_ok=True)

        actual = [_norm(word.word) for word in aligned]
        expected_norm = [_norm(word) for word in spoken_expected]
        if len(actual) != len(expected_norm) or actual != expected_norm:
            transcript = " ".join(segment.text.strip() for segment in segments)
            raise VoicePipelineError(
                f"Не удалось точно совместить озвучку и текст в строке {line_index + 1}. "
                f"Ожидалось {expected_norm}, распознано {actual}. Распознано: {transcript!r}. "
                "Для надёжных субтитров напиши числа словами и избегай неоднозначных сокращений."
            )

        offset = frame_cursor / sample_rate
        for original, aligned_word in zip(expected, aligned):
            words.append({
                "w": original,
                "line": line_index,
                "start": round(offset + float(aligned_word.start), 3),
                "end": round(offset + float(aligned_word.end), 3),
            })
        pcm_parts.append(frames)
        frame_cursor += len(frames) // 2
        gap = max(0.0, float(line.get("gap", 0.2)))
        gap_frames = int(gap * sample_rate)
        pcm_parts.append(b"\x00\x00" * gap_frames)
        frame_cursor += gap_frames

    tail_frames = int(max(0.0, float(score.get("tail", 0.6))) * sample_rate)
    pcm_parts.append(b"\x00\x00" * tail_frames)
    frame_cursor += tail_frames
    audio_path = project / "audio" / "voice.wav"
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(audio_path), "wb") as writer:
        writer.setnchannels(1); writer.setsampwidth(2); writer.setframerate(sample_rate)
        writer.writeframes(b"".join(pcm_parts))

    from_fields = {key: score.get(key) for key in ("lines", "say", "lead", "tail", "voice")}
    metadata = {
        "duration": round(frame_cursor / sample_rate, 3),
        "voice": "piper/ru_RU-dmitri-medium",
        "audio": hashlib.sha256(audio_path.read_bytes()).hexdigest(),
        "from": from_fields,
        "words": words,
    }
    (audio_path.parent / "words.json").write_text(json.dumps(metadata, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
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
