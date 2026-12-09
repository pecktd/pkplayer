# PK Player

A lightweight, RV-style frame player for Windows: movies and image sequences,
frame-accurate jogging, play range (in/out), loop / ping-pong / once, and a RAM cache.

![PK Player playing an image sequence with a play range set](assets/screenshot.png)

## Features

- **Movies and image sequences.** Pick any frame of a sequence (e.g. `shot.1001.exr`) and
  the whole sequence is loaded; missing frames are reported. Movies: mov, mp4, m4v, avi, mkv,
  webm, mxf, mpg, wmv, flv, gif. Images: exr, png, jpg, tif, bmp, hdr, webp, jp2.
- **Frame-accurate playback** forward and backward at any fps (presets 12-60, or type a
  value), with the actual playback rate shown.
- **Jogging:** drag in the viewer, scrub the timeline, or hold the arrow keys.
- **Play range:** set in / out with `[` and `]`; loop, ping-pong or play once.
- **RAM cache** (1-32 GB) filled in the background, shown on the timeline.
- Zoom, pan, fit / 100%, fullscreen, drag and drop.
- EXR and HDR are shown with a simple 2.2 display gamma.

Press **F1** in the app for all shortcuts.

## Shortcuts

| Action                      | Keys                              |
|-----------------------------|-----------------------------------|
| Play / pause                | Space                             |
| Play forward / back / stop  | L / J / K                         |
| Step 1 frame (hold to jog)  | Right / Left                      |
| Step 10 frames              | Shift + Right / Left              |
| Set in / out                | [ / ]                             |
| Clear play range            | \                                 |
| Go to in / out              | Home / End                        |
| Go to first / last frame    | Ctrl + Home / End                 |
| Zoom / pan                  | Wheel / middle-drag or Alt + drag |
| Fit / 100%                  | F / 1                             |
| Fullscreen                  | F11, \` or double-click           |
| Open                        | Ctrl + O (or drag and drop)       |

## Running from source

Requirements: Windows 10 or later, Python 3.10+.

```bat
pip install -r requirements.txt
pkplayer.bat [file]
```

`pythonw run.pyw [file]` and `python -m pkplayer [file]` also work.

## Building a standalone folder

```bat
pip install pyinstaller pillow
build.bat
```

This produces `dist\pkplayer\pkplayer.exe`. Build from a clean virtual environment with only
`requirements.txt` installed, so unrelated packages are not bundled.

## Feedback and bug reports

PK Player is in beta, so feedback is very welcome.
[Open an issue](https://github.com/pecktd/pkplayer/issues/new) with your PK Player version
(**Help > About**), your Windows version, the file type you opened and the steps to reproduce.

## License

PK Player's source code is released under the MIT License (see `LICENSE`).

The standalone build bundles third-party software under its own licences: Qt / PySide6
(LGPL v3), OpenCV (Apache 2.0, including FFmpeg under the LGPL), NumPy (BSD) and Python (PSF).
See `THIRD_PARTY_NOTICES.txt` and the `licenses` folder.
