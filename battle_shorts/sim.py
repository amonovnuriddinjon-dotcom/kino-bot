"""Battle simulations for rays and duel modes."""
from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass, field

from battle_shorts.config import FPS, WIDTH
from battle_shorts.physics import (
    Body,
    World,
    circle_hits_triangle,
    seeded_rng,
    step_world,
    tangent_points,
)

ARENA_CX = WIDTH / 2
ARENA_CY = 900
ARENA_R = 470
AVATAR_R = 75
INTRO_SECONDS = 2.0
PLANNED_SECONDS = 34.0
OUTRO_SECONDS = 4.0
BRIGHT_COLORS = ("#FFB000", "#00D4FF", "#FF4FD8", "#7CFF6B", "#B18CFF", "#FFFFFF", "#4D8DFF", "#FF8A65")
PICKUPS = ("sword", "hammer", "bomb", "laser", "shield", "heart")


@dataclass
class Fighter:
    name: str
    color: str
    border: str
    hp: float
    max_hp: float
    body: Body
    weapon: str = ""
    shield: float = 0.0
    speed_boost: float = 0.0
    attack: float = 0.0
    attack_kind: str = ""


@dataclass
class Ray:
    owner: int
    ix: float
    iy: float
    born: float
    life: float = 3.2


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: str
    size: float = 8.0


@dataclass
class Shockwave:
    x: float
    y: float
    radius: float
    life: float
    color: str


@dataclass
class Pickup:
    kind: str
    x: float
    y: float
    ttl: float
    rise: float = 0.0


@dataclass
class Beam:
    x1: float
    y1: float
    x2: float
    y2: float
    life: float
    color: str


@dataclass
class BattleState:
    mode: str
    title: str
    fighters: list[Fighter]
    world: World
    rays: list[Ray] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    shockwaves: list[Shockwave] = field(default_factory=list)
    pickups: list[Pickup] = field(default_factory=list)
    beams: list[Beam] = field(default_factory=list)
    time: float = 0.0
    phase: str = "intro"
    countdown: int = 3
    shake: float = 0.0
    flash: float = 0.0
    winner: int | None = None
    hits: int = 0
    last_ko: float = 0.0
    planned_end: float = PLANNED_SECONDS
    events: list[tuple[float, str]] = field(default_factory=list)


def _rgb(color: str) -> tuple[int, int, int]:
    text = color.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _hue(color: str) -> float:
    r, g, b = [c / 255 for c in _rgb(color)]
    return colorsys.rgb_to_hsv(r, g, b)[0]


def _visible_color(color: str, used: list[str]) -> str:
    rgb = _rgb(color)
    maximum = max(rgb)
    if maximum < 90:
        bright = "#FFFFFF"
        for candidate in BRIGHT_COLORS:
            if candidate.lower() not in [c.lower() for c in used]:
                bright = candidate
                break
    elif maximum < 200:
        factor = 200 / maximum
        rgb = tuple(min(255, round(c * factor)) for c in rgb)
        bright = "#" + "".join(f"{c:02X}" for c in rgb)
    else:
        bright = color if color.startswith("#") else f"#{color}"
    for other in used:
        delta = abs(_hue(bright) - _hue(other))
        delta = min(delta, 1 - delta)
        if delta < 0.08:
            for candidate in BRIGHT_COLORS:
                if candidate.lower() not in [c.lower() for c in used]:
                    return candidate
    return bright


