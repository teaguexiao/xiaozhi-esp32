"""Arc V3, mm. Check: cad model dfm "$ID" --process printing --technology fdm --material pla"""

import math
import build123d as b
from cad import model

# Coordinates relative to the PCB centre, viewed through the grille.
MX = model.param("mic_x", -2.77, unit="mm")
MY = model.param("mic_y", 6.35, unit="mm")
USB_DROPS = (4.4, 5.4)
PLUG_W, PLUG_H = 12.6, 7.2
USB_SIDE_CLEARANCE = 0.4
DEPTH = model.param("thread_depth", 0.8, unit="mm")
GAP = model.param("thread_gap", 0.35, unit="mm")
ROOT, PITCH, OD_R = 26.45, 3.0, 28.5
EDGE_GAP = model.param("edge_gap", 0.15, unit="mm")
RIB = model.param("rib_depth", 0.3, unit="mm")
PAD = model.param("pad_gap", 0.75, unit="mm")
FPC_GAP = model.param("fpc_gap", 0.60, unit="mm")
SPK_GAP = model.param("speaker_gap", 0.2, unit="mm")
SPK_T = model.param("speaker_depth", 7.5, unit="mm")
FOAM = model.param("speaker_pad", 0.5, unit="mm")
VENT_X = model.param("vent_x", 0.0, unit="mm")
VENT_Y = model.param("vent_y", 0.0, unit="mm")
VENT_R = model.param("vent_radius", 8.7, unit="mm")
GRIP = model.param("grip_height", 5.0, unit="mm")
FRONT_GAP = model.param("speaker_face_gap", 0.4, unit="mm")
SX = -10.35
ROOF, TOP = 20.1, 21.9
SHELF = ROOF - FRONT_GAP - SPK_T - FOAM
INNER, R = 25.6, 27.5
DX, DZ = 7.17, -4.0  # PR 8 board datum translated to the right bay
POSTS = [(0.65, -7.25), (7.55, -7.1), (7.55, 7.1)]

# Rotate Eagle clockwise: (dx, dy) -> (dy, -dx). MIC1 silk marks its top port.
PORT_OFFSET = model.param("port_offset", 0.95, unit="mm")
MIC_DROP = model.param("mic_drop", 2.0, unit="mm")
PCB_Z = 23.2 - MIC_DROP - 0.94
LEVER = model.param("lever_length", 2.0, unit="mm")
X = 4.5
PX, PY = X + MX, MY + PORT_OFFSET
U = 23.2 - sum(USB_DROPS) / 2
WHITE, RED, GOLD, ICE = "#eef1f6", "#b31c30", "#f7ae32", "#62dafa"


def box(x, y, z, w, d, h):
    return b.Pos(x, y, z + h / 2) * b.Box(w, d, h)


def disk(r, lo, hi, x=0, y=0):
    return b.Pos(x, y, (lo + hi) / 2) * b.Cylinder(r, hi - lo)


def ring(a, r, lo, hi):
    return disk(r, lo, hi) - disk(a, lo - 1, hi + 1)


def tag(s, name, color=WHITE):
    s.label, s.color = name, color
    return s


def usb_window():
    height = PLUG_H + (max(USB_DROPS) - min(USB_DROPS)) + 2 * 0.3
    return box(27, 0, U - height / 2, 9, PLUG_W + 2 * USB_SIDE_CLEARANCE, height)


def sector(points, width):
    # Radial section swept symmetrically about +X. Width in degrees.
    profile = b.Plane.XZ * b.Polygon(*points, align=None)
    return b.Rot(Z=-width / 2) * b.revolve(profile, axis=b.Axis.Z, revolution_arc=width)


