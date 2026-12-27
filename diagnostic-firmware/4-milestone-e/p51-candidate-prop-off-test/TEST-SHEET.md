# P-51 candidate firmware: test with the propeller off

About ten minutes, plus flashing. **Take the propeller off before you start, and leave it off.** This is candidate firmware, meant to become the one for flying. It has run on one real plane so far, on the bench only. There, the motor started by itself when the radio was switched off and on with the throttle up. Please don't fly with it.

It shows three things: whether the plane connects by itself without the Bind button, what happens when only the radio restarts, and whether the motor stops when the signal does.

You need the radio, the module, the plane with a full battery, and something to write on. A computer is only needed to copy the files to the radio's SD card. The test program isn't used.

## Safety

- Hold the plane down in every step and keep its battery plug within reach.
- **Pull the throttle all the way down before you switch the radio on.** The only exception is step 6.
- **If the motor starts when it shouldn't, unplug the plane's battery.** Stop there and write down what you did last.
- Keep other planes of this kind, and the F-35, switched off. This firmware connects to any that is waiting nearby.

## Before: flash and set up

1. **Keep the way back.** Have `P51_E3.bin` from the first test at hand (the same file is [`P51_E3_AETR.bin`](../e3-channel-orders/P51_E3_AETR.bin)). If you saved a backup of your module's own firmware, keep that too.
2. **Download the new file:** [`P51_CANDIDATE_PROP_OFF_TEST.bin`](P51_CANDIDATE_PROP_OFF_TEST.bin), with the button "Download raw file". SHA-256:
   `5ed9d49e653f8da7e14f0fa5cb3fcb84d30b799d89e764a5d76bde019331fd69`
   To see it on Windows, open PowerShell in the file's folder and type `Get-FileHash` followed by the file's name. If it differs, don't flash it.
3. **Flash it like the first one.** Plane unplugged, no USB cable on the module. Copy the file to the FIRMWARE folder on the SD card, hold ENTER on it and choose Flash External Multi. Wait until the radio says that it is done.
4. **Copy your test model and change two settings:**

| Setting | Value |
| --- | --- |
| Protocol | SGF22 (97) |
| Subtype | **P51. If the radio only shows numbers: 6** |
| Receiver No. | **19** |
| Bind on channel | off |
| First four channels | aileron, elevator, throttle, rudder |

5. **Check the throttle.** Open the channel monitor. Channel 3 must be the throttle and read -100 with the stick all the way down. If it doesn't, fix that first, or the motor could start when you don't expect it.

**Never press Bind in this test.** The firmware connects by itself.

## In every step

After the plane's light turns steady, **blip the throttle: up a little, then all the way down again.** Then move the other sticks and watch the tail. Without the blip the plane probably ignores the controls. A short run of the motor during the blip is fine.

## The steps

### 1. Does it connect by itself?
- **Do:** throttle down, radio on, then plug the plane in. When the light is steady, blip the throttle and move the sticks.
- **Watch:** the light, then the tail.
- **Write down:** seconds until the light was steady. Did the controls work? Did they work before the blip, or only after it?

If it doesn't connect within 30 seconds, unplug the plane and try once more. If it still doesn't, stop here and send your notes.

### 2. And again after a restart of both?
- **Do:** unplug the plane, radio off. Throttle down, radio on, plug the plane in, blip, move the sticks.
- **Write down:** the same as in step 1.

### 3. Does a new ID work?
- **Do:** unplug the plane and set the receiver number to **63**. Radio off, throttle down, radio on, plug the plane in, blip, move the sticks.
- **Write down:** the same as in step 1.

Then unplug the plane and set the receiver number back to **19**. If step 3 failed, go on anyway.

### 4. Only the radio restarts
- **Do:** connect as in step 1, with the controls working. **Throttle all the way down.** Switch the radio off and straight on again. Don't touch the plane or its battery.
- **Watch:** the light, the tail and the motor. Move the tail stick right away. If nothing moves after 10 seconds, blip the throttle and try again.
- **Write down:** Did the light blink? After how many seconds did the controls come back? Did they need the blip? Did the motor do anything?

If nothing comes back within 30 seconds, write that down and unplug the plane.

### 5. Does the motor stop when the signal does?
- **Do:** connect as in step 1. Hold the plane firmly, with its battery plug in reach. Raise the throttle until the motor turns slowly, then switch the radio off.
- **Watch:** the motor.
- **Write down:** Did it stop? After how many seconds? At once, or slowly?

**If it still turns after 5 seconds, unplug the plane's battery.** Unplug the battery in any case, and pull the throttle down before the radio goes on again.

### 6. Does the motor stay off with the throttle up?
- **Do, in this order:** plane unplugged, radio off. Put the throttle stick half up. Radio on, and skip its throttle warning. Hold the plane and plug it in.
- **Watch:** once the light is steady, the motor must stay off for 10 seconds.
- **Then:** pull the throttle all the way down, then raise it a little. Now the motor should turn. Throttle down again.
- **Write down:** Did the motor stay off? Did it follow the stick after it was down once?

**Don't switch the radio off and on in this step while the plane is plugged in.** With the stick up, the motor starts. To repeat the step, unplug the plane first.

## Afterwards

Unplug the plane, radio off. Flash `P51_E3.bin` or your own backup the same way. The subtype P51 doesn't exist there, so go back to your old model.

## What to send back

| Step | Connected after (s) | Controls work? | Before or after the blip? | Motor, light, anything odd |
| --- | --- | --- | --- | --- |
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | controls back after: | | | |
| 5 | motor stopped after: | | | |
| 6 | | | | motor stayed off: |

A "no" is as useful as a "yes". A short phone video of steps 4 and 5 would help too.
