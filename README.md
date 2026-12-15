<p align="center"><img src="assets/glissando.svg" width="128" alt="Glissando logo"></p>

# Glissando

Touchpad gestures and settings for KDE Plasma, in one window. Swipe for volume, slide along an edge
for brightness, tap four fingers to pause the music, or give each app its own gestures.

A *glissando* is a glide from one note to the next.

![Choosing what a three finger swipe does](docs/gestures.png)

## What it does

- **Swipe, pinch, rotate, tap and hold** with two to five fingers.
- **Edge sliders**: slide one finger along the left, right or top edge. The pointer stays where it is.
- **Actions**: volume, brightness, media, windows, desktops, screenshots, key presses, apps, commands, and
  every shortcut KDE knows, even those without a key.
- **Repeats by distance**: the further you swipe, the louder it gets. Go back and it gets quieter again.
- **App profiles**: for example, back and forward in the browser only.
- **All touchpad settings** KWin offers: pointer, tapping, scrolling and clicking.
- **Live view** of the fingers on your touchpad and the gestures they make.
- **Warnings** when KDE already uses a gesture.

## Install

You need KDE Plasma 6 on Wayland.

**Fedora**
```bash
sudo dnf copr enable oabdallat/glissando
sudo dnf install glissando
```

**Kubuntu 26.04**: download the `.deb` from the
[latest release](https://github.com/oabdallat/glissando/releases/latest), then
`sudo apt install ./glissando_*_all.deb`.

**Other distributions**: install Python 3.11+, PySide6, PyGObject, PyYAML, Kirigami, Kirigami Addons, libinput,
WirePlumber and kde-cli-tools from your package manager, then:
```bash
make install PREFIX=~/.local
sudo make install-udev
```

Open Glissando and press **Turn on now and at login**. If you used Fusuma before, Glissando offers to take over
its gestures and switch it off.

## Gestures KDE already uses

KWin has some gestures built in and no setting to turn them off. If you give one of them an action, both happen.
Glissando shows a warning in that case.

| Gesture | KDE does this |
|---|---|
| 3 or 4 fingers left, right | Switches virtual desktops, if you have more than one |
| 3 fingers up, down | Moves between rows of desktops, if you have more than one row |
| 4 fingers up, down | Opens the Overview or the desktop grid |
| 3 finger pinch | Zooms the screen |

## Privacy and safety

- Only touchpads are ever opened. The package adds a udev rule for them, so you don't have to join the `input`
  group, which would let every program you run read your keyboard.
- Nothing is sent anywhere. Glissando has no network code.
- On the lock screen only sound, media and brightness gestures work.
- Key presses go through the desktop portal, so KDE asks you first. You can take the permission back in System Settings.
- Importing someone else's settings shows any commands they contain before anything is changed.

## Command line

```
glissando                 open the window
glissando status          show what is set up
glissando pause | resume
glissando monitor         print gestures as they happen
glissando doctor          check that everything works
glissando import-fusuma   take over Fusuma's gestures and switch it off
```

Settings are in `~/.config/glissando/config.json`. Changes to the file apply at once.

## If something does not work

Run `glissando doctor` first. The log is in `journalctl --user -u glissando`. Pinches need some room, and small
touchpads may report only two or three fingers: the live view shows how many yours can see.

## Develop

```bash
python3 -m glissando daemon     # the service, in one terminal
python3 -m glissando            # the window, in another
make test
```

In VS Code, press F5 and pick **Window + gesture service**, or one of the test configurations. They use
`/usr/bin/python3`, because PySide6 and PyGObject come from your distribution. Stop an installed copy first with
`systemctl --user stop glissando`.

The device tests create a virtual touchpad with uinput and send real swipes through the kernel and libinput. They need
write access to `/dev/uinput` and are skipped without it. Stop other gesture tools first, because they see the virtual
touchpad too. `GLISSANDO_SHOTS=/some/folder make test` saves pictures of every screen.

| Part | File |
|---|---|
| Gesture recognition, pure logic | `glissando/recognizer.py` |
| libinput and raw finger positions | `glissando/libinput.py`, `glissando/evdev.py` |
| Actions | `glissando/actions.py`, `glissando/keyboard.py` |
| Background service | `glissando/daemon.py` |
| KWin's touchpad settings | `glissando/kwin.py` |
| Interface | `glissando/ui/` |

Packaging and releases: [packaging/README.md](packaging/README.md). The logo is drawn by `assets/make_logo.py`.
Colours: coral `#FF6A4D`, ink `#1B2033`, cream `#FFF3EA`.

## License

MIT, see [LICENSE](LICENSE). This covers the code and the artwork. Not affiliated with KDE.
