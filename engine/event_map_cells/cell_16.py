# WORD-DOCUMENT VERSION: landscape pitches sized to sit side by side in one row of a portrait page.
# Needs the variables from the previous cell (ints, base, W, H, clock).
# Each picture is cropped tight to the pitch (viewBox 4500 x 2950, ratio ~3:2) so it can be set to about
# 3.2 inches wide in Word (two fit across a 6.5 inch text width) with the labels as large as possible.
import math
VB = (250, 150, 4500, 2950)    # x, y, width, height of the cropped area
FONT_W = 135                   # label size (about 7 pt when the picture is 3.2 inches wide)

def box_w(x, y, text, anchor):
    w = FONT_W * 0.56 * len(text)
    x0 = x if anchor == 'start' else x - w
    return (x0, y - FONT_W, x0 + w, y + 25)

def make_word_svg(period, direction, filename):
    half = ints[ints['period'] == period].sort_values(['match_minute', 'match_second'])
    parts = []
    for x in (W / 3, 2 * W / 3):   # dashed lines marking the thirds
        parts.append(f'<line x1="{x:.1f}" y1="346" x2="{x:.1f}" y2="2912" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    counts = {z: int((half['zone'] == z).sum()) for z in ['Low', 'Mid', 'High']}
    order = ['Low', 'Mid', 'High'] if direction == 'right' else ['High', 'Mid', 'Low']
    for i, z in enumerate(order):
        parts.append(f'<text x="{W / 6 + i * W / 3:.1f}" y="285" text-anchor="middle" font-size="130" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="4">{z.upper()}: {counts[z]}</text>')
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts.append(f'<text x="{W / 2:.1f}" y="3060" text-anchor="middle" font-size="120" font-family="sans-serif" '
                 f'fill="white" stroke="black" stroke-width="4">{period}: attacking {arrow} ({len(half)} interceptions)</text>')

    pts = [(row['pitch_x'] * W, row['pitch_y'] * H) for _, row in half.iterrows()]
    taken = [(x - 60, y - 60, x + 60, y + 60) for x, y in pts]   # points are obstacles for labels
    circle = lambda x, y: f'<circle cx="{x:.1f}" cy="{y:.1f}" r="50" fill="#2563eb" stroke="black" stroke-width="9"/>'
    for n, (idx, row) in enumerate(half.iterrows()):
        cx, cy = pts[n]
        name = row['player_name'] if isinstance(row['player_name'], str) else 'Unknown'
        text = f'{name} {clock(row)}'
        # Label spots: right / left of the point first; if those collide, rings further away.
        # A label placed away from its point gets a thin leader line so it is clear whose it is.
        # Rings are tried starting with the directions pointing AWAY from the nearest other point,
        # so two close points send their labels in opposite directions and the leader lines never cross.
        others = [q for k, q in enumerate(pts) if k != n]
        nx, ny = min(others, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2) if others else (cx, cy)
        away = lambda ang: math.cos(math.radians(ang)) * (nx - cx) + math.sin(math.radians(ang)) * (ny - cy)
        angles = sorted((-90, 90, -45, 45, -135, 135, -20, 20, -160, 160), key=away)
        options = [(cx + 70, cy + 40, 'start', False), (cx - 70, cy + 40, 'end', False)]
        for d in (170, 290, 410, 530):
            for ang in angles:
                dx, dy = d * math.cos(math.radians(ang)), d * math.sin(math.radians(ang))
                options.append((cx + dx, cy + dy + 40, 'start' if dx >= 0 else 'end', True))
        chosen = options[0]
        for o in options:
            b = box_w(o[0], o[1], text, o[2])
            inside = b[0] > VB[0] and b[2] < VB[0] + VB[2] and b[1] > VB[1] and b[3] < VB[1] + VB[3]
            if inside and not any(not (b[2] < t[0] or t[2] < b[0] or b[3] < t[1] or t[3] < b[1]) for t in taken):
                chosen = o
                break
        if chosen[3]:
            lb = box_w(chosen[0], chosen[1], text, chosen[2])
            parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{(lb[0] + lb[2]) / 2:.1f}" y2="{(lb[1] + lb[3]) / 2:.1f}" '
                         f'stroke="white" stroke-width="6"/>')
        taken.append(box_w(chosen[0], chosen[1], text, chosen[2]))
        parts.append(circle(cx, cy))
        parts.append(f'<text x="{chosen[0]:.1f}" y="{chosen[1]:.1f}" text-anchor="{chosen[2]}" font-size="{FONT_W}" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="5">{text}</text>')
    svg = base.replace('</svg>', ''.join(parts) + '</svg>')
    svg = svg.replace('width="5001" height="3258" viewBox="0 0 5001 3258"',
                      f'width="{VB[2]}" height="{VB[3]}" viewBox="{VB[0]} {VB[1]} {VB[2]} {VB[3]}"')
    open(filename, 'w').write(svg)
    print(f'{period}: {len(half)} points, all labelled; saved {filename}')
    display(SVG(filename))

make_word_svg('1st half', 'right', '../visualizations/interceptions_1st_half_word.svg')
make_word_svg('2nd half', 'left', '../visualizations/interceptions_2nd_half_word.svg')
