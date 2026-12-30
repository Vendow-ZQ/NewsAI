"""Local Chinese forced alignment. No audio or transcripts leave this machine."""

import itertools
import logging
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from threading import Lock

import imageio_ffmpeg

MODEL = Path(__file__).resolve().parents[1] / "data/models/sensevoice"
_guard = Lock()
# Chinese characters are individual acoustic tokens. English words and numbers
# can expand to multiple spoken syllables, so keep them as single display units.
_UNIT = re.compile(r"[A-Za-z0-9]+(?:[.'-][A-Za-z0-9]+)*[%％]?|[\u3400-\u9fff]")
LOGGER = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _model():
    import onnxruntime as ort

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    session = ort.InferenceSession(
        str(MODEL / "model.int8.onnx"),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    tokens = {}
    for row in (MODEL / "tokens.txt").read_text(encoding="utf8").splitlines():
        key, idx = row.rsplit(" ", 1)
        tokens[key] = int(idx)
    return session, tokens


def _units(line):
    matches = list(_UNIT.finditer(line))
    return [
        (
            m.group(),
            line[
                m.start() if i else 0 : matches[i + 1].start()
                if i + 1 < len(matches)
                else len(line)
            ],
        )
        for i, m in enumerate(matches)
    ]


def _logits(audio):
    import kaldi_native_fbank as knf
    import numpy as np

    model, tokens = _model()
    raw = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-i",
            str(Path(audio).resolve()),
            "-map",
            "0:a:0",
            "-t",
            "301",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=45,
    ).stdout
    samples = np.frombuffer(raw, dtype="<i2")
    length = len(samples) / 16000
    if not 0.2 <= length <= 300:
        raise ValueError("录音时长无效")
    # SenseVoiceSmall expects 80-bin log filterbanks stacked seven deep at a 60ms stride.
    meta = model.get_modelmeta().custom_metadata_map
    opts = knf.FbankOptions()
    opts.frame_opts.window_type = "hamming"
    opts.frame_opts.snip_edges = False
    opts.frame_opts.dither = 0
    opts.mel_opts.num_bins = 80
    fb = knf.OnlineFbank(opts)
    for lo in range(0, len(samples), 160000):
        fb.accept_waveform(16000, samples[lo : lo + 160000].tolist())
    fb.input_finished()
    frames = np.stack([fb.get_frame(i) for i in range(fb.num_frames_ready)])
    win = int(meta["lfr_window_size"])
    step = int(meta["lfr_window_shift"])
    x = np.lib.stride_tricks.sliding_window_view(frames, (win, 80))[::step].reshape(
        -1, win * 80
    )
    mean = np.fromstring(meta["neg_mean"], sep=",", dtype=np.float32)
    scale = np.fromstring(meta["inv_stddev"], sep=",", dtype=np.float32)
    x = (x + mean) * scale

    # Chunk long material with 3 seconds of context on each side; skip the
    # model's four classification frames (language, emotion, event, ITN).
    def infer():
        for offset in range(0, len(x), 420):
            lo = max(0, offset - 50)
            part = x[lo : offset + 470]
            z = model.run(
                None,
                {
                    "x": part[None],
                    "x_length": np.array([len(part)], np.int32),
                    "language": np.array([int(meta["lang_zh"])], np.int32),
                    "text_norm": np.array([int(meta["without_itn"])], np.int32),
                },
            )[0]
            yield z[0, 4 + offset - lo : 4 + min(offset + 420, len(x)) - lo]

    return tokens, length, step / 100, infer()


def _peaks(scores, ids):
    """Viterbi on blank/character states. Score only the known transcript."""
    import numpy as np

    t, n = scores.shape
    if t < len(ids) or t * n > 14_000_000:
        raise ValueError("字数或音频过长")
    allowed = np.zeros(n, bool)
    allowed[3::2] = [a != b or a < 0 for a, b in itertools.pairwise(ids)]
    back = np.zeros((t, n), dtype=np.int8)
    prev = np.full(n, -np.inf, dtype=np.float32)
    prev[0] = 0.0
    for i, emissions in enumerate(scores):
        one = np.roll(prev, 1)
        one[0] = -np.inf
        two = np.where(allowed, np.roll(prev, 2), -np.inf)
        ways = np.stack((prev, one, two))
        back[i] = np.argmax(ways, axis=0)
        prev = np.max(ways, axis=0) + emissions
    k = n - 2 + int(prev[-1] > prev[-2])
    if not np.isfinite(prev[k]):
        raise ValueError("无法匹配脚本")
    intervals = [[] for _ in ids]
    for i in reversed(range(t)):
        if k % 2:
            intervals[k // 2].append(i)
        k -= int(back[i, k])
    return [(times[-1], times[0]) for times in intervals]


def _align(parts, audio):
    import numpy as np

    lines = [_units(line) for line in parts]
    if not lines or not all(lines):
        return []
    vocab, length, step, batches = _logits(audio)
    ids = [
        vocab.get(key, -1) if len(key) == 1 and ord(key) > 127 else -1
        for line in lines
        for key, _ in line
    ]
    if len(ids) > 2800 or sum(i > 0 for i in ids) < len(ids) * 0.45:
        return []
    cols = np.zeros(2 * len(ids) + 1, dtype=int)
    cols[1::2] = ids
    blocks = []
    greedy = []
    for logits in batches:
        greedy.extend(logits.argmax(axis=1).tolist())
        # Constrain out-of-vocabulary regions by adjacent known Chinese characters.
        # A wildcard can occupy several frames; unknown readings never count toward coverage.
        logits -= logits.max(axis=1, keepdims=True)
        scores = logits[:, cols]
        scores[:, cols < 0] = np.maximum(
            logits[:, 1:].max(axis=1, keepdims=True), logits[:, :1] - 0.3
        )
        blocks.append(scores)
    intervals = _peaks(np.concatenate(blocks), ids)
    exact = [k in greedy[a : b + 1] for k, (a, b) in zip(ids, intervals) if k > 0]
    coverage = round(sum(exact) / len(exact), 3)
    if coverage < 0.58:
        raise ValueError("录音与文稿不符")
    result = []
    offset = 0
    # CTC peaks identify token positions, not measured phoneme boundaries.
    # Pad each onset by one frame and let adjacent peaks bound the highlight.
    start_times = [max(0.0, a * step - 0.025) for a, _ in intervals] + [length]
    for line in lines:
        chars = []
        for _, text in line:
            chars.append(
                {
                    "text": text,
                    "start": round(start_times[offset], 3),
                    "end": round(start_times[offset + 1], 3),
                }
            )
            offset += 1
        result.append(
            {
                "start": result[-1]["end"] if result else 0.0,
                "end": round(
                    max(chars[-1]["start"] + 0.03, start_times[offset] - 0.03), 3
                ),
                "chars": chars,
                "method": "SenseVoice CTC",
                "coverage": coverage,
            }
        )
    result[-1]["end"] = length
    for line in result:
        line["chars"][-1]["end"] = line["end"]
    return result


def align(parts, audio):
    """Return absolute seconds for each line and display unit or [] on failure."""
    if not audio or not (MODEL / "model.int8.onnx").is_file():
        return []
    try:
        with _guard:
            return _align(parts, audio)
    except Exception as exc:  # noqa: BLE001 - optional native backend has provider-specific errors
        LOGGER.warning("本地逐字对齐不可用 (%s)", type(exc).__name__)
        return []
