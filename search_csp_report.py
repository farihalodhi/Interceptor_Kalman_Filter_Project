"""python search_csp_report.py -> tables and a route map in results/"""
import csv

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from core import mission
from core.csp import PlacementCSP


def main():
    buildings, placement, grid, routes = mission.plan()
    rows = [["method", "steps", "cost", "nodes_expanded"]]
    fig, ax = plt.subplots(figsize=(10, 7))
    for b in buildings:
        ax.add_patch(Rectangle((b.x, b.y), b.width, b.depth, color="0.75"))
    for method, (path, cost, expanded) in routes.items():
        rows.append([method, len(path) - 1, round(cost), expanded])
        xy = [mission.point(n) for n in path]
        ax.plot([p[0] for p in xy], [p[1] for p in xy], label=method)
    for name, (x, y) in placement.items():
        ax.plot(x, y, "k^" if name != "Radar" else "gs", markersize=10)
        ax.annotate(name, (x + 6, y + 6))
    ax.set(xlim=(0, 900), ylim=(0, 600), aspect="equal",
           title="Routes at low altitude, with CSP turret and radar sites")
    ax.legend()
    fig.savefig("results/search_routes.png", dpi=150)

    csp_rows = [["solver", "nodes_expanded", "solved"]]
    for name, smart in (("backtracking", False), ("MRV + forward check", True)):
        solver = PlacementCSP(buildings)
        solved = solver.solve(smart) is not None
        csp_rows.append([name, solver.nodes, solved])
    for file, data in (("search", rows), ("csp", csp_rows)):
        with open(f"results/{file}.csv", "w", newline="") as f:
            csv.writer(f).writerows(data)
        print(*data, sep="\n")


if __name__ == "__main__":
    main()
