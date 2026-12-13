from ursina import *
import random
import math
from collections import deque

app = Ursina()
window.title = 'The Dungeon of Time 3D'

# ---------- Settings ----------
WALK_SPEED = 7
ROLL_SPEED = 15
ROLL_TIME = 0.45
ROLL_COOLDOWN = 0.25
BOUNDARY = 39
GRAVITY = 30
MAX_CLIMB = 3.5          # tallest ledge (measured from your feet) you can climb
SWING_TIME = 0.35
SWORD_RANGE = 2.6
SWORD_DAMAGE = 20
PLAYER_MAX_HP = 100

# ledge jump (walking off a high edge makes you leap instead of drop)
LEDGE_DROP_MIN = 1.0     # drops smaller than this are just walked down
LEDGE_JUMP_SPEED = 9     # how fast you travel forward during the leap
LEDGE_JUMP_UP = 7        # how hard you hop upward at the start

# enemies
ENEMY_HP = 60
ENEMY_SPEED = 3.5
ENEMY_DAMAGE = 15
ENEMY_ATTACK_RANGE = 1.8
AGGRO_ON_SIGHT = False   # False = enemies stay passive until you hit them
SIGHT_RANGE = 12         # only used when AGGRO_ON_SIGHT is True

# Z-targeting
Z_TARGET_HOLD = True     # True = hold right mouse, False = click to lock / click again to release
TARGET_RANGE = 20        # how close an enemy must be to lock on
TARGET_BREAK_RANGE = 28  # lock-on drops if the enemy gets farther than this

# ---------- Time slow (cooldown ability) ----------
TIME_SLOW_KEY = 'e'
TIME_SLOW_FACTOR = 0.3      # enemies move at 30% speed while it is active (you stay normal speed)
TIME_SLOW_DURATION = 4      # seconds it lasts
TIME_SLOW_COOLDOWN = 12     # seconds until you can use it again (starts when the slow ends)

# ---------- Time stop (very long cooldown ability) ----------
TIME_STOP_KEY = 'r'         # TEMPORARY until the ability menu exists (the menu will pick the ability)
TIME_STOP_DURATION = 3      # seconds time is stopped
TIME_STOP_COOLDOWN = 90     # seconds until you can use it again (starts when time restarts)

# ---------- Rewind (item from boss rooms, NO cooldown) ----------
REWIND_SECONDS = 5          # how far back it takes you (position AND health)
REWIND_MIN_SECONDS = 0.5    # refuse if there is less than this to go back to (so the item isn't wasted)
REWIND_INVULN = 0.75        # short protection after rewinding
REWIND_MAX_CARRY = 3        # how many rewind items you can hold
REWIND_PICKUP_RANGE = 1.8
REWIND_SPAWN_MIN = 20       # a new item appears every 20-50 seconds (random), one on the map at a time
REWIND_SPAWN_MAX = 50
# placeholder for the boss rooms: swap these for the real boss-room item spots later
REWIND_SPAWN_POINTS = [(22, 22), (-22, 22), (22, -22), (-22, -22), (0, -30)]
LOSE_ITEMS_ON_DEATH = False

# TEMPORARY until the menu exists: this key cycles the equipped item (sword -> rewind -> sword ...)
EQUIP_KEY = 'q'

# ---------- World ----------
ground = Entity(model='plane', scale=80, texture='grass',
                texture_scale=(20, 20), collider='box')

pillars = []
random.seed(1)          # same pillar layout every launch
for _ in range(25):
    x, z = random.uniform(-35, 35), random.uniform(-35, 35)
    if not (abs(x) < 14 and -14 < z < 28):   # keep the start, enemy, and climbing areas clear
        pillars.append(Entity(model='cube', color=color.gray, position=(x, 2, z),
                              scale=(2, 4, 2), collider='box'))

random.seed()           # from here on random really is random (item timing, enemy sidesteps)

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

# ---------- Time state ----------
class TimeState:
    speed = 1.0              # 1.0 = normal. Enemies multiply their time by this.
time_state = TimeState()

