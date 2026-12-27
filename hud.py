"""Menu and heads-up display for the 3D viewer, in the 2D game's arcade style.

Plain pygame drawing onto a transparent surface; view3d.py puts that surface
over the 3D scene. Nothing here needs Panda3D.
"""
import pygame

from theme import (SPACE, PANEL, PANEL_LIGHT, OUTLINE, WHITE, MUTED, GOLD,
                   CYAN, GREEN, ORANGE, RED, PURPLE, BLUE, draw_panel,
                   draw_text, draw_outlined_text)

TURRETS = (("Raw radar", "RAW", ORANGE), ("Least squares", "LSQ", GREEN),
           ("Kalman", "KALMAN", PURPLE), ("IMM", "IMM", GOLD),
           ("GRU", "GRU", CYAN), ("RL trigger", "RL", WHITE))
PLAYER = "You"
COLOURS = {name: colour for name, _, colour in TURRETS}
COLOURS[PLAYER] = (170, 255, 90)

# (title, what it shows, lab topic, colour)
MODES = (("PATHS", "STRAIGHT, DIAGONAL, TURNING", "KALMAN + ML", GREEN),
         ("CITY", "DRONES ROUTE PAST BUILDINGS", "SEARCH + CSP", BLUE),
         ("BEHAVE", "THE AI NAMES THE FLIGHT", "CLUSTERING", PURPLE),
         ("EVADE", "A DRONE BRED TO SURVIVE", "GENETIC ALGO", ORANGE),
         ("DUEL", "ACE DRONE VS THE TURRETS", "ALPHA-BETA", RED),
         ("YOU VS AI", "SHOOT IT DOWN BEFORE THE AI", "CAN YOU WIN?", GOLD))

HELP = (("1 - 6", "TURRETS ON / OFF"), ("TAB", "NEXT VARIANT"),
        ("F", "WATCH ANOTHER AI"), ("CLICK", "FIRE (YOU VS AI)"),
        ("UP / DOWN", "RADAR NOISE"), ("C", "CAMERA"),
        ("ARROWS", "ORBIT"), ("P", "PAUSE"), ("M", "SOUND"),
        ("B", "GLOW"), ("F11", "FULL SCREEN"), ("F12", "SCREENSHOT"),
        ("ESC", "MENU"))


def caption(state):
    """One plain sentence saying what the extra marks on screen mean."""
    mode, watched = MODES[state["mode"]][0], state.get("watched")
    short = next((s for n, s, _ in TURRETS if n == watched), "")
    if mode in ("PATHS", "BEHAVE", "EVADE"):
        return (f"LINE: WHERE {short} THINKS IT IS    "
                "GHOST: WHERE IT WILL AIM    F: NEXT AI")
    if mode == "CITY":
        return f"PLACES CHECKED TO FIND THIS ROUTE: {state.get('searched', 0)}"
    if mode == "DUEL":
        return "DRONE'S OPTIONS    GREEN: CHOSEN    RED: WOULD BE HIT"
    return "CLICK TO FIRE.  AIM AHEAD OF THE DRONE."


