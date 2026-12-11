#!/usr/bin/env python3
"""Turn the overworld sprites written by extract_sprites.py into 3D models with a running
ComfyUI server, one job per character, using a workflow saved in ComfyUI (by default
"pixel art to 3d": Qwen Image 2.1 redraws the sprite as a 3D-style render, then
Pixal3D/Trellis2 build a textured mesh from it).

    python tools/comfy_batch.py [NAME ...] [-s build/sprites] [-o build/comfy]
        [--server http://127.0.0.1:8188] [--workflow "pixel art to 3d"]
        [--post] [--blender PATH] [--prompt-file FILE] [--seed N] [--force] [--dry-run]

NAME picks sheets by name from sheets.json (default: all of them). For each one the
front-facing standing frame is cut out, scaled up with nearest-neighbour onto the
light-grey background the prompt asks for, uploaded, and queued with the prompt below.
All jobs are queued first and then collected, so ComfyUI works through them back to back.
tools/comfy_notes.json maps a sheet name to a sentence about that sprite (hair, headwear, outfit)
that is appended to the prompt, for sprites the general prompt misreads.
Each character's outputs (the redrawn image and the GLB) land in OUT/NAME/; characters
whose folder already has a .glb are skipped unless --force.

--post then runs each downloaded GLB through tools/comfy_post.py in headless Blender (texture
clean-up, 2k textures; see there), writing NAME_pp.glb beside the raw one. --blender (or
$BLENDER) names the executable.

The workflow is read from ComfyUI's saved workflows and turned into an API prompt by the
ComfyUI frontend itself (tools/comfy/export_api.mjs, headless Chrome), so edits made in
the editor apply on the next run. Needs node 22+ and Chrome; --api FILE uses an API
export made by hand ("Export (API)" in the editor) instead.

The outputs are derived from Nintendo artwork: keep them out of the repository (build/).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent

PROMPT = """\
Reinterpret the attached pixel-art sprite as a modern 3D character render.

