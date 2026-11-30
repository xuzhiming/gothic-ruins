"""Update the wall maps in the optimized GLB without re-encoding its meshes.

Run src/make_textures.py first. This works on the checked-in T31 asset as well as
a previously updated copy, including its shared chimney normal and Meshopt data.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile

from PIL import Image


WALL_MAPS = {"decal_grime", "brick_bare_n"}
for material in ("brick", "brick_bare", "plaster", "plaster_b", "plaster_c", "plaster_d"):
    WALL_MAPS.update((material, material + "_n", material + "_r"))


def webp(path, name):
    output = BytesIO()
    with Image.open(path / (name + ".png")) as image:
        if name.endswith("_r"):
            # Wet/dry variation is broad. Normal maps carry the high-frequency relief.
            image = image.resize((512, 512), Image.Resampling.LANCZOS)
        quality = 89 if name.endswith("_n") else 84
        image.save(output, "WEBP", quality=quality, method=4)
    return output.getvalue()


def update(source, destination, texture_dir):
    data = source.read_bytes()
    magic, version, total, size, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, total, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("Expected a glTF 2 binary asset")
    doc = json.loads(data[20:20 + size])
    bin_size, bin_kind = struct.unpack_from("<I4s", data, 20 + size)
    if bin_kind != b"BIN\0" or 28 + size + bin_size != len(data):
        raise ValueError("Expected one embedded GLB buffer")
    old_buffer = memoryview(data)[28 + size:]
    views = doc["bufferViews"]
    images = {image["name"]: image for image in doc["images"]}
    bare = next(mat for mat in doc["materials"] if mat["name"] == "Brick_bare")
    if "brick_bare_n" not in images:
        # The original normal is also referenced by Brick_red. Give bare walls a dedicated map.
        normal = bare["normalTexture"]
        texture = dict(doc["textures"][normal["index"]])
        image = {"name": "brick_bare_n", "mimeType": "image/webp", "bufferView": len(views)}
        views.append({"buffer": 0})
        texture["extensions"] = {"EXT_texture_webp": {"source": len(doc["images"])}}
        normal["index"] = len(doc["textures"])
        doc["textures"].append(texture)
        doc["images"].append(image)
        images["brick_bare_n"] = image
    replacements = {images[name]["bufferView"]: webp(texture_dir, name) for name in sorted(WALL_MAPS)}

    new_buffer = bytearray()

    def append(view, replacement=None):
        if replacement is None:
            offset, length = view.get("byteOffset", 0), view["byteLength"]
            replacement = old_buffer[offset:offset + length]
            if len(replacement) != length:
                raise ValueError("GLB buffer view exceeds the binary chunk")
        view.update(byteOffset=len(new_buffer), byteLength=len(replacement))
        new_buffer.extend(replacement)
        new_buffer.extend(b"\0" * (-len(new_buffer) % 4))

    for index, view in enumerate(views):
        if view["buffer"] == 0:
            append(view, replacements.get(index))
        meshopt = view.get("extensions", {}).get("EXT_meshopt_compression")
        if meshopt and meshopt["buffer"] == 0:
            append(meshopt)
    doc["buffers"][0]["byteLength"] = len(new_buffer)
    packed = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    packed += b" " * (-len(packed) % 4)

    with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        output.write(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(packed) + len(new_buffer), len(packed), b"JSON"))
        output.write(packed)
        output.write(struct.pack("<I4s", len(new_buffer), b"BIN\0"))
        output.write(new_buffer)
    updated = Path(output.name)
    updated.chmod(0o644)
    updated.replace(destination)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--textures", type=Path, default=Path(__file__).resolve().parents[1] / "tex")
    args = cli.parse_args()
    update(args.source, args.destination, args.textures)
