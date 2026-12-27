"""Panda3D viewer: draws the Simulation and nothing else."""
import math

from direct.filter.CommonFilters import CommonFilters
from direct.gui.OnscreenText import OnscreenText
from direct.showbase.ShowBase import ShowBase
from panda3d.core import TextNode

import scene3d
from core import config as c, evasion, firing, mission
from core.city import SITE
from core.csp import MAST
from core.duel import AceDrone
from core.entities import PATTERNS, Turret3D
from core.gru import GRUEstimator
from core.simulation import Simulation
from core.tracks import (BEHAVIOURS, ReplayDrone, TrackClusterer,
                         TrackMonitor)

COLOURS = {"Raw radar": (1, .55, .1, 1), "Least squares": (.2, 1, .5, 1),
           "Kalman": (.75, .35, 1, 1),
           "IMM": (1, .9, .2, 1),
           "GRU": (.2, .95, 1, 1),
           "RL trigger": (1, 1, 1, 1)}


def add_rl_turret(sim):
    """GRU aim plus the Q-learning trigger, next to the other turrets."""
    site = sim.turrets[0].position if sim.turrets else SITE
    sim.turrets.append(Turret3D("RL trigger", site,
                                GRUEstimator(sim.radar.noise),
                                firing.load_policy("qtable")))
    return sim


