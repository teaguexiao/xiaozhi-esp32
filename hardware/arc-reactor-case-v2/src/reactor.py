"""Arc B, mm. Check: cad model dfm "$ID" --process printing --technology fdm --material pla"""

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
ROOT, PITCH, OD_R = 19.65, 3.0, 21.7
EDGE_GAP = model.param("edge_gap", 0.15, unit="mm")
RIB = model.param("rib_depth", 0.3, unit="mm")
PAD = model.param("pad_gap", 0.75, unit="mm")
FPC_GAP = model.param("fpc_gap", 0.60, unit="mm")
FPC_EXTRA = model.param("fpc_extra", 0.4, unit="mm")
POSTS = [(0.65, -7.25), (7.55, -7.1), (7.55, 7.1)]

# Rotate Eagle clockwise: (dx, dy) -> (dy, -dx). MIC1 silk marks its top port.
PORT_OFFSET = model.param("port_offset", 0.95, unit="mm")
MIC_DROP = model.param("mic_drop", 2.0, unit="mm")
PCB_Z = 23.2 - MIC_DROP - 0.94
LEVER = model.param("lever_length", 2.0, unit="mm")
INLET = 72.0
X = 4.5
PX, PY = X + MX, MY + PORT_OFFSET
AX = 16.7 * math.cos(math.radians(INLET))
AY = 16.7 * math.sin(math.radians(INLET))
U = 23.2 - sum(USB_DROPS) / 2
R, INNER = 20.7, 18.8
TOP = 33.6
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
    return box(19, 0, U - height / 2, 9, PLUG_W + 2 * USB_SIDE_CLEARANCE, height)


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
    s = ring(bore, OD_R, 24, 34.6) + ring(18.35, OD_R, 33.6, 34.6)
    return tag(s + thread(True), "Lock", RED)


def fpc_clips(upper):
    # The upper lips print from the baffle, avoiding unsupported hooks in the cup.
    r = INNER - FPC_GAP
    if upper:
        end = 5 + 17.5 + FPC_EXTRA
        profile = [
            (r - 1.25, 23.8),
            (18.6, 23.8),
            (18.6, end),
            (r, end),
            (r, end - 0.75),
            (r - 0.4, end - 1.15),
            (r - 1.25, end - 1.15),
        ]
    else:
        profile = [(r - 1.25, 5), (r, 5), (r, 5.75), (r - 0.4, 6.15), (r - 1.25, 6.15)]
    for angle in (131, 180, 229):
        clip = sector(profile, 12)
        if not upper and angle != 180:
            clip += sector([(r - 1.25, 5), (19, 5), (19, 2.6)], 12)
        yield b.Rot(Z=angle) * clip


def shell():
    s = disk(R, 0, 23.2) + disk(ROOT, 23.2, 31.8) - disk(INNER, 1.2, 33)
    # Cell locators and low end stops. The PCB guides travel with the tray.
    for sign in (-1, 1):
        s += box(sign * 17.25, 0, 1, 3.9, 5, 4)
        for x in (-4, 10):
            end = 19 if x < 0 else 16.5
            s += box(x, sign * (end + 10.35) / 2, 1, 1.6, end - 10.35, 6.2)
    for sign in (-1, 1):
        stop = X + 10.57 + EDGE_GAP
        s += box((stop + 17.9) / 2, sign * 8, 7.4, 17.9 - stop, 1.8, 7)
    for clip in fpc_clips(False):
        s += clip
    # Slide switch: open towards PCB, rails constrain both ends and faces.
    for sign in (-1, 1):
        s += box(sign * 5.15, -16.4, 8, 1.3, 5, 6.4)
    for z in (8, 13.4):
        s += box(0, -16.4, z, 10, 5, 1)
    s += box(0, -18.75, 8, 9.4, 1.1, 6.4)
    s -= box(0, -16.2, 9, 9, 4.4, 4.4)
    s -= box(0, -20, 9.6, 6, 5, 3.2)
    # Finger flat: 0.9 mm web behind the switch pocket, open rear for wiring.
    s -= box(0, -21.3, 8, 18, 4, 6.4)
    s -= usb_window()
    s &= disk(R, -1, 33)
    s -= b.Rot(Z=INLET) * box(19, 0, 30.6, 3, 3.4, 2)
    return tag(s + thread(False), "Base")


