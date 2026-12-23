"""Panda3D viewer: draws the Simulation and nothing else."""
import math

from direct.gui.OnscreenText import OnscreenText
from direct.showbase.ShowBase import ShowBase
from panda3d.core import LineSegs, TextNode

from core import config as c
from core.entities import PATTERNS
from core.simulation import Simulation

COLOURS = {"Raw radar": (1, .55, .1, 1), "Least squares": (.2, 1, .5, 1),
           "Kalman": (.75, .35, 1, 1)}


class View(ShowBase):
    def __init__(self):
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(.02, .03, .08, 1)
        self.sim = Simulation(pattern="straight")
        self.pattern = 0
        self.accumulator = 0.0
        self.angle, self.paused = 0.0, False
        self.draw_grid()
        self.drone = self.ball((1, .15, .15, 1), c.DRONE_RADIUS)
        self.dots = [self.ball((.2, .6, 1, 1), 3) for _ in range(30)]
        self.aims = {}
        for t in self.sim.turrets:
            self.aims[t.name] = self.ball(COLOURS[t.name], 5)
        base = self.ball((.8, .85, .9, 1), 18)
        base.setPos(*self.sim.turrets[0].position)
        self.bullets = []
        self.hud = OnscreenText(pos=(-1.3, .9), scale=.05, fg=(1, 1, 1, 1),
                                align=TextNode.ALeft, mayChange=True)
        self.accept("space", self.toggle_pause)
        self.accept("t", self.next_pattern)
        self.accept("f12", self.screenshot, ["shot3d"])
        self.accept("escape", self.userExit)
        self.taskMgr.add(self.tick, "tick")

    def ball(self, colour, radius):
        node = self.loader.loadModel("models/misc/sphere")
        node.reparentTo(self.render)
        node.setScale(radius)
        node.setColor(*colour)
        return node

    def draw_grid(self):
        lines = LineSegs()
        lines.setColor(.1, .5, .7, 1)
        for x in range(0, int(c.SIZE_X) + 1, 50):
            lines.moveTo(x, 0, 0)
            lines.drawTo(x, c.SIZE_Y, 0)
        for y in range(0, int(c.SIZE_Y) + 1, 50):
            lines.moveTo(0, y, 0)
            lines.drawTo(c.SIZE_X, y, 0)
        self.render.attachNewNode(lines.create())

    def toggle_pause(self):
        self.paused = not self.paused

    def next_pattern(self):
        self.pattern = (self.pattern + 1) % len(PATTERNS)
        self.sim = Simulation(pattern=PATTERNS[self.pattern])

    def tick(self, task):
        dt = self.clock.getDt()
        for key, way in (("arrow_left", -1), ("arrow_right", 1)):
            if self.mouseWatcherNode and self.mouseWatcherNode.isButtonDown(key):
                self.angle += way * dt
        cx, cy = c.SIZE_X / 2, c.SIZE_Y / 2
        self.camera.setPos(cx + 1300 * math.sin(self.angle),
                           cy - 1300 * math.cos(self.angle), 750)
        self.camera.lookAt(cx, cy, 80)

        if not self.paused:
            # fixed time steps, so the viewer behaves like the experiments
            self.accumulator += min(dt, .25)
            while self.accumulator >= c.DT:
                self.sim.update()
                self.accumulator -= c.DT
        self.draw()
        return task.cont

    def draw(self):
        sim = self.sim
        self.drone.setPos(*sim.drone.position)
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
            for p in t.projectiles:
                node = self.ball(COLOURS[t.name], c.PROJECTILE_RADIUS)
                node.setPos(*p.position)
                self.bullets.append(node)
        score = "\n".join(f"{t.name}: {t.hits}/{t.shots} ({t.hit_rate():.0f}%)"
                          for t in sim.turrets)
        self.hud.setText(f"Path: {sim.drone.pattern}\n{score}\n"
                         "Arrows orbit | T path | Space pause | F12 screenshot")


if __name__ == "__main__":
    View().run()
