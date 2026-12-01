from ursina import *
import random

app = Ursina()
window.title = 'The Dungeon of Time 3D'

# ---------- Settings ----------
WALK_SPEED = 7
ROLL_SPEED = 15
ROLL_TIME = 0.45
ROLL_COOLDOWN = 0.25

# ---------- World ----------
ground = Entity(model='plane', scale=80, texture='grass',
                texture_scale=(20, 20), collider='box')

random.seed(1)
for _ in range(25):
    Entity(model='cube', color=color.gray,
           position=(random.uniform(-35, 35), 2, random.uniform(-35, 35)),
           scale=(2, 4, 2), collider='box')

# ---------- Player ----------
player = Entity(model='cube', color=color.azure, scale=(1, 2, 1), y=1)
Entity(parent=player, model='cube', color=color.white,
       scale=(0.3, 0.15, 0.6), position=(0, 0.1, 0.6))
player.rolling = False
player.roll_timer = 0
player.roll_cooldown = 0
player.roll_dir = Vec3(0, 0, 1)

# ---------- Third person camera ----------
cam_pivot = Entity(position=player.position + Vec3(0, 1.5, 0), rotation_x=15)
camera.parent = cam_pivot
camera.position = (0, 0, -10)
camera.rotation = (0, 0, 0)
mouse.locked = True

def get_direction():
    """Direction the player is pushing, relative to the camera (or None)."""
    move = Vec3(held_keys['d'] - held_keys['a'], 0, held_keys['w'] - held_keys['s'])
    if move.length() == 0:
        return None
    d = cam_pivot.forward * move.z + cam_pivot.right * move.x
    d.y = 0
    return d.normalized()

def start_roll():
    direction = get_direction()
    # roll the way you're pushing, or straight ahead if standing still
    player.roll_dir = direction if direction else Vec3(player.forward.x, 0, player.forward.z).normalized()
    player.look_at(player.position + player.roll_dir)
    player.rolling = True
    player.roll_timer = ROLL_TIME

def update():
    # camera
    cam_pivot.position = lerp(cam_pivot.position,
                              player.position + Vec3(0, 1.5, 0), 10 * time.dt)
    cam_pivot.rotation_y += mouse.velocity[0] * 40
    cam_pivot.rotation_x = clamp(cam_pivot.rotation_x - mouse.velocity[1] * 40, -5, 55)

    player.roll_cooldown = max(0, player.roll_cooldown - time.dt)

    if player.rolling:
        # locked into the roll: move fast, ignore input, do a flip
        player.position += player.roll_dir * ROLL_SPEED * time.dt
        player.rotation_x += (360 / ROLL_TIME) * time.dt
        player.roll_timer -= time.dt
        if player.roll_timer <= 0:
            player.rolling = False
            player.rotation_x = 0
            player.roll_cooldown = ROLL_COOLDOWN
        return

    direction = get_direction()
    if direction:
        player.position += direction * WALK_SPEED * time.dt
        player.look_at(player.position + direction)

def input(key):
    if key == 'space' and not player.rolling and player.roll_cooldown <= 0:
        start_roll()
    if key == 'escape':
        quit()

app.run()