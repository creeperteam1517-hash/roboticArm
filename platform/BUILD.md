# Rising platform: how to build it

An MG996R servo turns a gear. The gear pushes a toothed bar (the rack) straight up and down inside a guide.
The 5-inch platform sits on top of the rack.

- **Lowest:** the platform top is about **3.9 in (98 mm)** above the desk.
- **Highest:** it rises about **1.8 in (45 mm)** more, to about **5.6 in (143 mm)**.

## 1. Print the parts (open each .stl in Cura)

| File | What it is | How to lay it on the bed |
|---|---|---|
| `1_servo_stand.stl` | Base plate with a wall that holds the servo | Flat plate down (as it opens) |
| `2_guide.stl` | Holds the rack upright | Standing up (as it opens) |
| `3_rack.stl` | The toothed bar | Lying flat, teeth pointing up (as it opens) |
| `4_gear.stl` | The gear for the servo | Flat (as it opens) |
| `5_platform_top.stl` | The 5-inch platform | Flat top down, the little square socket pointing up (as it opens) |

Settings: PLA, 0.2 mm layers, 20 to 30% infill, **no supports needed**. The gear and rack are stronger with 4 walls.

## 2. Check your servo fits

The stand is made for a standard MG996R:
- body about 40.7 x 19.7 mm
- mounting holes 49.5 mm apart

If yours is different, tell Claude the sizes, and it will remake the stand.

## 3. Put it together

1. **Servo:** push the servo into the stand's wall **from the back**, so the shaft pokes out of the front and is nearer the **right-hand** end of the hole. Screw its 4 tabs to the wall with the screws that came with the servo.
2. **Gear:** take the **round disc horn** that came with the servo. Glue the gear flat onto it, centred (superglue or epoxy), and let it dry. Then press the horn onto the servo shaft and put the small horn screw through the gear's centre hole.
3. **Rack:** slide the rack into the guide from the top, teeth facing the open front between the two lips. It should slide freely. If it's tight, sand the sides a little.
4. **Line up the guide:** stand the guide on the base plate, on the **left** of the gear, with the guide's open front facing the gear. Slide it until the rack teeth mesh with the gear: snug, but the rack still moves when you turn the gear by hand. Then **glue the guide's foot** to the plate.
5. **Platform:** push the platform's socket onto the top of the rack. Add a drop of glue if it's loose.

## 4. Wire it (with the power OFF)

Plug the servo into **channel 4** on the PCA9685 board. That's the next free one after claw 0, base 1, shoulder 2 and elbow 3.
- Brown or black wire to **GND**.
- Red wire to **V+**.
- Orange or yellow wire to **PWM**.

## 5. Tell Claude when it's built

Claude adds a "platform" joint to Jarvis, and you find its safe up and down limits together, slowly, before it's used for grabbing.

## Changing the design

`make_parts.py` makes all the files. To change a size, change it in the file and run `python3 make_parts.py .` on the Pi, or ask Claude.