def refresh_time_speed():
    """Enemy time speed: stopped beats slowed beats normal."""
    if player.stop_left > 0:
        time_state.speed = 0.0
    elif player.slow_left > 0:
        time_state.speed = TIME_SLOW_FACTOR
    else:
        time_state.speed = 1.0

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
player.jumping = False     # mid ledge-jump
player.jump_dir = Vec3(0, 0, 1)
player.attacking = False
player.attack_t = 0
player.swing_hits = set()
player.hp = PLAYER_MAX_HP
player.invuln = 0
player.dead = False
player.target = None       # the enemy you're Z-targeting
player.recenter = False    # camera swings behind you when nothing is in range
player.clock = 0           # our own seconds counter (not slowed by time slow)
player.history = deque()   # (time, position, hp) snapshots for rewind
player.items = {'rewind': 0}
player.equipped = 'sword'  # 'sword' or 'rewind'
player.slow_left = 0
player.slow_cooldown = 0
player.stop_left = 0
player.stop_cooldown = 0

# ---------- Sword (only visible while swinging) ----------
sword = Entity(enabled=False)
Entity(parent=sword, model='cube', color=color.light_gray,
       scale=(0.15, 0.1, 1.6), position=(0, 0, 1.1))

# ---------- HUD ----------
Text(text='HEALTH', parent=camera.ui, position=(-0.85, 0.48), scale=0.9)
hp_bg = Entity(parent=camera.ui, model='quad', color=color.black66,
               origin=(-.5, 0), position=(-0.85, 0.45), scale=(0.4, 0.035))
hp_fill = Entity(parent=camera.ui, model='quad', color=color.red,
                 origin=(-.5, 0), position=(-0.85, 0.45, -0.01), scale=(0.4, 0.035))
item_text = Text(text='', parent=camera.ui, position=(-0.85, 0.40), scale=0.9)
Text(text='TIME SLOW [E]', parent=camera.ui, position=(-0.85, 0.365), scale=0.9)
slow_bg = Entity(parent=camera.ui, model='quad', color=color.black66,
                 origin=(-.5, 0), position=(-0.85, 0.335), scale=(0.4, 0.025))
slow_fill = Entity(parent=camera.ui, model='quad', color=color.lime,
                   origin=(-.5, 0), position=(-0.85, 0.335, -0.01), scale=(0.4, 0.025))
Text(text='TIME STOP [R]', parent=camera.ui, position=(-0.85, 0.30), scale=0.9)
stop_bg = Entity(parent=camera.ui, model='quad', color=color.black66,
                 origin=(-.5, 0), position=(-0.85, 0.27), scale=(0.4, 0.025))
stop_fill = Entity(parent=camera.ui, model='quad', color=color.lime,
                   origin=(-.5, 0), position=(-0.85, 0.27, -0.01), scale=(0.4, 0.025))
stop_tint = Entity(parent=camera.ui, model='quad', color=Color(0.9, 0.8, 0.3, 0.16), scale=(3, 3), z=2.05)
stop_tint.enabled = False
slow_tint = Entity(parent=camera.ui, model='quad', color=Color(0.2, 0.4, 1, 0.18), scale=(3, 3), z=2)
slow_tint.enabled = False
flash = Entity(parent=camera.ui, model='quad', color=Color(1, 1, 1, 0), scale=(3, 3), z=-1)
death_text = Text(text='YOU DIED', origin=(0, 0), scale=3, color=color.red)
death_text.enabled = False

# black cinema bars while Z-targeting, like Ocarina of Time
top_bar = Entity(parent=camera.ui, model='quad', color=color.black, scale=(3, 0.1), y=0.5, z=1)
bottom_bar = Entity(parent=camera.ui, model='quad', color=color.black, scale=(3, 0.1), y=-0.5, z=1)
top_bar.enabled = False
bottom_bar.enabled = False

# yellow diamond that floats over the locked-on enemy
marker = Entity()
Entity(parent=marker, model='cube', color=color.yellow, scale=0.45, rotation=(45, 0, 45))
marker.t = 0
marker.enabled = False

def update_hp_bar():
    hp_fill.scale_x = 0.4 * max(player.hp, 0) / PLAYER_MAX_HP

def update_item_text():
    if player.equipped == 'rewind':
        item_text.text = f'EQUIPPED: REWIND x{player.items["rewind"]}'
    else:
        item_text.text = f'EQUIPPED: SWORD   (rewind x{player.items["rewind"]})'

