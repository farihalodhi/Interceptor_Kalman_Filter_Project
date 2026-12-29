"""Panda3D viewer: draws the Simulation and nothing else."""
import math
import os

import pygame
from direct.filter.CommonFilters import CommonFilters
from direct.showbase.ShowBase import ShowBase
from panda3d.core import (CardMaker, Point2, Point3, Texture,
                          TransparencyAttrib, WindowProperties,
                          loadPrcFileData)

import drama3d
import hud
import scene3d
import thinking3d
from core import config as c, evasion, firing, mission, showcase
from core.city import SITE
from core.csp import MAST
from core.duel import AceDrone
from core.entities import PATTERNS, Turret3D
from core.estimators import RawEstimator
from core.gru import GRUEstimator
from core.player import Trigger, aim_along
from core.search import RANGE, search
from core.simulation import Simulation, default_turrets
from core.tracks import (BEHAVIOURS, ReplayDrone, TrackClusterer,
                         TrackMonitor)
from music import Music
from sounds import SoundFX
from sprites import Effects, draw_reticle

loadPrcFileData("", """
window-title Interceptor 3D
win-size 1280 720
audio-library-name null
""")          # the 2D game's mixer plays the sound, not Panda3D

(MODE_PATHS, MODE_CITY, MODE_BEHAVE, MODE_EVADE, MODE_DUEL,
 MODE_YOU) = range(6)
VARIANTS = (PATTERNS, mission.METHODS, tuple(BEHAVIOURS),
            ("normal", "genetic", "weave", "random_search"),
            ("normal", "depth 1", "depth 3"),
            PATTERNS)
