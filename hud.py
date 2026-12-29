"""Menu and heads-up display for the 3D viewer, in the 2D game's arcade style.

Plain pygame drawing onto a transparent surface 720 units high; view3d.py
scales it to the window, so text grows with the screen. Every screen explains
itself in ordinary words. Nothing here needs Panda3D.
"""
import pygame

from theme import (SPACE, PANEL, PANEL_LIGHT, OUTLINE, WHITE, MUTED, GOLD,
                   CYAN, GREEN, ORANGE, RED, PURPLE, BLUE, draw_panel,
                   draw_text, draw_outlined_text)

BASE_HEIGHT = 720
TEXT = 16                      # smallest size used anywhere

# (turret, plain name, what it does, technical name, colour)
TURRETS = (
    ("Raw radar", "NO FILTER", "FIRES AT THE LAST BLIP", "RAW", ORANGE),
    ("Least squares", "LINE FIT", "FITS A LINE TO BLIPS", "LSQ", GREEN),
    ("Kalman", "SMOOTHER", "CALMS RADAR JITTER", "KALMAN", PURPLE),
    ("IMM", "SWITCHER", "SPOTS SHARP TURNS", "IMM", GOLD),
    ("GRU", "LEARNER", "AI THAT FIXES ERRORS", "GRU", CYAN),
    ("RL trigger", "PATIENT", "WAITS FOR GOOD SHOTS", "RL", WHITE))
PLAYER = "You"
COLOURS = {row[0]: row[4] for row in TURRETS}
COLOURS[PLAYER] = (170, 255, 90)
PLAIN = {row[0]: row[1] for row in TURRETS}
PLAIN[PLAYER] = "YOU"

# (title, what it shows, lab topic, colour)
MODES = (("PATHS", "CAN THE GUNS HIT A FLYING DRONE?", "PREDICTION", GREEN),
         ("CITY", "FIND A SAFE WAY PAST THE GUNS", "SEARCH + CSP", BLUE),
         ("BEHAVE", "THE AI NAMES HOW IT FLIES", "CLUSTERING", PURPLE),
         ("EVADE", "A DRONE BRED TO SURVIVE", "GENETIC ALGORITHM", ORANGE),
         ("DUEL", "A DRONE THAT DODGES BULLETS", "ALPHA-BETA", RED),
         ("YOU VS AI", "SHOOT IT DOWN BEFORE THE AI", "CAN YOU WIN?", GOLD))

# what each variant is called on its button
LABELS = {"straight": "STRAIGHT", "diagonal": "DIAGONAL",
          "turning": "TURNING", "bfs": "BFS", "ucs": "UCS", "astar": "A*",
          "cruiser": "CRUISER", "sprinter": "SPRINTER", "weaver": "WEAVER",
          "climber": "CLIMBER", "genetic": "EVOLVED", "weave": "ZIGZAG",
          "random_search": "RANDOM", "depth 1": "1 STEP",
          "depth 2": "2 STEPS", "depth 3": "3 STEPS"}

# the sentence that says what is going on, per variant where it differs
STORY = {
    "CITY": "FIND A SAFE WAY PAST THE GUNS",
    "EVADE": "CAN THE DRONE GET PAST THE GUNS?",
    "PATHS": "THE GUNS AT THE BOTTOM TRY TO HIT THE RED DRONE",
    "BEHAVE": "THE AI WATCHES THE DRONE MOVE AND NAMES ITS STYLE",
    "genetic": "THIS FLIGHT PATH WAS EVOLVED TO DODGE THE GUNS",
    "weave": "A SIMPLE ZIGZAG WRITTEN BY HAND",
    "random_search": "THE BEST PATH FOUND BY RANDOM GUESSING",
    "bfs": "BFS: FEWEST STEPS, BUT IGNORES THE GUNS",
    "ucs": "UCS: THE SAFEST ROUTE, AFTER A WIDE SEARCH",
    "astar": "A*: THE SAME SAFE ROUTE, WITH LESS SEARCHING",
    "DUEL": "THE DRONE SEES EACH BULLET AND PLANS ITS DODGE",
    "YOU VS AI": "YOU ARE THE GREEN GUN. HIT IT BEFORE THE AI DOES"}