def damage_player(amount):
    """Enemies call this. Rolling and the hit cooldown protect you."""
    if player.dead or player.rolling or player.invuln > 0:
        return
    player.hp -= amount
    player.invuln = 1.0
    update_hp_bar()
    if player.hp <= 0:
        player.dead = True
        player.visible = False
        player.target = None
        player.recenter = False
        sword.enabled = False
        cancel_time_slow()              # normal speed while you are dead
        cancel_time_stop()
        player.history.clear()
        death_text.enabled = True
        invoke(respawn, delay=2)

def respawn():
    player.hp = PLAYER_MAX_HP
    player.dead = False
    player.rolling = player.attacking = player.climbing = player.jumping = False
    player.target = None
    player.recenter = False
    player.rotation_x = 0
    player.position = (0, 1.02, 0)
    player.vy = 0
    player.invuln = 0
    player.visible = True
    death_text.enabled = False
    player.history.clear()          # you can never rewind to before you died
    cancel_time_slow()
    player.slow_cooldown = 0
    if LOSE_ITEMS_ON_DEATH:
        player.items['rewind'] = 0
        player.equipped = 'sword'
    update_hp_bar()
    update_item_text()

# ---------- Enemies ----------
targets = []

class Enemy(Entity):
    def __init__(self, x, z):
        super().__init__(position=(x, 0, z))
        self.max_hp = ENEMY_HP
        self.hp = ENEMY_HP
        self.aggro = False
        self.state = 'idle'      # idle -> chase -> windup -> recover -> chase ...
        self.state_t = 0
        self.knock = Vec3(0, 0, 0)
        self.side = random.choice((-1, 1))   # which way to sidestep around walls
        self.dead = False
        self.stored = 0          # damage you did while time was stopped
        self.base_color = color.red
        self.body = Entity(parent=self, model='cube', color=self.base_color,
                           scale=(1.2, 2, 1.2), y=1, collider='box')
        Entity(parent=self, model='cube', color=color.white,      # "face" so you can see where it looks
               scale=(0.8, 0.3, 0.2), position=(0, 1.5, 0.62))
        self.bar_bg = Entity(parent=self, model='quad', color=color.black,
                             scale=(1.5, 0.2), y=2.7, billboard=True)
        self.bar_fill = Entity(parent=self.bar_bg, model='quad', color=color.lime,
                               origin=(-.5, 0), x=-.5, z=-.01, scale=(1, 0.8))
        self.stored_text = Text(text='', parent=self, y=3.3, scale=14, origin=(0, 0),
                                billboard=True, color=color.yellow)
        targets.append(self)

    def refresh_color(self):
        if self.dead:
            return
        self.body.color = color.yellow if self.state == 'windup' else self.base_color

    def step(self, delta, slide=False):
        """Move with wall collision (same idea as the player).
        slide=True: if a wall blocks us, sidestep around it instead of getting stuck."""
        start = Vec3(self.x, 0, self.z)
        self.move_axes(delta)
        if slide and delta.length() > 0:
            moved = (Vec3(self.x, 0, self.z) - start).length()
            if moved < delta.length() * 0.3:               # barely moved = blocked
                side = Vec3(-delta.z, 0, delta.x).normalized() * delta.length() * self.side
                self.move_axes(side)

    def move_axes(self, delta):
        for axis in ('x', 'z'):
            d = delta.x if axis == 'x' else delta.z
            if d != 0:
                s = 1 if d > 0 else -1
                dir_vec = Vec3(s, 0, 0) if axis == 'x' else Vec3(0, 0, s)
                hit = raycast(Vec3(self.x, 0.5, self.z), dir_vec,
                              distance=0.7 + abs(d), ignore=[self.body])
                if not hit.hit:                  # only move if nothing is in the way
                    if axis == 'x':
                        self.x += d
                    else:
                        self.z += d
        self.x = clamp(self.x, -BOUNDARY, BOUNDARY)
        self.z = clamp(self.z, -BOUNDARY, BOUNDARY)

    def take_damage(self, amount):
        if player.stop_left > 0:                 # time is stopped: remember the hit, apply it later
            self.stored += amount
            self.stored_text.text = f'-{self.stored}'
            self.body.color = color.white
            invoke(self.refresh_color, delay=0.1)
            return
        self.apply_damage(amount)

    def release_stored_damage(self):
        amount, self.stored = self.stored, 0
        self.stored_text.text = ''
        if amount > 0:
            self.apply_damage(amount)

    def apply_damage(self, amount):
        self.hp -= amount
        self.bar_fill.scale_x = max(self.hp, 0) / self.max_hp
        if self.hp <= 0:
            self.dead = True
            targets.remove(self)
            if player.target is self:      # let go of the lock-on before this enemy is destroyed
                release_target()
            x, z = self.x, self.z
            destroy(self)
            invoke(respawn_enemy, x, z, delay=3)   # comes back so you can keep testing
            return
        self.aggro = True                   # getting hit wakes it up
        if self.state == 'windup':          # a hit interrupts its attack
            self.state, self.state_t = 'recover', 0
        elif self.state == 'idle':
            self.state = 'chase'
        away = Vec3(self.x - player.x, 0, self.z - player.z)
        if away.length() > 0:
            self.knock = away.normalized() * 9
        self.body.color = color.white
        invoke(self.refresh_color, delay=0.1)

    def update(self):
        if self.dead:
            return
        if time_state.speed == 0:                # time is stopped: frozen solid
            return
        dt = time.dt * time_state.speed      # time slow makes enemies use less time
        if self.knock.length() > 0.2:       # knockback slide
            self.step(self.knock * dt)
            self.knock = lerp(self.knock, Vec3(0, 0, 0), min(1, 8 * dt))
        to = Vec3(player.x - self.x, 0, player.z - self.z)
        dist = to.length()
        if AGGRO_ON_SIGHT and dist < SIGHT_RANGE:
            self.aggro = True
        if not self.aggro or player.dead or dist == 0:
            return                          # passive: does nothing
        if self.state == 'idle':
            self.state = 'chase'
        self.look_at(Vec3(player.x, self.y, player.z))
        self.state_t += dt
        if self.state == 'chase':
            if dist > ENEMY_ATTACK_RANGE:
                self.step(to.normalized() * ENEMY_SPEED * dt, slide=True)
            else:
                self.state, self.state_t = 'windup', 0     # starts flashing yellow
                self.refresh_color()
        elif self.state == 'windup':
            if self.state_t >= 0.5:
                close = dist <= ENEMY_ATTACK_RANGE + 0.6 + 0.001   # tiny tolerance for float rounding
                same_level = abs((player.y - 1) - self.y) < 2.5
                if close and same_level:
                    damage_player(ENEMY_DAMAGE)
                self.state, self.state_t = 'recover', 0
                self.refresh_color()
        elif self.state == 'recover':
            if self.state_t >= 0.8:
                self.state, self.state_t = 'chase', 0

