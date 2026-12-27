"""Panda3D viewer: draws the Simulation and nothing else."""
import math
import os

import pygame
from direct.filter.CommonFilters import CommonFilters
from direct.showbase.ShowBase import ShowBase
from panda3d.core import (CardMaker, Point2, Point3, Texture,
                          TransparencyAttrib, WindowProperties,
                          loadPrcFileData)

import hud
import scene3d
from core import config as c, evasion, firing, mission
from core.city import SITE
from core.csp import MAST
from core.duel import AceDrone
from core.entities import PATTERNS, Turret3D
from core.gru import GRUEstimator
from core.simulation import Simulation, default_turrets
from core.tracks import (BEHAVIOURS, ReplayDrone, TrackClusterer,
                         TrackMonitor)
from music import Music
from sounds import SoundFX
from sprites import Effects, draw_reticle
from theme import GOLD

loadPrcFileData("", """
window-title Interceptor 3D
win-size 1280 720
audio-library-name null
""")          # the 2D game's mixer plays the sound, not Panda3D

MODE_PATHS, MODE_CITY, MODE_BEHAVE, MODE_EVADE, MODE_DUEL = range(5)
VARIANTS = (PATTERNS, mission.METHODS, tuple(BEHAVIOURS),
            ("genetic", "weave", "random_search"),
            ("depth 1", "depth 2", "depth 3"))
FIRST_VARIANT = (0, 2, 0, 0, 1)          # CITY opens on A*, DUEL on depth 2
DEFAULT_ON = ("Kalman", "GRU", "RL trigger")
ROUTE_COLOUR = {"bfs": (1, .83, .31), "ucs": (.31, .86, 1),
                "astar": (.74, .47, 1)}


