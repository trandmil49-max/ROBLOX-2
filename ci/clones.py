"""Makes the 4 Turkish stand-in characters (copies of existing ones) after the engine is unpacked.
Replace them with your own look later (see KURULUM.md, 'Karakter')."""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = {"kasap_haci": ("lunchlady", "Haci the butcher (white apron)"),
     "cirak_ali": ("red", "Ali the apprentice (red top)"),
     "hacer_teyze": ("grandma", "Aunt Hacer (older lady)"),
     "nazim_usta": ("principal", "Master Nazim (older man, dark vest)")}
for n, (src, role) in M.items():
    dst = os.path.join(ROOT, "assets", "avatars_classic", n)
    if not os.path.isdir(dst):
        shutil.copytree(os.path.join(ROOT, "assets", "avatars_classic", src), dst)
    s = json.load(open(os.path.join(ROOT, "avatars_classic", src + ".json")))
    s["name"], s["role"] = n, role
    json.dump(s, open(os.path.join(ROOT, "avatars_classic", n + ".json"), "w"), indent=2)
    p = os.path.join(dst, "avatar.json")
    a = json.load(open(p))
    if "name" in a:
        a["name"] = n
    json.dump(a, open(p, "w"), indent=2)
print("clones ready")
