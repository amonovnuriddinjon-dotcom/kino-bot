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
)

ARENA_CX = WIDTH / 2
ARENA_CY = 650
ARENA_R = 480
AVATAR_R = 32
INTRO_SECONDS = 2.0
PLANNED_SECONDS = 30.0
OUTRO_SECONDS = 2.6
BRIGHT_COLORS = ("#FFB000", "#00D4FF", "#FF4FD8", "#7CFF6B", "#B18CFF", "#FFFFFF", "#4D8DFF", "#FF8A65")
INTRO_COLORS = ("#00E5FF", "#E10600", "#FF2BD6", "#FFE14A", "#39FF14", "#B14DFF", "#FF8A00", "#F2F2F2")
PICKUPS = ("sword", "hammer", "bomb", "laser", "shield", "heart")


@dataclass
class Fighter:
    name: str
    color: str
    border: str
    hp: float
    max_hp: float
    body: Body
    rays_made: int = 0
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
    fade: float = 1.0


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


def ray_base(ray: Ray, fighter: Fighter) -> tuple[tuple[float, float], tuple[float, float]]:
    dx = fighter.body.x - ray.ix
    dy = fighter.body.y - ray.iy
    dist = math.hypot(dx, dy) or 1.0
    px, py = -dy / dist, dx / dist
    half = fighter.body.radius
    return (
        (fighter.body.x + px * half, fighter.body.y + py * half),
        (fighter.body.x - px * half, fighter.body.y - py * half),
    )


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
        bright = BRIGHT_COLORS[len(used) % len(BRIGHT_COLORS)]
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


def _spawn_fighters(entries: list[dict], rng, count: int, mode: str) -> list[Fighter]:
    fighters = []
    used: list[str] = []
    for index, entry in enumerate(entries[:count]):
        angle = (2 * math.pi * index / count) - math.pi / 2
        if mode == "rays":
            color = INTRO_COLORS[index % len(INTRO_COLORS)]
            radius = AVATAR_R
            dist = ARENA_R - radius - 18
            speed = 310 + float(rng.uniform(-20, 30))
        else:
            color = _visible_color(entry["color"], used)
            radius = 70
            dist = ARENA_R * 0.38
            speed = 230 + float(rng.uniform(-15, 25))
        used.append(color)
        heading = angle + math.pi / 2 + float(rng.uniform(-0.35, 0.35))
        hp = float(rng.integers(110, 131))
        fighters.append(
            Fighter(
                name=entry["name"],
                color=color,
                border=color,
                hp=hp,
                max_hp=hp,
                body=Body(
                    x=ARENA_CX + math.cos(angle) * dist,
                    y=ARENA_CY + math.sin(angle) * dist,
                    vx=math.cos(heading) * speed,
                    vy=math.sin(heading) * speed,
                    radius=radius,
                ),
            )
        )
    return fighters


def make_battle(mode: str, title: str, entries: list[dict], seed: int) -> tuple[BattleState, object]:
    rng = seeded_rng(seed)
    count = 2 if mode == "duel" else min(8, len(entries))
    fighters = _spawn_fighters(entries, rng, count, mode)
    world = World(ARENA_CX, ARENA_CY, ARENA_R, [f.body for f in fighters])
    return BattleState(mode=mode, title=title, fighters=fighters, world=world), rng


def _burst(state: BattleState, rng) -> None:
    for fighter in state.fighters:
        angle = math.atan2(fighter.body.y - ARENA_CY, fighter.body.x - ARENA_CX)
        speed = 320 + float(rng.uniform(0, 40))
        fighter.body.vx = math.cos(angle) * speed
        fighter.body.vy = math.sin(angle) * speed


def _explode(state: BattleState, fighter: Fighter, rng) -> None:
    fighter.body.alive = False
    fighter.hp = 0
    state.last_ko = state.time
    state.shake = 0.7
    state.flash = 0.12
    state.events.append((state.time, "boom"))
    state.rays = [ray for ray in state.rays if state.fighters[ray.owner] is not fighter]
    state.shockwaves.append(Shockwave(fighter.body.x, fighter.body.y, fighter.body.radius, 0.4, fighter.color))
    for _ in range(int(rng.integers(46, 72))):
        angle = float(rng.uniform(0, math.tau))
        speed = float(rng.uniform(80, 320))
        state.particles.append(
            Particle(
                fighter.body.x, fighter.body.y,
                math.cos(angle) * speed, math.sin(angle) * speed,
                float(rng.uniform(0.4, 0.85)), fighter.color, float(rng.uniform(4, 10)),
            )
        )