HELP = (("1 - 6", "GUNS ON / OFF"), ("TAB", "NEXT CHOICE"),
        ("F", "WATCH ANOTHER GUN"), ("CLICK", "FIRE (YOU VS AI)"),
        ("UP / DOWN", "RADAR NOISE"), ("C", "CAMERA"), ("ARROWS", "ORBIT"),
        ("P", "PAUSE"), ("M", "SOUND"), ("B", "GLOW"),
        ("F11", "FULL SCREEN"), ("F12", "SCREENSHOT"), ("ESC", "MENU"))


def layout_size(window):
    """Size of the surface to draw on for a window of this size."""
    scale = window[1] / BASE_HEIGHT
    return (max(int(window[0] / scale), 960), BASE_HEIGHT)


def scanlines(size):
    """The 2D game's CRT lines and dark edges, at any window size."""
    width, height = size
    layer = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(0, height, 3):
        pygame.draw.line(layer, (0, 0, 0, 22), (0, y), (width, y))
    for i in range(30):
        alpha = int(80 * (1 - i / 30) ** 2)
        pygame.draw.rect(layer, (0, 0, 0, alpha),
                         (i, i, width - 2 * i, height - 2 * i), 1)
    return layer


def wrap(text, width, size=TEXT):
    """Split text into lines that fit `width` (the font is monospaced)."""
    lines = [""]
    for word in text.split():
        joined = (lines[-1] + " " + word).strip()
        if len(joined) * size > width and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = joined
    return lines