def tray(seated=False):
    # Release the plug directly downwards and towards +X. Key the floor to
    # the existing cell fences without narrowing the cell pocket.
    s = box(0, 0, 6.2, 30, 20.4, 1) - box(12, 0, 6, 10, 11, 2)
    y = 8.89 + EDGE_GAP
    x = X - 10.57 - EDGE_GAP
    for sign in (-1, 1):
        for key in (-5.5, -2.5):
            s += box(key, sign * 10.9, 6.2, 1.1, 1.8, 1)
        for cx, width in [(-4, 6.8), (11, 7)]:
            s += box(cx, sign * (y + 0.5), 7.2, width, 1, 8)
        # Support the BFF at its outside edges, clear of the central components.
        for cx in (-3.5, 10.5):
            s += box(cx, sign * 8.2, 7.2, 3, 1.78, 2)
        s += box(x - 0.5, sign * 7, 7.2, 1, 4.4, 8)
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
                amount=5.6,
                dir=(0, 0, 1),
            )
            lead = b.Plane.YZ * b.Polygon(
                (sign * (y - RIB - 0.5), 13),
                (sign * y, 14.8),
                (sign * y, 16),
                (sign * (y - RIB - 0.5), 16),
                align=None,
            )
            rib -= b.Pos(X=cx - 1) * b.extrude(lead, amount=2, dir=(1, 0, 0))
            if seated:
                rib -= box(X, 0, 8, 21.14, 17.78, 8)
            s += rib
    return tag(s, "Tray")


def divider():
    # Groove faces Sense. Close with thin adhesive film before fitting foam.
    s = disk(18.6, 23.8, 26.6)
    x, y = PX, PY
    assert math.hypot(x, y) < 16
    length = math.hypot(x - AX, y - AY)
    slot = (
        b.Pos(AX, AY, 0)
        * b.Rot(Z=math.degrees(math.atan2(y - AY, x - AX)))
        * box(length / 2, 0, 23, length, 2, 2.8)
    )
    s -= slot + disk(1, 23, 25.8, x, y) + disk(1, 23, 27, AX, AY)
    s -= disk(1.25, 23, 27, 0, 12) + box(0, 16, 23, 1.8, 8, 4)
    for x, y in POSTS:
        s += disk(0.85, PCB_Z + PAD, 23.8, x, y)
    for clip in fpc_clips(True):
        s += clip
    return tag(s, "Baffle")


def face():
    s = ring(10.5, 19.65, 31.8, TOP)
    s += b.Rot(Z=INLET) * box(18.65, 0, 30.85, 1.6, 2.9, 0.95)
    s += ring(14.2, 15.0, 26.6, 31.8)
    s += b.Rot(Z=INLET) * box(16.5, 0, 26.6, 4.0, 4, 5.2)
    s -= disk(1, 26, 34, AX, AY)
    # Coplanar inlays share the first four 0.2 mm print layers.
    rim = ring(18.0, 19.65, 32.8, TOP)
    s -= rim
    tiles = []
    for i in range(10):
        arc = b.Cylinder(14.8, 0.8, arc_size=26, align=None)
        tile = b.Pos(Z=32.8) * b.Rot(Z=36 * i + 5) * (arc - disk(11.6, -1, 2))
        tiles.append(tile)
    s = s.cut(*tiles)
    grille = disk(10.5, 32.2, TOP)
    holes = [disk(0.95, 32, 34)]
    for radius, count in ((2.9, 6), (5.8, 12), (8.65, 18)):
        for i in range(count):
            a = 2 * math.pi * i / count
            holes.append(disk(0.9, 32, 34, radius * math.cos(a), radius * math.sin(a)))
    return [
        tag(s, "Cover"),
        tag(rim, "Halo", RED),
        tag(b.Compound(children=tiles), "Coils", GOLD),
        tag(grille.cut(*holes), "Core", ICE),
    ]