def thread(female):
    # Same right-hand helix on each part. Fade the entering quarter-turn.
    assert 0.75 <= DEPTH <= 0.85 and 0.30 <= GAP <= 0.40
    r = ROOT + DEPTH + GAP if female else ROOT
    sign = -1 if female else 1
    z0 = 26 if female else 25
    path = b.Helix(PITCH, 4.5, r, center=(0, 0, z0))
    half = 0.20 + (DEPTH + 0.1) * 1.07
    profile = b.Plane.XZ * b.Polygon(
        (r - sign * 0.1, z0 - half),
        (r + sign * DEPTH, z0 - 0.2),
        (r + sign * DEPTH, z0 + 0.2),
        (r - sign * 0.1, z0 + half),
        align=None,
    )
    tooth = b.sweep(profile, path=path, is_frenet=True)
    if female:
        tooth -= b.Pos(Z=24.8) * b.Cone(
            r + 0.1, r - DEPTH, 1.5, align=(b.Align.CENTER, b.Align.CENTER, b.Align.MIN)
        )
    else:
        tooth &= disk(r + DEPTH + 0.2, 23, 29.2) + b.Pos(Z=29.2) * b.Cone(
            r + DEPTH + 0.2,
            r - 0.1,
            1.5,
            align=(b.Align.CENTER, b.Align.CENTER, b.Align.MIN),
        )
    return tooth


def collar():
    bore = ROOT + DEPTH + GAP
    s = ring(bore, OD_R, 1, 8.6) + ring(25.1, OD_R, 0, 1)
    return tag(s + flip(thread(True), 33.2), "Lock", RED)


def clips(upper):
    r = INNER - FPC_GAP
    for a in (40, 75, 110):
        lip = sector(
            [(r - 1.25, 2.2), (r, 2.2), (r, 3), (r - 0.4, 3.4), (r - 1.25, 3.4)], 12
        )
        yield b.Rot(Z=a) * (flip(lip, 22.3) if upper else lip)


def switch_shape():
    return b.Pos(0, -6.8, 3) * (
        box(0, -16.3, 9.2, 8.5, 4, 4) + box(0, -18.3 - LEVER / 2, 10.4, 5.2, LEVER, 1.6)
    )


def cup():
    s = ring(INNER, ROOT, 2.2, 9.45) + ring(INNER, R, 9.45, ROOF)
    # PR 8 switch pocket translated along -Y.
    rails = box(0, -18.75, 8, 9.4, 1.1, 6.4)
    for sign in (-1, 1):
        rails += box(sign * 5.15, -16.4, 8, 1.3, 5, 6.4)
    for z in (8, 13.4):
        rails += box(0, -16.4, z, 10, 5, 1)
    tr = b.Pos(0, -6.8, 3)
    s += tr * rails
    for cut in (
        box(0, -16.2, 9, 9, 4.4, 4.4),
        box(0, -20, 9.6, 6, 5, 3.2),
        box(0, -21.3, 8, 18, 4, 6.4),
    ):
        s -= tr * cut
    s -= b.Pos(Z=DZ) * usb_window()
    s -= box(25.6, 0, 2, 1.7, 3.6, 2)
    s += flip(thread(False), 33.2)
    return s


def base(seated=False):
    s = disk(ROOT, 1, 2.2)
    s += box(25.4, 0, 2.2, 1.5, 3.1, 1.5)
    for lip in clips(False):
        s += lip
    for sign in (-1, 1):
        s += box(SX, sign * 15.9, 2.2, 6.3, 1.2, 4.6)
        s += box(SX + sign * 10.8, 0, 2.2, 0.9, 5, 4.6)
    # Build the open USB cradle directly on the backplate.
    s += b.Pos(DX, 0, DZ) * cradle(seated)
    return tag(s, "Base")