def respawn_enemy(x, z):
    # wait until the player has moved away so it doesn't spawn on top of them
    if Vec3(player.x - x, 0, player.z - z).length() < 3:
        invoke(respawn_enemy, x, z, delay=1)
    else:
        Enemy(x, z)

Enemy(6, -6)
Enemy(-6, -6)
Enemy(0, -14)

# ---------- Third person camera ----------
cam_pivot = Entity(position=player.position + Vec3(0, 1.5, 0), rotation_x=15)
camera.parent = cam_pivot
camera.position = (0, 0, -10)
camera.rotation = (0, 0, 0)
mouse.locked = True

def ease_yaw(goal, speed):
    """Turn the camera toward a yaw angle the short way round."""
    diff = (goal - cam_pivot.rotation_y + 180) % 360 - 180
    cam_pivot.rotation_y += diff * min(1, speed * time.dt)

# ---------- Z-targeting ----------
def acquire_target():
    best, best_d = None, TARGET_RANGE
    for t in targets:
        d = Vec3(t.x - player.x, 0, t.z - player.z).length()
        if 0 < d < best_d:
            los = raycast(Vec3(player.x, player.y, player.z),
                          Vec3(t.x - player.x, 0, t.z - player.z).normalized(),
                          distance=d, ignore=[player, t.body])
            if not los.hit:             # a wall in the way means you can't lock on
                best, best_d = t, d
    return best

def press_target():
    player.target = acquire_target()
    player.recenter = Z_TARGET_HOLD and player.target is None

def release_target():
    player.target = None
    player.recenter = False