def _alive(state: BattleState) -> list[int]:
    return [i for i, fighter in enumerate(state.fighters) if fighter.body.alive]


def _update_fx(state: BattleState, dt: float) -> None:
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
        wave.radius += 240 * dt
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


def _maybe_finish(state: BattleState) -> None:
    alive = _alive(state)
    if len(alive) <= 1 or state.time >= 31.2:
        state.winner = max(alive, key=lambda i: state.fighters[i].hp) if alive else 0
        state.phase = "outro"
        if state.last_ko <= 0:
            state.last_ko = state.time
        state.events.append((state.time, "win"))


def _rays_damage(state: BattleState) -> float:
    fight = max(0.0, state.time - INTRO_SECONDS)
    alive = len(_alive(state))
    dps = 5.5
    if fight < 4:
        dps = 8.0
    elif alive <= 2:
        dps = 2.4
    if state.time >= 29:
        dps = 12.0
    return dps


def step_rays(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        state.countdown = 3 if state.time < 0.66 else 2 if state.time < 1.33 else 1
        if abs(state.time - 0.04) < dt or abs(state.time - 0.66) < dt or abs(state.time - 1.33) < dt:
            state.events.append((state.time, "beep"))
        if state.time >= INTRO_SECONDS:
            state.phase = "fight"
            state.events.append((state.time, "go"))
        _update_fx(state, dt)
        return
    if state.phase == "outro":
        _update_fx(state, dt)
        return

    hits = step_world(state.world, dt, collide=False)
    for index, ix, iy in hits:
        fighter = state.fighters[index]
        if not fighter.body.alive:
            continue
        fighter.rays_made += 1
        owned = [ray for ray in state.rays if ray.owner == index]
        if len(owned) >= 3:
            oldest = min(owned, key=lambda ray: ray.born)
            oldest.fade = min(oldest.fade, 0.35)
        state.rays.append(Ray(index, ix, iy, state.time))
        state.events.append((state.time, "bounce"))
        inward = math.atan2(ARENA_CY - iy, ARENA_CX - ix)
        for _ in range(7):
            angle = inward + float(rng.uniform(-0.5, 0.5))
            speed = float(rng.uniform(60, 180))
            state.particles.append(
                Particle(ix, iy, math.cos(angle) * speed, math.sin(angle) * speed, 0.28, fighter.color, 5)
            )
    # Drop fully faded older rays, keep newest three visible per owner.
    visible = []
    for index in range(len(state.fighters)):
        owned = sorted((ray for ray in state.rays if ray.owner == index), key=lambda ray: ray.born, reverse=True)
        for rank, ray in enumerate(owned):
            if rank >= 3:
                ray.fade -= dt * 2.2
            if ray.fade > 0.05 and state.fighters[index].body.alive:
                visible.append(ray)
    state.rays = visible

    dps = _rays_damage(state) * dt
    gained = [0.0] * len(state.fighters)
    for ray in state.rays:
        owner = state.fighters[ray.owner]
        if not owner.body.alive or ray.fade < 0.2:
            continue
        b1, b2 = ray_base(ray, owner)
        tri = ((ray.ix, ray.iy), b1, b2)
        for index, fighter in enumerate(state.fighters):
            if index == ray.owner or not fighter.body.alive:
                continue
            if circle_hits_triangle(fighter.body.x, fighter.body.y, fighter.body.radius * 0.85, tri):
                fighter.hp -= dps
                gained[ray.owner] += dps
                if int(state.time * FPS) % 6 == 0:
                    state.hits += 1
                    state.events.append((state.time, "damage"))
                if fighter.hp <= 0:
                    _explode(state, fighter, rng)
    for index, amount in enumerate(gained):
        if state.fighters[index].body.alive and amount:
            state.fighters[index].hp += amount

    _pace_rays(state, rng, dt)
    _maybe_finish(state)
    _update_fx(state, dt)


def _pace_rays(state: BattleState, rng, dt: float) -> None:
    if state.phase != "fight":
        return
    fight = state.time - INTRO_SECONDS
    alive = [fighter for fighter in state.fighters if fighter.body.alive]
    dead = len(state.fighters) - len(alive)
    target_dead = 0
    if fight >= 1.6:
        target_dead = 1
    if fight >= 4:
        target_dead = 3
    if fight >= 8:
        target_dead = 5
    if fight >= 11:
        target_dead = 6
    if len(alive) == 2 and fight >= 24:
        weakest = min(alive, key=lambda fighter: fighter.hp)
        weakest.hp -= 55 * dt
        if weakest.hp <= 0:
            _explode(state, weakest, rng)
        return
    if dead >= target_dead or not alive:
        return
    weakest = min(alive, key=lambda fighter: fighter.hp)
    weakest.hp -= 42 * dt
    if weakest.hp <= 0:
        _explode(state, weakest, rng)


def step_duel(state: BattleState, rng, dt: float) -> None:
    state.time += dt
    if state.phase == "intro":
        state.countdown = 3 if state.time < 0.66 else 2 if state.time < 1.33 else 1
        if state.time >= INTRO_SECONDS:
            state.phase = "fight"
            _burst(state, rng)
            state.events.append((state.time, "go"))
        _update_fx(state, dt)
        return
    if state.phase == "outro":
        _update_fx(state, dt)
        return

    if float(rng.random()) < 0.04 and len(state.pickups) < 3:
        x = float(rng.uniform(180, WIDTH - 180))
        y = float(rng.uniform(ARENA_CY - 40, ARENA_CY + 280))
        state.pickups.append(Pickup(str(rng.choice(PICKUPS)), x, y, 6.5, 0.0))

    for fighter in state.fighters:
        fighter.shield = max(0.0, fighter.shield - dt)
        fighter.attack = max(0.0, fighter.attack - dt)

    step_world(state.world, dt, collide=True)
    kept = []
    for pickup in state.pickups:
        pickup.ttl -= dt
        pickup.rise = min(1.0, pickup.rise + dt * 3)
        taken = False
        for fighter in state.fighters:
            if fighter.body.alive and math.hypot(fighter.body.x - pickup.x, fighter.body.y - pickup.y) <= fighter.body.radius + 28:
                state.events.append((state.time, "pickup"))
                if pickup.kind == "heart":
                    fighter.hp = min(fighter.max_hp + 20, fighter.hp + 18)
                elif pickup.kind == "shield":
                    fighter.shield = 3.0
                else:
                    fighter.weapon = pickup.kind
                taken = True
                break
        if not taken and pickup.ttl > 0:
            kept.append(pickup)
    state.pickups = kept

    a, b = state.fighters
    if a.body.alive and b.body.alive:
        dist = math.hypot(a.body.x - b.body.x, a.body.y - b.body.y)
        if dist <= a.body.radius + b.body.radius + 20 or (a.weapon == "laser" or b.weapon == "laser") and dist < 280:
            _duel_hit(state, a, b, rng)
            _duel_hit(state, b, a, rng)
        if state.time > 22:
            a.hp -= 2.4 * dt
            b.hp -= 2.1 * dt
            if a.hp <= 0:
                _explode(state, a, rng)
            if b.hp <= 0:
                _explode(state, b, rng)
    _maybe_finish(state)
    _update_fx(state, dt)


def _duel_hit(state: BattleState, attacker: Fighter, defender: Fighter, rng) -> None:
    if attacker.attack > 0 or not attacker.body.alive or not defender.body.alive:
        return
    base = {"sword": 3.2, "hammer": 3.8, "bomb": 4.6, "laser": 3.4}.get(attacker.weapon, 2.0)
    if defender.shield > 0:
        base *= 0.35
    defender.hp -= base
    attacker.attack = 0.28
    attacker.attack_kind = attacker.weapon or "punch"
    state.hits += 1
    state.shake = 0.7
    state.events.append((state.time, "damage"))
    state.beams.append(Beam(attacker.body.x, attacker.body.y, defender.body.x, defender.body.y, 0.16, attacker.color))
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
    return state.phase == "outro" and state.winner is not None and state.time >= state.last_ko + OUTRO_SECONDS
