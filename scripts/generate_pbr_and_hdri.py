#!/usr/bin/env python3
"""
Deterministic 2K (2048x2048) Tileable PBR Material & Studio HDRI Generator
for SpatialView PBR E-Commerce Material & Lighting Pack Vol 1.

All textures are mathematically periodic on the 2D torus [0, 1)^2, guaranteeing
zero seam discontinuity when tiled 2x2 or across arbitrary UV repeats.
Normal maps use OpenGL tangent-space (+Y up, green on top slope, red on right slope).
"""

import json
import math
import os
import struct
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("/Volumes/Data/projects/personal/spatialview-pbr-pack-vol1")
MATERIALS_DIR = ROOT / "materials"
HDRI_DIR = ROOT / "hdri"
SHOWCASE_TEX_DIR = ROOT / "showcase" / "public" / "textures"
PROOF_DIR = ROOT / "proof"

SIZE = 2048
WEB_SIZE = 1024


# ---------------------------------------------------------------------------
# Periodic (toroidal) noise primitives — 100% seamless by construction
# ---------------------------------------------------------------------------

def smoothstep(t: np.ndarray) -> np.ndarray:
    return t * t * (3.0 - 2.0 * t)


def quintic(t: np.ndarray) -> np.ndarray:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def periodic_value_noise(
    shape: tuple[int, int],
    px: int,
    py: int,
    seed: int,
) -> np.ndarray:
    """Bilinear quintic-interpolated periodic value noise on a (px, py) lattice."""
    h, w = shape
    rng = np.random.default_rng(seed)
    grid = rng.random((py, px), dtype=np.float32)

    y = np.linspace(0.0, py, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0.0, px, w, endpoint=False, dtype=np.float32)

    yi = np.floor(y).astype(np.int32)
    xi = np.floor(x).astype(np.int32)
    yf = quintic(y - yi)[:, None]
    xf = quintic(x - xi)[None, :]

    y0 = yi % py
    y1 = (yi + 1) % py
    x0 = xi % px
    x1 = (xi + 1) % px

    c00 = grid[np.ix_(y0, x0)]
    c10 = grid[np.ix_(y0, x1)]
    c01 = grid[np.ix_(y1, x0)]
    c11 = grid[np.ix_(y1, x1)]

    top = c00 + (c10 - c00) * xf
    bot = c01 + (c11 - c01) * xf
    return top + (bot - top) * yf


