"""A text PDF for reports and build books: paragraphs, headings, bullets, tables and pictures on A4 pages."""
from __future__ import annotations

from pathlib import Path

INK, MUTED, ACCENT, GOOD, BAD, WARN = "#1d2433", "#6b7280", "#ff6b2c", "#1a7f37", "#b42318", "#9a6700"
W_IN, H_IN = 8.27, 11.69


# ------------------------------------------------------------------------------------------------ a text PDF
class Doc:
    """Paragraphs, headings, bullets, tables and pictures flowed onto A4 pages with matplotlib."""

    def __init__(self, path: Path, title: str):
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.backends.backend_pdf import PdfPages
        self.plt = __import__("matplotlib.pyplot", fromlist=["x"])
        self.pdf = PdfPages(path)
        self.title, self.page, self.fig, self.y = title, 0, None, 0.0
        self.new()

    def new(self):
        if self.fig is not None:
            self._foot()
            self.pdf.savefig(self.fig)
            self.plt.close(self.fig)
        self.page += 1
        self.fig = self.plt.figure(figsize=(W_IN, H_IN), facecolor="white")
        self.y = 0.95

    def _foot(self):
        self.fig.text(0.07, 0.025, self.title, fontsize=7, color=MUTED)
        self.fig.text(0.93, 0.025, str(self.page), fontsize=7, color=MUTED, ha="right")

    def need(self, h):
        if self.y - h < 0.06:
            self.new()

    def text(self, s, size=9.5, color=INK, bold=False, indent=0.0, width=None, gap=0.004):
        n = width or int(90 * 9.5 / size * (1 - indent))
        for line in _wrap(s, n):
            lh = size / 72 / H_IN * 1.35
            self.need(lh)
            self.fig.text(0.07 + indent, self.y, line, fontsize=size, color=color,
                          fontweight="bold" if bold else "normal", va="top", family="DejaVu Sans")
            self.y -= lh
        self.y -= gap

    def h1(self, s):
        self.need(0.06)
        self.text(s, 17, bold=True, gap=0.01)

    def h2(self, s):
        self.need(0.05)
        self.y -= 0.006
        self.text(s, 12, ACCENT, bold=True, gap=0.006)

    def bullet(self, s, color=INK):
        self.text("•  " + s, 9.2, color, indent=0.015)

    def table(self, head, rows, widths):
        size, lh = 8, 8 / 72 / H_IN * 1.4
        cols = [0.07 + sum(widths[:i]) for i in range(len(widths))]
        def row(cells, bold=False):
            wrapped = [_wrap(str(c), max(6, int(w * 128))) for c, w in zip(cells, widths)]
            h = lh * max(len(x) for x in wrapped) + 0.004
            self.need(h)
            for x, lines in zip(cols, wrapped):
                for i, ln in enumerate(lines):
                    self.fig.text(x, self.y - i * lh, ln, fontsize=size, va="top", color=INK,
                                  fontweight="bold" if bold else "normal")
            self.y -= h
        if head:
            row(head, True)
        for r in rows:
            row(r)
        self.y -= 0.008

    def image(self, path, h=0.3, w=0.86, caption=None):
        if not path or not Path(path).exists():
            return
        self.need(h + 0.01)
        img = self.plt.imread(str(path))
        ax = self.fig.add_axes([0.07 + (0.86 - w) / 2, self.y - h, w, h])
        ax.imshow(img)
        ax.set_axis_off()
        self.y -= h + 0.01
        if caption:
            self.text(caption, 7.5, MUTED)

    def close(self):
        self._foot()
        self.pdf.savefig(self.fig)
        self.plt.close(self.fig)
        self.pdf.close()


def _wrap(text: str, n: int) -> list[str]:
    out, line = [], ""
    for w in str(text).split():
        if len(line) + len(w) + 1 > n and line:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + ([line] if line else [""])
