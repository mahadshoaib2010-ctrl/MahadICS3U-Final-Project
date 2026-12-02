from ursina import *
import random

app = Ursina()
window.title = 'The Dungeon of Time 3D'

# ---------- Settings ----------
WALK_SPEED = 7
ROLL_SPEED = 15
ROLL_TIME = 0.45
ROLL_COOLDOWN = 0.25
BOUNDARY = 39
GRAVITY = 30
MAX_CLIMB = 3.5        # tallest ledge (measured from your feet) you can climb
SWING_TIME = 0.35
SWORD_RANGE = 2.6
SWORD_DAMAGE = 20
PLAYER_MAX_HP = 100

# ---------- World ----------
ground = Entity(model='plane', scale=80, texture='grass',
                texture_scale=(20, 20), collider='box')

random.seed(1)
for _ in range(25):
    x, z = random.uniform(-35, 35), random.uniform(-35, 35)
    if abs(x) < 14 and -8 < z < 28:   # keep the start and climbing areas clear
        continue
    Entity(model='cube', color=color.gray, position=(x, 2, z),
           scale=(2, 4, 2), collider='box')

def make_block(x, z, w, d, h, climbable=True):
    b = Entity(model='cube', color=color.brown if climbable else color.dark_gray,
               position=(x, h / 2, z), scale=(w, h, d), collider='box')
    b.top = h
    b.climbable = climbable
    return b

# a staircase of ledges to climb, plus one wall that is too tall
make_block(0, 12, 4, 4, 2.5)
make_block(0, 16, 4, 4, 5)
make_block(0, 20, 4, 4, 7.5)
make_block(-9, 12, 6, 2, 8, climbable=False)

# ---------- Player ----------
player = Entity(model='cube', color=color.azure, scale=(1, 2, 1), position=(0, 1.02, 0))
Entity(parent=player, model='cube', color=color.white,
       scale=(0.3, 0.15, 0.6), position=(0, 0.1, 0.6))
player.rolling = False
player.roll_timer = 0
player.roll_cooldown = 0
player.roll_dir = Vec3(0, 0, 1)
player.vy = 0
player.grounded = True
player.climbing = False
player.attacking = False
player.attack_t = 0
player.swing_hits = set()
player.hp = PLAYER_MAX_HP
player.invuln = 0
player.dead = False

# ---------- Sword (only visible while swinging) ----------
sword = Entity(enabled=False)
Entity(parent=sword, model='cube', color=color.light_gray,
       scale=(0.15, 0.1, 1.6), position=(0, 0, 1.1))

# ---------- Health bar (HUD) ----------
Text(text='HEALTH', parent=camera.ui, position=(-0.85, 0.48), scale=0.9)
hp_bg = Entity(parent=camera.ui, model='quad', color=color.black66,
               origin=(-.5, 0), position=(-0.85, 0.45), scale=(0.4, 0.035))
hp_fill = Entity(parent=camera.ui, model='quad', color=color.red,
                 origin=(-.5, 0), position=(-0.85, 0.45, -0.01), scale=(0.4, 0.035))
death_text = Text(text='YOU DIED', origin=(0, 0), scale=3, color=color.red)
death_text.enabled = False

def update_hp_bar():
    hp_fill.scale_x = 0.4 * max(player.hp, 0) / PLAYER_MAX_HP

def damage_player(amount):
    """Enemies will call this later. Rolling and the hit cooldown protect you."""
    if player.dead or player.rolling or player.invuln > 0:
        return
    player.hp -= amount
    player.invuln = 1.0
    update_hp_bar()
    if player.hp <= 0:
        player.dead = True
        player.visible = False
        sword.enabled = False
        death_text.enabled = True
        invoke(respawn, delay=2)

def respawn():
    player.hp = PLAYER_MAX_HP
    player.dead = False
    player.rolling = player.attacking = player.climbing = False
    player.rotation_x = 0
    player.position = (0, 1.02, 0)
    player.vy = 0
    player.invuln = 0
    player.visible = True
    death_text.enabled = False
    update_hp_bar()