def face_target():
    if player.target is not None:
        player.look_at(Vec3(player.target.x, player.y, player.target.z))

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
        if d != 0:
            step = 1 if d > 0 else -1
            dir_vec = Vec3(step, 0, 0) if axis == 'x' else Vec3(0, 0, step)
            perp = Vec3(0, 0, 1) if axis == 'x' else Vec3(1, 0, 0)
            hit = None
            for offset in (0, -0.45, 0.45):   # center first, then both sides of the body
                if hit is None:               # once a wall is found, stop looking
                    origin = Vec3(player.x, player.y - 0.5, player.z) + perp * offset
                    h = raycast(origin, dir_vec, distance=0.55 + abs(d), ignore=[player])
                    if h.hit:
                        hit = h
            if hit is not None:               # blocked on this axis (unless it is a climb)
                e = hit.entity
                if (can_climb and player.grounded and getattr(e, 'climbable', False)
                        and abs(d) >= 0.4 * delta.length()):
                    height = e.top - (player.y - 1)
                    if 0.3 < height <= MAX_CLIMB:
                        start_climb(e, dir_vec)
                        return True
            else:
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

# ---------- Ledge jump ----------
def check_ledge(direction):
    """Walking off a high edge makes you leap forward (like Link) instead of dropping straight down."""
    if not player.grounded:
        return False
    # a wall right ahead means this isn't a ledge
    wall = raycast(Vec3(player.x, player.y - 0.5, player.z), direction,
                   distance=0.9, ignore=[player])
    if wall.hit:
        return False
    # look at the ground just past your feet
    probe = Vec3(player.x, player.y, player.z) + direction * 0.6
    ahead = raycast(probe, Vec3(0, -1, 0), distance=100, ignore=[player])
    if not ahead.hit:
        return False
    drop = (player.y - 1.02) - ahead.world_point.y
    if drop > LEDGE_DROP_MIN:
        player.jumping = True
        player.jump_dir = direction
        player.vy = LEDGE_JUMP_UP
        player.grounded = False
        player.look_at(player.position + direction)
        return True
    return False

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
    face_target()           # when locked on, the swing aims at the target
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
            if tgt not in player.swing_hits:
                to = Vec3(tgt.x - player.x, 0, tgt.z - player.z)
                dist = to.length()
                in_front = 0 < dist <= SWORD_RANGE and forward.dot(to.normalized()) > 0.3
                same_level = abs(tgt.y - (player.y - 1)) <= 2.5      # not too far above or below
                if in_front and same_level:
                    los = raycast(Vec3(player.x, player.y, player.z), to.normalized(),
                                  distance=dist, ignore=[player, tgt.body])
                    if not los.hit:                                  # no wall in the way
                        player.swing_hits.add(tgt)                   # one hit per target per swing
                        tgt.take_damage(SWORD_DAMAGE)
    if t >= 1:
        end_attack()

# ---------- Time slow ----------
def start_time_slow():
    if player.dead or player.slow_left > 0 or player.slow_cooldown > 0:
        return False
    player.slow_left = TIME_SLOW_DURATION
    refresh_time_speed()
    return True

def cancel_time_slow():
    """Stop the slow with no cooldown (used when you die)."""
    player.slow_left = 0
    slow_tint.enabled = False       # update() stops running when you die, so switch it off here
    refresh_time_speed()

def end_time_slow():
    cancel_time_slow()
    player.slow_cooldown = TIME_SLOW_COOLDOWN

# ---------- Time stop ----------
def start_time_stop():
    if player.dead or player.stop_left > 0 or player.stop_cooldown > 0:
        return False
    player.stop_left = TIME_STOP_DURATION
    refresh_time_speed()
    return True

def end_time_stop():
    """Time restarts: every enemy takes all the damage you stored on it, all at once."""
    player.stop_left = 0
    refresh_time_speed()
    player.stop_cooldown = TIME_STOP_COOLDOWN
    for e in list(targets):
        e.release_stored_damage()

def cancel_time_stop():
    """You died while time was stopped: time restarts, stored damage is thrown away."""
    if player.stop_left > 0:
        player.stop_left = 0
        player.stop_cooldown = TIME_STOP_COOLDOWN     # you did use it
    stop_tint.enabled = False         # update() stops running when you die, so switch it off here
    refresh_time_speed()
    for e in list(targets):
        e.stored = 0
        e.stored_text.text = ''

