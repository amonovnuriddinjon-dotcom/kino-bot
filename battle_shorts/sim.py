"""Battle simulations for rays and duel modes."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from battle_shorts.config import FPS, HEIGHT, WIDTH
from battle_shorts.physics import (
    Body,
    World,
    circle_hits_triangle,
    seeded_rng,
    step_world,
    tangent_points,
)

ARENA_CX = WIDTH / 2
ARENA_CY = 980
ARENA_R = 390
AVATAR_R = 52


@dataclass
class Fighter:
    name: str
    color: str
    hp: float
    max_hp: float
    body: Body
    weapon: str = ""
    shield: float = 0.0
    speed_boost: float = 0.0


@dataclass
class Ray:
    owner: int
    ix: float
    iy: float


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: str


@dataclass
class Pickup:
    kind: str
    x: float
    y: float
    ttl: float


@dataclass
class BattleState:
    mode: str
    title: str
    fighters: list[Fighter]
    world: World
    rays: list[Ray] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    pickups: list[Pickup] = field(default_factory=list)
    time: float = 0.0
    phase: str = "intro"
    countdown: int = 3
    shake: float = 0.0
    winner: int | None = None
    hits: int = 0
    events: list[tuple[float, str]] = field(default_factory=list)


def _spawn_fighters(entries: list[dict], rng, count: int) -> list[Fighter]:
    fighters = []
    for index, entry in enumerate(entries[:count]):
        angle = (2 * math.pi * index / count) - math.pi / 2
        dist = 40 if count > 2 else 120
        speed = 210 + float(rng.uniform(-20, 30))
        heading = angle + math.pi / 2 + float(rng.uniform(-0.4, 0.4))
        hp = float(rng.integers(110, 131))
        fighters.append(
            Fighter(
                name=entry["name"],
                color=entry["color"],
                hp=hp,
                max_hp=hp,
                body=Body(
                    x=ARENA_CX + math.cos(angle) * dist,
                    y=ARENA_CY + math.sin(angle) * dist,
                    vx=math.cos(heading) * speed,
                    vy=math.sin(heading) * speed,
                    radius=AVATAR_R if count > 2 else 70,
                ),
            )
        )
    return fighters


def make_battle(mode: str, title: str, entries: list[dict], seed: int) -> tuple[BattleState, object]:
    rng = seeded_rng(seed)
    count = 2 if mode == "duel" else min(8, len(entries))
    fighters = _spawn_fighters(entries, rng, count)
    world = World(ARENA_CX, ARENA_CY, ARENA_R, [f.body for f in fighters])
    state = BattleState(mode=mode, title=title, fighters=fighters, world=world)
    return state, rng


def _burst(state: BattleState, rng) -> None:
    for fighter in state.fighters:
        angle = math.atan2(fighter.body.y - ARENA_CY, fighter.body.x - ARENA_CX)
        speed = 240 + float(rng.uniform(0, 40))
        fighter.body.vx = math.cos(angle) * speed
        fighter.body.vy = math.sin(angle) * speed


def _explode(state: BattleState, fighter: Fighter, rng) -> None:
    fighter.body.alive = False
    fighter.hp = 0
    state.events.append((state.time, "boom"))
    for _ in range(28):
        angle = float(rng.uniform(0, math.tau))
        speed = float(rng.uniform(80, 280))
        state.particles.append(
            Particle(
                fighter.body.x, fighter.body.y,
                math.cos(angle) * speed, math.sin(angle) * speed,
                0.7, fighter.color,
            )
        )


def _alive(state: BattleState) -> list[int]:
    return [i for i, fighter in enumerate(state.fighters) if fighter.body.alive]


def _update_particles(state: BattleState, dt: float) -> None:
    kept = []
    for particle in state.particles:
        particle.life -= dt
        particle.x += particle.vx * dt
        particle.y += particle.vy * dt
        if particle.life > 0:
            kept.append(particle)
    state.particles = kept
    state.shake = max(0.0, state.shake - dt * 8)


def step_rays(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        if state.time >= 1.0:
            state.countdown = 3
        if state.time >= 2.0:
            state.countdown = 2
        if state.time >= 3.0:
            state.countdown = 1
        if state.time < 1.0 or abs(state.time - round(state.time)) < dt and 1 <= state.time <= 3:
            if abs(state.time - round(state.time)) < dt:
                state.events.append((state.time, "beep"))
        if state.time >= 4.0:
            state.phase = "fight"
            _burst(state, rng)
            state.events.append((state.time, "go"))
        _update_particles(state, dt)
        return
    if state.phase == "outro":
        _update_particles(state, dt)
        return

    hits = step_world(state.world, dt)
    for index, ix, iy in hits:
        if state.fighters[index].body.alive:
            state.rays.append(Ray(index, ix, iy))
            state.events.append((state.time, "bounce"))
    # Keep the newest rays so the arena stays readable.
    if len(state.rays) > 48:
        state.rays = state.rays[-48:]

    damage = 6.2 * dt
    for ray in state.rays:
        owner = state.fighters[ray.owner]
        if not owner.body.alive:
            continue
        t1, t2 = tangent_points(owner.body.x, owner.body.y, owner.body.radius, ray.ix, ray.iy)
        tri = ((ray.ix, ray.iy), t1, t2)
        for index, fighter in enumerate(state.fighters):
            if index == ray.owner or not fighter.body.alive:
                continue
            if circle_hits_triangle(fighter.body.x, fighter.body.y, fighter.body.radius * 0.85, tri):
                fighter.hp -= damage
                if int(state.time * FPS) % 4 == 0:
                    state.hits += 1
                    state.events.append((state.time, "damage"))
                    state.particles.append(
                        Particle(fighter.body.x, fighter.body.y, 0, -40, 0.25, owner.color)
                    )
                if fighter.hp <= 0:
                    _explode(state, fighter, rng)

    alive = _alive(state)
    if (len(alive) <= 1 and state.time >= 25) or state.time >= 40:
        state.winner = alive[0] if alive else 0
        state.phase = "outro"
        state.events.append((state.time, "win"))
    _update_particles(state, dt)


PICKUPS = ("sword", "bomb", "laser", "shield", "heart", "speed")


def step_duel(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        if state.time >= 3.0:
            state.phase = "fight"
            _burst(state, rng)
            state.events.append((state.time, "go"))
        elif abs(state.time - round(state.time)) < dt:
            state.events.append((state.time, "beep"))
        _update_particles(state, dt)
        return
    if state.phase == "outro":
        _update_particles(state, dt)
        return

    if float(rng.random()) < 0.035 and len(state.pickups) < 3:
        angle = float(rng.uniform(0, math.tau))
        dist = float(rng.uniform(40, ARENA_R - 80))
        state.pickups.append(
            Pickup(str(rng.choice(PICKUPS)), ARENA_CX + math.cos(angle) * dist, ARENA_CY + math.sin(angle) * dist, 6.0)
        )

    for fighter in state.fighters:
        if fighter.speed_boost > 0:
            fighter.speed_boost -= dt
        if fighter.shield > 0:
            fighter.shield -= dt

    step_world(state.world, dt)
    kept = []
    for pickup in state.pickups:
        pickup.ttl -= dt
        taken = False
        for fighter in state.fighters:
            if not fighter.body.alive:
                continue
            if math.hypot(fighter.body.x - pickup.x, fighter.body.y - pickup.y) <= fighter.body.radius + 22:
                _apply_pickup(state, fighter, pickup.kind, rng)
                taken = True
                break
        if not taken and pickup.ttl > 0:
            kept.append(pickup)
    state.pickups = kept

    a, b = state.fighters
    if a.body.alive and b.body.alive and math.hypot(a.body.x - b.body.x, a.body.y - b.body.y) <= a.body.radius + b.body.radius + 4:
        _duel_hit(state, a, b, rng)
        _duel_hit(state, b, a, rng)

    alive = _alive(state)
    if (len(alive) <= 1 and state.time >= 25) or state.time >= 40:
        state.winner = alive[0] if alive else 0
        state.phase = "outro"
        state.events.append((state.time, "win"))
    _update_particles(state, dt)


def _apply_pickup(state: BattleState, fighter: Fighter, kind: str, rng) -> None:
    state.events.append((state.time, "pickup"))
    if kind == "heart":
        fighter.hp = min(fighter.max_hp, fighter.hp + 18)
    elif kind == "shield":
        fighter.shield = 3.0
    elif kind == "speed":
        fighter.speed_boost = 3.0
        fighter.body.vx *= 1.25
        fighter.body.vy *= 1.25
    else:
        fighter.weapon = kind


def _duel_hit(state: BattleState, attacker: Fighter, defender: Fighter, rng) -> None:
    base = {"sword": 9, "bomb": 14, "laser": 11}.get(attacker.weapon, 5)
    if defender.shield > 0:
        base *= 0.35
    defender.hp -= base
    state.hits += 1
    state.shake = 1.0
    state.events.append((state.time, "damage"))
    if attacker.weapon == "bomb":
        attacker.weapon = ""
    if defender.hp <= 0:
        _explode(state, defender, rng)


def step_battle(state: BattleState, rng, dt: float = 1 / FPS) -> None:
    if state.mode == "duel":
        step_duel(state, rng, dt)
    else:
        step_rays(state, rng, dt)


def battle_finished(state: BattleState) -> bool:
    return state.phase == "outro" and state.time >= (state.events[-1][0] + 5.0 if state.events else 5.0)