class View(ShowBase):
    def __init__(self):
        super().__init__()
        self.disableMouse()
        # hits do not restart the round, so there is time to read the track
        self.sim = add_rl_turret(
            Simulation(pattern="straight", auto_reset=False))
        self.pattern = 0
        self.route = -1
        self.behaviour = -1
        self.evader = -1
        self.clusterer = TrackClusterer()
        self.monitor = TrackMonitor(self.sim.radar.noise)
        _, placement, _, routes = mission.plan()
        self.placement, self.routes = placement, routes
        self.accumulator = 0.0
        self.angle, self.paused = 0.0, False
        scene3d.build_world(self)
        self.filters, self.glow = CommonFilters(self.win, self.cam), False
        self.drone, self.rotors = scene3d.make_drone(self)
        self.trail, self.trail_node = [], None
        self.chase = False
        self.dots = [self.ball((.2, .6, 1, 1), 3) for _ in range(30)]
        self.aims = {}
        for t in self.sim.turrets:
            self.aims[t.name] = self.ball(COLOURS[t.name], 5)
        scene3d.make_turret(self)
        self.barrels = {
            t.name: scene3d.make_barrel(self, i * 7 - 17.5, COLOURS[t.name][:3])
            for i, t in enumerate(self.sim.turrets)}
        self.bullets = []
        self.hud = OnscreenText(pos=(-1.3, .9), scale=.05, fg=(1, 1, 1, 1),
                                align=TextNode.ALeft, mayChange=True)
        self.accept("space", self.toggle_pause)
        self.accept("t", self.next_pattern)
        self.accept("r", self.next_route)
        self.accept("v", self.next_behaviour)
        self.accept("g", self.next_evader)
        self.accept("h", self.ace)
        colours = {"bfs": (1, .9, .2), "ucs": (.2, 1, .9), "astar": (1, .3, .9)}
        for i, m in enumerate(mission.METHODS):
            line = [tuple(mission.point(n) + (0, 0, i * 3)) for n in routes[m][0]]
            scene3d.polyline(self.render, line, colours[m])
        scene3d.make_defences(self, placement, MAST)
        self.accept("c", self.toggle_chase)
        self.accept("b", self.toggle_glow)
        self.accept("f12", self.screenshot, ["shot3d"])
        self.accept("escape", self.userExit)
        self.taskMgr.add(self.tick, "tick")

    def ball(self, colour, radius):
        node = self.loader.loadModel("models/misc/sphere")
        node.reparentTo(self.render)
        node.setScale(radius)
        node.setColor(*colour)
        node.setLightOff(1)
        return node

    def toggle_pause(self):
        self.paused = not self.paused

    def toggle_glow(self):
        self.glow = not self.glow
        scene3d.set_glow(self, self.filters, self.glow)

    def toggle_chase(self):
        self.chase = not self.chase

    def next_route(self):
        self.route = (self.route + 1) % len(mission.METHODS)
        self.use(mission.routed_simulation(mission.METHODS[self.route]))

    def use(self, sim):
        sim.auto_reset = False
        self.sim, self.trail = add_rl_turret(sim), []
        self.monitor.reset()
        for i, t in enumerate(sim.turrets):
            self.barrels[t.name].setPos(*(t.position + (i * 7 - 17.5, 0, 24
                                        if t.position[2] == 0 else 10)))

    def next_behaviour(self):
        self.behaviour = (self.behaviour + 1) % len(BEHAVIOURS)
        sim = Simulation()
        sim.drone = ReplayDrone(list(BEHAVIOURS)[self.behaviour])
        self.use(sim)

    def next_evader(self):
        names = ("genetic", "weave", "random_search")
        self.evader = (self.evader + 1) % len(names)
        sim = Simulation()
        sim.drone = evasion.EvasiveDrone(
            evasion.load_plan(names[self.evader]), names[self.evader])
        self.use(sim)

    def ace(self):
        """The minimax drone; depth 2 keeps the frame rate smooth."""
        sim = Simulation()
        sim.drone = AceDrone(SITE, depth=2)
        self.use(sim)

    def next_pattern(self):
        self.pattern = (self.pattern + 1) % len(PATTERNS)
        self.use(Simulation(pattern=PATTERNS[self.pattern]))

    def tick(self, task):
        dt = self.clock.getDt()
        for key, way in (("arrow_left", -1), ("arrow_right", 1)):
            if self.mouseWatcherNode and self.mouseWatcherNode.isButtonDown(key):
                self.angle += way * dt
        if not self.paused:
            # fixed time steps, so the viewer behaves like the experiments
            self.accumulator += min(dt, .25)
            while self.accumulator >= c.DT:
                self.sim.update()
                if self.sim.drone.is_out():
                    self.sim.reset_round()
                    self.trail = []
                    self.monitor.reset()
                else:
                    self.monitor.step(self.sim.readings[-1])
                self.accumulator -= c.DT
        self.draw()
        self.move_camera()
        for rotor in self.rotors:
            rotor.setH(rotor, 1400 * dt)
        return task.cont

    def move_camera(self):
        if self.chase:
            x, y, z = self.sim.drone.position
            self.camera.setPos(x - 170, y - 190, z + 90)
            self.camera.lookAt(x + 60, y, z)
            return
        cx = c.SIZE_X / 2
        self.camera.setPos(cx + 1000 * math.sin(self.angle),
                           300 - 1000 * math.cos(self.angle), 430)
        self.camera.lookAt(cx, 300, 80)

    def draw_trail(self):
        here = tuple(self.sim.drone.position)
        if self.trail and here[0] < self.trail[-1][0]:
            self.trail = []                     # a new round started
        if not self.paused or not self.trail:
            self.trail = (self.trail + [here])[-90:]
        if self.trail_node:
            self.trail_node.removeNode()
            self.trail_node = None
        if len(self.trail) > 1:
            self.trail_node = scene3d.polyline(self.render, self.trail,
                                               (1, .25, .25))

    def draw(self):
        sim = self.sim
        self.drone.setPos(*sim.drone.position)
        vx, vy, _ = sim.drone.velocity
        self.drone.setH(math.degrees(math.atan2(vy, vx)))
        self.draw_trail()
        for i, dot in enumerate(self.dots):
            if i < len(sim.readings):
                dot.setPos(*sim.readings[i])
                dot.show()
            else:
                dot.hide()
        for node in self.bullets:
            node.removeNode()
        self.bullets = []
        for t in sim.turrets:
            if t.aim_point is None:
                self.aims[t.name].hide()
            else:
                self.aims[t.name].setPos(*t.aim_point)
                self.aims[t.name].show()
                self.barrels[t.name].lookAt(*t.aim_point)
            for p in t.projectiles:
                node = self.ball(COLOURS[t.name], c.PROJECTILE_RADIUS)
                node.setPos(*p.position)
                self.bullets.append(node)
        score = "\n".join(f"{t.name}: {t.hits}/{t.shots} ({t.hit_rate():.0f}%)"
                          for t in sim.turrets)
        row = self.monitor.features()
        kind = "observing..." if row is None else self.clusterer.classify(row)
        self.hud.setText(f"Path: {sim.drone.pattern}\nBehaviour: {kind}\n{score}\n"
                         "Arrows orbit | T path | R route | V behaviour | G evasion | H ace | C camera | B glow | Space pause | F12 screenshot")


if __name__ == "__main__":
    View().run()