# ---------- Rewind ----------
def use_rewind():
    """Take you back REWIND_SECONDS: position and health. Needs an item and you must be alive."""
    if player.dead or player.items['rewind'] <= 0 or not player.history:
        return False
    when, pos, hp = player.history[0]                 # oldest snapshot = about REWIND_SECONDS ago
    if player.clock - when < REWIND_MIN_SECONDS:      # nothing worth going back to
        return False
    player.items['rewind'] -= 1
    player.position = Vec3(pos)
    player.hp = max(player.hp, hp)                    # rewind can give health back, never take it
    player.vy = 0
    player.rolling = player.attacking = player.climbing = player.jumping = False
    player.rotation_x = 0
    sword.enabled = False
    player.invuln = REWIND_INVULN
    player.history.clear()                            # start recording again from here
    player.history.append((player.clock, Vec3(player.position), player.hp))
    if player.items['rewind'] == 0:
        player.equipped = 'sword'
    update_hp_bar()
    update_item_text()
    flash.color = Color(1, 1, 1, 0.6)
    flash.animate_color(Color(1, 1, 1, 0), duration=0.4)
    return True

def cycle_equipped():
    """TEMPORARY stand-in for the menu: sword <-> rewind (only if you own one)."""
    if player.equipped == 'sword' and player.items['rewind'] > 0:
        player.equipped = 'rewind'
    else:
        player.equipped = 'sword'
    update_item_text()

def use_equipped():
    if player.equipped == 'rewind':
        use_rewind()
    else:
        start_attack()

# ---------- Rewind item pickups ----------
rewind_pickups = []

class RewindPickup(Entity):
    def __init__(self, x, z):
        super().__init__(model='cube', color=color.cyan, position=(x, 1, z),
                         scale=0.7, rotation=(45, 0, 45))
        self.t = 0
        rewind_pickups.append(self)

    def update(self):
        self.t += time.dt
        self.rotation_y += 120 * time.dt
        self.y = 1 + math.sin(self.t * 3) * 0.15
        if player.dead or player.items['rewind'] >= REWIND_MAX_CARRY:
            return
        near = Vec3(player.x - self.x, 0, player.z - self.z).length() <= REWIND_PICKUP_RANGE
        if near and abs(player.y - self.y) < 2.5:     # roughly on the same level
            player.items['rewind'] += 1
            rewind_pickups.remove(self)
            update_item_text()
            destroy(self)

def next_spawn_delay():
    return random.uniform(REWIND_SPAWN_MIN, REWIND_SPAWN_MAX)

def spawn_rewind_item():
    invoke(spawn_rewind_item, delay=next_spawn_delay())    # always line up the next attempt
    if rewind_pickups:                                      # only one on the map at a time
        return
    spots = [p for p in REWIND_SPAWN_POINTS
             if all(math.hypot(p[0] - q.x, p[1] - q.z) > 3 for q in pillars)]
    if spots:
        x, z = random.choice(spots)
        RewindPickup(x, z)

invoke(spawn_rewind_item, delay=next_spawn_delay())

