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
SNAP_DEPTH = model.param("snap_depth", 0.55, unit="mm")
SNAP_GAP = model.param("snap_gap", 0.20, unit="mm")
SNAPS = (46, 166, 286)
LIP_TOP = 24.0  # One extra layer preserves the overlap above the window.
# Rotate Eagle clockwise: (dx, dy) -> (dy, -dx). MIC1 silk marks its top port.
PORT_OFFSET = model.param("port_offset", 0.95, unit="mm")
MIC_DROP = model.param("mic_drop", 2.0, unit="mm")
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


def seat_cut():
    # Preserve the inner wall for the antenna. The bead ramps print upright.
    return sector(
        [
            (19.65, 17.2),
            (19.65, 19.2),
            (20.2, 19.8),
            (20.2, 21.1),
            (19.66, 21.8),
            (19.66, 22.2),
            (22, 22.2),
            (22, 17.2),
        ],
        18,
    )


def latch():
    # Face-down printing: the release slope grows inward by <= 0.6 in 0.7.
    r = 20.2 + SNAP_GAP
    tip = r - SNAP_DEPTH
    assert 0.1 <= SNAP_GAP <= 0.3 and 0.4 <= SNAP_DEPTH <= 0.6 and tip >= 19.75 - 1e-8
    return sector(
        [
            (r, 17.8),
            (tip, 18.9),
            (tip, 19.2),
            (r, 19.9),
            (r, 26),
            (19.8, 29),
            (19.8, 30.6),
            (20.65, 30.6),
            (20.65, 29),
            (r + 0.85, 26),
            (r + 0.85, 17.8),
        ],
        14,
    )


def slotted_cover(s):
    # Rounded ends of both relief slots distribute strain at the root.
    arm = latch()
    cut = sector([(18, 21), (22, 21), (22, 30.6), (18, 30.6)], 20)
    cut = b.fillet(
        [e for e in cut.edges() if e.center().Z > 30.59 and abs(e.length - 4) < 0.01],
        0.45,
    )
    # Blend the thin spring into the full wall at its fixed end.
    cut += sector([(18, 30.5), (19.75, 30.6), (18.75, 31.6), (18, 31.6)], 14)
    for a in reversed(SNAPS):
        rot = b.Rot(Z=a)
        s = s - rot * cut
        s = s + rot * arm
    return s


def shell():
    s = disk(R, 0, 22) + disk(19.65, 22, LIP_TOP) - disk(INNER, 1.2, 25)
    # Cell locators and low end stops. The PCB guides travel with the tray.
    for sign in (-1, 1):
        s += box(sign * 17.25, 0, 1, 3.9, 5, 4)
        for x in (-4, 10):
            end = 19 if x < 0 else 16.5
            s += box(x, sign * (end + 10.35) / 2, 1, 1.6, end - 10.35, 6.2)
    for sign in (-1, 1):
        s += box(16.6, sign * 8, 7.4, 2.6, 1.8, 5)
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
    seat = seat_cut()
    for a in reversed(SNAPS):
        s -= b.Rot(Z=a) * seat
    return tag(s & disk(R, -1, 25), "Base")


def tray():
    # Rigid insulating pad, with guides above so the cell can drop in first.
    s = box(0, 0, 6.2, 30, 20.4, 1)
    for sign in (-1, 1):
        for x in (-4, 10):
            s += box(x, sign * 9.7, 7.2, 3, 1, 3)
    s += box(-6.8, 0, 7.2, 1, 8, 3)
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
    return tag(s, "Baffle")


def face():
    s = ring(18.8, R, LIP_TOP, TOP) + ring(19.85, R, 22, LIP_TOP)
    s -= usb_window()
    s = slotted_cover(s)
    s += ring(10.5, R, 31.8, TOP)
    s += ring(14.2, 15.0, 26.6, 31.8)
    s += b.Rot(Z=INLET) * box(16.9, 0, 26.6, 4.6, 4, 5.2)
    s -= disk(1, 26, 34, AX, AY)
    # Coplanar inlays share the first four 0.2 mm print layers.
    rim = ring(18.6, 19.8, 32.8, TOP)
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
    pcb = top - 0.94
    return [
        tag(box(X, 0, 7.2, 21.14, 17.78, pcb - 7.2), "Sense_stack", "#198569"),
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
        tray(),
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
def snap_detail_b():
    # Radial half-section of one engaged latch, cropped to show the release ramp.
    crop = box(19, 2, 16, 7, 4, 16)
    rot = b.Rot(Z=-SNAPS[0])
    return b.Compound(
        children=[
            tag((rot * shell()) & crop, "Seat", "#398899"),
            tag((rot * face()[0]) & crop, "Spring", "#f1b44e"),
        ]
    )


if __name__ == "__main__":
    assembled_b()
    beauty_b()
    exploded_b()
    assembled_low_b()
    snap_detail_b()
    print_b()
