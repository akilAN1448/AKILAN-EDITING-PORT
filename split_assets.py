import os, re, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import quote

LIMIT = 95 * 1000 * 1000   # 100 MB-க்கு கொஞ்சம் கீழே
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp"}
MEDIA = VIDEO | IMAGE | {".gif", ".svg", ".mp3", ".wav", ".ogg", ".pdf",
                         ".woff", ".woff2", ".ttf", ".otf", ".zip", ".glb"}
TEXT = {".html", ".htm", ".css", ".js", ".json"}

src = Path(__file__).resolve().parent
out = src.parent / (src.name + "_ready")
if not (src / "assets").is_dir():
    sys.exit("index.html மற்றும் assets folder இருக்கும் இடத்தில் இந்த script-ஐ வைக்கவும்.")
if out.exists():
    sys.exit(f"{out} ஏற்கனவே உள்ளது. அதை நீக்கிவிட்டு மீண்டும் run செய்யவும்.")
shutil.copytree(src, out, ignore=shutil.ignore_patterns(".git", "*.py"))

def compress_video(f):
    secs = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "csv=p=0", str(f)]))
    kbps = int(LIMIT * 0.9 * 8 / secs / 1000) - 128
    if kbps < 100:
        return f
    new = f.with_name(f.stem + "_small.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-c:v", "libx264",
        "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", str(new)], check=True)
    return new

def compress_image(f):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    while f.stat().st_size > LIMIT:
        im = Image.open(f)
        im.resize((int(im.width * 0.8), int(im.height * 0.8))).save(f, quality=85)
    return f

moves, failed = {}, []          # பழைய path -> புதிய path
files = [f for f in (out / "assets").rglob("*") if f.is_file() and f.suffix.lower() in MEDIA]
ready = []
for f in files:
    old = f.relative_to(out)
    if f.stat().st_size > LIMIT:
        try:
            ext = f.suffix.lower()
            new = compress_video(f) if ext in VIDEO else compress_image(f) if ext in IMAGE else f
            if new != f and new.stat().st_size <= LIMIT:
                f.unlink()
                f = new
        except Exception as e:
            print("Compress error:", old, e)
    if f.stat().st_size > LIMIT:
        failed.append(str(old))
    else:
        ready.append((old, f))

bins = []                       # [size, files]
for old, f in sorted(ready, key=lambda x: -x[1].stat().st_size):
    size = f.stat().st_size
    b = next((b for b in bins if b[0] + size <= LIMIT), None)
    if b is None:
        b = [0, []]
        bins.append(b)
    b[0] += size
    b[1].append((old, f))

for i, (size, items) in enumerate(bins, 1):
    folder = out / "assets" / f"part{i}"
    folder.mkdir(exist_ok=True)
    for n, (old, f) in enumerate(items):
        dest = folder / f.name
        if dest.exists():
            dest = folder / f"{n}_{f.name}"
        shutil.move(str(f), dest)
        moves[old.as_posix()] = dest.relative_to(out).as_posix()
    print(f"part{i}: {size / 1e6:.1f} MB")

for t in [p for p in out.rglob("*") if p.is_file() and p.suffix.lower() in TEXT]:
    # CSS path அதன் folder-ஐ பொறுத்தது; HTML/JS path site root அல்லது page folder-ஐ பொறுத்தது
    base = t.parent if t.suffix.lower() in {".css", ".html", ".htm"} else out
    table = {}
    for old, new in moves.items():
        o = Path(os.path.relpath(out / old, base)).as_posix()
        n = Path(os.path.relpath(out / new, base)).as_posix()
        table[o] = n
        table[quote(o)] = quote(n)
    if not table:
        continue
    keys = "|".join(map(re.escape, sorted(table, key=len, reverse=True)))
    pat = re.compile(r"""(?<=["'(=\s,])(\./)?(""" + keys + r""")(?=["')\s,?#>])""")
    text = t.read_text(encoding="utf-8", errors="surrogateescape")
    changed = pat.sub(lambda m: (m.group(1) or "") + table[m.group(2)], text)
    if changed != text:
        t.write_text(changed, encoding="utf-8", errors="surrogateescape")

print("\nமுடிந்தது:", out)
if failed:
    print("95 MB-க்கு கீழே வராத files:", *failed, sep="\n  ")
