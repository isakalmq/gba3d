#!/usr/bin/env python3
# Generate a texture for the models with an image model, Muse Image 2 on OpenRouter by default:
#
#   python3 tools/blender/interior/texgen.py OUT.jpg "prompt" [--ref IMG]... \
#       [--model meta/muse-image-2] [--size 1024x1024] [--quality low] [--n 1] \
#       [--transparent] [--tileable] [--resize 512]
#
# OUT's extension picks the format (.jpg, .png, .webp). Next to OUT it writes OUT.json with
# the prompt and settings, so a texture can be regenerated or varied later. --ref sends
# images along, e.g. an upscaled crop of the GBA sprite to follow. Muse copies
# a sprite's pixels into the texture, also when told not to: for a plain material, describe
# the colours in words and leave --ref out.
# --n N writes OUT_1 .. OUT_N to choose from. --tileable cross-fades the edges so the image
# repeats without a seam, --resize scales it down (both need Pillow and numpy).
#
# A model with a slash in its name (meta/muse-image-2) goes to OpenRouter, any other
# (gpt-image-2.6-flare) to OpenAI. --quality and --transparent are OpenAI's only.
#
# Cost: Muse is about $0.01 an image. OpenAI charges by quality and size, from about $0.025.
# Most of a room's bill is retries and variants: use --n only when asked, and OpenAI's
# --quality medium or high only for pictures the player looks at (a painting, a poster, a
# screen) that Muse doesn't get right. Each call's token usage is saved in OUT.json and added to
# textures/usage.jsonl, so a room's spend can be totalled.
#
# The key comes from OPENROUTER_API_KEY or OPENAI_API_KEY; in a Claude Code cloud
# session the network proxy adds it, so no key is needed there.
import argparse
import base64
import datetime
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid

OPENAI = "https://api.openai.com/v1/images/"
OPENROUTER = "https://openrouter.ai/api/v1/images"

p = argparse.ArgumentParser()
p.add_argument("out")
p.add_argument("prompt")
p.add_argument("--ref", action="append", default=[])
p.add_argument("--model", default="meta/muse-image-2")
p.add_argument("--size", default="1024x1024")
p.add_argument("--quality", choices=["low", "medium", "high", "auto"])
p.add_argument("--n", type=int, default=1)
p.add_argument("--transparent", action="store_true")
p.add_argument("--tileable", action="store_true")
p.add_argument("--resize", type=int, default=0)
args = p.parse_args()
openrouter = "/" in args.model
if openrouter and (args.quality or args.transparent):
    sys.exit("--quality and --transparent need an OpenAI model, such as --model gpt-image-2.6-flare")
if not openrouter and not args.quality:
    args.quality = "low"
if args.quality == "high" or args.n > 1:
    print("note: high quality or several images cost several times a single one", file=sys.stderr)

ext = os.path.splitext(args.out)[1].lower().lstrip(".")
fmt = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}[ext]
if args.transparent and fmt == "jpeg":
    sys.exit("a transparent background needs .png or .webp")
fields = {
    "model": args.model,
    "prompt": args.prompt,
    "size": args.size,
    "n": str(args.n),
    "output_format": fmt,
}
if args.quality:
    fields["quality"] = args.quality
if args.transparent:
    fields["background"] = "transparent"
key = os.environ.get("OPENROUTER_API_KEY" if openrouter else "OPENAI_API_KEY", "sk-from-proxy")
headers = {"Authorization": "Bearer " + key}


def data_url(path):
    with open(path, "rb") as f:
        return f"data:{mimetypes.guess_type(path)[0] or 'image/png'};base64," + base64.b64encode(f.read()).decode()


if openrouter:
    payload = dict(fields, n=args.n, response_format="b64_json")
    if args.ref:
        payload["input_references"] = [{"type": "image_url", "image_url": {"url": data_url(r)}} for r in args.ref]
    headers["Content-Type"] = "application/json"
    req = urllib.request.Request(OPENROUTER, data=json.dumps(payload).encode(), headers=headers, method="POST")
elif args.ref:
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for path in args.ref:
        mime = mimetypes.guess_type(path)[0] or "image/png"
        with open(path, "rb") as f:
            data = f.read()
        body += (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; '
                f'filename="{os.path.basename(path)}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode()
            + data
            + b"\r\n"
        )
    body += f"--{boundary}--\r\n".encode()
    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(OPENAI + "edits", data=body, headers=headers, method="POST")
else:
    payload = dict(fields, n=args.n)
    headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        OPENAI + "generations", data=json.dumps(payload).encode(), headers=headers, method="POST"
    )

try:
    with urllib.request.urlopen(req, timeout=600) as r:
        resp = json.load(r)
except urllib.error.HTTPError as e:
    sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:2000]}")


def post(path):
    if not (args.tileable or args.resize):
        return
    import numpy as np
    from PIL import Image

    im = Image.open(path)
    mode = im.mode
    a = np.asarray(im.convert("RGBA" if "A" in mode else "RGB")).astype(np.float32)
    if args.tileable:
        h, w = a.shape[:2]
        rolled = np.roll(np.roll(a, h // 2, 0), w // 2, 1)
        # weight 1 in the middle, 0 at the edges (where the rolled copy wraps seamlessly)
        band = 0.25
        wx = np.clip(np.minimum(np.arange(w), w - 1 - np.arange(w)) / (w * band), 0, 1)
        wy = np.clip(np.minimum(np.arange(h), h - 1 - np.arange(h)) / (h * band), 0, 1)
        m = np.minimum.outer(wy, wx)[..., None]
        m = m * m * (3 - 2 * m)
        a = a * m + rolled * (1 - m)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if args.resize:
        im = im.resize((args.resize, round(args.resize * im.height / im.width)), Image.LANCZOS)
    im.save(path, quality=92) if fmt == "jpeg" else im.save(path)


stem, _ = os.path.splitext(args.out)
os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
written = []
for i, d in enumerate(resp["data"]):
    path = args.out if args.n == 1 else f"{stem}_{i + 1}.{ext}"
    with open(path, "wb") as f:
        f.write(base64.b64decode(d["b64_json"]))
    post(path)
    meta = {
        "prompt": args.prompt,
        "model": args.model,
        "size": args.size,
        "quality": args.quality,
        "refs": [os.path.basename(r) for r in args.ref],
        "transparent": args.transparent,
        "tileable": args.tileable,
        "resize": args.resize,
        "revised_prompt": d.get("revised_prompt"),
        "usage": resp.get("usage"),
        "created": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
    }
    with open(os.path.splitext(path)[0] + ".json", "w") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    written.append(path)
# one line per call, so a room's spend can be totalled
ledger = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", "usage.jsonl")
with open(ledger, "a") as f:
    f.write(
        json.dumps(
            {
                "out": os.path.basename(args.out),
                "model": args.model,
                "quality": args.quality,
                "size": args.size,
                "n": args.n,
                "refs": len(args.ref),
                "usage": resp.get("usage"),
                "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
            }
        )
        + "\n"
    )
print("wrote", " ".join(written), "| usage", json.dumps(resp.get("usage")))