def card_rects(size):
    """Two rows of three cards."""
    width = size[0]
    card, gap = 300, 18
    left = (width - 3 * card - 2 * gap) // 2
    return [pygame.Rect(left + (i % 3) * (card + gap),
                        300 + (i // 3) * 180, card, 164)
            for i in range(len(MODES))]


def draw_menu(surface, mouse):
    width, height = surface.get_size()
    draw_outlined_text(surface, "INTERCEPTOR", 72, PURPLE,
                       (width // 2 + 4, 116), thickness=4)
    draw_outlined_text(surface, "INTERCEPTOR", 72, WHITE,
                       (width // 2, 110), thickness=4)
    draw_text(surface, "COMPUTER-CONTROLLED GUNS AGAINST A DRONE", TEXT, CYAN,
              (width // 2, 196))
    draw_text(surface, "PICK SOMETHING TO WATCH, OR PLAY", TEXT, WHITE,
              (width // 2, 250))
    for i, ((name, text, topic, colour), rect) in enumerate(
            zip(MODES, card_rects((width, height)))):
        hover = rect.collidepoint(mouse)
        r = rect.move(0, -6 if hover else 0)
        pygame.draw.rect(surface, OUTLINE, r.move(0, 6), border_radius=14)
        draw_panel(surface, r, border=colour, radius=14, alpha=238,
                   border_width=5 if hover else 3)
        strip = pygame.Rect(r.x + 8, r.y + 8, r.width - 16, 34)
        pygame.draw.rect(surface, colour, strip, border_radius=8)
        draw_text(surface, f"{i + 1}  {name}", TEXT, OUTLINE, strip.center,
                  shadow=False)
        for line, words in enumerate(wrap(text, r.width - 20)):
            draw_text(surface, words, TEXT, WHITE,
                      (r.centerx, r.y + 66 + line * 24), shadow=False)
        draw_text(surface, topic, TEXT, colour, (r.centerx, r.bottom - 26),
                  shadow=False)
    draw_text(surface, "M: SOUND      F11: FULL SCREEN", TEXT, MUTED,
              (width // 2, height - 26))


def toggle_rects(size):
    height = size[1]
    rects, x = [], 10
    for i, row in enumerate(TURRETS):
        wide = (len(row[1]) + 2) * TEXT + 14
        rects.append(pygame.Rect(x, height - 50, wide, 40))
        x += wide + 6
    return rects


def variant_rects(labels):
    """Buttons for the current mode's choices, inside the top-left panel."""
    rects, x, y = [], 28, 60
    for label in labels:
        wide = len(label) * TEXT + 20
        if x + wide > 500:
            x, y = 28, y + 38
        rects.append(pygame.Rect(x, y, wide, 32))
        x += wide + 8
    return rects


def draw_mode_panel(surface, state):
    name, _, _, colour = MODES[state["mode"]]
    rects = variant_rects([LABELS[v] for v in state["variants"]])
    box = pygame.Rect(16, 16, 496, rects[-1].bottom + 40 - 16)
    draw_panel(surface, box, border=colour, alpha=225)
    draw_text(surface, name, 24, colour, (28, 28), anchor="topleft")
    draw_text(surface, "TAB: NEXT", TEXT, GOLD, (500, 32), anchor="topright")
    for value, rect in zip(state["variants"], rects):
        chosen = value == state["variant"]
        pygame.draw.rect(surface, colour if chosen else PANEL_LIGHT, rect,
                         border_radius=8)
        pygame.draw.rect(surface, OUTLINE, rect, 3, border_radius=8)
        draw_text(surface, LABELS[value], TEXT,
                  OUTLINE if chosen else WHITE, rect.center, shadow=False)
    draw_text(surface, f"RADAR NOISE {state['noise']}  (UP/DOWN)", TEXT,
              MUTED, (28, box.bottom - 26), anchor="topleft", shadow=False)
    return box


def draw_scoreboard(surface, state):
    width = surface.get_width()
    rows = [(n, plain, what, tech, tint)
            for n, plain, what, tech, tint in TURRETS if n in state["turrets"]]
    if PLAYER in state["turrets"]:
        rows.append((PLAYER, "YOU", "AIM WITH THE MOUSE", "",
                     COLOURS[PLAYER]))
    step = 46 if len(rows) <= 4 else 44
    board = pygame.Rect(width - 416, 16, 400, 46 + step * len(rows))
    draw_panel(surface, board, alpha=225)
    draw_text(surface, "GUN", TEXT, MUTED, (board.x + 14, 28),
              anchor="topleft", shadow=False)
    draw_text(surface, "HITS/SHOTS", TEXT, MUTED, (board.right - 14, 28),
              anchor="topright", shadow=False)
    for i, (turret, plain, what, tech, tint) in enumerate(rows):
        y = 54 + i * step
        hits, shots = state["turrets"][turret]
        named = draw_text(surface, plain, TEXT, tint, (board.x + 14, y),
                          anchor="topleft")
        if tech:
            draw_text(surface, tech, TEXT, MUTED, (named.right + 12, y),
                      anchor="topleft", shadow=False)
        draw_text(surface, f"{hits}/{shots}", TEXT, WHITE,
                  (board.right - 14, y), anchor="topright")
        draw_text(surface, what, TEXT, (200, 204, 225),
                  (board.x + 14, y + 20), anchor="topleft", shadow=False)


def draw_routes(surface, state, top):
    """City mode: the three planners side by side."""
    box = pygame.Rect(16, top, 496, 160)
    draw_panel(surface, box, border=BLUE, alpha=225)
    for text, x in (("ROUTE", 28), ("CHECKED", 180), ("UNDER FIRE", 500)):
        draw_text(surface, text, TEXT, MUTED, (x, top + 14), shadow=False,
                  anchor="topright" if x == 500 else "topleft")
    for i, (method, checked, fire) in enumerate(state["routes"]):
        y = top + 46 + i * 28
        chosen = method == state["variant"]
        colour = GOLD if chosen else WHITE
        draw_text(surface, ("> " if chosen else "  ") + LABELS[method], TEXT,
                  colour, (28, y), anchor="topleft")
        draw_text(surface, str(checked), TEXT, colour, (180, y),
                  anchor="topleft")
        draw_text(surface, f"{fire}%", TEXT,
                  RED if fire > 30 else GREEN, (500, y), anchor="topright")
    draw_text(surface, "DOTS = PLACES CHECKED", TEXT, MUTED, (28, top + 132),
              anchor="topleft", shadow=False)


def captions(state):
    """(what is happening, what the marks mean)."""
    mode = MODES[state["mode"]][0]
    story = STORY.get(state["variant"]) or STORY.get(mode, "")
    watched = PLAIN.get(state.get("watched"), "")
    if mode in ("PATHS", "BEHAVE", "EVADE"):
        key = f"LINE: WHERE {watched} SEES IT. GHOST: ITS AIM. F: NEXT"
    elif mode == "CITY":
        key = "THE DRONE FLIES FROM START TO GOAL"
    elif mode == "DUEL":
        key = "LINES: ITS CHOICES. GREEN: PICKED. RED: GETS HIT"
    else:
        key = "CLICK JUST AHEAD OF THE DRONE TO FIRE"
    return story, key


def draw_captions(surface, state):
    width, height = surface.get_size()
    story, key = captions(state)
    box = pygame.Rect(0, 0, max(len(story), len(key)) * TEXT + 36, 64)
    box.midbottom = (width // 2, height - 66)
    draw_panel(surface, box, alpha=225)
    draw_text(surface, story, TEXT, WHITE, (box.centerx, box.y + 19),
              shadow=False)
    draw_text(surface, key, TEXT, CYAN, (box.centerx, box.y + 45),
              shadow=False)


def draw_labels(surface, labels):
    """Name tags pinned to things in the 3D world: (x, y, text, colour)."""
    for x, y, text, colour in labels:
        tag = pygame.Rect(0, 0, len(text) * TEXT + 14, 26)
        tag.midbottom = (int(x), int(y))
        draw_panel(surface, tag, border=colour, radius=6, alpha=225)
        draw_text(surface, text, TEXT, WHITE, tag.center, shadow=False)


def draw_result(surface, you, rival):
    width, height = surface.get_size()
    title, colour = (("VICTORY", GOLD) if you > rival else
                     ("DEFEAT", RED) if you < rival else ("DRAW", WHITE))
    box = pygame.Rect(0, 0, 640, 250)
    box.center = (width // 2, height // 2)
    draw_panel(surface, box, fill=SPACE, border=colour, alpha=245)
    draw_outlined_text(surface, title, 48, colour, (box.centerx, box.y + 66))
    draw_text(surface, f"YOU {you}   -   BEST AI {rival}", 24, WHITE,
              (box.centerx, box.y + 140))
    draw_text(surface, "ENTER: PLAY AGAIN     ESC: MENU", TEXT, MUTED,
              (box.centerx, box.bottom - 36))


def draw_game(surface, state):
    width, height = surface.get_size()
    panel = draw_mode_panel(surface, state)
    if state.get("routes"):
        draw_routes(surface, state, panel.bottom + 10)
    draw_scoreboard(surface, state)

    if state["behaviour"]:
        pill = pygame.Rect(0, 0, 420, 48)
        pill.center = (width // 2, 250)
        draw_panel(surface, pill, border=PURPLE, alpha=230)
        draw_text(surface, "AI SAYS: " + state["behaviour"].upper(), TEXT,
                  WHITE, pill.center)

    bar = pygame.Rect(0, height - 60, width, 60)
    draw_panel(surface, bar, border=PANEL_LIGHT, radius=0, alpha=205)
    pygame.draw.line(surface, CYAN, bar.topleft, bar.topright, 3)
    for i, (row, rect) in enumerate(zip(TURRETS, toggle_rects((width, height)))):
        on, tint = row[0] in state["turrets"], row[4]
        pygame.draw.rect(surface, tint if on else PANEL, rect, border_radius=8)
        pygame.draw.rect(surface, OUTLINE, rect, 3, border_radius=8)
        draw_text(surface, f"{i + 1} {row[1]}", TEXT,
                  OUTLINE if on else MUTED, rect.center, shadow=False)
    draw_text(surface, "H HELP", TEXT, GOLD, (width - 10, height - 40),
              anchor="midright")
    draw_text(surface, "MUTED" if state["muted"] else "ESC", TEXT, WHITE,
              (width - 10, height - 18), anchor="midright")

    draw_captions(surface, state)
    if state.get("time_left") is not None:
        left = int(state["time_left"] + .99)
        draw_outlined_text(surface, f"0:{left:02d}", 32,
                           RED if left <= 10 else WHITE, (width // 2 + 40, 40))
    if state.get("count_in"):
        draw_text(surface, "GET READY", 24, WHITE,
                  (width // 2, height // 2 - 90))
        draw_outlined_text(surface, str(int(state["count_in"] + .99)), 96,
                           GOLD, (width // 2, height // 2), thickness=5)
    if state.get("result"):
        draw_result(surface, *state["result"])
    if state["paused"]:
        draw_outlined_text(surface, "PAUSED", 48, CYAN,
                           (width // 2, height // 2), thickness=4)
    if state["help"]:
        box = pygame.Rect(0, 0, 600, 40 + 32 * len(HELP))
        box.center = (width // 2, height // 2)
        draw_panel(surface, box, fill=SPACE, border=CYAN, alpha=245)
        for i, (key, what) in enumerate(HELP):
            y = box.y + 28 + i * 32
            draw_text(surface, key, TEXT, GOLD, (box.x + 30, y),
                      anchor="midleft")
            draw_text(surface, what, TEXT, WHITE, (box.x + 220, y),
                      anchor="midleft")
