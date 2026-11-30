"""Compare project textures with Blender KTX2 output (one mip level; not production-ready).

Run: Blender -b -P work/blender/test_ktx2_textures.py
"""
import json
import math
import struct
import time
from pathlib import Path
from types import SimpleNamespace
import bpy
import numpy as np
from io_scene_gltf2.io.exp.ktx import KtxEncoder
from io_scene_gltf2.io.imp.gltf2_io_ktx import KtxDecoder

root = Path(__file__).resolve().parents[2]
public = root / 'outputs/stadium-pilot/public'
out = root / 'work/exports/ktx2-trial'
out.mkdir(parents=True, exist_ok=True)
settings = {}
decoder = SimpleNamespace()
results = []
textures = [
    ('sports-turf.webp', False),
    ('concrete-diff.webp', False),
    ('grass-normal.webp', True),
    ('track-normal.jpg', True),
]
for filename, is_data in textures:
    image = bpy.data.images.load(str(public / filename), check_existing=False)
    if is_data:
        image.colorspace_settings.name = 'Non-Color'
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    target = out / (Path(filename).stem + ('.uastc.ktx2' if is_data else '.etc1s.ktx2'))
    start = time.monotonic()
    result = KtxEncoder.encode_file(
        settings, target, pixels, width, height, 4,
        quality=95, is_data=is_data, compress=6 if is_data else 0,
    )
    if result:
        raise RuntimeError(f'{filename}: encoding error {result}')
    duration = round(time.monotonic() - start, 2)
    w, h, decoded = KtxDecoder.decode_file(decoder, target)
    if (w, h) != (width, height):
        raise ValueError(f'{filename}: wrong dimensions')
    decoded = np.asarray(decoded, dtype=np.float32).reshape(-1, 4)
    original = pixels.reshape(-1, 4)
    error = decoded[:, :3] - original[:, :3]
    mse = float(np.mean(error * error))
    with target.open('rb') as file:
        header = file.read(48)
    data = {
        'source': filename,
        'output': target.name,
        'format': 'UASTC+zstd' if is_data else 'ETC1S',
        'source_bytes': (public / filename).stat().st_size,
        'output_bytes': target.stat().st_size,
        'width': width,
        'height': height,
        'mip_levels': struct.unpack_from('<I', header, 40)[0],
        'seconds': duration,
        'mae_rgb_8bit': round(float(np.mean(np.abs(error))) * 255, 3),
        'mean_error_rgb_8bit': [round(float(value) * 255, 3) for value in np.mean(error, axis=0)],
        'psnr_rgb_db': round(-10 * math.log10(mse), 2) if mse else None,
    }
    if is_data:
        a = original[:, :3] * 2 - 1
        b = decoded[:, :3] * 2 - 1
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-8)
        b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-8)
        angle = np.degrees(np.arccos(np.clip(np.sum(a * b, axis=1), -1, 1)))
        data['normal_angle_mean_degrees'] = round(float(np.mean(angle)), 3)
        data['normal_angle_p95_degrees'] = round(float(np.percentile(angle, 95)), 3)
    preview = bpy.data.images.new(target.stem, width=width, height=height, alpha=True)
    if is_data:
        preview.colorspace_settings.name = 'Non-Color'
    preview.pixels.foreach_set(decoded.reshape(-1))
    preview.filepath_raw = str(out / (target.stem + '.png'))
    preview.file_format = 'PNG'
    preview.save()
    results.append(data)
    print('KTX_TRIAL', json.dumps(data), flush=True)
(out / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