# ---------- Training dummies ----------
targets = []

class Dummy(Entity):
    def __init__(self, x, z):
        super().__init__(position=(x, 0, z))
        self.max_hp = 60
        self.hp = 60
        self.body = Entity(parent=self, model='cube', color=color.red,
                           scale=(1.2, 2, 1.2), y=1, collider='box')
        self.bar_bg = Entity(parent=self, model='quad', color=color.black,
                             scale=(1.5, 0.2), y=2.7, billboard=True)
        self.bar_fill = Entity(parent=self.bar_bg, model='quad', color=color.lime,
                               origin=(-.5, 0), x=-.5, z=-.01, scale=(1, 0.8))
        targets.append(self)

    def take_damage(self, amount):
        self.hp -= amount
        self.bar_fill.scale_x = max(self.hp, 0) / self.max_hp
        if self.hp <= 0:
            targets.remove(self)
            x, z = self.x, self.z
            destroy(self)
            invoke(Dummy, x, z, delay=3)   # respawn for more testing
        else:
            self.body.color = color.white
            invoke(setattr, self.body, 'color', color.red, delay=0.1)

Dummy(6, -6)
Dummy(-6, -6)

# ---------- Third person camera ----------
cam_pivot = Entity(position=player.position + Vec3(0, 1.5, 0), rotation_x=15)
camera.parent = cam_pivot
camera.position = (0, 0, -10)
camera.rotation = (0, 0, 0)
mouse.locked = True

# ---------- Movement helpers ----------
def get_direction():
    move = Vec3(held_keys['d'] - held_keys['a'], 0, held_keys['w'] - held_keys['s'])
    if move.length() == 0:
        return None
    d = cam_pivot.forward * move.z + cam_pivot.right * move.x
    d.y = 0
    return d.normalized()

def move_player(delta, can_climb=False):
    """Move with wall collision. Returns True if a ledge climb started."""
    for axis in ('x', 'z'):
        d = delta.x if axis == 'x' else delta.z
        if d == 0:
            continue
        step = 1 if d > 0 else -1
        dir_vec = Vec3(step, 0, 0) if axis == 'x' else Vec3(0, 0, step)
        knee = Vec3(player.x, player.y - 0.5, player.z)
        hit = raycast(knee, dir_vec, distance=0.55 + abs(d), ignore=[player])
        if hit.hit:
            e = hit.entity
            if (can_climb and player.grounded and getattr(e, 'climbable', False)
                    and abs(d) >= 0.4 * delta.length()):
                height = e.top - (player.y - 1)
                if 0.3 < height <= MAX_CLIMB:
                    start_climb(e, dir_vec)
                    return True
            continue   # blocked on this axis
        if axis == 'x':
            player.x += d
        else:
            player.z += d
    player.x = clamp(player.x, -BOUNDARY, BOUNDARY)
    player.z = clamp(player.z, -BOUNDARY, BOUNDARY)
    return False

def apply_gravity():
    hit = raycast(player.world_position, Vec3(0, -1, 0), distance=100, ignore=[player])
    target = (hit.world_point.y if hit.hit else -100) + 1.02
    player.vy -= GRAVITY * time.dt
    player.y += player.vy * time.dt
    if player.y <= target:
        player.y = target
        player.vy = 0
        player.grounded = True
    else:
        player.grounded = False

# ---------- Climbing ----------
def start_climb(block, dir_vec):
    top_y = block.top + 1.02
    player.climbing = True
    player.climb_t = 0
    player.climb_start = Vec3(player.position)
    player.climb_end = Vec3(player.x + dir_vec.x * 1.2, top_y, player.z + dir_vec.z * 1.2)
    player.climb_time = 0.5 + (top_y - player.y) * 0.15
    player.look_at(player.position + dir_vec)