STYLE (keep identical for every character):
- Stylized 3D, like a high-quality modern Pokémon / Nintendo Switch era game model: soft rounded forms, clean simple shapes, smooth matte materials with subtle subsurface on skin, no visible pixels or voxels.
- Faithful to the sprite: same clothing pieces, same hairstyle and accessories, same body proportions (stylized, about 3 heads tall, large head). Do not add items, logos, patterns or details that are not in the sprite.
- Colours: use the sprite's main fill colours, not its outline colours. Sprites draw a thin dark outline (black, dark brown, maroon, dark navy) around every shape; it is shading, not a material. Never turn an outline colour into hair, skin or clothing colour, and never add a red or maroon tint to hair or skin because of it. Hair takes the colour of the sprite's hair fill (the large area on the head), and stays the same shade throughout. Skin is one even natural skin tone. Headwear (hat, cap, beret, bandana, hood) is smooth fabric that covers the top of the head. The brownish-maroon pixels beside the face are ear and skin shading, never hair colour. Do not add hair the sprite does not show; a per-character CHARACTER NOTE below, when present, says what the hair and head look like.
- Eyes: proper modelled 3D eyes with white sclera, a dark brown or black iris, a pupil and a small specular highlight, like a modern stylized game character. The sprite's eyes are only a few dark pixels because of its resolution; do not copy them as solid dots or slits, and do not make them red.
- Resolution artefacts: the sprite's stair-stepped outlines and square pixel blocks are only a side effect of its low resolution, so reinterpret them as real forms. Keep the colours, silhouette and proportions, but every edge is a smooth curve and every surface is smooth. Hair is soft rounded locks with a few fine strand lines. Hats, caps and bandanas are smooth fabric with soft seams and a gentle fold, and their coloured patches become smooth printed or sewn panels with rounded corners. Clothing stripes and panels are smooth fabric with soft hems and folds. Wristbands, socks and shoes are smooth rounded shapes. No square steps, blocks, cubes, grid, checker or mosaic patterns anywhere, including on clothes and hats.
- Full body, standing in a relaxed neutral pose, facing the camera, arms at the sides.
- Camera: front view, slightly above eye level (about 15°), orthographic-looking 50-85 mm lens, character centred, entire figure visible with margin on all sides.
- Lighting: soft studio three-point lighting, key light from upper left, gentle rim light, soft contact shadow directly under the feet.
- Background: plain seamless solid light grey (#E6E6E6), no gradient, no floor line, no scenery, no text.

Output: one character, square image.
"""

NEGATIVE = ("pixelated, pixel art, pixels, voxels, voxel art, blocky, low resolution, 8-bit, 16-bit, "
            "retro game sprite, dithering, jagged edges, aliasing, mosaic, minecraft, lego bricks, "
            "square stair-stepped outlines, blocky hair, blocky hat, checkerboard, flat 2D, black dot eyes, "
            "red hair, red eyes, red skin tint, text, watermark")

NOTES_FILE = HERE / "comfy_notes.json"

BACKGROUND = (0xE6, 0xE6, 0xE6)
CANVAS = 1024      # input image size; the sprite fills about FILL of its height
FILL = 0.75


class Comfy:
    def __init__(self, url: str):
        self.url = url.rstrip("/")
        self.client_id = uuid.uuid4().hex

    def _req(self, path: str, data: bytes | None = None, headers: dict | None = None):
        req = urllib.request.Request(self.url + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{path}: HTTP {e.code}: {e.read().decode(errors='replace')[:2000]}") from None

    def get_json(self, path: str):
        return json.loads(self._req(path))

    def upload(self, png: bytes, name: str, subfolder: str) -> str:
        """Upload to ComfyUI's input folder; returns the value LoadImage takes."""
        boundary = uuid.uuid4().hex
        parts = []
        for field, value in (("subfolder", subfolder), ("type", "input"), ("overwrite", "true")):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                     f'Content-Type: image/png\r\n\r\n'.encode() + png + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        r = json.loads(self._req("/upload/image", b"".join(parts),
                                 {"Content-Type": f"multipart/form-data; boundary={boundary}"}))
        return f"{r['subfolder']}/{r['name']}" if r.get("subfolder") else r["name"]

    def queue(self, prompt: dict) -> str:
        body = json.dumps({"prompt": prompt, "client_id": self.client_id}).encode()
        r = json.loads(self._req("/prompt", body, {"Content-Type": "application/json"}))
        if r.get("node_errors"):
            raise RuntimeError(f"workflow rejected: {json.dumps(r['node_errors'])[:2000]}")
        return r["prompt_id"]

    def wait(self, prompt_id: str, poll: float = 2.0) -> dict:
        while True:
            h = self.get_json(f"/history/{prompt_id}")
            if prompt_id in h:
                entry = h[prompt_id]
                status = entry.get("status", {})
                if status.get("completed") or status.get("status_str") in ("success", "error"):
                    return entry
            time.sleep(poll)

    def view(self, f: dict) -> bytes:
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""),
                                    "type": f.get("type", "output")})
        return self._req(f"/view?{q}")


def export_api(server: str, workflow: str, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", str(HERE / "comfy" / "export_api.mjs"), "--server", server,
                    "--workflow", workflow, str(out)], check=True)
    return json.loads(out.read_text())


def post_process(blender: str, glb: Path, extra: list[str]) -> Path:
    out = glb.with_name(glb.stem + "_pp.glb")
    subprocess.run([blender, "-b", "-P", str(HERE / "comfy_post.py"), "--", str(glb), str(out), *extra],
                   check=True, stdout=subprocess.DEVNULL)
    return out


def front_frame(sheet_dir: Path, s: dict) -> Image.Image:
    """The standing, facing-down frame: cell (0, 0) of extract_sprites' grid."""
    w, h = s["width"], s["height"]
    col, row = s["grid"]["cells"][0]
    return Image.open(sheet_dir / s["file"]).convert("RGBA").crop((col * w, row * h, (col + 1) * w, (row + 1) * h))


