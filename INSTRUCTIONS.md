# Using a Tilta Nucleus Nano II wheel as a game controller

This makes the Nucleus Nano II hand wheel show up in Windows as an Xbox 360
controller, so software that reads game controllers can read the wheel.

| On the wheel | On the controller |
|---|---|
| Focus wheel | Left stick, left-right |
| Zoom rocker | Right stick, left-right |
| REC button | A button (a short tap per press) |

The program only listens to the wheel. It never sends anything to it, so it
cannot change the wheel's settings, calibration or firmware.

## What you need

- A Windows 10 or 11 PC with Bluetooth.
- A Tilta Nucleus Nano II hand wheel (the wheel, not the motor).
- Permission to install software on the PC. Setup installs a driver.
- About 10 minutes.

So far this has been tested on one Windows 11 PC with one wheel.

## Setup (once)

### 1. Install Python

If you don't already have it: download Python 3 from
https://www.python.org/downloads/ and run the installer with its default
options. Version 3.11 or newer is needed.

### 2. Get the files

Download this project as a ZIP and unzip it somewhere you'll find it again,
for example `Documents\nano2-controller`. (On GitHub: the green **Code**
button, then **Download ZIP**.)

### 3. Pair the wheel with Windows

Turn the wheel on, then **turn on Bluetooth in the wheel's menu**. The wheel
switches its Bluetooth off every time it is powered off, so this has to be
done each time you turn it on.

In Windows, open **Settings > Bluetooth & devices > Add device > Bluetooth**
and choose **NUCLEUS Nano II**. When asked for a PIN, enter **123456**. It
may show as "not connected" afterwards; that's normal.

### 4. Run setup

Double-click **`setup.bat`** in the unzipped folder.

Partway through, a **ViGEmBus** installer window opens. Click through it and
accept. This is the driver that creates the virtual Xbox controller. Windows
may ask for permission to make changes; choose Yes.

When it says "Setup finished", you're done.

## Every time you use it

1. Turn the wheel on.
2. **Turn on Bluetooth in the wheel's menu.** It is off again after every
   power cycle, so do this every time.
3. Double-click **`run.bat`**.
4. Wait for "connected". You'll see a live readout like this:

       FOCUS 4821  [##########..........]   ZOOM  818  [##..................]   REC off

   Turn the wheel and the FOCUS number should run from 0 to 9999.
5. Leave that window open while you work. Closing it removes the controller.

If the wheel is switched off or goes out of range, the program keeps trying
and reconnects by itself.

### Check that Windows sees it

Press **Win+R**, type `joy.cpl`, press Enter. You should see an Xbox 360
controller. Select it, click **Properties**, and turn the wheel: the left
stick marker moves side to side.

## Important if you also use a real controller

Your software will now see two controllers: the wheel appears as an
**Xbox 360** controller. A real modern Xbox pad usually appears as
**Xbox One**, but check which is which in your software.

The wheel's stick is **not centred at rest**. With the focus wheel at one end
stop, the controller reports the left stick pushed fully to one side, and it
stays there. If your other controller drives something that moves (a robot,
a motion-control rig, a gimbal), make sure that software is listening only to
the real controller before you enable motion. Test with motion disabled
first.

## Things to know

- **The wheel reports positions, not speed.** Mid-travel is stick centre.
- **The zoom rocker doesn't spring back.** Holding it ramps the zoom position
  up or down; letting go leaves it where it is.
- **Stick deadzones.** Many programs ignore small movements near stick centre,
  which can make the wheel feel unresponsive around mid-travel.
- **The function button and TF/DF switch do nothing here.** The wheel doesn't
  send them over Bluetooth.
- **Xbox controllers have no "wheel" input**, so the mapping above is a choice.
  To change it, see below.

## Changing the mapping

Open **`config.toml`** in Notepad, edit, save, and restart `run.bat`. You can
move the wheel or rocker to another stick or a trigger, reverse a direction
(`invert = true`), and choose which button REC presses. The file explains the
options.

If two wheels are in range, set `address` in that file to pin one. The
address is printed in the `run.bat` window when it connects.

## Troubleshooting

**"looking for the wheel... not found"**
- Is Bluetooth turned on in the wheel's menu? It turns off whenever the wheel
  is powered off, so this is the most common cause.
- Is the wheel on, and close to the PC?
- Is something else connected to the wheel over Bluetooth? Disconnect it.
- Turn the PC's Bluetooth off and on.
- In Windows Bluetooth settings, remove NUCLEUS Nano II, pair it again (PIN
  **123456**), and restart `run.bat`.

**It connects, but FOCUS and ZOOM stay at `----` or never change**
- Wait about 15 seconds; the wheel repeats its values every several seconds.
- Check the wheel's own menu. On the test unit, one session reported only the
  REC button and a later one reported everything; the wheel setting that made
  the difference was not identified. Bluetooth mode and motor pairing are the
  first places to look.

**"Could not start the virtual gamepad"**
- Run `setup.bat` again and accept the ViGEmBus installer when it appears.
- Restart the PC once after installing the driver.

**The numbers move in the window but my software doesn't react**
- Check `joy.cpl` as described above. If the controller moves there, the
  problem is in your software's controller settings, not here.

**To see the wheel's values without creating a controller**
- Open a terminal in the folder and run `run.bat --dry-run`.

## About the driver

The virtual controller uses ViGEmBus. Its author retired the project in
November 2023, so it gets no further updates, but it still installs and works
on Windows 10 and 11. Setup installs the copy bundled with the `vgamepad`
Python package.

## Removing it

- Delete the folder.
- To remove the driver: **Settings > Apps > Installed apps**, find
  **ViGEm Bus Driver**, and uninstall.
