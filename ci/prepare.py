"""Step 1 of a render: turn the 3 things you sent (script, plan.json, voice) into a ready clip + the list of chunks.

    python ci/prepare.py <job_dir> <fps> <chunk_seconds>

<job_dir> holds: script.txt, plan.json, voice.<ext>.  Writes bounce/clips/v/..., ci_out/matrix.json, ci_out/check.txt
"""
import difflib
import json
import os
import re
import subprocess
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
job, fps, chunk_s = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
CLIP = os.path.join(ROOT, "bounce", "clips", "v")
OUT = os.path.join(ROOT, "ci_out")
os.makedirs(os.path.join(CLIP, "audio"), exist_ok=True)
os.makedirs(OUT, exist_ok=True)
STUB = open(os.path.join(ROOT, "ci", "story_stub.py")).read()


def sh(*a):
    subprocess.run(list(a), check=True)


def toks(text):
    return [w for w in text.split() if w.strip()]


def norm(w):
    return re.sub(r"[^\w']", "", w.casefold())


# ---- files
plan = json.load(open(os.path.join(job, "plan.json"), encoding="utf8"))
open(os.path.join(CLIP, "plan.json"), "w", encoding="utf8").write(json.dumps(plan, ensure_ascii=False, indent=1))
words = [w for b in plan["beats"] for w in toks(b["text"])]
open(os.path.join(CLIP, "script.txt"), "w", encoding="utf8").write(" ".join(words))
open(os.path.join(CLIP, "story.py"), "w").write(STUB)
voice = [os.path.join(job, f) for f in os.listdir(job) if f.startswith("voice.")][0]
wav = os.path.join(CLIP, "audio", "vo.wav")
sh("ffmpeg", "-v", "error", "-y", "-i", voice, "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", wav)
w = wave.open(wav)
dur = w.getnframes() / w.getframerate()
w.close()
print("voice: %.2f s, script: %d words" % (dur, len(words)))

# ---- word timings (works for any language: Whisper finds when every word is spoken)
heard = []
try:
    from faster_whisper import WhisperModel
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    segs, info = model.transcribe(wav, word_timestamps=True, vad_filter=False, beam_size=5)
    for s in segs:
        for x in (s.words or []):
            heard.append((x.word.strip(), float(x.start), float(x.end)))
    print("language heard:", info.language, " words heard:", len(heard))
except Exception as e:                                   # no whisper: fall back to an even spread
    print("whisper failed (%s): spreading words evenly" % e)

times = [None] * len(words)
if heard:
    sm = difflib.SequenceMatcher(a=[norm(x) for x in words], b=[norm(h[0]) for h in heard], autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            _, s0, e0 = heard[blk.b + k]
            times[blk.a + k] = [s0, e0]
# fill the gaps: interpolate between the neighbours that are known
known = [i for i, t in enumerate(times) if t]
if not known:
    lead, tail = 0.15, dur - 0.2
    step = (tail - lead) / max(1, len(words))
    times = [[lead + i * step, lead + (i + 1) * step * 0.9] for i in range(len(words))]
else:
    first, last = known[0], known[-1]
    t_start = times[first][0]
    t_end = times[last][1]
    prev_i, prev_t = -1, max(0.0, t_start - 0.05 * first)
    for i in range(len(words)):
        if times[i]:
            prev_i, prev_t = i, times[i][1]
            continue
        nxt = next((j for j in range(i, len(words)) if times[j]), None)
        a0 = prev_t
        b0 = times[nxt][0] if nxt is not None else min(dur, t_end + 0.4 * (len(words) - i))
        n = (nxt if nxt is not None else len(words)) - (prev_i + 1)
        k = i - (prev_i + 1)
        step = (b0 - a0) / max(1, n)
        times[i] = [a0 + k * step, a0 + (k + 0.9) * step]
for i in range(1, len(times)):                          # strictly increasing starts
    if times[i][0] <= times[i - 1][0]:
        times[i][0] = times[i - 1][0] + 0.02
        times[i][1] = max(times[i][1], times[i][0] + 0.05)
times = [[round(a, 3), round(b, 3)] for a, b in times]
json.dump(dict(words=words, times=times, duration=round(dur + 0.4, 3)),
          open(os.path.join(CLIP, "timings.json"), "w"), ensure_ascii=False)

# ---- check the staging (report only; the render goes on)
env = dict(os.environ, STORY_FPS=str(fps), PYTHONIOENCODING="utf8")
r = subprocess.run([sys.executable, os.path.join(ROOT, "make_video.py"), "check", "v"], capture_output=True,
                   text=True, env=env, cwd=ROOT)
open(os.path.join(OUT, "check.txt"), "w", encoding="utf8").write(r.stdout + "\n" + r.stderr)
print(r.stdout[-3000:])
if r.returncode not in (0, 1) and "Traceback" in r.stderr:
    print(r.stderr[-3000:])
    sys.exit("the plan could not be built: see above")

# ---- chunks: each story beat is split into pieces of <= chunk_s seconds, every piece = one parallel job
sys.path.insert(0, os.path.join(ROOT, "bounce", "tools"))
os.environ["STORY_FPS"] = str(fps)
import plan_story  # noqa: E402
FPS, SEGMENTS, frames_of, build = plan_story.load(CLIP)
per = int(round(chunk_s * fps))
matrix = []
for si, (name, t0, t1, set_name, fn) in enumerate(SEGMENTS):
    f0, f1 = frames_of(t0, t1)
    n = f1 - f0
    pieces = max(1, round(n / per))
    size = -(-n // pieces)
    a = 1
    while a <= n:
        b = min(n, a + size - 1)
        matrix.append(dict(seg=si, a=a, b=b, f0=f0, idx=len(matrix)))
        a = b + 1
total = sum(m["b"] - m["a"] + 1 for m in matrix)
json.dump(dict(include=matrix, total_frames=total, fps=fps, duration=dur), open(os.path.join(OUT, "matrix.json"), "w"))
print("chunks: %d  frames: %d  (%.1f s of video at %d fps)" % (len(matrix), total, total / fps, fps))