def cradle(seated):
    s = None
    y = 8.89 + EDGE_GAP
    x = X - 10.57 - EDGE_GAP
    for sign in (-1, 1):
        for cx, width in [(-4, 6.8), (11, 7)]:
            side = box(cx, sign * (y + 0.5), 6.2, width, 1, 8)
            s = side if s is None else s + side
        for cx in (-3.5, 10.5):
            s += box(cx, sign * 8.2, 6.2, 3, 1.78, 3)
        s += box(x - 0.5, sign * 7, 6.2, 1, 4.4, 8)
        s += box(X + 10.57 + EDGE_GAP + 0.5, sign * 8, 6.2, 1, 1.8, 8)
        for cx in (-3.5, 10.5):
            # Taper both the rib crest and its entry. Clip only the displaced
            # material in the seated dummy, never in the printed part.
            rib = b.Pos(cx, sign * y, 9.2) * b.extrude(
                b.Polygon(
                    (-0.6, sign * 0.12),
                    (0.6, sign * 0.12),
                    (0.14, -sign * RIB),
                    (-0.14, -sign * RIB),
                    align=None,
                ),
                amount=5.0,
                dir=(0, 0, 1),
            )
            lead = b.Plane.YZ * b.Polygon(
                (sign * (y - RIB - 0.5), 12.4),
                (sign * y, 14.2),
                (sign * y, 16),
                (sign * (y - RIB - 0.5), 16),
                align=None,
            )
            rib -= b.Pos(X=cx - 1) * b.extrude(lead, amount=2, dir=(1, 0, 0))
            if seated:
                rib -= box(X, 0, 8, 21.14, 17.78, 8)
            s += rib

    return s


def bridge():
    # Self-supporting table over the cell. Print deck down.
    s = box(SX, 0, SHELF - 1.2, 19, 30, 1.2)
    for sign in (-1, 1):
        for x in (SX - 5.2, SX + 5.2):
            s += box(x, sign * 15.1, SHELF - 1.2, 3.5, 3.4, 1.2)
            s += box(x, sign * 16.1, 2.2, 3.5, 1.4, SHELF - 3.4)
    return tag(s, "Bridge")


def face():
    assert SHELF - 1.2 > 7.2 and 0 <= GRIP < ROOF - SHELF
    assert 7.05 + 0.735 + 0.8 <= VENT_R <= 9
    assert abs(VENT_X) + VENT_R <= 9 and abs(VENT_Y) + VENT_R <= 14
    assert math.hypot(SX + VENT_X, VENT_Y) + 12.25 < 23.65
    s = cup() + disk(R, ROOF, TOP)
    for lip in clips(True):
        s += lip
    for sign in (-1, 1) if GRIP else ():
        for y in (-12, 12):
            s += box(SX + sign * (10 + SPK_GAP + 0.5), y, ROOF - GRIP, 1, 5, GRIP)
        s += box(SX, sign * (15 + SPK_GAP + 0.5), ROOF - GRIP, 11, 1, GRIP)
    for x, y in POSTS:
        s += disk(0.85, PCB_Z + PAD + DZ, ROOF, x + DX, y)
    x, y = PX + DX, PY
    s += disk(1.9, 18, ROOF, x, y)
    s -= disk(1, 17, 23, x, y)
    rim = ring(23.65, 25.8, TOP - 0.8, TOP)
    s -= rim
    tiles = []
    vx, vy = SX + VENT_X, VENT_Y
    for i in range(10):
        tile = sector(
            [(10.1, TOP - 0.8), (12.25, TOP - 0.8), (12.25, TOP), (10.1, TOP)], 26
        )
        tiles.append(b.Pos(vx, vy, 0) * b.Rot(Z=i * 36) * tile)
    s = s.cut(*tiles)
    s -= disk(VENT_R, 19, 23, vx, vy)
    grille = disk(VENT_R, ROOF + 0.4, TOP, vx, vy)
    holes = [disk(0.74, 20, 23, vx, vy)]
    for radius, count in ((2.35, 6), (4.7, 12), (7.05, 18)):
        for i in range(count):
            a = 2 * math.pi * i / count
            holes.append(
                disk(
                    0.735, 20, 23, vx + radius * math.cos(a), vy + radius * math.sin(a)
                )
            )
    return [
        tag(s, "Cover"),
        tag(rim, "Halo", RED),
        tag(b.Compound(children=tiles), "Coils", GOLD),
        tag(grille.cut(*holes), "Core", ICE),
    ]


def antenna():
    a = math.degrees(37.5 / (INNER - 0.2))
    return tag(
        b.Rot(Z=75) * sector([(25.3, 2.4), (25.5, 2.4), (25.5, 19.9), (25.3, 19.9)], a),
        "FPC",
        "#393a4b",
    )