def input_image(frame: Image.Image) -> bytes:
    """Frame trimmed to its pixels, scaled by a whole factor (crisp pixels) and centred on
    a square light-grey canvas."""
    bbox = frame.getbbox() or (0, 0, *frame.size)
    frame = frame.crop(bbox)
    k = max(1, int(CANVAS * FILL) // max(frame.size))
    big = frame.resize((frame.width * k, frame.height * k), Image.NEAREST)
    canvas = Image.new("RGB", (CANVAS, CANVAS), BACKGROUND)
    canvas.paste(big, ((CANVAS - big.width) // 2, (CANVAS - big.height) // 2), big)
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    return buf.getvalue()


def nodes_of(prompt: dict, class_type: str) -> list[str]:
    return [k for k, n in prompt.items() if n["class_type"] == class_type]


def prompt_literal(prompt: dict) -> str:
    """The text the workflow's image-edit encoder ends up with: follow its prompt input
    through pass-through nodes (switches, previews) to the literal."""
    enc = nodes_of(prompt, "TextEncodeQwenImage21")
    if len(enc) != 1:
        raise SystemExit(f"expected one TextEncodeQwenImage21 node, found {len(enc)}")
    todo, seen = [prompt[enc[0]]["inputs"]["prompt"]], set()
    while todo:
        v = todo.pop()
        if isinstance(v, str):
            return v
        if isinstance(v, list) and v[0] not in seen:
            seen.add(v[0])
            n = prompt[v[0]]
            if n["class_type"] == "ComfySwitchNode":
                key = "on_true" if n["inputs"].get("switch") is True else "on_false"
                todo.append(n["inputs"].get(key))
            else:
                todo.extend(x for k, x in n["inputs"].items() if k in ("source", "value", "on_false", "on_true"))
    raise SystemExit("couldn't find the workflow's prompt text")


def ancestors(p: dict, roots: list[str]) -> set[str]:
    keep, todo = set(), list(roots)
    while todo:
        k = todo.pop()
        if k in keep:
            continue
        keep.add(k)
        todo += [v[0] for v in p[k]["inputs"].values() if isinstance(v, list) and v[0] in p]
    return keep


def build_job(template: dict, image: str, text: str, negative: str, name: str, seed: int | None,
              cfg: float | None = None, image_only: bool = False) -> dict:
    p = json.loads(json.dumps(template))
    loads = nodes_of(p, "LoadImage")
    if len(loads) != 1:
        raise SystemExit(f"expected one LoadImage node, found {len(loads)}")
    p[loads[0]]["inputs"]["image"] = image
    # The prompt literal can be held by several nodes (the switch and the prompt
    # enhancer): replace it everywhere.
    old = prompt_literal(p)
    for n in p.values():
        for k, v in n["inputs"].items():
            if v == old:
                n["inputs"][k] = text
    for k in nodes_of(p, "TextEncodeQwenImage21"):
        p[k]["inputs"]["negative_prompt"] = negative
    for k in nodes_of(p, "SaveImageAdvanced") + nodes_of(p, "SaveImage"):
        p[k]["inputs"]["filename_prefix"] = f"gba3d/{name}/{name}"
    for k in nodes_of(p, "Save3DAdvanced") + nodes_of(p, "SaveGLB"):
        p[k]["inputs"]["filename_prefix"] = f"gba3d/{name}/{name}"
    if cfg is not None:
        # The image model's sampler: the one fed by the text encoder. (At cfg 1 the
        # negative prompt is ignored.)
        enc = set(nodes_of(p, "TextEncodeQwenImage21"))
        for k in nodes_of(p, "KSampler"):
            if p[k]["inputs"].get("positive", [None])[0] in enc:
                p[k]["inputs"]["cfg"] = cfg
    if image_only:
        keep = ancestors(p, nodes_of(p, "SaveImageAdvanced") + nodes_of(p, "SaveImage"))
        p = {k: n for k, n in p.items() if k in keep}
    if seed is not None:
        for n in p.values():
            for k in ("seed", "noise_seed", "sampling_mode.seed"):
                if isinstance(n["inputs"].get(k), int):
                    n["inputs"][k] = seed
    return p


def saved_files(entry: dict) -> list[dict]:
    """Every file a job saved to ComfyUI's output folder (previews are temp files)."""
    files = []
    for out in entry.get("outputs", {}).values():
        for v in out.values():
            if isinstance(v, list):
                files += [f for f in v if isinstance(f, dict) and "filename" in f and f.get("type") == "output"]
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="sheet names (default: all in sheets.json)")
    ap.add_argument("-s", "--sprites", type=Path, default=Path("build/sprites"))
    ap.add_argument("-o", "--out", type=Path, default=Path("build/comfy"))
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--workflow", default="pixel art to 3d", help="saved ComfyUI workflow name")
    ap.add_argument("--api", type=Path, help="use this API-format export instead of exporting the workflow")
    ap.add_argument("--prompt-file", type=Path, help="prompt text (default: the built-in one)")
    ap.add_argument("--negative", default=NEGATIVE, help="negative prompt (default: the built-in anti-pixelation one)")
    ap.add_argument("--cfg", type=float, help="cfg of the image model's sampler (workflow default 1, which ignores --negative)")
    ap.add_argument("--image-only", action="store_true", help="stop after the redrawn image, skip the 3D stages (for tuning the prompt)")
    ap.add_argument("--seed", type=int, help="override every sampler seed (default: the workflow's)")
    ap.add_argument("--post", action="store_true", help="clean up each GLB's textures with Blender (tools/comfy_post.py)")
    ap.add_argument("--post-args", default="", help='extra comfy_post.py options, e.g. "--faces 200000"')
    ap.add_argument("--blender", default=os.environ.get("BLENDER", "blender"))
    ap.add_argument("--force", action="store_true", help="redo characters that already have a .glb")
    ap.add_argument("--dry-run", action="store_true", help="write the input images and job JSON, queue nothing")
    args = ap.parse_args()

    sheets = json.loads((args.sprites / "sheets.json").read_text())
    by_name = {s["name"]: s for s in sheets}
    unknown = [n for n in args.names if n not in by_name]
    if unknown:
        raise SystemExit(f"unknown sheets: {', '.join(unknown)} (have: {', '.join(by_name)})")
    todo = [by_name[n] for n in args.names] if args.names else sheets
    if not args.force:
        todo = [s for s in todo if not any((args.out / s["name"]).glob("*.glb"))]
    if not todo:
        print("nothing to do (use --force to redo)")
        return

    text = args.prompt_file.read_text() if args.prompt_file else PROMPT
    template = json.loads(args.api.read_text()) if args.api else \
        export_api(args.server, args.workflow, args.out / "workflow.api.json")

    notes = json.loads(NOTES_FILE.read_text()) if NOTES_FILE.exists() else {}
    comfy = Comfy(args.server)
    jobs = []
    for s in todo:
        name, d = s["name"], args.out / s["name"]
        d.mkdir(parents=True, exist_ok=True)
        png = input_image(front_frame(args.sprites, s))
        (d / f"{name}_input.png").write_bytes(png)
        image = "gba3d/" + f"{name}.png" if args.dry_run else comfy.upload(png, f"{name}.png", "gba3d")
        note = notes.get(name)
        job_text = text + f"\nCHARACTER NOTE (this sprite specifically, overrides the guesses above): {note}\n" if note else text
        job = build_job(template, image, job_text, args.negative, name, args.seed, args.cfg, args.image_only)
        (d / "job.json").write_text(json.dumps(job, indent=2) + "\n")
        if args.dry_run:
            print(f"{name:28} prepared {d}", flush=True)
            continue
        pid = comfy.queue(job)
        jobs.append((name, d, pid))
        print(f"{name:28} queued {pid}", flush=True)
    if args.dry_run:
        return

    failed = []
    for name, d, pid in jobs:
        t0 = time.time()
        entry = comfy.wait(pid)
        status = entry.get("status", {})
        if status.get("status_str") == "error":
            msgs = [m[1] for m in status.get("messages", []) if m[0] == "execution_error"]
            err = msgs[0] if msgs else {}
            print(f"{name:28} FAILED in {err.get('node_type', '?')} ({err.get('node_id', '?')}): "
                  f"{err.get('exception_message', '').strip()}", file=sys.stderr)
            failed.append(name)
            continue
        files = saved_files(entry)
        for f in files:
            (d / f["filename"]).write_bytes(comfy.view(f))
        if args.post:
            for f in files:
                if f["filename"].endswith(".glb") and not f["filename"].endswith("_pp.glb"):
                    out = post_process(args.blender, d / f["filename"], args.post_args.split())
                    files.append({"filename": out.name})
        print(f"{name:28} done after {time.time() - t0:.0f}s: {', '.join(f['filename'] for f in files)}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