# ---------- Main loop ----------
def update():
    # drop the lock-on if the target died or got too far away
    t = player.target
    if t is not None and (t.dead or Vec3(t.x - player.x, 0, t.z - player.z).length() > TARGET_BREAK_RANGE):
        release_target()

    # camera
    cam_pivot.position = lerp(cam_pivot.position,
                              player.position + Vec3(0, 1.5, 0), 10 * time.dt)
    if player.target is not None:
        # locked on: swing behind the player so the target is straight ahead
        to = player.target.position - player.position
        ease_yaw(math.degrees(math.atan2(to.x, to.z)), 8)
        cam_pivot.rotation_x = lerp(cam_pivot.rotation_x, 18, min(1, 6 * time.dt))
    elif player.recenter:
        # nothing to lock on to: swing behind the way you're facing
        ease_yaw(player.rotation_y, 8)
        cam_pivot.rotation_x = lerp(cam_pivot.rotation_x, 15, min(1, 6 * time.dt))
    else:
        cam_pivot.rotation_y += mouse.velocity[0] * 40
        cam_pivot.rotation_x = clamp(cam_pivot.rotation_x - mouse.velocity[1] * 40, -5, 55)

    # lock-on visuals
    locked = player.target is not None
    top_bar.enabled = locked
    bottom_bar.enabled = locked
    marker.enabled = locked
    if locked:
        marker.t += time.dt
        marker.position = player.target.position + Vec3(0, 3.6 + math.sin(marker.t * 5) * 0.15, 0)
        marker.rotation_y += 180 * time.dt

    if player.dead:
        return

    # still holding the lock button but the target died/dropped: grab the next one
    if (Z_TARGET_HOLD and held_keys['right mouse'] and player.target is None
            and not player.recenter and not player.climbing and not player.jumping):
        press_target()

    player.roll_cooldown = max(0, player.roll_cooldown - time.dt)
    if player.invuln > 0:
        player.invuln = max(0, player.invuln - time.dt)
        player.visible = player.invuln == 0 or int(player.invuln * 14) % 2 == 0  # flicker

    # time slow timers + bar
    if player.slow_left > 0:
        player.slow_left -= time.dt
        if player.slow_left <= 0:
            end_time_slow()
    elif player.slow_cooldown > 0:
        player.slow_cooldown = max(0, player.slow_cooldown - time.dt)
    slow_tint.enabled = player.slow_left > 0
    if player.slow_left > 0:
        slow_fill.color = color.azure
        slow_fill.scale_x = 0.4 * player.slow_left / TIME_SLOW_DURATION
    elif player.slow_cooldown > 0:
        slow_fill.color = color.gray
        slow_fill.scale_x = 0.4 * (1 - player.slow_cooldown / TIME_SLOW_COOLDOWN)
    else:
        slow_fill.color = color.lime
        slow_fill.scale_x = 0.4

    # time stop timers + bar
    if player.stop_left > 0:
        player.stop_left -= time.dt
        if player.stop_left <= 0:
            end_time_stop()
    elif player.stop_cooldown > 0:
        player.stop_cooldown = max(0, player.stop_cooldown - time.dt)
    stop_tint.enabled = player.stop_left > 0
    if player.stop_left > 0:
        stop_fill.color = color.gold
        stop_fill.scale_x = 0.4 * player.stop_left / TIME_STOP_DURATION
    elif player.stop_cooldown > 0:
        stop_fill.color = color.gray
        stop_fill.scale_x = 0.4 * (1 - player.stop_cooldown / TIME_STOP_COOLDOWN)
    else:
        stop_fill.color = color.lime
        stop_fill.scale_x = 0.4

    # remember where you were (for rewind)
    player.clock += time.dt
    player.history.append((player.clock, Vec3(player.position), player.hp))
    while player.clock - player.history[0][0] > REWIND_SECONDS:
        player.history.popleft()

    if player.climbing:
        update_climb()
        return

    apply_gravity()

    if player.jumping:        # mid-leap: fly forward until you land
        move_player(player.jump_dir * LEDGE_JUMP_SPEED * time.dt)
        if player.grounded:
            player.jumping = False
        return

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
    started_climb = False
    if direction:
        started_climb = move_player(direction * WALK_SPEED * time.dt, can_climb=True)
    if not started_climb:
        if direction and check_ledge(direction):
            return                                          # leap off the edge
        if player.target is not None:
            face_target()                                   # strafe around the target
        elif direction:
            player.look_at(player.position + direction)     # face the way you walk

def input(key):
    if key == 'escape':
        quit()
    if key == 'right mouse up' and Z_TARGET_HOLD:
        release_target()
    if key == 'k':      # test key: take 20 damage (works any time)
        damage_player(20)
    if key == 'h' and not player.dead:     # test key: heal 20
        player.hp = min(PLAYER_MAX_HP, player.hp + 20)
        update_hp_bar()
    if key == TIME_SLOW_KEY:
        start_time_slow()                  # checks for dead / cooldown itself
    if key == TIME_STOP_KEY:
        start_time_stop()                  # (the ability menu will call these later)
    if player.dead or player.climbing or player.jumping:
        return
    if key == EQUIP_KEY:
        cycle_equipped()
    if key == 'right mouse down':
        if Z_TARGET_HOLD or player.target is None:
            press_target()
        else:
            release_target()
    if key == 'space' and not player.rolling and player.roll_cooldown <= 0:
        start_roll()
    if key == 'left mouse down' and not player.rolling and not player.attacking:
        use_equipped()

update_item_text()

app.run()