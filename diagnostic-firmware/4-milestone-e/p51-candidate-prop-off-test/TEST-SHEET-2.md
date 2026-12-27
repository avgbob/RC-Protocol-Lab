# P-51 candidate firmware: second test, propeller off

**The propeller stays off the whole time.** This is still a test build. Please don't fly with it.

This test uses a **new file, so the module has to be flashed once.** It is a complete firmware with the usual aircraft protocols. Its P-51 part is the same as in the first test. In an emulator both files sent exactly the same signals to a P-51, but the new file has not run on a real module yet. That is why step 1 repeats a little of the first test.

It takes about 50 minutes with a full battery, plus flashing. You can stop after any step and still send your notes. One person can do it alone.

## Safety

- **Pull the throttle all the way down every time before you switch the radio on.** With the throttle up, the motor starts by itself after a radio restart.
- Hold the plane or put it where it can't fall. Keep its battery plug within reach. **If something runs when it shouldn't, unplug the plane's battery.**
- Keep other planes of this kind, and the F-35, switched off.

## Before: flash and set up

1. **Keep the way back.** Have your backup, or the file from the first test ([`P51_CANDIDATE_PROP_OFF_TEST.bin`](P51_CANDIDATE_PROP_OFF_TEST.bin)), at hand.
2. **Download [`P51_CANDIDATE_FULL.bin`](P51_CANDIDATE_FULL.bin)** with the button "Download raw file". It has 118,136 bytes. SHA-256:
   `7d01d6044306c3ef8df7cc4ebff2e845078a8387b37314cffafac20ea63da1c7`
   To see it on Windows, open PowerShell in the file's folder and type `Get-FileHash` followed by the file's name. If it differs, don't flash it.
3. **Flash it like the last one.** Plane unplugged, no USB cable on the module. Copy the file to the FIRMWARE folder on the SD card, hold ENTER on it and choose Flash External Multi. Wait until the radio says that it is done. It takes longer than last time, because the file is bigger.
4. **Use the same model as last time:** SGF22 (97), type P51 (6), receiver number 19, first four channels aileron, elevator, throttle, rudder.
5. **Check the throttle** in the channel monitor. Channel 3 must read -100 with the stick all the way down.

## How to connect

Throttle down, radio on, plug the plane in, wait for the steady light. Then **blip the throttle: up a little, then all the way down again.** You don't need the Bind button for this.

**After a battery change with the radio left on, the plane doesn't come back by itself. That is normal for this plane.** Press Bind, or switch the radio off and on with the throttle down. Then blip again.

## The steps

### 1. Is the new file as good as the first one?

- **Do:** connect, blip, move the sticks. Then unplug the plane and switch the radio off. Put the throttle half up, switch the radio on and skip its throttle warning. Hold the plane and plug it in.
- **Watch:** once the light is steady, the motor must stay off for 10 seconds. Then pull the throttle all the way down and raise it a little. Now the motor should turn. Throttle down again.
- **Write down:** Did it connect, and after how many seconds? Did the controls work? Did the motor stay off with the stick half up?

While the plane is plugged in, don't switch the radio off and on with the stick up. If it doesn't connect, or the motor doesn't stay off, stop here and send your notes.

### 2. Do the controls move the right way?

- **Do:** connect. Move one stick at a time, all the way to each side and back.
- **Watch, from behind the plane:**

| Stick | What should happen |
| --- | --- |
| Elevator stick pulled towards you | the elevator goes up |
| Rudder stick to the right | the rudder goes to the right |
| Aileron stick to the right | the right aileron goes up, the left one down (if your plane has moving ailerons) |
| Throttle up slowly | the motor runs faster, evenly |

- **Write down:** right or wrong way for each one, and whether everything returns to the middle.

### 3. The flight modes

- **Do:** put channel 5 on a three-position switch and channel 6 on a two-position switch, if they aren't yet. With the plane connected and the throttle down, try each position. Tilt the plane by hand in each one.
- **Write down for each position:** what the light does, whether the controls move against the tilt by themselves, and whether they move more or less than before. If nothing changes, write that.

### 4. Radio off for 30 seconds

- **Do:** connect, and check that the controls work. **Throttle all the way down.** Switch the radio off, wait 30 seconds, switch it on again. Don't touch the plane.
- **Write down:** seconds until the light was steady again. Did the controls work at once, or only after a blip? Did the motor stay off?

### 5. Dropout with the radio left on, and range

Do this outside in an open place, or in a long hallway. The radio stays in one place and **stays switched on**. You carry the plane away from it.

1. Connect. Put the radio down at about waist height. Turn on **Range** on the model page of the external module, if it is there. It lowers the power, so the distances get shorter.
2. Raise the throttle until the motor turns slowly, and leave the stick there. Carry the plane away slowly, with your fingers clear of the motor shaft.
3. When the motor stops, stop walking. **Keep holding the plane firmly: the motor can start again by itself.**
4. Walk back slowly without touching the radio, and count your steps.

- **Write down:** how many steps from the radio the motor stopped, and **whether it came back by itself on the way back, and at how many steps.**

If the motor never stops, turn round after 100 steps and write that down. If it doesn't come back even next to the radio, pull the throttle down, blip, and write down whether that helped.

Then pull the throttle down, switch Range off, and repeat it once at normal power if you have the space.

### 6. A long run

- **Do:** charge the battery and connect. Let the motor turn slowly and move the sticks now and then, for 20 minutes or until the battery is weak. Stop earlier if the motor, the battery or the plane gets hot.
- **Watch:** the light and the motor. Any blink or stop counts as a dropout.
- **Write down:** how many dropouts and when, how long it ran, and what the plane did when the battery got weak.

Afterwards: throttle down, unplug the plane, radio off.

## What to send back

| Step | Result |
| --- | --- |
| 1 | connected after: / controls: / motor stayed off: |
| 2 | elevator: / rudder: / aileron: / throttle: |
| 3 | channel 5 down, middle, up: / channel 6 off, on: |
| 4 | light steady after: / controls at once or after a blip: / motor stayed off: |
| 5, Range on | motor stopped at: steps / came back by itself: yes or no, at: steps |
| 5, normal power | motor stopped at: steps / came back by itself: yes or no, at: steps |
| 6 | dropouts: / ran for: minutes / weak battery: |

A "no" is as useful as a "yes".
