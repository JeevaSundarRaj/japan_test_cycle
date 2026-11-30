"""Compare audio captured from a call against reference recordings using loudness envelopes."""
import wave
from pathlib import Path

import numpy as np

HOP = 0.05  # seconds per envelope frame (matches the in-browser capture)
SILENCE_RMS = 0.005  # below this peak the capture is treated as silence


def wav_rms(path: Path) -> np.ndarray:
    """RMS per HOP seconds of a 16-bit mono WAV, scaled to 0..1."""
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768
        n = int(w.getframerate() * HOP)
    k = len(x) // n
    return np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(1))


def _shape(rms: np.ndarray) -> np.ndarray:
    return np.log1p(rms / (rms.max() + 1e-9) * 100)


def similarity(captured, reference) -> float:
    """Best normalized correlation of the captured envelope against any window of the reference."""
    cap, ref = np.asarray(captured, float), np.asarray(reference, float)
    if len(cap) < 10 or cap.max() < SILENCE_RMS:
        return 0.0
    cap, ref = _shape(cap), _shape(ref)
    if len(cap) > len(ref):
        cap = cap[: len(ref)]
    c = cap - cap.mean()
    c /= np.linalg.norm(c) + 1e-9
    best = 0.0
    for i in range(len(ref) - len(c) + 1):
        r = ref[i : i + len(c)]
        r = r - r.mean()
        best = max(best, float(c @ r / (np.linalg.norm(r) + 1e-9)))
    return best


# --- Speech-to-text matching: robust to timing offsets, noise and small glitches ---
_model = None


def _to_16k(pcm, rate: int) -> np.ndarray:
    x = np.asarray(pcm, dtype=np.float32) / 32768
    if rate == 16000:
        return x
    if rate % 16000 == 0:  # average-decimate (acts as a low-pass)
        f = rate // 16000
        return x[: len(x) // f * f].reshape(-1, f).mean(1)
    return np.interp(np.arange(0, len(x), rate / 16000), np.arange(len(x)), x).astype(np.float32)


def transcribe(pcm, rate: int) -> str:
    """Japanese speech-to-text of 16-bit samples (faster-whisper, CPU)."""
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel("small", compute_type="int8")
    x = _to_16k(pcm, rate)
    if len(x) < 16000 or np.abs(x).max() < 0.005:
        return ""
    segments, _ = _model.transcribe(x, language="ja", vad_filter=True)
    return "".join(s.text for s in segments)


def _grams(text: str) -> set:
    t = "".join(ch for ch in text.lower() if ch.isalnum())
    return {t[i : i + 2] for i in range(len(t) - 1)}


def text_similarity(captured: str, reference: str) -> float:
    """Share of the reference's character bigrams found in the captured transcript (0..1)."""
    ref = _grams(reference)
    return len(ref & _grams(captured)) / len(ref) if ref else 0.0
