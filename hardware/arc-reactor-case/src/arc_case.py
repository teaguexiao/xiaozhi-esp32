"""Arc-reactor puck enclosure for the kids AI voice box (XIAO ESP32S3 + Sense + Audio BFF).

Parts: base (floor + wall), lid (top plate, prints face-down), speaker_cap (closes the
speaker's sealed back cavity). Units mm, +Z up, assembled frame: z=0 is the base's bottom.

Plan (top view): the two boards sit side by side along X (BFF x<0, XIAO x>0), USB-C on
the XIAO half facing -Y through the wall; the battery lies under the boards; the speaker
sits under the lid at +Y in its own sealed cavity; the FPC antenna is taped to the inner
wall at +Y behind the speaker; the slide switch sits in a holder on the +X wall.

Check: cad model dfm "$ID" --process printing --technology fdm --material pla
"""
import math

import build123d as bd
from cad import model

# ---- tunable numbers --------------------------------------------------------
OD = model.param("outer_diameter", 60.0, min=56, max=70, unit="mm")
WALL = model.param("wall", 2.0, min=1.6, max=3, unit="mm")
FLOOR = model.param("floor", 2.0, min=1.2, max=3, unit="mm")
LID_T = model.param("lid_thickness", 2.4, min=1.6, max=3.5, unit="mm")
FIT = model.param("lid_fit_clearance", 0.15, min=0.05, max=0.4, unit="mm")

BOARD_X = model.param("board_length", 35.7, unit="mm")       # two boards side by side
BOARD_Y = model.param("board_width", 21.0, unit="mm")        # PCB body, USB excluded
BOARD_H = model.param("board_stack_height", 10.0, unit="mm")
USB_PROTRUDE = model.param("usb_protrusion", 2.1, unit="mm")  # 23.1 - 21.0
USB_Z = model.param("usb_center_above_board_bottom", 2.6, min=1, max=6, unit="mm")
BAT_X = model.param("battery_length", 30.0, unit="mm")
BAT_Y = model.param("battery_width", 20.0, unit="mm")
BAT_T = model.param("battery_thickness", 5.0, unit="mm")
PAD = model.param("insulation_pad", 1.0, min=0.5, max=3, unit="mm")  # foam/kapton over back wires
HEADROOM = model.param("headroom_above_boards", 2.5, min=1, max=5, unit="mm")

SPK_L = model.param("speaker_length", 15.0, unit="mm")
SPK_W = model.param("speaker_width", 10.0, unit="mm")
SPK_T = model.param("speaker_thickness", 3.3, unit="mm")
SPK_Y = model.param("speaker_center_y", 13.5, unit="mm")
BACK_AIR = model.param("speaker_back_air", 5.0, min=2, max=8, unit="mm")

MIC_X = model.param("mic_x", 2.0, unit="mm")     # from the boards' centre line, XIAO side +
MIC_Y = model.param("mic_y", -8.4, unit="mm")
SW_L = model.param("switch_length", 8.5, unit="mm")
SW_D = model.param("switch_depth", 4.0, unit="mm")
SW_H = model.param("switch_height", 4.0, unit="mm")
SW_ANGLE = model.param("switch_angle", 10.0, min=-40, max=40, unit="deg")

# ---- derived layout ---------------------------------------------------------
R_OUT = OD / 2
R_IN = R_OUT - WALL
Z_WALL_TOP = FLOOR + BAT_T + PAD + BOARD_H + HEADROOM          # lid underside
BOARD_Z0 = FLOOR + BAT_T + PAD                                  # board bottom
# boards pushed toward -Y so the USB face is close to the wall
BOARD_Y0 = -math.sqrt((R_IN - 0.8) ** 2 - (BOARD_X / 2) ** 2)   # USB-side PCB edge
BOARD_CY = BOARD_Y0 + BOARD_Y / 2
USB_X = BOARD_X / 4                                             # centre of the XIAO half
USB_FACE_Y = BOARD_Y0 - USB_PROTRUDE

