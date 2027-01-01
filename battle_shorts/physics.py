"""Deterministic arena physics: no gravity, elastic wall and body bounces."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Body:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    alive: bool = True


@dataclass
class World:
    cx: float
    cy: float
    radius: float
    bodies: list[Body] = field(default_factory=list)


def bounce_walls(body: Body, world: World) -> tuple[bool, float, float]:
    dx = body.x - world.cx
    dy = body.y - world.cy
    dist = math.hypot(dx, dy) or 1e-6
    limit = world.radius - body.radius
    if dist <= limit:
        return False, 0.0, 0.0
    nx, ny = dx / dist, dy / dist
    body.x = world.cx + nx * limit
    body.y = world.cy + ny * limit
    dot = body.vx * nx + body.vy * ny
    if dot > 0:
        body.vx -= 2 * dot * nx
        body.vy -= 2 * dot * ny
    impact_x = world.cx + nx * world.radius
    impact_y = world.cy + ny * world.radius
    return True, impact_x, impact_y


def collide_bodies(a: Body, b: Body) -> bool:
    if not a.alive or not b.alive:
        return False
    dx = b.x - a.x
    dy = b.y - a.y
    dist = math.hypot(dx, dy) or 1e-6
    min_dist = a.radius + b.radius
    if dist >= min_dist:
        return False
    nx, ny = dx / dist, dy / dist
    overlap = min_dist - dist
    a.x -= nx * overlap * 0.5
    a.y -= ny * overlap * 0.5
    b.x += nx * overlap * 0.5
    b.y += ny * overlap * 0.5
    rvx = b.vx - a.vx
    rvy = b.vy - a.vy
    closing = rvx * nx + rvy * ny
    if closing < 0:
        a.vx += closing * nx
        a.vy += closing * ny
        b.vx -= closing * nx
        b.vy -= closing * ny
    return True


def step_world(world: World, dt: float, collide: bool = True) -> list[tuple[int, float, float]]:
    hits = []
    for index, body in enumerate(world.bodies):
        if not body.alive:
            continue
        body.x += body.vx * dt
        body.y += body.vy * dt
        hit, ix, iy = bounce_walls(body, world)
        if hit:
            hits.append((index, ix, iy))
    if collide:
        for i, a in enumerate(world.bodies):
            for b in world.bodies[i + 1 :]:
                collide_bodies(a, b)
                bounce_walls(a, world)
                bounce_walls(b, world)
    return hits


def tangent_points(px: float, py: float, radius: float, ix: float, iy: float) -> tuple[tuple[float, float], tuple[float, float]]:
    dx, dy = px - ix, py - iy
    dist = math.hypot(dx, dy) or 1e-6
    if dist <= radius + 1:
        nx, ny = dx / dist, dy / dist
        return (px - ny * radius, py + nx * radius), (px + ny * radius, py - nx * radius)
    length = math.sqrt(max(0.0, dist * dist - radius * radius))
    base = math.atan2(dy, dx)
    offset = math.acos(max(-1.0, min(1.0, length / dist)))
    a1 = base + offset
    a2 = base - offset
    return (ix + math.cos(a1) * length, iy + math.sin(a1) * length), (
        ix + math.cos(a2) * length,
        iy + math.sin(a2) * length,
    )


def point_in_triangle(px: float, py: float, a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
    v0x, v0y = c[0] - a[0], c[1] - a[1]
    v1x, v1y = b[0] - a[0], b[1] - a[1]
    v2x, v2y = px - a[0], py - a[1]
    dot00 = v0x * v0x + v0y * v0y
    dot01 = v0x * v1x + v0y * v1y
    dot02 = v0x * v2x + v0y * v2y
    dot11 = v1x * v1x + v1y * v1y
    dot12 = v1x * v2x + v1y * v2y
    denom = dot00 * dot11 - dot01 * dot01
    if abs(denom) < 1e-9:
        return False
    inv = 1.0 / denom
    u = (dot11 * dot02 - dot01 * dot12) * inv
    v = (dot00 * dot12 - dot01 * dot02) * inv
    return u >= 0 and v >= 0 and u + v <= 1


def circle_hits_triangle(cx: float, cy: float, radius: float, tri: tuple[tuple[float, float], tuple[float, float], tuple[float, float]]) -> bool:
    if point_in_triangle(cx, cy, *tri):
        return True
    for i in range(3):
        x1, y1 = tri[i]
        x2, y2 = tri[(i + 1) % 3]
        vx, vy = x2 - x1, y2 - y1
        length2 = vx * vx + vy * vy or 1e-6
        t = max(0.0, min(1.0, ((cx - x1) * vx + (cy - y1) * vy) / length2))
        dx, dy = cx - (x1 + t * vx), cy - (y1 + t * vy)
        if dx * dx + dy * dy <= radius * radius:
            return True
    return False


def seeded_rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(int(seed))