def _spawn_fighters(entries: list[dict], rng, count: int) -> list[Fighter]:
    fighters = []
    used: list[str] = []
    spread = ARENA_R * (0.68 if count > 2 else 0.40)
    for index, entry in enumerate(entries[:count]):
        angle = (2 * math.pi * index / count) - math.pi / 2
        speed = 230 + float(rng.uniform(-15, 25))
        heading = angle + math.pi / 2 + float(rng.uniform(-0.25, 0.25))
        hp = float(rng.integers(110, 131))
        color = _visible_color(entry["color"], used)
        used.append(color)
        fighters.append(
            Fighter(
                name=entry["name"],
                color=color,
                border=color,
                hp=hp,
                max_hp=hp,
                body=Body(
                    x=ARENA_CX + math.cos(angle) * spread,
                    y=ARENA_CY + math.sin(angle) * spread,
                    vx=math.cos(heading) * speed,
                    vy=math.sin(heading) * speed,
                    radius=AVATAR_R if count > 2 else 82,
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
        speed = 260 + float(rng.uniform(0, 40))
        fighter.body.vx = math.cos(angle) * speed
        fighter.body.vy = math.sin(angle) * speed


def _explode(state: BattleState, fighter: Fighter, rng) -> None:
    fighter.body.alive = False
    fighter.hp = 0
    state.last_ko = state.time
    state.shake = 1.0
    state.flash = 0.18
    state.events.append((state.time, "boom"))
    state.shockwaves.append(Shockwave(fighter.body.x, fighter.body.y, fighter.body.radius, 0.45, fighter.color))
    count = int(rng.integers(40, 81))
    for _ in range(count):
        angle = float(rng.uniform(0, math.tau))
        speed = float(rng.uniform(90, 340))
        state.particles.append(
            Particle(
                fighter.body.x, fighter.body.y,
                math.cos(angle) * speed, math.sin(angle) * speed,
                float(rng.uniform(0.45, 0.9)), fighter.color, float(rng.uniform(5, 12)),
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
    waves = []
    for wave in state.shockwaves:
        wave.life -= dt
        wave.radius += 220 * dt
        if wave.life > 0:
            waves.append(wave)
    state.shockwaves = waves
    beams = []
    for beam in state.beams:
        beam.life -= dt
        if beam.life > 0:
            beams.append(beam)
    state.beams = beams
    state.shake = max(0.0, state.shake - dt * 6)
    state.flash = max(0.0, state.flash - dt)


def _damage_scale(state: BattleState) -> float:
    fight = max(0.0, state.time - INTRO_SECONDS)
    scale = 1.0 + fight * 0.03
    alive = len(_alive(state))
    expected_alive = max(1, 8 - int(max(0.0, fight - 5) / 2.8)) if state.mode == "rays" else (2 if fight < 20 else 1)
    if alive > expected_alive:
        scale *= 1.25
    if state.time > 26:
        scale *= 1.7
        state.world.radius = max(320.0, state.world.radius - 10 * (1 / FPS))
    return min(scale, 2.6)


def _maybe_finish(state: BattleState) -> None:
    alive = _alive(state)
    if len(alive) <= 1 or state.time >= 36:
        state.winner = max(alive, key=lambda i: state.fighters[i].hp) if alive else 0
        state.phase = "outro"
        if state.last_ko <= 0:
            state.last_ko = state.time
        state.events.append((state.time, "win"))


def step_rays(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        state.countdown = 3 if state.time < 0.7 else 2 if state.time < 1.3 else 1
        if abs(state.time - 0.05) < dt or abs(state.time - 0.7) < dt or abs(state.time - 1.3) < dt:
            state.events.append((state.time, "beep"))
        if state.time >= INTRO_SECONDS:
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
        if not state.fighters[index].body.alive:
            continue
        owned = [ray for ray in state.rays if ray.owner == index]
        if len(owned) >= 3:
            oldest = min(owned, key=lambda ray: ray.born)
            state.rays.remove(oldest)
        state.rays.append(Ray(index, ix, iy, state.time))
        state.events.append((state.time, "bounce"))
    state.rays = [ray for ray in state.rays if state.time - ray.born <= ray.life and state.fighters[ray.owner].body.alive]

    damage = 18.0 * dt * _damage_scale(state)
    if state.last_ko and state.time - state.last_ko < 1.1:
        damage *= 0.25
    for ray in state.rays:
        owner = state.fighters[ray.owner]
        t1, t2 = tangent_points(owner.body.x, owner.body.y, owner.body.radius, ray.ix, ray.iy)
        tri = ((ray.ix, ray.iy), t1, t2)
        for index, fighter in enumerate(state.fighters):
            if index == ray.owner or not fighter.body.alive:
                continue
            if circle_hits_triangle(fighter.body.x, fighter.body.y, fighter.body.radius * 0.9, tri):
                fighter.hp -= damage
                if int(state.time * FPS) % 5 == 0:
                    state.hits += 1
                    state.events.append((state.time, "damage"))
                    state.particles.append(Particle(fighter.body.x, fighter.body.y, 0, -50, 0.22, owner.color, 6))
                if fighter.hp <= 0:
                    _explode(state, fighter, rng)

    _pace_eliminations(state, rng, dt)
    _maybe_finish(state)
    _update_particles(state, dt)


def _pace_eliminations(state: BattleState, rng, dt: float) -> None:
    if state.mode != "rays" or state.phase != "fight":
        return
    fight = state.time - INTRO_SECONDS
    # First KO around 6s of fighting, then one every ~3s, leaving a final duel.
    target_dead = 0
    if fight >= 5:
        target_dead = min(6, 1 + int((fight - 5) / 2.8))
    alive = [fighter for fighter in state.fighters if fighter.body.alive]
    dead = len(state.fighters) - len(alive)
    if len(alive) == 2 and fight >= 24:
        weakest = min(alive, key=lambda fighter: fighter.hp)
        weakest.hp -= 22 * dt
        if weakest.hp <= 0:
            _explode(state, weakest, rng)
        return
    if dead >= target_dead or not alive:
        return
    weakest = min(alive, key=lambda fighter: fighter.hp)
    weakest.hp -= 32 * dt
    if weakest.hp <= 0:
        _explode(state, weakest, rng)


def step_duel(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        state.countdown = 3 if state.time < 0.7 else 2 if state.time < 1.3 else 1
        if abs(state.time - 0.05) < dt or abs(state.time - 0.7) < dt or abs(state.time - 1.3) < dt:
            state.events.append((state.time, "beep"))
        if state.time >= INTRO_SECONDS:
            state.phase = "fight"
            _burst(state, rng)
            state.events.append((state.time, "go"))
        _update_particles(state, dt)
        return
    if state.phase == "outro":
        _update_particles(state, dt)
        return

    if float(rng.random()) < 0.04 and len(state.pickups) < 3:
        x = float(rng.uniform(180, WIDTH - 180))
        y = float(rng.uniform(ARENA_CY - 80, ARENA_CY + 280))
        state.pickups.append(Pickup(str(rng.choice(PICKUPS)), x, y, 6.5, 0.0))
        for _ in range(10):
            state.particles.append(Particle(x, y, float(rng.uniform(-40, 40)), float(rng.uniform(-80, -10)), 0.35, "#C2B280", 5))

    for fighter in state.fighters:
        fighter.speed_boost = max(0.0, fighter.speed_boost - dt)
        fighter.shield = max(0.0, fighter.shield - dt)
        fighter.attack = max(0.0, fighter.attack - dt)

    step_world(state.world, dt)
    kept = []
    for pickup in state.pickups:
        pickup.ttl -= dt
        pickup.rise = min(1.0, pickup.rise + dt * 3)
        taken = False
        for fighter in state.fighters:
            if fighter.body.alive and math.hypot(fighter.body.x - pickup.x, fighter.body.y - pickup.y) <= fighter.body.radius + 28:
                _apply_pickup(state, fighter, pickup.kind)
                taken = True
                break
        if not taken and pickup.ttl > 0:
            kept.append(pickup)
    state.pickups = kept

    a, b = state.fighters
    reach = 36 if (a.weapon or b.weapon) else 8
    dist = math.hypot(a.body.x - b.body.x, a.body.y - b.body.y) if a.body.alive and b.body.alive else 999
    if a.body.alive and b.body.alive and dist <= a.body.radius + b.body.radius + reach:
        _duel_hit(state, a, b, rng)
        _duel_hit(state, b, a, rng)
    elif a.body.alive and b.body.alive and dist < 240 and int(state.time * FPS) % 8 == 0:
        closer = a if a.weapon else b
        other = b if closer is a else a
        _duel_hit(state, closer, other, rng)
    elif a.body.alive and b.body.alive and a.weapon == "laser" and math.hypot(a.body.x - b.body.x, a.body.y - b.body.y) < 280:
        _duel_hit(state, a, b, rng)
    elif a.body.alive and b.body.alive and b.weapon == "laser" and math.hypot(a.body.x - b.body.x, a.body.y - b.body.y) < 280:
        _duel_hit(state, b, a, rng)

    if state.time > 22 and a.body.alive and b.body.alive:
        chip = 3.2 * dt * _damage_scale(state)
        a.hp -= chip
        b.hp -= chip * 0.85
        if a.hp <= 0:
            _explode(state, a, rng)
        if b.hp <= 0:
            _explode(state, b, rng)
    _maybe_finish(state)
    _update_particles(state, dt)


def _apply_pickup(state: BattleState, fighter: Fighter, kind: str) -> None:
    state.events.append((state.time, "pickup"))
    if kind == "heart":
        fighter.hp = min(fighter.max_hp, fighter.hp + 18)
    elif kind == "shield":
        fighter.shield = 3.0
    else:
        fighter.weapon = kind


def _duel_hit(state: BattleState, attacker: Fighter, defender: Fighter, rng) -> None:
    if attacker.attack > 0:
        return
    scale = _damage_scale(state)
    base = {"sword": 3.4, "hammer": 4.0, "bomb": 5.2, "laser": 3.6}.get(attacker.weapon, 2.2) * scale
    if defender.shield > 0:
        base *= 0.35
    defender.hp -= base
    attacker.attack = 0.28
    attacker.attack_kind = attacker.weapon or "punch"
    state.hits += 1
    state.shake = 0.8
    state.events.append((state.time, "damage"))
    state.beams.append(Beam(attacker.body.x, attacker.body.y, defender.body.x, defender.body.y, 0.16, attacker.color))
    if attacker.weapon == "bomb":
        attacker.weapon = ""
        state.shockwaves.append(Shockwave(defender.body.x, defender.body.y, 20, 0.3, "#FFB000"))
    if defender.hp <= 0:
        _explode(state, defender, rng)


def step_battle(state: BattleState, rng, dt: float = 1 / FPS) -> None:
    if state.mode == "duel":
        step_duel(state, rng, dt)
    else:
        step_rays(state, rng, dt)


def battle_finished(state: BattleState) -> bool:
    return state.phase == "outro" and state.winner is not None and state.time >= state.last_ko + OUTRO_SECONDS