def periodic_fbm(
    shape: tuple[int, int],
    base_px: int,
    base_py: int,
    octaves: int,
    seed: int,
    persistence: float = 0.5,
) -> np.ndarray:
    """Multi-octave periodic fBm normalized to [0, 1]."""
    acc = np.zeros(shape, dtype=np.float32)
    amp = 1.0
    total_amp = 0.0
    px, py = base_px, base_py
    for i in range(octaves):
        acc += amp * periodic_value_noise(shape, px, py, seed + i * 101)
        total_amp += amp
        amp *= persistence
        px = min(px * 2, shape[1] // 2)
        py = min(py * 2, shape[0] // 2)
    return acc / total_amp


def periodic_worley(
    shape: tuple[int, int],
    cells_x: int,
    cells_y: int,
    seed: int,
    jitter: float = 0.85,
) -> tuple[np.ndarray, np.ndarray]:
    """Periodic cellular Worley distance (f1, f2-f1) on a (cells_x, cells_y) grid."""
    h, w = shape
    rng = np.random.default_rng(seed)
    pts_x = (np.arange(cells_x, dtype=np.float32)[None, :] + 0.5 + (rng.random((cells_y, cells_x), dtype=np.float32) - 0.5) * jitter)
    pts_y = (np.arange(cells_y, dtype=np.float32)[:, None] + 0.5 + (rng.random((cells_y, cells_x), dtype=np.float32) - 0.5) * jitter)

    gx = np.linspace(0.0, cells_x, w, endpoint=False, dtype=np.float32)[None, :]
    gy = np.linspace(0.0, cells_y, h, endpoint=False, dtype=np.float32)[:, None]

    cx = np.floor(gx).astype(np.int32)
    cy = np.floor(gy).astype(np.int32)

    f1 = np.full(shape, 1e9, dtype=np.float32)
    f2 = np.full(shape, 1e9, dtype=np.float32)

    for dy in (-1, 0, 1):
        ny = (cy + dy) % cells_y
        # unwrap neighbor coordinate
        shift_y = np.where((cy + dy) < 0, -cells_y, np.where((cy + dy) >= cells_y, cells_y, 0)).astype(np.float32)
        for dx in (-1, 0, 1):
            nx = (cx + dx) % cells_x
            shift_x = np.where((cx + dx) < 0, -cells_x, np.where((cx + dx) >= cells_x, cells_x, 0)).astype(np.float32)

            px_val = pts_x[ny, nx] + shift_x
            py_val = pts_y[ny, nx] + shift_y
            dist = np.sqrt((gx - px_val) ** 2 + (gy - py_val) ** 2)

            mask1 = dist < f1
            f2 = np.where(mask1, f1, np.minimum(f2, dist))
            f1 = np.where(mask1, dist, f1)

    return np.clip(f1, 0.0, 1.5), np.clip(f2 - f1, 0.0, 1.5)


def periodic_warp(field: np.ndarray, dx_px: np.ndarray, dy_px: np.ndarray) -> np.ndarray:
    """Bilinear periodic domain warp of a 2D array by pixel offsets (dx_px, dy_px)."""
    h, w = field.shape
    y = (np.arange(h, dtype=np.float32)[:, None] + dy_px) % h
    x = (np.arange(w, dtype=np.float32)[None, :] + dx_px) % w

    y0 = np.floor(y).astype(np.int32)
    x0 = np.floor(x).astype(np.int32)
    y1 = (y0 + 1) % h
    x1 = (x0 + 1) % w

    fy = y - y0
    fx = x - x0

    c00 = field[y0, x0]
    c10 = field[y0, x1]
    c01 = field[y1, x0]
    c11 = field[y1, x1]

    top = c00 + (c10 - c00) * fx
    bot = c01 + (c11 - c01) * fx
    return top + (bot - top) * fy


def periodic_box_blur(field: np.ndarray, radius: int) -> np.ndarray:
    """Fast periodic box blur (2 passes approximates Gaussian)."""
    if radius <= 0:
        return field
    k = 2 * radius + 1
    out = field.copy()
    for _ in range(2):
        # horizontal
        padded = np.pad(out, ((0, 0), (radius, radius)), mode="wrap")
        cs = np.cumsum(np.pad(padded, ((0, 0), (1, 0)), mode="constant"), axis=1)
        out = (cs[:, k:] - cs[:, :-k]) / k
        # vertical
        padded = np.pad(out, ((radius, radius), (0, 0)), mode="wrap")
        cs = np.cumsum(np.pad(padded, ((1, 0), (0, 0)), mode="constant"), axis=0)
        out = (cs[k:, :] - cs[:-k, :]) / k
    return out.astype(np.float32)


def height_to_normal_opengl(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """
    Convert heightmap [0, 1] to OpenGL tangent-space (+Y) normal map RGB uint8.
    Uses periodic Sobel-like differences for clean anti-aliased slopes.
    """
    # Periodic Sobel kernel
    h_l = np.roll(height, 1, axis=1)
    h_r = np.roll(height, -1, axis=1)
    h_u = np.roll(height, 1, axis=0)   # row - 1 (above, +V)
    h_d = np.roll(height, -1, axis=0)  # row + 1 (below, -V)

    h_ul = np.roll(h_u, 1, axis=1)
    h_ur = np.roll(h_u, -1, axis=1)
    h_dl = np.roll(h_d, 1, axis=1)
    h_dr = np.roll(h_d, -1, axis=1)

    dh_du = ((h_ur + 2.0 * h_r + h_dr) - (h_ul + 2.0 * h_l + h_dl)) * 0.125
    dh_dv = ((h_ul + 2.0 * h_u + h_ur) - (h_dl + 2.0 * h_d + h_dr)) * 0.125

    nx = -dh_du * strength
    ny = -dh_dv * strength
    nz = np.ones_like(height, dtype=np.float32)

    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    rgb = np.empty((height.shape[0], height.shape[1], 3), dtype=np.uint8)
    rgb[..., 0] = np.clip((nx * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgb[..., 1] = np.clip((ny * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgb[..., 2] = np.clip((nz * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return rgb


def height_to_ao(height: np.ndarray, radius: int = 10, strength: float = 0.65, floor_val: float = 0.55) -> np.ndarray:
    """Derive cavity ambient occlusion from periodic heightfield."""
    local_mean = periodic_box_blur(height, radius)
    cavity = np.clip((local_mean - height) * 2.5, 0.0, 1.0)
    ao = 1.0 - cavity * strength
    return np.clip(ao, floor_val, 1.0)


def lerp_rgb(c0: tuple[float, float, float], c1: tuple[float, float, float], t: np.ndarray) -> np.ndarray:
    t3 = np.clip(t, 0.0, 1.0)[..., None]
    a = np.array(c0, dtype=np.float32)[None, None, :]
    b = np.array(c1, dtype=np.float32)[None, None, :]
    return a + (b - a) * t3


def to_u8(arr: np.ndarray) -> np.ndarray:
    return np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 8 E-Commerce PBR Material Generators
# ---------------------------------------------------------------------------

def gen_01_boucle_cream(n: int = SIZE) -> dict:
    """01-boucle-cream: Woven off-white upholstery boucle with looped yarn nubs."""
    shape = (n, n)
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    # Underlying basket weave
    wx = np.sin(2.0 * np.pi * u * 72.0)
    wy = np.sin(2.0 * np.pi * v * 72.0)
    checker = np.sin(2.0 * np.pi * u * 36.0) * np.sin(2.0 * np.pi * v * 36.0)
    weave = 0.5 + 0.25 * (wx * (checker > 0) + wy * (checker <= 0)) + 0.15 * np.cos(2.0 * np.pi * u * 72.0) * np.cos(2.0 * np.pi * v * 72.0)

    # Organic looped boucle nubs via dual-scale periodic Worley
    f1_a, edge_a = periodic_worley(shape, 56, 56, seed=101, jitter=0.92)
    f1_b, _ = periodic_worley(shape, 96, 96, seed=102, jitter=0.95)
    nub_a = np.clip(1.0 - f1_a * 1.45, 0.0, 1.0) ** 0.75
    nub_b = np.clip(1.0 - f1_b * 1.55, 0.0, 1.0) ** 0.8

    # Domain-warp nubs gently so loops feel hand-spun
    warp_x = (periodic_fbm(shape, 16, 16, 4, seed=103) - 0.5) * 14.0
    warp_y = (periodic_fbm(shape, 16, 16, 4, seed=104) - 0.5) * 14.0
    nubs = periodic_warp(0.62 * nub_a + 0.38 * nub_b, warp_x, warp_y)

    # Fine cotton yarn fuzz
    fuzz = periodic_fbm(shape, 128, 128, 3, seed=105)
    macro_var = periodic_fbm(shape, 6, 6, 3, seed=106)

    height = np.clip(0.28 * weave + 0.58 * nubs + 0.14 * fuzz, 0.0, 1.0)
    ao = height_to_ao(height, radius=10, strength=0.72, floor_val=0.56)

    # Warm architectural cream boucle palette
    albedo = lerp_rgb((0.76, 0.71, 0.63), (0.92, 0.89, 0.83), np.clip(height * 0.75 + macro_var * 0.28, 0.0, 1.0))
    # Darken crevices subtly for realistic weave depth
    albedo *= (0.78 + 0.22 * ao[..., None])

    roughness = np.clip(0.86 + 0.10 * (1.0 - nubs) + 0.03 * (fuzz - 0.5), 0.82, 0.98)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=4.8)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_02_warm_walnut(n: int = SIZE) -> dict:
    """02-warm-walnut: Straight-grain mid-century American walnut hardwood."""
    shape = (n, n)
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    # Elongated vertical noise for organic growth rings
    flow = periodic_fbm(shape, 8, 2, 5, seed=201, persistence=0.52)
    fine_flow = periodic_fbm(shape, 32, 6, 4, seed=202, persistence=0.5)

    # Straight-grain growth rings along U with subtle cathedral undulation along V
    ring_coord = u * 16.0 + (flow - 0.5) * 3.4 + (fine_flow - 0.5) * 0.55 + 0.35 * np.sin(2.0 * np.pi * v * 1.0)
    rings = 0.5 + 0.5 * np.sin(2.0 * np.pi * ring_coord)
    rings_sharp = np.power(rings, 0.65)
    # Secondary fine grain striations
    striations = 0.5 + 0.5 * np.sin(2.0 * np.pi * (u * 96.0 + flow * 5.0))
    # Subtle vertical planks / tone variation
    macro_tone = periodic_fbm(shape, 6, 2, 3, seed=203)

    # Open walnut wood pores (short vertical dark micro-streaks)
    pore_noise = periodic_fbm(shape, 256, 48, 3, seed=204, persistence=0.55)
    pores = smoothstep(np.clip((pore_noise - 0.66) / 0.14, 0.0, 1.0))

    # Albedo: mid-century warm oiled walnut (#341F13 latewood -> #6F4B34 heartwood)
    grain_mix = np.clip(0.62 * rings_sharp + 0.22 * striations + 0.16 * macro_tone, 0.0, 1.0)
    albedo = lerp_rgb((0.18, 0.10, 0.06), (0.45, 0.29, 0.19), grain_mix)
    # Warm golden-chocolate undertone variation
    warm_streak = periodic_fbm(shape, 12, 3, 3, seed=205)
    albedo = np.clip(albedo + lerp_rgb((-0.03, -0.02, -0.01), (0.05, 0.03, 0.01), warm_streak), 0.0, 1.0)
    # Darken open pores
    albedo *= (1.0 - 0.36 * pores[..., None])

    height = np.clip(0.55 + 0.20 * rings_sharp + 0.10 * striations - 0.42 * pores, 0.0, 1.0)
    ao = height_to_ao(height, radius=6, strength=0.45, floor_val=0.72)
    roughness = np.clip(0.36 + 0.10 * (1.0 - rings_sharp) + 0.24 * pores + 0.04 * (fine_flow - 0.5), 0.30, 0.72)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=2.6)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_03_natural_oak(n: int = SIZE) -> dict:
    """03-natural-oak: Light Scandinavian brushed white oak."""
    shape = (n, n)
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    flow = periodic_fbm(shape, 10, 2, 5, seed=301, persistence=0.5)
    fine = periodic_fbm(shape, 48, 8, 4, seed=302, persistence=0.5)

    ring_coord = u * 20.0 + (flow - 0.5) * 2.6 + (fine - 0.5) * 0.45
    rings = 0.5 + 0.5 * np.sin(2.0 * np.pi * ring_coord)
    rings_soft = np.power(rings, 0.75)

    # Characteristic white-oak brushed fibers & open pores
    pores_raw = periodic_fbm(shape, 320, 40, 3, seed=303, persistence=0.55)
    pores = smoothstep(np.clip((pores_raw - 0.64) / 0.15, 0.0, 1.0))

    # Medullary rays (short pale horizontal flecks characteristic of quarter-sawn white oak)
    rays_raw = periodic_fbm(shape, 28, 128, 3, seed=304, persistence=0.45)
    rays = smoothstep(np.clip((rays_raw - 0.70) / 0.12, 0.0, 1.0)) * 0.45

    macro = periodic_fbm(shape, 6, 2, 3, seed=305)
    grain_mix = np.clip(0.55 * rings_soft + 0.25 * fine + 0.20 * macro, 0.0, 1.0)

    # Scandinavian white oak palette (#B89B74 -> #E1CEB2)
    albedo = lerp_rgb((0.68, 0.56, 0.42), (0.87, 0.79, 0.67), grain_mix)
    albedo = np.clip(albedo + rays[..., None] * np.array([0.07, 0.06, 0.04], dtype=np.float32), 0.0, 1.0)
    albedo *= (1.0 - 0.20 * pores[..., None])

    height = np.clip(0.58 + 0.18 * rings_soft + 0.08 * fine - 0.36 * pores + 0.05 * rays, 0.0, 1.0)
    ao = height_to_ao(height, radius=6, strength=0.40, floor_val=0.76)
    roughness = np.clip(0.48 + 0.10 * (1.0 - rings_soft) + 0.22 * pores - 0.06 * rays, 0.42, 0.78)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=2.4)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_04_honed_travertine(n: int = SIZE) -> dict:
    """04-honed-travertine: Matte porous architectural Italian limestone."""
    shape = (n, n)
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    # Sedimentary horizontal strata with gentle geological warp
    geo_warp = periodic_fbm(shape, 4, 6, 5, seed=401, persistence=0.52)
    mid_noise = periodic_fbm(shape, 12, 24, 5, seed=402, persistence=0.55)
    fine_grain = periodic_fbm(shape, 64, 64, 4, seed=403, persistence=0.5)

    strata_coord = v * 10.0 + (geo_warp - 0.5) * 2.2 + (mid_noise - 0.5) * 0.45
    strata = 0.5 + 0.5 * np.sin(2.0 * np.pi * strata_coord)
    strata2 = 0.5 + 0.5 * np.sin(2.0 * np.pi * (v * 24.0 + geo_warp * 3.5))

    # Elongated horizontal travertine pores/cavities aligned with bedding planes
    pore_field = periodic_fbm(shape, 28, 128, 4, seed=404, persistence=0.55)
    pore_mask = periodic_fbm(shape, 8, 24, 3, seed=405)
    cavities = smoothstep(np.clip((pore_field * (0.65 + 0.55 * pore_mask) - 0.64) / 0.11, 0.0, 1.0))

    # Secondary smaller micro-pits
    micro_pits_raw = periodic_fbm(shape, 96, 256, 3, seed=406)
    micro_pits = smoothstep(np.clip((micro_pits_raw - 0.72) / 0.10, 0.0, 1.0)) * 0.5

    pits = np.clip(cavities + micro_pits * 0.6, 0.0, 1.0)

    # Warm limestone travertine palette (#C6B69E veins -> #E6DDD0 pale stone)
    tone = np.clip(0.45 * strata + 0.25 * strata2 + 0.20 * mid_noise + 0.10 * fine_grain, 0.0, 1.0)
    albedo = lerp_rgb((0.71, 0.64, 0.54), (0.89, 0.85, 0.78), tone)
    # Darken cavities slightly like natural unfilled travertine pockets
    albedo = albedo * (1.0 - 0.30 * pits[..., None]) + pits[..., None] * np.array([0.08, 0.06, 0.04], dtype=np.float32)
    albedo = np.clip(albedo, 0.0, 1.0)

    height = np.clip(0.72 + 0.08 * strata + 0.06 * fine_grain - 0.62 * pits, 0.0, 1.0)
    ao = height_to_ao(height, radius=10, strength=0.68, floor_val=0.55)
    roughness = np.clip(0.56 + 0.08 * (1.0 - tone) + 0.30 * pits + 0.05 * (fine_grain - 0.5), 0.50, 0.92)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=3.6)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_05_slate_charcoal_linen(n: int = SIZE) -> dict:
    """05-slate-charcoal-linen: Fine-weave dark architectural upholstery linen."""
    shape = (n, n)
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    # Warp and weft threads (plain weave, 144 threads across tile)
    threads = 144.0
    warp_phase = 2.0 * np.pi * u * threads
    weft_phase = 2.0 * np.pi * v * threads

    # Organic linen slub variation per thread
    slub_u = periodic_fbm(shape, 144, 12, 3, seed=501)
    slub_v = periodic_fbm(shape, 12, 144, 3, seed=502)

    warp_profile = np.power(0.5 + 0.5 * np.cos(warp_phase), 0.65) * (0.78 + 0.32 * slub_u)
    weft_profile = np.power(0.5 + 0.5 * np.cos(weft_phase), 0.65) * (0.78 + 0.32 * slub_v)

    # Alternating over-under plain weave modulation
    over_u = 0.5 + 0.5 * np.sin(np.pi * u * threads) * np.sin(np.pi * v * threads)
    over_v = 1.0 - over_u

    warp_h = warp_profile * (0.45 + 0.55 * over_u)
    weft_h = weft_profile * (0.45 + 0.55 * over_v)

    weave_h = np.maximum(warp_h, weft_h)
    micro = periodic_fbm(shape, 256, 256, 3, seed=503)
    macro = periodic_fbm(shape, 8, 8, 3, seed=504)

    height = np.clip(0.82 * weave_h + 0.12 * micro + 0.06 * macro, 0.0, 1.0)
    ao = height_to_ao(height, radius=6, strength=0.65, floor_val=0.58)

    # Deep slate charcoal linen with subtle warp/weft heathering
    warp_wins = (warp_h >= weft_h).astype(np.float32)
    base_dark = lerp_rgb((0.12, 0.135, 0.16), (0.23, 0.255, 0.30), np.clip(0.55 * height + 0.25 * macro + 0.20 * slub_u * warp_wins + 0.20 * slub_v * (1.0 - warp_wins), 0.0, 1.0))
    albedo = base_dark * (0.80 + 0.20 * ao[..., None])

    roughness = np.clip(0.84 + 0.11 * (1.0 - weave_h) + 0.04 * (micro - 0.5), 0.80, 0.97)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=3.4)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_06_brushed_champagne_brass(n: int = SIZE) -> dict:
    """06-brushed-champagne-brass: Anisotropic satin architectural brass."""
    shape = (n, n)

    # Fine horizontal directional brushed grain (high frequency in Y, elongated in X)
    brush_fine = periodic_fbm(shape, 8, 512, 4, seed=601, persistence=0.6)
    brush_mid = periodic_fbm(shape, 4, 192, 4, seed=602, persistence=0.55)
    brush_broad = periodic_fbm(shape, 4, 24, 3, seed=603, persistence=0.5)
    micro_patina = periodic_fbm(shape, 16, 16, 4, seed=604, persistence=0.5)

    # Combine brushed streaks
    brush = np.clip(0.50 * brush_fine + 0.35 * brush_mid + 0.15 * brush_broad, 0.0, 1.0)

    # Calibrated champagne satin brass sRGB albedo (refined muted gold, never neon)
    albedo = lerp_rgb((0.73, 0.62, 0.43), (0.87, 0.77, 0.58), np.clip(0.65 * brush + 0.35 * micro_patina, 0.0, 1.0))

    height = np.clip(0.50 + 0.35 * (brush - 0.5) + 0.08 * (micro_patina - 0.5), 0.0, 1.0)
    ao = np.clip(0.92 + 0.08 * brush, 0.90, 1.0)
    roughness = np.clip(0.24 + 0.12 * (1.0 - brush) + 0.04 * (micro_patina - 0.5), 0.18, 0.38)
    metallic = np.clip(0.96 + 0.04 * brush, 0.94, 1.0)
    normal = height_to_normal_opengl(height, strength=1.15)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_07_matte_ceramic_sand(n: int = SIZE) -> dict:
    """07-matte-ceramic-sand: Speckled stoneware ceramic glaze."""
    shape = (n, n)
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]

    # Subtle hand-thrown pottery wheel turning lines + kiln glaze clouding
    glaze_cloud = periodic_fbm(shape, 6, 6, 4, seed=701, persistence=0.52)
    orange_peel = periodic_fbm(shape, 64, 64, 4, seed=702, persistence=0.5)
    wheel_lines = 0.5 + 0.5 * np.sin(2.0 * np.pi * (v * 38.0 + (glaze_cloud - 0.5) * 0.4))

    # Iron-oxide stoneware speckles via periodic Worley droplets + random micro-flecks
    f1_sp1, _ = periodic_worley(shape, 44, 44, seed=703, jitter=0.95)
    f1_sp2, _ = periodic_worley(shape, 84, 84, seed=704, jitter=0.95)
    speckle_mask1 = periodic_value_noise(shape, 44, 44, seed=705)
    speckle_mask2 = periodic_value_noise(shape, 84, 84, seed=706)

    sp1 = smoothstep(np.clip((0.14 - f1_sp1) / 0.06, 0.0, 1.0)) * (speckle_mask1 > 0.62)
    sp2 = smoothstep(np.clip((0.12 - f1_sp2) / 0.05, 0.0, 1.0)) * (speckle_mask2 > 0.55)
    speckles = np.clip(sp1 + 0.85 * sp2, 0.0, 1.0)

    # Warm sand stoneware palette
    albedo = lerp_rgb((0.76, 0.70, 0.61), (0.88, 0.83, 0.76), np.clip(0.65 * glaze_cloud + 0.25 * orange_peel + 0.10 * wheel_lines, 0.0, 1.0))
    # Dark espresso-iron speckles
    speckle_col = np.array([0.23, 0.17, 0.13], dtype=np.float32)[None, None, :]
    albedo = albedo * (1.0 - 0.82 * speckles[..., None]) + speckle_col * (0.82 * speckles[..., None])

    height = np.clip(0.58 + 0.10 * wheel_lines + 0.14 * orange_peel - 0.20 * speckles, 0.0, 1.0)
    ao = height_to_ao(height, radius=6, strength=0.35, floor_val=0.84)
    roughness = np.clip(0.45 + 0.12 * (1.0 - glaze_cloud) + 0.08 * orange_peel + 0.28 * speckles, 0.40, 0.84)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=1.55)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


def gen_08_forest_velvet(n: int = SIZE) -> dict:
    """08-forest-velvet: Deep emerald soft-sheen upholstery velvet."""
    shape = (n, n)

    # Broad brushed velvet nap regions (light-catching crushed pile patches)
    nap_warp_x = (periodic_fbm(shape, 4, 4, 4, seed=801) - 0.5) * 140.0
    nap_warp_y = (periodic_fbm(shape, 4, 4, 4, seed=802) - 0.5) * 140.0
    nap_raw = periodic_fbm(shape, 5, 5, 4, seed=803, persistence=0.52)
    nap = periodic_warp(nap_raw, nap_warp_x, nap_warp_y)

    # Fine dense velvet micro-pile fiber grain
    pile_fine = periodic_fbm(shape, 256, 256, 3, seed=804, persistence=0.58)
    pile_dir = periodic_fbm(shape, 96, 256, 3, seed=805, persistence=0.55)
    pile = 0.6 * pile_fine + 0.4 * pile_dir

    # Deep forest emerald palette (#0B261C shadow nap -> #1F5742 brushed sheen)
    tone = np.clip(0.72 * nap + 0.28 * pile, 0.0, 1.0)
    albedo = lerp_rgb((0.045, 0.155, 0.115), (0.145, 0.365, 0.275), tone)

    height = np.clip(0.42 * nap + 0.58 * pile, 0.0, 1.0)
    ao = height_to_ao(height, radius=8, strength=0.45, floor_val=0.76)
    roughness = np.clip(0.70 + 0.16 * (1.0 - nap) + 0.06 * (pile - 0.5), 0.64, 0.90)
    metallic = np.zeros(shape, dtype=np.float32)
    normal = height_to_normal_opengl(height, strength=1.85)

    return {
        "albedo": to_u8(albedo),
        "normal": normal,
        "roughness": to_u8(roughness),
        "metallic": to_u8(metallic),
        "ao": to_u8(ao),
    }


# ---------------------------------------------------------------------------
# Tileability Seam Verification
# ---------------------------------------------------------------------------

def measure_seam_ratio(img: np.ndarray) -> dict:
    """
    Compare mean absolute gradient across wrap-around seams (col -1 -> col 0,
    row -1 -> row 0) against interior adjacent pixel gradients.
    A ratio near 1.0 proves mathematically seamless tiling with zero edge jump.
    """
    arr = img.astype(np.float32)
    if arr.ndim == 2:
        arr = arr[..., None]

    seam_h = np.mean(np.abs(arr[:, 0, :] - arr[:, -1, :]))
    int_h = np.mean(np.abs(arr[:, 1:, :] - arr[:, :-1, :])) + 1e-6

    seam_v = np.mean(np.abs(arr[0, :, :] - arr[-1, :, :]))
    int_v = np.mean(np.abs(arr[1:, :, :] - arr[:-1, :, :])) + 1e-6

    return {
        "seam_h_delta": round(float(seam_h), 4),
        "interior_h_delta": round(float(int_h), 4),
        "ratio_h": round(float(seam_h / int_h), 3),
        "seam_v_delta": round(float(seam_v), 4),
        "interior_v_delta": round(float(int_v), 4),
        "ratio_v": round(float(seam_v / int_v), 3),
    }


# ---------------------------------------------------------------------------
# Radiance .hdr RLE Writer & Studio HDRI Domes
# ---------------------------------------------------------------------------

def float_rgb_to_rgbe(rgb: np.ndarray) -> np.ndarray:
    """Convert linear float32 RGB image (H, W, 3) to Radiance RGBE uint8 (H, W, 4)."""
    max_c = np.max(rgb, axis=2)
    rgbe = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    mask = max_c > 1e-32
    mantissa, exp = np.frexp(max_c[mask])
    scale = (mantissa * 256.0) / max_c[mask]
    rgbe[mask, 0] = np.clip(rgb[mask, 0] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 1] = np.clip(rgb[mask, 1] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 2] = np.clip(rgb[mask, 2] * scale, 0, 255).astype(np.uint8)
    rgbe[mask, 3] = np.clip(exp + 128, 0, 255).astype(np.uint8)
    return rgbe


def rle_encode_channel(row: bytes) -> bytearray:
    """Standard Radiance RLE encoding for one scanline channel."""
    out = bytearray()
    n = len(row)
    i = 0
    while i < n:
        # Look for run of >= 4 identical bytes
        run_len = 1
        while i + run_len < n and run_len < 127 and row[i + run_len] == row[i]:
            run_len += 1
        if run_len >= 4:
            out.append(128 + run_len)
            out.append(row[i])
            i += run_len
        else:
            # Literal run up to 128 bytes, stopping before a run of >= 4
            lit_start = i
            lit_len = 0
            while i < n and lit_len < 128:
                # Peek ahead for a run of 4
                if i + 3 < n and row[i] == row[i + 1] == row[i + 2] == row[i + 3]:
                    break
                i += 1
                lit_len += 1
            if lit_len == 0:
                lit_len = 1
                i += 1
            out.append(lit_len)
            out.extend(row[lit_start : lit_start + lit_len])
    return out


def write_radiance_hdr(path: Path, rgb: np.ndarray) -> int:
    """Write a standard RLE-compressed Radiance RGBE .hdr file and return byte size."""
    h, w, _ = rgb.shape
    rgbe = float_rgb_to_rgbe(rgb)

    header = (
        "#?RADIANCE\n"
        "# SpatialView Studio Neutral HDRI Dome (Khangle Studio)\n"
        "FORMAT=32-bit_rle_rgbe\n"
        "EXPOSURE=1.0\n\n"
        f"-Y {h} +X {w}\n"
    ).encode("ascii")

    scanline_prefix = bytes([2, 2, (w >> 8) & 0xFF, w & 0xFF])
    with open(path, "wb") as f:
        f.write(header)
        for y in range(h):
            f.write(scanline_prefix)
            row = rgbe[y]
            for c in range(4):
                f.write(rle_encode_channel(row[:, c].tobytes()))
    return path.stat().st_size


def softbox_rect(az: np.ndarray, el: np.ndarray, az0: float, el0: float, half_w: float, half_h: float, feather: float = 0.08) -> np.ndarray:
    """Soft-edged studio rectangular softbox mask in equirectangular (az, el) coordinates."""
    d_az = np.abs(np.arctan2(np.sin(az - az0), np.cos(az - az0)))
    d_el = np.abs(el - el0)
    mx = 1.0 - smoothstep(np.clip((d_az - (half_w - feather)) / feather, 0.0, 1.0))
    my = 1.0 - smoothstep(np.clip((d_el - (half_h - feather)) / feather, 0.0, 1.0))
    return mx * my


def generate_studio_hdris() -> dict:
    """Generate two calibrated <= 350 KB Radiance .hdr domes."""
    w, h = 1024, 512
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32)[:, None]

    az = (u - 0.5) * 2.0 * np.pi          # [-pi, pi]
    el = (0.5 - v) * np.pi                 # [+pi/2 zenith .. -pi/2 nadir]

    results = {}

    # 1. studio-softbox-neutral.hdr (clean commercial product photography 3-point softbox dome)
    # Neutral cyclorama gradient
    floor_mask = smoothstep(np.clip((-el + 0.08) / 0.25, 0.0, 1.0))
    wall_base = np.ones((h, w, 3), dtype=np.float32) * np.array([0.24, 0.245, 0.255], dtype=np.float32)
    floor_col = np.ones((h, w, 3), dtype=np.float32) * np.array([0.14, 0.142, 0.148], dtype=np.float32)
    dome1 = wall_base * (1.0 - floor_mask[..., None]) + floor_col * floor_mask[..., None]

    # Overhead main softbox canopy (soft zenith panel)
    overhead = smoothstep(np.clip((el - 0.92) / 0.22, 0.0, 1.0))
    dome1 += overhead[..., None] * np.array([4.8, 4.78, 4.75], dtype=np.float32)

    # Key left-front tall strip softbox (sculpts reflections)
    key_box = softbox_rect(az, el, az0=-0.85, el0=0.42, half_w=0.38, half_h=0.34, feather=0.07)
    dome1 += key_box[..., None] * np.array([9.5, 9.35, 9.15], dtype=np.float32)

    # Right fill softbox (cooler balanced fill)
    fill_box = softbox_rect(az, el, az0=1.05, el0=0.28, half_w=0.45, half_h=0.30, feather=0.09)
    dome1 += fill_box[..., None] * np.array([3.6, 3.72, 3.92], dtype=np.float32)

    # Back-right crisp rim strip (edge highlight separation)
    rim_box = softbox_rect(az, el, az0=2.35, el0=0.48, half_w=0.26, half_h=0.22, feather=0.06)
    dome1 += rim_box[..., None] * np.array([6.4, 6.45, 6.60], dtype=np.float32)

    # Gentle low bounce card on front-floor
    bounce = softbox_rect(az, el, az0=0.0, el0=-0.35, half_w=0.90, half_h=0.22, feather=0.14)
    dome1 += bounce[..., None] * np.array([0.45, 0.45, 0.46], dtype=np.float32)

    p1 = HDRI_DIR / "studio-softbox-neutral.hdr"
    sz1 = write_radiance_hdr(p1, dome1)
    results["studio-softbox-neutral.hdr"] = {"path": str(p1), "bytes": sz1, "kb": round(sz1 / 1024, 1)}

    # 2. studio-warm-gallery.hdr (warm sunlit architectural gallery dome)
    plaster_wall = np.ones((h, w, 3), dtype=np.float32) * np.array([0.34, 0.30, 0.25], dtype=np.float32)
    oak_floor = np.ones((h, w, 3), dtype=np.float32) * np.array([0.22, 0.17, 0.12], dtype=np.float32)
    dome2 = plaster_wall * (1.0 - floor_mask[..., None]) + oak_floor * floor_mask[..., None]

    # Tall sunlit gallery window with architectural mullion divider on left-front
    win_outer = softbox_rect(az, el, az0=-0.95, el0=0.32, half_w=0.46, half_h=0.42, feather=0.05)
    mullion_v = 1.0 - softbox_rect(az, el, az0=-0.95, el0=0.32, half_w=0.032, half_h=0.44, feather=0.012)
    mullion_h = 1.0 - softbox_rect(az, el, az0=-0.95, el0=0.32, half_w=0.48, half_h=0.028, feather=0.012)
    window_mask = win_outer * mullion_v * mullion_h
    dome2 += window_mask[..., None] * np.array([11.5, 9.9, 7.8], dtype=np.float32)

    # Warm museum overhead skylight
    skylight = softbox_rect(az, el, az0=0.15, el0=1.18, half_w=0.85, half_h=0.28, feather=0.10)
    dome2 += skylight[..., None] * np.array([3.9, 3.65, 3.30], dtype=np.float32)

    # Opposite cool-sky wall fill bounce
    cool_fill = softbox_rect(az, el, az0=1.35, el0=0.18, half_w=0.65, half_h=0.36, feather=0.12)
    dome2 += cool_fill[..., None] * np.array([2.0, 2.25, 2.55], dtype=np.float32)

    # Subtle warm gallery spotlight accent from back
    spot = softbox_rect(az, el, az0=-2.55, el0=0.62, half_w=0.18, half_h=0.18, feather=0.07)
    dome2 += spot[..., None] * np.array([6.8, 5.7, 4.3], dtype=np.float32)

    p2 = HDRI_DIR / "studio-warm-gallery.hdr"
    sz2 = write_radiance_hdr(p2, dome2)
    results["studio-warm-gallery.hdr"] = {"path": str(p2), "bytes": sz2, "kb": round(sz2 / 1024, 1)}

    # Save tone-mapped visual preview of both HDRIs
    def tonemap_srgb(hdr: np.ndarray) -> np.ndarray:
        # Reinhard + gamma 2.2
        tm = hdr / (1.0 + hdr)
        return to_u8(np.power(np.clip(tm, 0.0, 1.0), 1.0 / 2.2))

    preview = np.vstack([
        tonemap_srgb(dome1)[::2, ::2],
        np.full((12, 512, 3), 18, dtype=np.uint8),
        tonemap_srgb(dome2)[::2, ::2],
    ])
    Image.fromarray(preview).save(PROOF_DIR / "hdri-domes-preview.png")
    return results


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------

MATERIAL_SPECS = [
    ("01-boucle-cream", "Boucle Cream", "Fabric", "Woven off-white upholstery boucle with looped yarn depth.", gen_01_boucle_cream),
    ("02-warm-walnut", "Warm Walnut", "Wood", "Straight-grain mid-century American walnut with satin oil pores.", gen_02_warm_walnut),
    ("03-natural-oak", "Natural Oak", "Wood", "Light Scandinavian brushed white oak with fine medullary rays.", gen_03_natural_oak),
    ("04-honed-travertine", "Honed Travertine", "Stone", "Matte architectural limestone with sedimentary strata and pores.", gen_04_honed_travertine),
    ("05-slate-charcoal-linen", "Slate Charcoal Linen", "Fabric", "Fine-weave dark upholstery linen with subtle yarn slub.", gen_05_slate_charcoal_linen),
    ("06-brushed-champagne-brass", "Brushed Champagne Brass", "Metal", "Anisotropic satin architectural brass calibrated for ACES Filmic.", gen_06_brushed_champagne_brass),
    ("07-matte-ceramic-sand", "Matte Ceramic Sand", "Ceramic", "Speckled stoneware glaze with subtle wheel-turned texture.", gen_07_matte_ceramic_sand),
    ("08-forest-velvet", "Forest Velvet", "Fabric", "Deep emerald upholstery velvet with directional brushed pile.", gen_08_forest_velvet),
]


def save_map_pair(arr: np.ndarray, out_dir: Path, name: str, mode: str, lossless_webp: bool = False) -> None:
    img = Image.fromarray(arr, mode=mode)
    img.save(out_dir / f"{name}.png", optimize=True, compress_level=9)
    if lossless_webp:
        img.save(out_dir / f"{name}.webp", lossless=True, quality=95)
    else:
        img.save(out_dir / f"{name}.webp", quality=92, method=5)


def main() -> None:
    t0 = time.time()
    MATERIALS_DIR.mkdir(parents=True, exist_ok=True)
    HDRI_DIR.mkdir(parents=True, exist_ok=True)
    SHOWCASE_TEX_DIR.mkdir(parents=True, exist_ok=True)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating 2 studio Radiance HDRIs...")
    hdri_stats = generate_studio_hdris()
    for name, info in hdri_stats.items():
        print(f"  {name}: {info['kb']} KB ({info['bytes']} bytes)")
        assert info["bytes"] <= 350 * 1024, f"{name} exceeds 350 KB!"

    seam_report = {}
    tiled_cells = []

    for slug, label, category, desc, fn in MATERIAL_SPECS:
        mt0 = time.time()
        print(f"Generating 2K PBR set: {slug} ({label})...")
        maps = fn(SIZE)

        mat_dir = MATERIALS_DIR / slug
        mat_dir.mkdir(parents=True, exist_ok=True)
        web_dir = SHOWCASE_TEX_DIR / slug
        web_dir.mkdir(parents=True, exist_ok=True)

        # Save 2K PNG + WebP maps
        save_map_pair(maps["albedo"], mat_dir, "albedo", "RGB", lossless_webp=False)
        save_map_pair(maps["normal"], mat_dir, "normal", "RGB", lossless_webp=True)
        save_map_pair(maps["roughness"], mat_dir, "roughness", "L", lossless_webp=False)
        save_map_pair(maps["metallic"], mat_dir, "metallic", "L", lossless_webp=True)
        save_map_pair(maps["ao"], mat_dir, "ao", "L", lossless_webp=False)

        # Save 1K WebP textures for fast interactive WebGL showcase
        for map_name, mode in [("albedo", "RGB"), ("normal", "RGB"), ("roughness", "L"), ("metallic", "L"), ("ao", "L")]:
            img_1k = Image.fromarray(maps[map_name], mode=mode).resize((WEB_SIZE, WEB_SIZE), Image.Resampling.LANCZOS)
            if map_name == "normal":
                img_1k.save(web_dir / f"{map_name}.webp", quality=95, method=5)
            else:
                img_1k.save(web_dir / f"{map_name}.webp", quality=88, method=5)

        # Measure mathematical seam continuity
        seam_report[slug] = {
            "albedo": measure_seam_ratio(maps["albedo"]),
            "normal": measure_seam_ratio(maps["normal"]),
            "roughness": measure_seam_ratio(maps["roughness"]),
        }

        # Build 2x2 tiled verification tile (512x512 total -> each tile 256x256, centered on seam cross!)
        small = Image.fromarray(maps["albedo"]).resize((256, 256), Image.Resampling.LANCZOS)
        tile2x2 = Image.new("RGB", (512, 512))
        tile2x2.paste(small, (0, 0))
        tile2x2.paste(small, (256, 0))
        tile2x2.paste(small, (0, 256))
        tile2x2.paste(small, (256, 256))
        tiled_cells.append(tile2x2)

        print(
            f"  done in {time.time() - mt0:.1f}s | seam ratio albedo H={seam_report[slug]['albedo']['ratio_h']} "
            f"V={seam_report[slug]['albedo']['ratio_v']} | normal H={seam_report[slug]['normal']['ratio_h']} V={seam_report[slug]['normal']['ratio_v']}"
        )

    # Save 4x2 contact sheet of 2x2 tiled swatches so seams can be visually verified
    sheet = Image.new("RGB", (512 * 4 + 24 * 5, 512 * 2 + 24 * 3), (11, 13, 18))
    for idx, cell in enumerate(tiled_cells):
        c = idx % 4
        r = idx // 4
        sheet.paste(cell, (24 + c * (512 + 24), 24 + r * (512 + 24)))
    sheet.save(PROOF_DIR / "tileability-2x2-sheet.png")

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "resolution": f"{SIZE}x{SIZE}",
        "hdri": hdri_stats,
        "seams": seam_report,
    }
    (PROOF_DIR / "generation-report.json").write_text(json.dumps(report, indent=2))
    print(f"All 8 2K PBR sets + 2 HDRIs finished in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