FIRST_VARIANT = (0, 2, 0, 0, 0, 0)       # CITY opens on A*
# EVADE and DUEL open on a normal drone, then switch to the one that wins
HERO = {MODE_EVADE: 1, MODE_DUEL: 2}
DEFAULT_ON = ("Kalman", "GRU", "RL trigger")
YOU_ON = ("Kalman",)                     # one rival, to keep it a fair race
PLAYER = hud.PLAYER
ROUND_TIME, COUNTDOWN, SEARCH_TIME = 30.0, 3.0, 3.5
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

        self.on, self.rivals = set(DEFAULT_ON), set(YOU_ON)
        self.focus_name = "Kalman"
        _, _, self.grid, _ = mission.plan()
        self.route_facts = mission.route_facts()
        self.times_hit = showcase.times_hit()
        self.trips, self.banner = {}, None     # escapes seen on screen
        self.variant = list(FIRST_VARIANT)
        self.mode, self.menu = MODE_PATHS, True
        self.noise, self.paused, self.help = 15, False, False
        self.angle, self.accumulator, self.camera_mode = 0.0, 0.0, 0
        _, self.placement, _, self.routes = mission.plan()
        self.clusterer = TrackClusterer()
        self.effects = Effects()

        self.towers, self.outer = scene3d.build_world(self)
        self.filters, self.glow = CommonFilters(self.win, self.cam), False
        self.drone, self.rotors = scene3d.make_drone(self)
        self.dots = [scene3d.make_dot(self) for _ in range(12)]
        self.base_node = self.defences = self.route_node = None
        self.belief_node = self.branch_node = self.search_node = None
        self.ghost = thinking3d.make_ghost(self)
        self.drama = drama3d.Drama(self)
        self.turret_nodes, self.bullet_nodes, self.trail_node = {}, [], None

        self.overlay = Texture("hud")
        self.hud_node = self.surface = None

        for key, action in (
                ("escape", self.back), ("tab", self.next_variant),
                ("t", self.next_variant), ("p", self.toggle_pause),
                ("space", self.toggle_pause), ("m", self.toggle_sound),
                ("c", self.next_camera), ("b", self.toggle_glow),
                ("h", self.toggle_help), ("f11", self.toggle_fullscreen),
                ("f", self.next_focus), ("enter", self.play_again),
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
                variant if self.mode in (MODE_PATHS, MODE_YOU)
                else "straight"))
        site = sim.turrets[0].position
        everyone = default_turrets(self.noise, site) + [Turret3D(
            "RL trigger", site, GRUEstimator(self.noise),
            firing.load_policy("qtable"))]
        sim.turrets = [t for t in everyone if t.name in self.active()]
        if self.mode == MODE_YOU:
            sim.turrets.append(Turret3D(PLAYER, site, RawEstimator(),
                                        Trigger()))
        sim.auto_reset = False
        if self.mode == MODE_BEHAVE:
            sim.drone = ReplayDrone(variant)
        elif self.mode == MODE_EVADE and variant != "normal":
            sim.drone = evasion.EvasiveDrone(evasion.load_plan(variant),
                                             variant)
        elif self.mode == MODE_DUEL and variant != "normal":
            sim.drone = AceDrone(SITE, int(variant[-1]), showcase.LATE)
        return sim, site

    def reload(self):
        self.sim, site = self.make_simulation()
        self.monitor = TrackMonitor(self.noise)
        self.trail, self.accumulator = [], 0.0
        self.effects = Effects()
        self.counts = {t.name: (0, 0) for t in self.sim.turrets}

        self.drama.clear()
        self.drone.setHpr(0, 0, 0)
        self.belief, self.clock_left, self.count_in = [], ROUND_TIME, 0.0
        self.count_in = COUNTDOWN if self.mode == MODE_YOU else 0.0
        self.result, self.intro = None, None
        self.cursor(self.mode != MODE_YOU or self.menu)
        for node in [*self.turret_nodes.values(), self.base_node,
                     self.defences, self.route_node, self.search_node]:
            if node is not None:
                node.removeNode()
        self.base_node = scene3d.make_turret_base(self, site)
        self.turret_nodes, self.defences, self.route_node = {}, None, None
        self.search_node = None
        count = len(self.sim.turrets)
        for i, t in enumerate(self.sim.turrets):
            node = scene3d.make_turret(self, hud.COLOURS[t.name])
            node.setHpr(0, 0, 0)
            spread = (i - (count - 1) / 2) * min(24, 66 / max(count - 1, 1))
            node.setPos(site[0] + spread, site[1], site[2] + 24)
            node.lookAt(site[0] - 200, site[1], site[2] + 100)
            self.turret_nodes[t.name] = node
        if self.mode == MODE_CITY:
            self.towers.show()
            for group in (self.towers, self.outer):
                group.setSz(.3)             # low blocks, so it reads as a map
                group.setColorScale(1.6, 1.6, 1.7, 1)
        else:
            self.towers.hide()                  # open sky around the action
            self.outer.setSz(1)
            self.outer.clearColorScale()
        if self.mode == MODE_CITY:
            # only the route being flown, so the city stays readable
            method = VARIANTS[MODE_CITY][self.variant[MODE_CITY]]
            line = [tuple(mission.point(n)) for n in self.routes[method][0]]
            exposed = [bool(self.grid.exposure[n])
                       for n in self.routes[method][0][1:]]
            self.route_node = scene3d.route_line(self, line, exposed)
            self.route_node.hide()      # appears when the search is done
            order = []
            search(self.grid, mission.START, mission.GOAL, method, order)
            self.intro = {"order": order, "shown": 0, "age": 0.0}
            self.search_node = self.render.attachNewNode("search")
            self.defences = scene3d.make_defences(self, self.placement, MAST)
            for name, place in self.placement.items():
                if name != "Radar":
                    scene3d.range_ring(self.defences, place, RANGE)
            for node, colour in ((mission.START, (.35, 1, .5)),
                                 (mission.GOAL, (1, .3, .35))):
                scene3d.make_flag(self, self.defences, mission.point(node),
                                  colour)

    def start(self, mode):
        if mode in HERO:
            self.variant[mode] = 0
        self.banner = None
        self.mode, self.menu, self.help, self.paused = mode, False, False, False
        self.reload()

    def active(self):
        return self.rivals if self.mode == MODE_YOU else self.on

    def cursor(self, visible):
        wanted = WindowProperties()
        wanted.setCursorHidden(not visible)
        if hasattr(self.win, "requestProperties"):    # not offscreen
            self.win.requestProperties(wanted)

    def focus(self):
        """The one turret whose thinking is drawn."""
        rivals = [t for t in self.sim.turrets if t.name != PLAYER]
        return next((t for t in rivals if t.name == self.focus_name),
                    rivals[0] if rivals else None)

    def next_focus(self):
        names = [t.name for t in self.sim.turrets if t.name != PLAYER]
        if not self.menu and names:
            current = self.focus().name
            self.focus_name = names[(names.index(current) + 1) % len(names)]
            self.belief = []

    def play_again(self):
        if not self.menu and self.result:
            self.reload()

    def fire(self):
        """Shoot from the player's turret at what is under the mouse."""
        ready = not (self.menu or self.paused or self.help or self.count_in
                     or self.result or self.drama.falling)
        if not ready or not self.mouseWatcherNode.hasMouse():
            return
        near, far = Point3(), Point3()
        self.camLens.extrude(self.mouseWatcherNode.getMouse(), near, far)
        start = self.render.getRelativePoint(self.cam, near)
        end = self.render.getRelativePoint(self.cam, far)
        player = self.sim.turrets[-1]
        target = aim_along(tuple(start), tuple(end), player.position,
                           self.sim.drone.position, self.sim.drone.velocity)
        if target is not None:
            self.turret_nodes[PLAYER].lookAt(*target)
            player.fire_at(target)

    def number(self, index):
        if self.menu:
            if index < len(hud.MODES):
                self.start(index)
            return
        name = hud.TURRETS[index][0]
        chosen = self.active()
        if name in chosen and len(chosen) == 1:
            return                          # keep at least one turret
        chosen ^= {name}
        self.reload()

    def click(self):
        if not self.mouseWatcherNode.hasMouse() or self.surface is None:
            return
        if self.result:
            self.play_again()
            return
        mouse = self.mouse_position()
        if not self.menu:
            labels = [hud.LABELS[v] for v in VARIANTS[self.mode]]
            for i, rect in enumerate(hud.variant_rects(labels)):
                if rect.collidepoint(mouse):
                    self.variant[self.mode] = i
                    self.reload()
                    return
        size = self.surface.get_size()
        rects = hud.card_rects(size) if self.menu else hud.toggle_rects(size)
        for i, rect in enumerate(rects):
            if rect.collidepoint(mouse):
                self.number(i)
                return
        if not self.menu and self.mode == MODE_YOU:
            self.fire()

    def back(self):
        if self.menu:
            self.userExit()
        elif self.help:
            self.help = False
        else:
            self.menu = True
            self.cursor(True)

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
            self.advance(dt)
            for rotor in self.rotors:
                rotor.setH(rotor, 1400 * dt)
        if self.menu:
            self.angle = .35 * math.sin(task.time * .2)     # slow sway
        self.draw_world()
        self.move_camera()
        self.draw_overlay()
        return task.cont

    def advance(self, dt):
        """One screen frame of game time."""
        rate = self.drama.time_rate()           # slow motion after a hit
        if self.drama.update(dt, dt * rate, self.drone):
            self.trip_over(escaped=False)
        if self.banner:
            left = self.banner[2] - dt
            self.banner = (*self.banner[:2], left) if left > 0 else None
        self.effects.update(dt * rate)
        if self.intro:
            self.spread_search(dt)
        elif self.count_in and not self.menu:
            self.count_in = max(0.0, self.count_in - dt)
        elif not (self.drama.falling or self.result):
            # fixed time steps, so the viewer behaves like the experiments
            self.accumulator += dt * rate
            while self.accumulator >= c.DT and not self.drama.falling:
                self.step()
                self.accumulator -= c.DT
        if (self.mode == MODE_YOU and not self.menu and not self.count_in
                and not self.result):
            self.clock_left = max(0.0, self.clock_left - dt * rate)
            if not self.clock_left:
                self.finish()

    def finish(self):
        scores = {t.name: t.hits for t in self.sim.turrets}
        you = scores.pop(PLAYER)
        self.result = (you, max(scores.values()))
        self.cursor(True)

    def spread_search(self, dt):
        intro, order = self.intro, self.intro["order"]
        intro["age"] += dt
        upto = min(len(order), int(len(order) * intro["age"] / SEARCH_TIME))
        method = VARIANTS[MODE_CITY][self.variant[MODE_CITY]]
        if upto > intro["shown"]:
            thinking3d.explored(self.search_node,
                                order[intro["shown"]:upto],
                                ROUTE_COLOUR[method])
            intro["shown"] = upto
        if intro["age"] >= SEARCH_TIME + .6:
            self.route_node.show()
            self.search_node.hide()
            self.intro = None

    def trip_over(self, escaped):
        """A flight ended: note it, and move on from the normal drone."""
        if self.mode not in HERO or self.menu:
            self.new_flight()
            return
        variant = VARIANTS[self.mode][self.variant[self.mode]]
        record = self.trips.setdefault(variant, [0, 0])
        record[0] += escaped
        record[1] += 1
        if variant == "normal" and not escaped:
            self.variant[self.mode] = HERO[self.mode]
            self.reload()
            self.banner = ("NOW THE SMART DRONE", True, 2.0)
        else:
            self.banner = (("DRONE ESCAPED!", True, 1.5) if escaped else
                           ("SHOT DOWN", False, 1.5))
            self.new_flight()

    def new_flight(self):
        self.sim.reset_round()
        for t in self.sim.turrets:
            t.projectiles, t.aim_point = [], None
        self.trail, self.belief = [], []
        self.monitor.reset()

    def step(self):
        before = tuple(self.sim.drone.position)
        self.sim.update()
        heard, was_hit = set(), False
        for t in self.sim.turrets:
            hits, shots = self.counts[t.name]
            events = [e for e, new in (("fire", t.shots > shots),
                                       ("hit", t.hits > hits)) if new]
            self.counts[t.name] = (t.hits, t.shots)
            if self.menu:
                continue                    # the title screen is quiet
            if "fire" in events:
                self.drama.flash(self.turret_nodes[t.name])
            was_hit = was_hit or "hit" in events
            for event in events:
                if event not in heard:
                    self.sfx.play(event, t.name)
                    heard.add(event)
                if event == "hit":
                    spot = self.to_screen(before)
                    if spot:
                        self.effects.explode(*spot, hud.COLOURS[t.name],
                                             "HIT!")
        # the flight ends at the first hit, except while the AI is naming it
        if was_hit and self.mode != MODE_BEHAVE:
            self.drama.down(self.sim.drone.position, self.sim.drone.velocity)
        elif self.sim.drone.is_out():
            self.trip_over(escaped=True)
        else:
            self.monitor.step(self.sim.readings[-1])
            watched = self.focus()
            if watched is not None:
                self.belief = (self.belief + [
                    tuple(watched.estimator.predict_ahead(0.0))])[-70:]

    def move_camera(self):
        x, y, z = self.sim.drone.position
        if self.camera_mode == 1 and not self.menu:          # chase
            self.camera.setPos(x - 180, y - 200, z + 90)
            self.camera.lookAt(x + 60, y, z)
        elif self.camera_mode == 2 and not self.menu:        # top, like 2D
            self.camera.setPos(c.SIZE_X / 2, 300, 1350)
            self.camera.setHpr(0, -90, 0)
        elif self.mode == MODE_DUEL and not self.menu:   # close on the drone
            self.camera.setPos(x + 640 * math.sin(self.angle),
                               y - 640 * math.cos(self.angle), z + 350)
            self.camera.lookAt(x + 40, y, z)
        else:
            city = self.mode == MODE_CITY and not self.menu
            cx = c.SIZE_X / 2
            # CITY looks down steeply, like a map
            far, high = (620, 1500) if city else (1020, 290)
            if city:
                cx -= 40
            self.camera.setPos(cx + far * math.sin(self.angle),
                               300 - far * math.cos(self.angle), high)
            self.camera.lookAt(cx, 330 if city else 300, 20 if city else 105)
        self.drama.jolt(self.camera)

    def draw_thinking(self):
        """One idea per mode: the tracker's belief, or the drone's options."""
        for node in (self.belief_node, self.branch_node):
            if node:
                node.removeNode()
        self.belief_node = self.branch_node = None
        self.ghost.hide()
        if self.drama.falling or self.intro:
            return
        if self.mode == MODE_DUEL:
            if hasattr(self.sim.drone, "search"):   # not the normal drone
                self.branch_node = thinking3d.branches(self.render, self.sim.drone)
        elif self.mode in (MODE_PATHS, MODE_BEHAVE, MODE_EVADE):
            watched = self.focus()
            colour = hud.COLOURS[watched.name]
            if len(self.belief) > 1:
                self.belief_node = scene3d.polyline(
                    self.render, self.belief, scene3d.rgb(colour), 3)
            if watched.aim_point is not None and not self.menu:
                thinking3d.tint(self.ghost, colour)
                self.ghost.setPos(*watched.aim_point)
                vx, vy, _ = self.sim.drone.velocity
                self.ghost.setH(math.degrees(math.atan2(vy, vx)))
                self.ghost.show()

    def draw_world(self):
        sim = self.sim
        here = tuple(sim.drone.position)
        if not self.drama.falling:
            self.drone.setPos(*here)
            vx, vy, _ = sim.drone.velocity
            self.drone.setH(math.degrees(math.atan2(vy, vx)))
        self.draw_thinking()

        if not (self.paused or self.help or self.drama.falling or self.intro
                or self.count_in or self.result):
            self.trail = (self.trail + [here])[-70:]
        if self.trail_node:
            self.trail_node.removeNode()
            self.trail_node = None
        if len(self.trail) > 1:
            self.trail_node = scene3d.polyline(self.render, self.trail,
                                               (1, .32, .36), 3)
        readings = sim.readings[-len(self.dots):]
        for i, dot in enumerate(self.dots):
            if i < len(readings) and self.mode != MODE_DUEL:
                dot.setPos(*readings[i])
                dot.show()
            else:
                dot.hide()

        for node in self.bullet_nodes:
            node.removeNode()
        self.bullet_nodes = []
        for t in sim.turrets:
            if t.aim_point is not None and t.name != PLAYER:
                self.turret_nodes[t.name].lookAt(*t.aim_point)
            for p in t.projectiles if not self.drama.falling else ():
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
                "variant": VARIANTS[self.mode][self.variant[self.mode]],
                "variants": VARIANTS[self.mode],
                "banner": self.banner[:2] if self.banner else None,
                "record": ([(v, self.times_hit[v],
                             *self.trips.get(v, (0, 0)))
                            for v in VARIANTS[self.mode]]
                           if self.mode in HERO else None),
                "routes": (self.route_facts
                           if self.mode == MODE_CITY else None),
                "noise": self.noise, "paused": self.paused,
                "muted": self.sfx.muted, "help": self.help,
                "turrets": {t.name: (t.hits, t.shots)
                            for t in self.sim.turrets},
                "watched": (self.focus().name if self.focus() else None),
                "count_in": self.count_in, "result": self.result,
                "time_left": (self.clock_left if self.mode == MODE_YOU
                              else None)}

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

    def world_labels(self):
        """Name tags for the things on the ground."""
        if self.mode == MODE_CITY:
            points = [(mission.point(mission.START), "START", (90, 255, 130)),
                      (mission.point(mission.GOAL), "GOAL", (255, 90, 100))]
            points = [((*p[:2], 75), text, col) for p, text, col in points]
            for name, (x, y) in self.placement.items():
                if name == "Radar":
                    points.append(((x, y, MAST + 12), "RADAR", (80, 220, 255)))
        else:
            points = []
        if not self.drama.falling:
            x, y, z = self.sim.drone.position
            points.append(((x, y, z + 22), "DRONE", (255, 90, 100)))
        labels = []
        for place, text, colour in points:
            spot = self.to_screen(place)
            if spot:
                labels.append((*spot, text, colour))
        return labels

    def draw_overlay(self):
        window = (self.win.getXSize(), self.win.getYSize())
        if min(window) < 1:
            return                                    # minimised
        size = hud.layout_size(window)
        if self.surface is None or self.surface.get_size() != size:
            self.surface = pygame.Surface(size, pygame.SRCALPHA)
            self.lines = hud.scanlines(size)
            self.make_hud_card(size)
        self.surface.fill((0, 0, 0, 0))
        if self.menu:
            hud.draw_menu(self.surface, self.mouse_position())
        else:
            now = self.clock.getFrameTime()
            watched = self.focus()
            if (self.mode in (MODE_PATHS, MODE_BEHAVE, MODE_EVADE)
                    and watched.aim_point is not None
                    and not self.drama.falling):
                spot = self.to_screen(watched.aim_point)
                if spot:
                    draw_reticle(self.surface, *spot, now,
                                 hud.COLOURS[watched.name])
            if self.mode == MODE_YOU and not (self.result or self.help):
                draw_reticle(self.surface, *self.mouse_position(), 0.0,
                             hud.COLOURS[PLAYER])
            self.effects.draw(self.surface)
            hud.draw_labels(self.surface, self.world_labels())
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