def update_climb():
    player.climb_t += time.dt / player.climb_time
    t = min(player.climb_t, 1)
    s, e = player.climb_start, player.climb_end
    if t < 0.7:      # pull yourself up the wall first...
        player.position = Vec3(s.x, lerp(s.y, e.y, t / 0.7), s.z)
    else:            # ...then step forward onto the ledge
        k = (t - 0.7) / 0.3
        player.position = Vec3(lerp(s.x, e.x, k), e.y, lerp(s.z, e.z, k))
    if player.climb_t >= 1:
        player.climbing = False
        player.vy = 0

# ---------- Roll ----------
def start_roll():
    if player.attacking:
        end_attack()
    direction = get_direction()
    player.roll_dir = direction if direction else Vec3(player.forward.x, 0, player.forward.z).normalized()
    player.look_at(player.position + player.roll_dir)
    player.rolling = True
    player.roll_timer = ROLL_TIME

# ---------- Sword ----------
def start_attack():
    player.attacking = True
    player.attack_t = 0
    player.swing_hits = set()
    sword.enabled = True

def end_attack():
    player.attacking = False
    sword.enabled = False

def update_attack():
    player.attack_t += time.dt
    t = player.attack_t / SWING_TIME
    sword.position = player.position + Vec3(0, 0.2, 0)
    sword.rotation_y = player.rotation_y + lerp(-80, 80, min(t, 1))
    if 0.2 < t < 0.8:   # the part of the swing that can actually hit
        forward = Vec3(player.forward.x, 0, player.forward.z).normalized()
        for tgt in targets[:]:
            if tgt in player.swing_hits:
                continue
            to = Vec3(tgt.x - player.x, 0, tgt.z - player.z)
            dist = to.length()
            if 0 < dist <= SWORD_RANGE and forward.dot(to.normalized()) > 0.3:
                player.swing_hits.add(tgt)   # one hit per target per swing
                tgt.take_damage(SWORD_DAMAGE)
    if t >= 1:
        end_attack()

# ---------- Main loop ----------
def update():
    cam_pivot.position = lerp(cam_pivot.position,
                              player.position + Vec3(0, 1.5, 0), 10 * time.dt)
    cam_pivot.rotation_y += mouse.velocity[0] * 40
    cam_pivot.rotation_x = clamp(cam_pivot.rotation_x - mouse.velocity[1] * 40, -5, 55)

    if player.dead:
        return

    player.roll_cooldown = max(0, player.roll_cooldown - time.dt)
    if player.invuln > 0:
        player.invuln = max(0, player.invuln - time.dt)
        player.visible = player.invuln == 0 or int(player.invuln * 14) % 2 == 0  # flicker

    if player.climbing:
        update_climb()
        return

    apply_gravity()

    if player.rolling:
        move_player(player.roll_dir * ROLL_SPEED * time.dt)
        player.rotation_x += (360 / ROLL_TIME) * time.dt
        player.roll_timer -= time.dt
        if player.roll_timer <= 0:
            player.rolling = False
            player.rotation_x = 0
            player.roll_cooldown = ROLL_COOLDOWN
        return

    if player.attacking:      # can't walk while swinging
        update_attack()
        return

    direction = get_direction()
    if direction:
        if not move_player(direction * WALK_SPEED * time.dt, can_climb=True):
            player.look_at(player.position + direction)

def input(key):
    if key == 'escape':
        quit()
    if player.dead or player.climbing:
        return
    if key == 'space' and not player.rolling and player.roll_cooldown <= 0:
        start_roll()
    if key == 'left mouse down' and not player.rolling and not player.attacking:
        start_attack()
    if key == 'k':      # test key: take 20 damage
        damage_player(20)
    if key == 'h':      # test key: heal 20
        player.hp = min(PLAYER_MAX_HP, player.hp + 20)
        update_hp_bar()

app.run()