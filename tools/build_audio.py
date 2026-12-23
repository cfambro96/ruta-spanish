#!/usr/bin/env python3
"""Build the app's audio from the recorded takes in tools/source.

Each take holds phrases separated by ~1.5 s of silence, in the same order as
phrases.js. Output, for level L and phrase NN:
  audio/lL-NN-en.mp3, -es, -slow   single clips, used by scored practice
  audio/lL-NN.mp3  listen-only track: English, Spanish, your turn, slow, your turn, Spanish
                 (the repeat pauses are part of the track, so playback never stops)
  audio/wL-NN.mp3  picture words for the games
  audio/cue-*.mp3  spoken feedback, in the order of CUES below

Needs ffmpeg and numpy.  Run: python3 tools/build_audio.py [first level]
"""
import pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np

SR = 44100
ROOT = pathlib.Path(__file__).resolve().parent.parent
CUES = {'es': ['go', 'good1', 'good2', 'good3', 'again', 'next'],
        'en': ['done', 'silent', 'placement', 'test', 'pass', 'fail', 'placed', 'retry']}

def decode(path, *filters):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), *filters, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()

def encode(x, path, rate='64k'):
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                    '-b:a', rate, '-map_metadata', '-1', str(path)], input=x.astype(np.float32).tobytes(), check=True)

def slow(x, tempo=0.75):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                        '-af', f'atempo={tempo}', '-f', 'f32le', '-'], input=x.tobytes(), check=True, capture_output=True)
    return np.frombuffer(r.stdout, np.float32).copy()

def split(x, want, gap=1.2, pad=0.08):
    """Cut a take at every silence longer than `gap` seconds."""
    hop = SR // 100
    rms = np.sqrt(np.mean(x[:len(x) // hop * hop].reshape(-1, hop) ** 2, axis=1))
    loud = np.flatnonzero(rms > 0.006)
    cuts = np.flatnonzero(np.diff(loud) > gap * 100)
    starts, ends = np.r_[loud[0], loud[cuts + 1]], np.r_[loud[cuts], loud[-1]]
    assert len(starts) == want, f'expected {want} phrases, found {len(starts)}'
    out = []
    for a, b in zip(starts, ends):
        c = x[max(0, int(a * hop - pad * SR)):int((b + 1) * hop + pad * SR)].copy()
        n = int(0.02 * SR); c[:n] *= np.linspace(0, 1, n); c[-n:] *= np.linspace(1, 0, n)
        level = np.sqrt(np.mean(c[np.abs(c) > 0.01] ** 2))      # even loudness across phrases
        out.append((c * min(0.14 / level, 0.95 / np.abs(c).max())).astype(np.float32))
    return out

def quiet(sec): return np.zeros(int(sec * SR), np.float32)

def takes(n, lang):
    """Level 1 is two takes of 16, levels 2-10 one take of 30 each, levels 11-30 four levels to a take of 120."""
    cut = lambda name, k: split(decode(ROOT / f'tools/source/{lang}-{name}.mp3'), k)
    if n == 1: return cut(1, 16) + cut(2, 16)
    if n <= 10: return cut(f'L{n:02d}', 30)
    first = n - (n - 11) % 4
    return cut(f'L{first}-{first + 3}', 120)[(n - first) * 30:(n - first + 1) * 30]

def level(n):
    en, es = takes(n, 'en'), takes(n, 'es')
    rng = np.random.default_rng(n)
    for i, (e, s) in enumerate(zip(en, es), 1):
        sl = slow(s)
        turn = lambda clip: quiet(len(clip) / SR * 1.2 + 1.5)
        t = np.concatenate([quiet(.4), e, quiet(.7), s, turn(s), sl, turn(sl), s, quiet(1.1)])
        t += rng.normal(0, 0.0005, len(t)).astype(np.float32)    # inaudible (-66 dB) floor: some car stereos mute on pure silence
        base = ROOT / f'audio/l{n}-{i:02d}'
        encode(t, f'{base}.mp3', '48k')
        for kind, clip in (('en', e), ('es', s), ('slow', sl)): encode(clip, f'{base}-{kind}.mp3')
    return f'level {n}: {len(en)} phrases'

def main(first=1):
    """Pass a level number to rebuild only from that level up."""
    (ROOT / 'audio').mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(level, range(first, 31)): print(line)
    words = sum((split(decode(ROOT / f'tools/source/words-{i}.mp3'), k) for i, k in ((1, 36), (2, 36), (3, 48), (4, 120), (5, 120))), [])
    for i, w in enumerate(words): encode(w, ROOT / f'audio/w{i // 12 + 1}-{i % 12 + 1:02d}.mp3')
    for lang, names in CUES.items():
        for name, clip in zip(names, split(decode(ROOT / f'tools/source/cues-{lang}.mp3'), len(names))):
            encode(clip, ROOT / f'audio/cue-{name}.mp3')

if __name__ == '__main__':
    main(*map(int, sys.argv[1:]))