SPK_POCKET_L, SPK_POCKET_W = SPK_L + 0.4, SPK_W + 0.4
SPK_WALL = 1.2
SPK_DEPTH = SPK_T + BACK_AIR


def stadium(length, width):
    """A flat obround on z=0 centred on the origin, long axis X."""
    return bd.SlotOverall(length, width)


def stadium_prism(length, width, height):
    return bd.extrude(bd.Sketch() + stadium(length, width), height)


def base_body():
    shell = bd.Cylinder(R_OUT, Z_WALL_TOP, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    cavity = bd.Pos(0, 0, FLOOR) * bd.Cylinder(R_IN, Z_WALL_TOP, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    body = shell - cavity

    # battery locating ribs on the floor
    rib_h, rib_t, g = 2.0, 1.0, 0.25
    bx, by = BAT_X + 2 * g, BAT_Y + 2 * g
    frame = bd.Box(bx + 2 * rib_t, by + 2 * rib_t, rib_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)) - bd.Box(
        bx, by, rib_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    # leave the long sides open in the middle for the battery leads / fingers
    frame -= bd.Box(bx * 0.5, by + 4, rib_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    body += bd.Pos(0, BOARD_CY, FLOOR) * frame

    # L-shaped corner guides for the board pair, floor to mid board height
    guide_h = BOARD_Z0 + BOARD_H * 0.45 - FLOOR
    arm, t, c = 4.0, 1.2, 0.3
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx = sx * (BOARD_X / 2 + c)
            cy = BOARD_CY + sy * (BOARD_Y / 2 + c)
            leg_x = bd.Pos(cx - sx * arm / 2 + sx * t / 2 * 0, cy + sy * t / 2, FLOOR) * bd.Box(
                arm, t, guide_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            leg_y = bd.Pos(cx + sx * t / 2, cy - sy * arm / 2 + sy * t, FLOOR) * bd.Box(
                t, arm, guide_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            body += leg_x + leg_y
    body = body & bd.Cylinder(R_OUT, Z_WALL_TOP, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    # keep the USB corner guide clear of the USB receptacle
    body -= bd.Pos(USB_X, BOARD_Y0, BOARD_Z0) * bd.Box(12, 6, BOARD_H, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

    # USB-C opening: plug overmold (12 x 6.5) passes through the wall to the receptacle
    usb_zc = BOARD_Z0 + USB_Z
    body -= bd.Pos(USB_X, -R_OUT, usb_zc) * bd.Box(12.6, 2 * (R_OUT - (-USB_FACE_Y)) + 0.6, 7.2)

    # slide-switch holder on the wall, cavity open at the top for dropping the switch in
    rot = bd.Rot(0, 0, SW_ANGLE)
    sw_zc = FLOOR + 1.0 + SW_H / 2 + 2.0
    block_r0 = R_IN - SW_D - 1.6
    holder = bd.Pos((block_r0 + R_IN + 0.5) / 2, 0, FLOOR) * bd.Box(
        R_IN + 0.5 - block_r0, SW_L + 2 * 1.4, sw_zc + SW_H / 2 + 1.5 - FLOOR,
        align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    pocket = bd.Pos(R_IN - SW_D / 2 - 0.1, 0, sw_zc - SW_H / 2 - 0.1) * bd.Box(
        SW_D + 0.4, SW_L + 0.3, Z_WALL_TOP, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    slot = bd.Pos(R_IN + WALL / 2, 0, sw_zc) * bd.Box(WALL * 4, 4.6, 2.4)
    # open back: the switch pins and its wires come out here; two 1 mm end lips keep it in
    back_window = bd.Pos(block_r0 - 1.0, 0, sw_zc - SW_H / 2 - 0.1) * bd.Box(
        2 * (R_IN - SW_D - 0.3 - block_r0) + 2.0, SW_L - 2.0, Z_WALL_TOP,
        align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    body += rot * holder
    body -= rot * pocket
    body -= rot * back_window
    body -= rot * slot
    body = body & bd.Cylinder(R_OUT, Z_WALL_TOP, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

    body.label = "base"
    body.color = "#b8323a"
    return body


def lid_body():
    plate = bd.Pos(0, 0, Z_WALL_TOP) * bd.Cylinder(R_OUT, LID_T, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    lip_h = 2.5
    lip = bd.Pos(0, 0, Z_WALL_TOP - lip_h) * (
        bd.Cylinder(R_IN - FIT, lip_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        - bd.Cylinder(R_IN - FIT - 1.4, lip_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)))
    # notch the lip where the switch holder rises close to the wall top
    lid = plate + lip
    lid -= bd.Rot(0, 0, SW_ANGLE) * bd.Pos(R_IN - 3, 0, Z_WALL_TOP - lip_h) * bd.Box(
        8, SW_L + 4, lip_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

    # speaker pocket + sealed back cavity hanging from the lid
    outer = stadium_prism(SPK_POCKET_L + 2 * SPK_WALL, SPK_POCKET_W + 2 * SPK_WALL, SPK_DEPTH)
    inner = stadium_prism(SPK_POCKET_L, SPK_POCKET_W, SPK_DEPTH)
    pocket = outer - inner
    wire_notch = bd.Pos(SPK_POCKET_L / 2 + SPK_WALL / 2, 0, 0) * bd.Box(SPK_WALL * 3, 2.2, 2.0, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    pocket -= wire_notch
    lid += bd.Pos(0, SPK_Y, Z_WALL_TOP - SPK_DEPTH) * pocket

    # mic gasket ring: holds a foam ring between the lid and the Sense board's mic
    mic_boss_h = HEADROOM - 0.6
    boss = bd.Cylinder(2.8, mic_boss_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MAX)) - bd.Cylinder(
        1.6, mic_boss_h, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MAX))
    lid += bd.Pos(MIC_X, MIC_Y, Z_WALL_TOP) * boss

    z_top = Z_WALL_TOP + LID_T
    groove_d = 0.8

    def ring_groove(r, w):
        return bd.Pos(0, 0, z_top - groove_d) * (
            bd.Cylinder(r + w / 2, groove_d, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
            - bd.Cylinder(r - w / 2, groove_d, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)))

    # arc-reactor face, engraved so the face prints flat on the bed
    lid -= ring_groove(R_OUT - 3.0, 1.2)
    lid -= ring_groove(23.0, 1.0)
    lid -= ring_groove(10.8, 1.2)
    for k in range(1, 10):  # k=0 (90 deg) is left clear for the speaker grille
        ang = 90 + 36 * k
        coil = bd.Pos((12.6 + 21.5) / 2, 0, z_top - groove_d) * bd.Box(
            21.5 - 12.6, 3.4, groove_d, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        lid -= bd.Rot(0, 0, ang) * coil
    # centre triangle outline (Mark VI style)
    tri_r, tri_w = 7.0, 1.2
    pts_o = [(tri_r * math.cos(math.radians(90 + 120 * i)), tri_r * math.sin(math.radians(90 + 120 * i))) for i in range(3)]
    ri = tri_r - 2 * tri_w
    pts_i = [(ri * math.cos(math.radians(90 + 120 * i)), ri * math.sin(math.radians(90 + 120 * i))) for i in range(3)]
    tri = bd.extrude(bd.Sketch() + bd.Polygon(*pts_o) - bd.Polygon(*pts_i), groove_d)
    lid -= bd.Pos(0, 0, z_top - groove_d) * tri

    # speaker grille: hex pattern of 1.4 mm holes inside the speaker's face
    pitch = 2.4
    for row in range(-3, 4):
        for col in range(-4, 5):
            x = col * pitch + (row % 2) * pitch / 2
            y = row * pitch * math.sqrt(3) / 2
            if (x / ((SPK_L - 2.5) / 2)) ** 2 + (y / ((SPK_W - 2.5) / 2)) ** 2 <= 1.0:
                lid -= bd.Pos(x, SPK_Y + y, Z_WALL_TOP - 0.5) * bd.Cylinder(0.7, LID_T + 1, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    # mic port
    lid -= bd.Pos(MIC_X, MIC_Y, Z_WALL_TOP - 0.5) * bd.Cylinder(0.65, LID_T + 1, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))

    lid.label = "lid"
    lid.color = "#d9a441"
    return lid


def speaker_cap_body():
    plug_h, flange_t, g = 1.6, 1.0, 0.12
    plug = stadium_prism(SPK_POCKET_L - 2 * g, SPK_POCKET_W - 2 * g, plug_h)
    flange = bd.Pos(0, 0, -flange_t) * stadium_prism(SPK_POCKET_L + 2 * SPK_WALL, SPK_POCKET_W + 2 * SPK_WALL, flange_t)
    cap = plug + flange
    cap -= bd.Pos(SPK_POCKET_L / 2, 0, 0) * bd.Box(3.0, 2.2, 2 * plug_h)  # wire pass, seal with glue
    cap = bd.Pos(0, SPK_Y, Z_WALL_TOP - SPK_DEPTH) * cap
    cap.label = "speaker_cap"
    cap.color = "#444444"
    return cap


@model
def base():
    return base_body()


@model
def lid():
    return lid_body()


@model
def speaker_cap():
    return speaker_cap_body()


@model
def lid_print():
    """The lid turned face-down, as it prints."""
    p = bd.Rot(180, 0, 0) * lid_body()
    p = bd.Pos(0, 0, Z_WALL_TOP + LID_T) * p
    p.label = "lid_print"
    p.color = "#d9a441"
    return p


@model
def speaker_cap_print():
    p = bd.Pos(0, -SPK_Y, -(Z_WALL_TOP - SPK_DEPTH) + 1.0) * speaker_cap_body()
    p.label = "speaker_cap_print"
    return p


@model
def assembly():
    """Case plus stand-in blocks for the electronics, for clearance checks."""
    def block(sx, sy, sz, label, color):
        b = bd.Box(sx, sy, sz, align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
        b.label, b.color = label, color
        return b

    boards = bd.Pos(0, BOARD_CY, BOARD_Z0) * block(BOARD_X, BOARD_Y, BOARD_H, "boards_dummy", "#1d1d1d")
    usb = bd.Pos(USB_X, BOARD_Y0 - USB_PROTRUDE / 2, BOARD_Z0 + USB_Z - 1.6) * block(8.9, USB_PROTRUDE, 3.2, "usb_dummy", "#999999")
    battery = bd.Pos(0, BOARD_CY, FLOOR) * block(BAT_X, BAT_Y, BAT_T, "battery_dummy", "#c0c0c0")
    speaker = bd.Pos(0, SPK_Y, Z_WALL_TOP - SPK_T) * stadium_prism(SPK_L, SPK_W, SPK_T)
    speaker.label, speaker.color = "speaker_dummy", "#222222"
    sw_zc = FLOOR + 1.0 + SW_H / 2 + 2.0
    switch = bd.Rot(0, 0, SW_ANGLE) * bd.Pos(R_IN - SW_D / 2 - 0.1, 0, sw_zc - SW_H / 2) * block(SW_D, SW_L, SW_H, "switch_dummy", "#3355aa")
    return bd.Compound(children=[base_body(), lid_body(), speaker_cap_body(), boards, usb, battery, speaker, switch], label="arc_case")


if __name__ == "__main__":
    base()
    lid()
    speaker_cap()
    lid_print()
    speaker_cap_print()
    assembly()