def draw_caption(surface, state):
    width, height = surface.get_size()
    text = caption(state)
    box = pygame.Rect(0, 0, len(text) * 12 + 36, 34)
    box.center = (width // 2, height - 92)
    draw_panel(surface, box, alpha=200)
    draw_text(surface, text, 12, WHITE, box.center, shadow=False)


def draw_result(surface, you, rival):
    width, height = surface.get_size()
    title, colour = (("VICTORY", GOLD) if you > rival else
                     ("DEFEAT", RED) if you < rival else ("DRAW", WHITE))
    box = pygame.Rect(0, 0, 560, 250)
    box.center = (width // 2, height // 2)
    draw_panel(surface, box, fill=SPACE, border=colour, alpha=240)
    draw_outlined_text(surface, title, 48, colour, (box.centerx, box.y + 66))
    draw_text(surface, f"YOU {you}   -   BEST AI {rival}", 24, WHITE,
              (box.centerx, box.y + 140))
    draw_text(surface, "CLICK OR ENTER: PLAY AGAIN    ESC: MENU", 12, MUTED,
              (box.centerx, box.bottom - 36))


def scanlines(size):
    """The 2D game's CRT lines and dark edges, at any window size."""
    width, height = size
    layer = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(0, height, 3):
        pygame.draw.line(layer, (0, 0, 0, 30), (0, y), (width, y))
    for i in range(40):
        alpha = int(90 * (1 - i / 40) ** 2)
        pygame.draw.rect(layer, (0, 0, 0, alpha),
                         (i, i, width - 2 * i, height - 2 * i), 1)
    return layer


def card_rects(size):
    width, height = size
    card = min(220, (width - 60) // len(MODES) - 14)
    left = (width - len(MODES) * (card + 14) + 14) // 2
    top = height - 250
    return [pygame.Rect(left + i * (card + 14), top, card, 170)
            for i in range(len(MODES))]


def draw_menu(surface, mouse):
    width, height = surface.get_size()
    title = min(72, width // 15)
    draw_outlined_text(surface, "INTERCEPTOR", title, PURPLE,
                       (width // 2 + 4, 116), thickness=4)
    draw_outlined_text(surface, "INTERCEPTOR", title, WHITE,
                       (width // 2, 110), thickness=4)
    draw_text(surface, "3D  -  HUNT THE DRONE WITH AI", 16, CYAN,
              (width // 2, 182))
    for i, ((name, text, topic, colour), rect) in enumerate(
            zip(MODES, card_rects((width, height)))):
        hover = rect.collidepoint(mouse)
        r = rect.move(0, -8 if hover else 0)
        pygame.draw.rect(surface, OUTLINE, r.move(0, 6), border_radius=14)
        draw_panel(surface, r, border=colour, radius=14, alpha=235,
                   border_width=4 if hover else 3)
        strip = pygame.Rect(r.x + 8, r.y + 8, r.width - 16, 36)
        pygame.draw.rect(surface, colour, strip, border_radius=8)
        draw_text(surface, name, 16, OUTLINE, strip.center, shadow=False)
        words, line, y = text.split(), "", r.y + 66
        for word in words + [None]:
            if word and len(line + word) * 12 < r.width - 16:
                line += word + " "
                continue
            draw_text(surface, line.strip(), 12, WHITE, (r.centerx, y),
                      shadow=False)
            line, y = (word or "") + " ", y + 20
        draw_text(surface, topic, 12, colour, (r.centerx, r.bottom - 38),
                  shadow=False)
        draw_text(surface, f"[{i + 1}]", 12, MUTED, (r.centerx, r.bottom - 16),
                  shadow=False)
    draw_text(surface, f"CLICK A MODE OR PRESS 1-{len(MODES)}     M: SOUND     "
              "F11: FULL SCREEN", 12, MUTED, (width // 2, height - 40))


def toggle_rects(size):
    width, height = size
    return [pygame.Rect(16 + i * 118, height - 48, 110, 34)
            for i in range(len(TURRETS))]


def draw_game(surface, state):
    """state: mode, variant, noise, behaviour, turrets {name: (hits, shots)},
    paused, muted, help."""
    width, height = surface.get_size()
    name, _, _, colour = MODES[state["mode"]]

    draw_panel(surface, (16, 16, 300, 62), border=colour, alpha=205)
    draw_text(surface, name, 16, colour, (30, 28), anchor="topleft")
    draw_text(surface, state["variant"].upper(), 12, WHITE, (30, 54),
              anchor="topleft")

    rows = [t for t in TURRETS + ((PLAYER, "YOU", COLOURS[PLAYER]),)
            if t[0] in state["turrets"]]
    if rows:
        board = pygame.Rect(width - 316, 16, 300, 40 + 26 * len(rows))
        draw_panel(surface, board, alpha=205)
        draw_text(surface, "HITS / SHOTS", 12, MUTED, (board.x + 14, 28),
                  anchor="topleft", shadow=False)
        for i, (turret, short, tint) in enumerate(rows):
            y = 52 + i * 26
            hits, shots = state["turrets"][turret]
            rate = f"{100 * hits / shots:.0f}%" if shots else "-"
            draw_text(surface, short, 12, tint, (board.x + 14, y),
                      anchor="topleft")
            draw_text(surface, f"{hits}/{shots}", 12, WHITE,
                      (board.right - 76, y), anchor="topright")
            draw_text(surface, rate, 12, tint, (board.right - 14, y),
                      anchor="topright")

    if state["behaviour"]:
        pill = pygame.Rect(width // 2 - 170, 16, 340, 46)
        draw_panel(surface, pill, border=PURPLE, alpha=215)
        draw_text(surface, "AI: " + state["behaviour"].upper(), 12, WHITE,
                  pill.center)

    bar = pygame.Rect(0, height - 62, width, 62)
    draw_panel(surface, bar, border=PANEL_LIGHT, radius=0, alpha=190)
    pygame.draw.line(surface, CYAN, bar.topleft, bar.topright, 3)
    for i, ((turret, short, tint), rect) in enumerate(
            zip(TURRETS, toggle_rects((width, height)))):
        on = turret in state["turrets"]
        pygame.draw.rect(surface, tint if on else PANEL, rect, border_radius=8)
        pygame.draw.rect(surface, OUTLINE, rect, 3, border_radius=8)
        draw_text(surface, f"{i + 1} {short}"[:8], 12,
                  OUTLINE if on else MUTED, rect.center, shadow=False)
    right = f"NOISE {state['noise']}    H HELP    ESC MENU"
    if state["muted"]:
        right = "MUTED    " + right
    draw_text(surface, right, 12, WHITE, (width - 18, height - 31),
              anchor="midright")

    draw_caption(surface, state)
    if state.get("time_left") is not None:
        left = int(state["time_left"] + .99)
        draw_outlined_text(surface, f"0:{left:02d}", 32,
                           RED if left <= 10 else WHITE, (width // 2, 40))
    if state.get("count_in"):
        draw_text(surface, "GET READY", 24, WHITE,
                  (width // 2, height // 2 - 100))
        draw_outlined_text(surface, str(int(state["count_in"] + .99)), 96,
                           GOLD, (width // 2, height // 2), thickness=5)
    if state.get("result"):
        draw_result(surface, *state["result"])
    if state["paused"]:
        draw_outlined_text(surface, "PAUSED", 48, CYAN,
                           (width // 2, height // 2), thickness=4)
    if state["help"]:
        box = pygame.Rect(0, 0, 500, 40 + 30 * len(HELP))
        box.center = (width // 2, height // 2)
        draw_panel(surface, box, fill=SPACE, border=CYAN, alpha=240)
        for i, (key, what) in enumerate(HELP):
            y = box.y + 28 + i * 30
            draw_text(surface, key, 12, GOLD, (box.x + 30, y),
                      anchor="midleft")
            draw_text(surface, what, 12, WHITE, (box.x + 200, y),
                      anchor="midleft")
