import os
import wave
from pathlib import Path

import numpy as np

from pages.dialer_page import DialerPage
from functools import lru_cache

from tests.audio_match import text_similarity, transcribe
from tests.test_search_and_message import _logged_in_page

AUDIO_DIR = Path(__file__).resolve().parent.parent / "audio"
CAPTURE_SECONDS = 40
MATCH = 0.2  # share of the IVR's reference words (bigrams) heard in the capture
MARGIN = 0.1  # and it must beat the other IVR by this much
NO_IVR = 0.25  # below this against every IVR reference counts as "no IVR"


def _read_wav(path: Path):
    with wave.open(str(path)) as w:
        return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


@lru_cache(maxsize=None)
def _reference_text(name: str) -> str:
    return transcribe(*reversed(_read_wav(AUDIO_DIR / f"ivr_{name}.wav")))


def heard(dialer) -> str:
    """Transcript of the dialer's last capture."""
    rate, pcm = dialer.last_audio
    return transcribe(pcm, rate)


def scores(text: str) -> dict:
    return {n: round(text_similarity(text, _reference_text(n)), 2) for n in ("test_cc", "test_dept")}


def setup(browser, credentials, test_data, keys):
    pages = {k: _logged_in_page(browser, credentials[k], test_data["app_url"]) for k in keys}
    dialers = {k: DialerPage(p) for k, p in pages.items()}
    for d in dialers.values():  # clear calls left over from an earlier run, which block new outbound calls
        d.end_call_if_active()
    return pages, dialers


def assert_ivr(text: str, target: str) -> None:
    s = scores(text)
    other = max(v for k, v in s.items() if k != target)
    assert s[target] >= MATCH and s[target] - other >= MARGIN, f"{target} IVR not detected: {s}; heard: {text!r}"


def save_reference(dialer, name: str) -> None:
    """With IVR_RECORD=1, write the dialer's last capture to audio/<name>.wav (16-bit mono) as a new reference."""
    if not os.environ.get("IVR_RECORD"):
        return
    rate, pcm = dialer.last_audio
    with wave.open(str(AUDIO_DIR / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.asarray(pcm, dtype=np.int16).tobytes())