def antenna():
    # 37.5 mm arc at mean radius 18.6. Thickness includes adhesive.
    angle = math.degrees(37.5 / 18.6)
    arc = b.Cylinder(18.7, 17.5, arc_size=angle, align=None) - disk(18.5, -1, 19)
    return tag(b.Pos(Z=5.2) * b.Rot(Z=180 - angle / 2) * arc, "FPC", "#333949")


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
            box(PX, MY, top, 2.6, 3.5, 23.8 - top) - disk(0.5, top - 1, 24, PX, PY),
            "Foam",
            "#333333",
        ),
    ]


def fit_parts(travel=False, usb_z=U):
    return [
        tag(box(0, 0, 1.2, 30, 20, 5), "Cell", "#7791ab"),
        tray(seated=True),
        *sense(),
        tag(box(17.07 - 1, 0, usb_z - 1.6, 2, 9, 3.2), "USB", "#959595"),
        tag(box(21.07, 0, usb_z - PLUG_H / 2, 8, PLUG_W, PLUG_H), "Plug", "#444444"),
        tag(
            box(0, -16.3, 9.2, 8.5, 4, 4)
            + box(0, -18.3 - LEVER / 2, 10.4, 5.2 if travel else 2, LEVER, 1.6),
            "Switch",
            "#404556",
        ),
        antenna(),
        tag(disk(14, 30.1, 31.8) + disk(8, 26.8, 30.1), "Driver", "#484953"),
    ]


def flip(part, z):
    return b.Pos(Z=z) * b.Rot(X=180) * part


@model
def assembled_b():
    return b.Compound(
        children=[
            shell(),
            collar(),
            divider(),
            *face(),
            *fit_parts(travel=True, usb_z=23.2 - USB_DROPS[0]),
        ]
    )


@model
def assembled_low_b():
    return b.Compound(
        children=[
            shell(),
            collar(),
            divider(),
            *face(),
            *fit_parts(travel=True, usb_z=23.2 - USB_DROPS[1]),
        ]
    )


@model
def print_b():
    return b.Compound(
        children=[
            shell(),
            b.Pos(X=92) * flip(collar(), 34.6),
            b.Pos(X=46, Y=46, Z=-6.2) * tray(),
            b.Pos(X=46) * flip(divider(), 26.6),
            *[b.Pos(Y=46) * flip(p, TOP) for p in face()],
        ]
    )


@model
def beauty_b():
    return b.Compound(
        children=[
            shell(),
            collar(),
            divider(),
            *face(),
            *[p for p in fit_parts() if p.label != "Plug"],
        ]
    )


@model
def exploded_b():
    cell, pad, *board, usb, _, switch, fpc, speaker = fit_parts()
    return b.Compound(
        children=[
            shell(),
            b.Pos(Z=69) * collar(),
            cell,
            switch,
            fpc,
            b.Pos(Z=21) * pad,
            *[b.Pos(Z=27) * p for p in board],
            b.Pos(Z=27) * usb,
            b.Pos(Z=33) * divider(),
            b.Pos(Z=40) * speaker,
            *[b.Pos(Z=55) * p for p in face()],
        ]
    )


@model
def thread_detail_b():
    crop = box(19, 1.5, 22, 8, 3, 14)
    return b.Compound(
        children=[
            tag(shell() & crop, "Neck", "#398899"),
            tag(collar() & crop, "Lock", "#f1b44e"),
            tag(face()[0] & crop, "Cover"),
            tag(face()[1] & crop, "Halo", RED),
        ]
    )


@model
def bracket_b():
    return b.Compound(
        children=[
            tag(tray(), "Tray", "#387a92"),
            tag(b.Pos(Z=2) * divider(), "Baffle", "#ecac49"),
        ]
    )


@model
def clips_b():
    # Open the cup towards +X, retaining the -X antenna rails and an exit gap.
    crop = box(-16, 0, -1, 15, 40, 30)
    return b.Compound(
        children=[
            tag(shell() & crop, "Base", "#478195"),
            tag(antenna(), "FPC", "#dd8536"),
            tag(divider() & crop, "Baffle", "#96cdd8"),
        ]
    )


if __name__ == "__main__":
    assembled_b()
    beauty_b()
    exploded_b()
    assembled_low_b()
    thread_detail_b()
    bracket_b()
    clips_b()
    print_b()
