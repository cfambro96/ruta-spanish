#!/usr/bin/env python3
"""Build the app's audio from the recorded takes in tools/source.

Each take holds 16 phrases separated by ~1.5 s of silence, in the same order as
RAW in index.html. Output, per phrase NN:
  audio/NN-en.mp3, NN-es.mp3, NN-slow.mp3   single clips, used by scored practice
  audio/NN.mp3   listen-only track: English, Spanish, your turn, slow, your turn, Spanish
                 (the repeat pauses are part of the track, so playback never stops)
  audio/cue-*.mp3  spoken feedback, in the order of CUES below

Needs ffmpeg and numpy.  Run: python3 tools/build_audio.py
"""
import pathlib, subprocess
import numpy as np

SR = 44100
ROOT = pathlib.Path(__file__).resolve().parent.parent
CUES = {'es': ['go', 'good1', 'good2', 'good3', 'again', 'next'],
        'en': ['done', 'silent', 'placement', 'test', 'pass', 'fail', 'placed', 'retry']}
rng = np.random.default_rng(1)

def decode(path, *filters):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), *filters, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()

def encode(x, path):
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                    '-b:a', '64k', '-map_metadata', '-1', str(path)], input=x.astype(np.float32).tobytes(), check=True)

def slow(x, tempo=0.75):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                        '-af', f'atempo={tempo}', '-f', 'f32le', '-'], input=x.tobytes(), check=True, capture_output=True)
    return np.frombuffer(r.stdout, np.float32).copy()

def split(x, want=16, gap=1.2, pad=0.08):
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

def main():
    takes = {l: sum((split(decode(ROOT / f'tools/source/{l}-{i}.mp3')) for i in (1, 2)), []) for l in ('en', 'es')}
    (ROOT / 'audio').mkdir(exist_ok=True)
    total = 0
    for i, (en, es) in enumerate(zip(takes['en'], takes['es']), 1):
        sl = slow(es)
        turn = lambda clip: quiet(len(clip) / SR * 1.2 + 1.5)
        t = np.concatenate([quiet(.4), en, quiet(.7), es, turn(es), sl, turn(sl), es, quiet(1.1)])
        t += rng.normal(0, 0.0005, len(t)).astype(np.float32)    # inaudible (-66 dB) floor: some car stereos mute on pure silence
        encode(t, ROOT / f'audio/{i:02d}.mp3')
        for kind, clip in (('en', en), ('es', es), ('slow', sl)): encode(clip, ROOT / f'audio/{i:02d}-{kind}.mp3')
        total += len(t) / SR
        print(f'{i:02d}  en {len(en)/SR:.2f}s  es {len(es)/SR:.2f}s  track {len(t)/SR:.1f}s')
    for lang, names in CUES.items():
        for name, clip in zip(names, split(decode(ROOT / f'tools/source/cues-{lang}.mp3'), len(names))):
            encode(clip, ROOT / f'audio/cue-{name}.mp3')
    print(f'total {total/60:.1f} min')

if __name__ == '__main__':
    main()
