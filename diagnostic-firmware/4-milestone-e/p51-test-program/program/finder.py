"""Finds the module among the serial ports and says in plain words why it can't be used."""
import engine as E
import p51ctl_link as L

MODULE = (0x1EAF, 0x0004)               # the module's own USB port
LOADER = (0x1EAF, 0x0003)               # the same module waiting for new firmware: never opened
SKIP = {LOADER, (0x0483, 0xDF11)}

WORDS = {   # code: (title, text)
    "cable": ("The module isn't connected", "Connect the USB cable to the module at the back of the radio (not to the radio's own USB socket) and to this computer. Some cables only charge; if nothing happens, try another cable."),
    "busy": ("Another program is using the module", "Close RC Protocol Lab completely, not only its page in the browser. Also close Flash Multi and any serial monitor. If this message stays, unplug the module's USB cable, wait five seconds and plug it in again."),
    "loader": ("The module is waiting for new firmware", "Unplug its USB cable, switch the radio off and on again, then plug the cable back in."),
    "silent": ("The module doesn't answer", "Is the radio on, and is the test model selected? The module gets its power and its orders from the radio. If you have just switched it on, wait half a minute."),
    "protocol": ("The radio is set to another protocol", "In the model's settings choose: External module MULTI, protocol SGF22, subtype F35."),
    "option": ("One setting is missing", "In the model's settings, under the external module, set the option value to 2."),
    "receiver": ("The receiver number is wrong", "In the model's settings, under the external module, set the receiver number to 5. Don't press Bind."),
    "autobind": ("Autobind is on", "In the model's settings, under the external module, switch \"Bind on channel\" (autobind) off."),
    "binding": ("The radio is binding", "Leave the Bind screen on the radio and wait a moment."),
    "firmware": ("The module has other firmware", "This program only works with the firmware P51_E3 or P51_T3 (they call themselves p51r2e3 and p51r2t3). Put one of them on the module, then try again."),
    "refused": ("The module isn't ready", "Switch the radio off and on again, and wait half a minute."),
}


def ports():
    """[(name, (vid, pid))] of this computer. Nothing is opened."""
    from serial.tools import list_ports
    return [(p.device, (p.vid, p.pid)) for p in list_ports.comports() if p.vid is not None]


def connect(journal=None, ports=ports, serial_factory=None, timeout=1.0):
    """An open Link on the first port where the test firmware answers, or Trouble. The module's own USB port is asked first, and if there is one,
    no other device is touched."""
    found = ports()
    mine = [n for n, v in found if v == MODULE]
    ask = mine or [n for n, v in found if v not in SKIP]
    if not ask:
        raise E.Trouble("loader" if any(v == LOADER for _, v in found) else "cable")
    worst = "cable"
    for name in ask:
        try:
            t = L.SerialTransport(name, serial_factory=serial_factory)
        except L.PortError as e:
            worst = "busy" if e.code == "PORT_BUSY" else worst
            continue
        link = L.Link(t, journal=journal, expect_fw=None, journal_log_lines=True, timeout=timeout)
        try:
            link.open(hello_attempts=2)
            if link.fw not in E.FIRMWARE:
                raise E.Trouble("firmware")
            return link
        except (L.UnknownFirmware, L.FirmwareSuperseded, L.FirmwareChanged, E.Trouble):
            worst = "firmware"
        except (OSError, L.ProtocolError):
            if worst not in ("firmware", "busy"):
                worst = "silent"
        link.close()
    raise E.Trouble(worst if mine or worst != "silent" else "cable")
