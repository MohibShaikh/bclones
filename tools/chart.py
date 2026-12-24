"""Draws docs/space-{light,dark}.svg and docs/speed-{light,dark}.svg from the numbers next to them, and prints what they say."""
import json
def ms(v): return f"{v / 1000:.1f} s" if v >= 1000 else f"{v:.0f} ms" if v >= 10 else f"{v:.1f} ms"
def gb(v): return f"{v:.1f} GB"
# With a background of their own, because GitHub can show the light one on a dark page.
LOOKS = {"light": ("#1f2328", "#59636e", "#c8ced5", "#c1121f", "#ffffff"), "dark": ("#f0f6fc", "#9198a1", "#3d444d", "#ff4d5a", "#0d1117")}
def draw(name, key, fmt, hot, order, h, size):
    rows = [json.loads(l) for l in open(f"docs/{name}.jsonl")]
    for look, (ink, dim, bar, red, paper) in LOOKS.items():
        y, out = 0, []
        for r in rows:
            y += size + 12; out.append(f'<text x="0" y="{y}" fill="{ink}" font-weight="600">{r["label"]}</text>'); y += 9; top = max(r[key].values())
            for k, v in order(r[key].items()):
                me = hot(k); w = max(v / top * 470, 2); b = " font-weight='600'" if me else ""; c = ink if me else dim; m = y + 3 + h / 2 + size * .35
                out.append(f'<text x="125" y="{m:.1f}" fill="{c}" text-anchor="end"{b}>{k}</text><rect x="135" y="{y + 3}" width="{w:.1f}" height="{h}" rx="3" fill="{red if me else bar}"/><text x="{143 + w:.1f}" y="{m:.1f}" fill="{c}"{b}>{fmt(v)}</text>'); y += h + 7
            y += 8
        open(f"docs/{name}-{look}.svg", "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-16 -4 732 {y + 12}" width="732" height="{y + 12}" font-family="system-ui, sans-serif" font-size="{size}"><rect x="-16" y="-4" width="732" height="{y + 12}" rx="8" fill="{paper}"/>{"".join(out)}</svg>\n')
    return ". ".join(r["label"] + ": " + ", ".join(f"{k} {fmt(v)}" for k, v in order(r[key].items())) for r in rows)
print(draw("space", "gb", gb, lambda k: k.startswith("after save"), list, 22, 14))
print(draw("speed", "ms", ms, lambda k: k.startswith("bclones"), lambda i: sorted(i, key=lambda kv: kv[1]), 14, 13))
