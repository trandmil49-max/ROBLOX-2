"""Step 2 (runs on many machines at once): draw one chunk of the video -> grade -> captions -> chunk_<idx>.mp4

    python ci/render_chunk.py <seg> <a> <b> <f0> <idx> <fps> <samples> <quality>
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
seg, a, b, f0, idx, fps, samples, quality = sys.argv[1:9]
seg, a, b, f0, idx, fps, samples = int(seg), int(a), int(b), int(f0), int(idx), int(fps), int(samples)
CLIP = os.path.join(ROOT, "bounce", "clips", "v")
OUT = os.path.join(ROOT, "ci_out", "chunk_%03d" % idx)
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
t_start = time.time()
env = dict(os.environ, STORY_FPS=str(fps), SEG=str(seg), PYTHONIOENCODING="utf8")
cmd = [sys.executable, os.path.join(ROOT, "bounce", "run.py"), os.path.join(CLIP, "story.py"), "--fps", str(fps),
       "--res", os.environ.get("RES", "1080x1920"), "--samples", str(samples), "--sheet-only", "--out", OUT,
       "--frames", "%d-%d" % (a, b), "--quality", quality]
r = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=ROOT)
fdir = os.path.join(OUT, "frames")
got = sorted(glob.glob(os.path.join(fdir, "*.png")))
print("blender done in %.0f s, frames: %d / %d" % (time.time() - t_start, len(got), b - a + 1), flush=True)
if len(got) < b - a + 1:
    print(r.stdout[-3000:], r.stderr[-3000:])
    sys.exit("chunk %d failed" % idx)

# colour grade (same look as the engine)
sys.path.insert(0, os.path.join(ROOT, "bounce", "tools"))
import grade  # noqa: E402
grade.grade_files([(f, f) for f in got], "vivid")

# one-word captions, timed on the whole video, shifted to this chunk
import post  # noqa: E402
tm = json.load(open(os.path.join(CLIP, "timings.json"), encoding="utf8"))
words, times = tm["words"], tm["times"]
upper = os.environ.get("CAPTION_UPPER", "0") == "1"
base = f0 / fps
caps = []
for k, w in enumerate(words):
    t0 = times[k][0]
    t1 = times[k + 1][0] if k + 1 < len(words) else tm["duration"]
    text = w.strip('".,!?;:¿¡…()-–—«»“”').strip()
    text = text.upper() if upper else text.lower()
    if text:
        caps.append([t0 - base, t1 - base, text, "word"])
# the engine numbers frames by file name: our files are named by the frame number inside the beat (a..b),
# post.captions turns that into time = (n-1)/fps, so shift by the beat's own offset: file n <-> beat time (n-1)/fps
post.captions(fdir, dict(fps=fps, captions=caps, effects=[]))

# encode this chunk (frames a..b are named by their number, so start at a)
mp4 = os.path.join(ROOT, "ci_out", "chunk_%03d.mp4" % idx)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-start_number", str(a), "-i",
                os.path.join(fdir, "%04d.png"), "-frames:v", str(b - a + 1), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "15", "-preset", "fast", "-g", str(fps), "-r", str(fps), mp4], check=True)
shutil.rmtree(OUT, ignore_errors=True)
print("chunk %d ready: %s  (%.0f s total)" % (idx, mp4, time.time() - t_start))