def sense():
    # Top-side parts use Eagle placement origins, not bounding-box centres.
    top = 23.2 - MIC_DROP
    pcb = PCB_Z
    return [
        tag(box(X, 0, 9.2, 21.14, 17.78, pcb - 10.2), "Stack", "#198569"),
        tag(
            b.Pos(1.0365, 0, pcb - 1)
            * b.extrude(b.RectangleRounded(15.367, 17.78, 1.905), amount=1),
            "Sense",
            "#198569",
        ),
        tag(box(3.77, 7.11, pcb, 0.5, 1, 0.55), "C7", "#b59964"),
        tag(box(11.55, -0.76, 7.2, 5, 7.5, 2), "BFF_socket", "#eeeede"),
        tag(box(11.55, -0.76, 6.55, 5.6, 8, 0.65), "Plug_relief", "#91887e"),
        *[
            tag(disk(0.8, pcb, pcb + PAD, x, y), f"Pad_{i}", "#434345")
            for i, (x, y) in enumerate(POSTS)
        ],
        tag(box(X + MX, MY, pcb, 2.65, 3.5, 0.94), "MIC1", "#858580"),
        tag(box(X - 10.19 + 2.5, 0, pcb, 5, 17.6, 23.2 - pcb), "JA1", "#464744"),
        tag(box(X - 0.48 + 2.05, 0, pcb, 4.9, 11.41, 23.2 - pcb), "JA2", "#9ca2a7"),
        tag(
            box(PX, MY, top, 2.6, 3.5, 22 - top) - disk(0.5, top - 1, 24, PX, PY),
            "Foam",
            "#333333",
        ),
    ]


def flip(part, z):
    return b.Pos(Z=z) * b.Rot(X=180) * part


def parts(drop=4.4, plug=True):
    usb = 19.2 - drop
    items = [
        base(True),
        collar(),
        bridge(),
        *face(),
        tag(box(SX, 0, 2.2, 20, 30, 5), "Cell", "#7092b4"),
        tag(box(SX, 0, SHELF + FOAM, 20, 30, SPK_T), "Speaker", "#373f48"),
        tag(box(SX, 0, SHELF, 17, 26, FOAM), "Cushion", "#a8a6a1"),
        tag(switch_shape(), "Switch", "#45434d"),
        antenna(),
        tag(
            box(SX, 0, ROOF - FRONT_GAP, 20, 30, FRONT_GAP)
            - box(SX, 0, ROOF - FRONT_GAP - 1, 18, 28, FRONT_GAP + 2),
            "Gasket",
            "#9497a2",
        ),
        *[b.Pos(DX, 0, DZ) * p for p in sense()],
        tag(box(DX + 16.07, 0, usb - 1.6, 2, 9, 3.2), "USB", "#828993"),
    ]
    if plug:
        items.append(
            tag(box(DX + 21.07, 0, usb - 3.6, 8, 12.6, 7.2), "Plug", "#37374a")
        )
    return items


@model
def assembled():
    return b.Compound(children=parts())


@model
def beauty():
    return b.Compound(children=parts(4.9, False))


@model
def exploded():
    items = parts(4.9, False)
    offsets = [0, -13, 11, 50, 50, 50, 50, 4, 21, 19, 21, 13, 24]
    return b.Compound(
        children=[
            b.Pos(Z=offsets[i] if i < len(offsets) else 9) * p
            for i, p in enumerate(items)
        ]
    )


@model
def low():
    return b.Compound(children=parts(5.4))


@model
def section():
    cut = box(0, 17, -1, 65, 34, 28)
    bodies = []
    for p in parts():
        q = p & cut
        if q and q.volume > 1e-5:
            bodies.append(tag(q, p.label, p.color))
    return b.Compound(children=bodies)


@model
def plate():
    return b.Compound(
        children=[
            b.Pos(Z=-1) * base(),
            b.Pos(X=62) * collar(),
            b.Pos(X=62, Y=62) * flip(bridge(), SHELF),
            *[b.Pos(Y=62) * flip(p, TOP) for p in face()],
        ]
    )


if __name__ == "__main__":
    assembled()
    beauty()
    exploded()
    low()
    section()
    plate()
