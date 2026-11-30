"""Plot recall@10 vs p50 latency from scale/results/scale_report.json -> scale/results/recall_latency.png."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
# Fixed categorical order (validated default palette, light mode).
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def main() -> None:
    rep = json.loads((RESULTS / "scale_report.json").read_text())
    runs = rep["runs"]
    panels = [("sweep_item_queries", "Item → item (1,000 held-out ABO items)"),
              ("sweep_text_queries", "Text → item (300 AgentShelf shopping queries)")]
    panels = [p for p in panels if any(p[0] in r for r in runs)]
    fig, axes = plt.subplots(1, len(panels), figsize=(6.4 * len(panels), 4.8), sharey=True, facecolor=SURFACE)
    axes = [axes] if len(panels) == 1 else list(axes)
    for ax, (key, title) in zip(axes, panels):
        ax.set_facecolor(SURFACE)
        for i, r in enumerate(runs):
            sw = r.get(key)
            if not sw:
                continue
            x = [s["p50_ms"] for s in sw]
            y = [s["recall_at_10"] for s in sw]
            label = f"N={r['n']:,}  M={r['M']}, efC={r['ef_construction']}"
            ax.plot(x, y, color=COLORS[i % len(COLORS)], lw=2, marker="o", ms=5,
                    markeredgecolor=SURFACE, markeredgewidth=1.5, label=label)
            if r["M"] == 32 and r["n"] == max(q["n"] for q in runs):
                for s in sw:
                    ax.annotate(f"ef={s['ef_search']}", (s["p50_ms"], s["recall_at_10"]), fontsize=7,
                                color=INK2, xytext=(4, -10), textcoords="offset points")
        ax.set_xscale("log")
        fmt = matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}")
        ax.xaxis.set_major_formatter(fmt)
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_xlabel("p50 latency per query, ms (log; 1 thread, in-process)", fontsize=9, color=INK2)
        ax.grid(True, color=GRID, lw=0.8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(GRID)
        ax.tick_params(colors=INK2, labelsize=8)
    axes[0].set_ylabel("recall@10 vs exact kNN", fontsize=9, color=INK2)
    axes[0].legend(fontsize=7.5, frameon=False, loc="lower right", labelcolor=INK)
    m = rep["meta"]
    fig.suptitle(f"FAISS HNSW on ABO + synthetic variants · {m['embedding_file'].removeprefix('emb_').removesuffix('.npy')} "
                 f"({m['dim']}-d) · CPU only", fontsize=11, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(RESULTS / "recall_latency.png", dpi=150, facecolor=SURFACE)
    print("wrote", RESULTS / "recall_latency.png")


if __name__ == "__main__":
    main()
