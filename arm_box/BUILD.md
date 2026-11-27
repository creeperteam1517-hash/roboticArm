# Arm box: how to build it

A hollow box the arm bolts onto with M4 screws. The Pi 5 and the PCA9685 hide inside.
It lifts the arm **64 mm (2.5 in)**, so the rising platform is no longer too high for the claw.

## 1. Print (Bambu Studio or Cura)

| File | What it is | How to lay it on the bed |
|---|---|---|
| `6_arm_box.stl` | The box (180 x 160 mm, 64 mm tall) | **Flat top on the bed**, open side up (as it opens) |
| `7_board_tray.stl` | Flat tray with posts for the boards | Flat, posts up (as it opens) |

PLA, 0.2 mm layers, 15 to 20% infill, **no supports**. Both fit the P2S bed.

## 2. Boards onto the tray

- **Pi 5** on the 4 posts on the left, with its USB-C power edge facing the **back** edge of the tray.
- **PCA9685** on the 4 posts on the right.
- Use M2.5 screws, about 6 mm long; they cut their own thread in the posts. No M2.5 screws? Double-sided foam tape works too.
- The fuse holder can lie loose in the empty front area.

## 3. Arm onto the box

1. Stand the box the right way up (open side down). The wide gap in one wall is the **back**: cables go out there.
2. Put the arm on top, centred over the middle hole. Feed its servo wires down through the middle hole.
3. Turn the arm until its screw holes sit over the slots.
4. Push an **M4 screw** down through each hole and slot, then put a **washer and nut** on from underneath.
   Screw length: the thickness of the arm's base + about 12 mm.
5. Tighten them firmly, but don't crush the plastic.

## 4. Put it together

1. Plug the wires into the boards on the tray (as they are now: same channels).
2. Slide the tray under the box, with the Pi's USB-C edge at the back gap.
3. Run the power cables out through the back gap.

## Changing it

`make_box.py` makes both files. `BOX_HEIGHT` is how much the arm is lifted. If the arm's holes don't line up with the slots, tell Claude how far apart they are.