class View(ShowBase):
    def __init__(self):
        super().__init__()
        self.disableMouse()
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        self.sfx, self.music = SoundFX(), Music()
        self.music.start()

        self.on = set(DEFAULT_ON)
        self.variant = list(FIRST_VARIANT)
        self.mode, self.menu = MODE_PATHS, True
        self.noise, self.paused, self.help = 15, False, False
        self.angle, self.accumulator, self.camera_mode = 0.0, 0.0, 0
        _, self.placement, _, self.routes = mission.plan()
        self.clusterer = TrackClusterer()
        self.effects = Effects()

        self.towers = scene3d.build_world(self)
        self.filters, self.glow = CommonFilters(self.win, self.cam), False
        self.drone, self.rotors = scene3d.make_drone(self)
        self.dots = [scene3d.make_dot(self) for _ in range(12)]
        self.base_node = self.defences = self.route_node = None
        self.turret_nodes, self.bullet_nodes, self.trail_node = {}, [], None

        self.overlay = Texture("hud")
        self.hud_node = self.surface = None

        for key, action in (
                ("escape", self.back), ("tab", self.next_variant),
                ("t", self.next_variant), ("p", self.toggle_pause),
                ("space", self.toggle_pause), ("m", self.toggle_sound),
                ("c", self.next_camera), ("b", self.toggle_glow),
                ("h", self.toggle_help), ("f11", self.toggle_fullscreen),
                ("mouse1", self.click)):
            self.accept(key, action)
        self.accept("arrow_up", self.change_noise, [5])
        self.accept("arrow_down", self.change_noise, [-5])
        for number in range(1, 7):
            self.accept(str(number), self.number, [number - 1])
        self.accept("f12", self.screenshot, ["shot3d"])
        self.reload()
        self.taskMgr.add(self.tick, "tick")

    # ----- choosing what to watch -----
    def make_simulation(self):
        variant = VARIANTS[self.mode][self.variant[self.mode]]
        if self.mode == MODE_CITY:
            sim = mission.routed_simulation(variant, self.noise)
        else:
            sim = Simulation(self.noise, pattern=(
                variant if self.mode == MODE_PATHS else "straight"))
        site = sim.turrets[0].position
        everyone = default_turrets(self.noise, site) + [Turret3D(
            "RL trigger", site, GRUEstimator(self.noise),
            firing.load_policy("qtable"))]
        sim.turrets = [t for t in everyone if t.name in self.on]
        sim.auto_reset = False
        if self.mode == MODE_BEHAVE:
            sim.drone = ReplayDrone(variant)
        elif self.mode == MODE_EVADE:
            sim.drone = evasion.EvasiveDrone(evasion.load_plan(variant),
                                             variant)
        elif self.mode == MODE_DUEL:
            sim.drone = AceDrone(SITE, depth=int(variant[-1]))
        return sim, site

    def reload(self):
        self.sim, site = self.make_simulation()
        self.monitor = TrackMonitor(self.noise)
        self.trail, self.accumulator = [], 0.0
        self.effects = Effects()
        self.counts = {t.name: (0, 0) for t in self.sim.turrets}

        for node in [*self.turret_nodes.values(), self.base_node,
                     self.defences, self.route_node]:
            if node is not None:
                node.removeNode()
        self.base_node = scene3d.make_turret_base(self, site)
        self.turret_nodes, self.defences, self.route_node = {}, None, None
        count = len(self.sim.turrets)
        for i, t in enumerate(self.sim.turrets):
            node = scene3d.make_turret(self, hud.COLOURS[t.name])
            spread = (i - (count - 1) / 2) * min(24, 66 / max(count - 1, 1))
            node.setPos(site[0] + spread, site[1], site[2] + 24)
            node.lookAt(site[0] - 200, site[1], site[2] + 100)
            self.turret_nodes[t.name] = node
        if self.mode == MODE_CITY:
            self.towers.show()
        else:
            self.towers.hide()                  # open sky around the action
        if self.mode == MODE_CITY:
            # only the route being flown, so the city stays readable
            method = VARIANTS[MODE_CITY][self.variant[MODE_CITY]]
            line = [tuple(mission.point(n)) for n in self.routes[method][0]]
            self.route_node = scene3d.polyline(self.render, line,
                                               ROUTE_COLOUR[method], 3)
            self.defences = scene3d.make_defences(self, self.placement, MAST)

    def start(self, mode):
        self.mode, self.menu, self.help, self.paused = mode, False, False, False
        self.reload()

    def number(self, index):
        if self.menu:
            if index < len(hud.MODES):
                self.start(index)
            return
        name = hud.TURRETS[index][0]
        if name in self.on and len(self.on) == 1:
            return                          # keep at least one turret
        self.on ^= {name}
        self.reload()

    def click(self):
        if not self.mouseWatcherNode.hasMouse() or self.surface is None:
            return
        mouse = self.mouse_position()
        size = self.surface.get_size()
        rects = hud.card_rects(size) if self.menu else hud.toggle_rects(size)
        for i, rect in enumerate(rects):
            if rect.collidepoint(mouse):
                self.number(i)
                return

    def back(self):
        if self.menu:
            self.userExit()
        elif self.help:
            self.help = False
        else:
            self.menu = True

    def next_variant(self):
        if not self.menu:
            self.variant[self.mode] = ((self.variant[self.mode] + 1)
                                       % len(VARIANTS[self.mode]))
            self.reload()

    def change_noise(self, step):
        if not self.menu:
            self.noise = min(100, max(0, self.noise + step))
            self.reload()

    def toggle_pause(self):
        self.paused = not self.paused and not self.menu

    def toggle_help(self):
        self.help = not self.help and not self.menu

    def toggle_sound(self):
        self.sfx.toggle_mute()
        self.music.set_muted(self.sfx.muted)

    def toggle_glow(self):
        self.glow = not self.glow
        scene3d.set_glow(self, self.filters, self.glow)

    def next_camera(self):
        self.camera_mode = (self.camera_mode + 1) % 3

    def toggle_fullscreen(self):
        wanted = WindowProperties()
        if self.win.getProperties().getFullscreen():
            wanted.setFullscreen(False)
            wanted.setSize(1280, 720)
        else:
            wanted.setFullscreen(True)
            wanted.setSize(self.pipe.getDisplayWidth(),
                           self.pipe.getDisplayHeight())
        self.win.requestProperties(wanted)

    # ----- every frame -----
    def tick(self, task):
        dt = min(self.clock.getDt(), .25)
        for key, way in (("arrow_left", -1), ("arrow_right", 1)):
            if self.mouseWatcherNode and self.mouseWatcherNode.isButtonDown(key):
                self.angle += way * dt
        if not (self.paused or self.help):
            # fixed time steps, so the viewer behaves like the experiments
            self.accumulator += dt
            while self.accumulator >= c.DT:
                self.step()
                self.accumulator -= c.DT
            self.effects.update(dt)
            for rotor in self.rotors:
                rotor.setH(rotor, 1400 * dt)
        if self.menu:
            self.angle = .35 * math.sin(task.time * .2)     # slow sway
        self.draw_world()
        self.move_camera()
        self.draw_overlay()
        return task.cont

    def step(self):
        before = tuple(self.sim.drone.position)
        self.sim.update()
        heard = set()
        for t in self.sim.turrets:
            hits, shots = self.counts[t.name]
            events = [e for e, new in (("fire", t.shots > shots),
                                       ("hit", t.hits > hits)) if new]
            self.counts[t.name] = (t.hits, t.shots)
            if self.menu:
                continue                    # the title screen is quiet
            for event in events:
                if event not in heard:
                    self.sfx.play(event, t.name)
                    heard.add(event)
                if event == "hit":
                    spot = self.to_screen(before)
                    if spot:
                        self.effects.explode(*spot, hud.COLOURS[t.name],
                                             "HIT!")
        if self.sim.drone.is_out():
            self.sim.reset_round()
            self.trail = []
            self.monitor.reset()
        else:
            self.monitor.step(self.sim.readings[-1])

    def move_camera(self):
        x, y, z = self.sim.drone.position
        if self.camera_mode == 1 and not self.menu:          # chase
            self.camera.setPos(x - 180, y - 200, z + 90)
            self.camera.lookAt(x + 60, y, z)
        elif self.camera_mode == 2 and not self.menu:        # top, like 2D
            self.camera.setPos(c.SIZE_X / 2, 300, 1350)
            self.camera.setHpr(0, -90, 0)
        else:
            cx = c.SIZE_X / 2
            self.camera.setPos(cx + 1000 * math.sin(self.angle),
                               300 - 1000 * math.cos(self.angle),
                               600 if self.mode == MODE_CITY else 430)
            self.camera.lookAt(cx, 300, 80)

    def draw_world(self):
        sim = self.sim
        here = tuple(sim.drone.position)
        self.drone.setPos(*here)
        vx, vy, _ = sim.drone.velocity
        self.drone.setH(math.degrees(math.atan2(vy, vx)))

        if not (self.paused or self.help):
            self.trail = (self.trail + [here])[-70:]
        if self.trail_node:
            self.trail_node.removeNode()
            self.trail_node = None
        if len(self.trail) > 1:
            self.trail_node = scene3d.polyline(self.render, self.trail,
                                               (1, .32, .36), 3)
        readings = sim.readings[-len(self.dots):]
        for i, dot in enumerate(self.dots):
            if i < len(readings):
                dot.setPos(*readings[i])
                dot.show()
            else:
                dot.hide()

        for node in self.bullet_nodes:
            node.removeNode()
        self.bullet_nodes = []
        for t in sim.turrets:
            if t.aim_point is not None:
                self.turret_nodes[t.name].lookAt(*t.aim_point)
            for p in t.projectiles:
                node = scene3d.make_bullet(self, hud.COLOURS[t.name])
                node.setPos(*p.position)
                self.bullet_nodes.append(node)

    # ----- the 2D layer -----
    def to_screen(self, position):
        """Window pixel under a 3D point, or None if it is out of view."""
        if self.surface is None:
            return None
        local = self.cam.getRelativePoint(self.render, Point3(*position))
        flat = Point2()
        if not self.camLens.project(local, flat):
            return None
        width, height = self.surface.get_size()
        return ((flat.x + 1) / 2 * width, (1 - flat.y) / 2 * height)

    def mouse_position(self):
        if not (self.mouseWatcherNode and self.mouseWatcherNode.hasMouse()):
            return (-1, -1)
        m = self.mouseWatcherNode.getMouse()
        width, height = self.surface.get_size()
        return ((m.x + 1) / 2 * width, (1 - m.y) / 2 * height)

    def state(self):
        behaviour = None
        if self.mode == MODE_BEHAVE:
            row = self.monitor.features()
            behaviour = ("observing..." if row is None
                         else self.clusterer.classify(row))
        return {"mode": self.mode, "behaviour": behaviour,
                "variant": VARIANTS[self.mode][self.variant[self.mode]]
                .replace("_", " ").replace("astar", "A*"),
                "noise": self.noise, "paused": self.paused,
                "muted": self.sfx.muted, "help": self.help,
                "turrets": {t.name: (t.hits, t.shots)
                            for t in self.sim.turrets}}

    def make_hud_card(self, size):
        """Full-window card. The texture has power-of-two sides, which every
        graphics driver accepts, and only its lower left part is shown."""
        wide, tall = (1 << (side - 1).bit_length() for side in size)
        self.padded = pygame.Surface((wide, tall), pygame.SRCALPHA)
        self.overlay.setup2dTexture(wide, tall, Texture.T_unsigned_byte,
                                    Texture.F_rgba8)
        card = CardMaker("hud")
        card.setFrameFullscreenQuad()
        card.setUvRange((0, 0), (size[0] / wide, size[1] / tall))
        if self.hud_node:
            self.hud_node.removeNode()
        self.hud_node = self.render2d.attachNewNode(card.generate())
        self.hud_node.setTransparency(TransparencyAttrib.MAlpha)
        self.hud_node.setTexture(self.overlay)

    def draw_overlay(self):
        size = (self.win.getXSize(), self.win.getYSize())
        if min(size) < 1:
            return                                    # minimised
        if self.surface is None or self.surface.get_size() != size:
            self.surface = pygame.Surface(size, pygame.SRCALPHA)
            self.lines = hud.scanlines(size)
            self.make_hud_card(size)
        self.surface.fill((0, 0, 0, 0))
        if self.menu:
            hud.draw_menu(self.surface, self.mouse_position())
        else:
            for t in self.sim.turrets:                # where each one aims
                spot = t.aim_point is not None and self.to_screen(t.aim_point)
                if spot:
                    draw_reticle(self.surface, *spot, self.clock.getFrameTime(),
                                 hud.COLOURS.get(t.name, GOLD))
            self.effects.draw(self.surface)
            hud.draw_game(self.surface, self.state())
        self.surface.blit(self.lines, (0, 0))
        self.padded.fill((0, 0, 0, 0))
        self.padded.blit(self.surface,
                         (0, self.padded.get_height() - size[1]),
                         special_flags=pygame.BLEND_RGBA_ADD)
        self.overlay.setRamImageAs(
            pygame.image.tobytes(self.padded, "RGBA", True), "RGBA")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # for screenshots
    View().run()
