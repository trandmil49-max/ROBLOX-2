"""Step 3: join the chunks in order, add voice (80 %) and music (20 %), write final.mp4

    python ci/join.py <chunks_dir> <music.mp3> <out.mp4>
"""
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
chunks_dir, music, out = sys.argv[1:4]
files = sorted(glob.glob(os.path.join(chunks_dir, "**", "chunk_*.mp4"), recursive=True))
print("chunks:", len(files))
lst = os.path.join(ROOT, "ci_out", "list.txt")
open(lst, "w").write("".join("file '%s'\n" % os.path.abspath(f) for f in files))
silent = os.path.join(ROOT, "ci_out", "silent.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
vo = os.path.join(ROOT, "bounce", "clips", "v", "audio", "vo.wav")
dur = json.load(open(os.path.join(ROOT, "bounce", "clips", "v", "timings.json")))["duration"]
fade = max(0.0, dur - 1.5)
flt = ("[1:a]volume=0.8,apad[v];"
       "[2:a]atrim=0:%.3f,volume=0.2,afade=t=out:st=%.3f:d=1.5[m];"
       "[v][m]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]" % (dur, fade))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", vo, "-stream_loop", "-1", "-i", music,
                "-filter_complex", flt, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-t", "%.3f" % dur, "-movflags", "+faststart", out], check=True)
print("final:", out, os.path.getsize(out) // 1024 // 1024, "MB")
