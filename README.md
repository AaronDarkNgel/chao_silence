# chao_silence

A small desktop app that records voice audio, automatically removes the silences, and saves everything into your video project folder, all in one step.

I built it to speed up my own video editing workflow. Before, every voice take meant: record, save, find the file, drag it onto a script, close the console, and listen to the result. Now it's **press F9, speak, press F9**, and the trimmed audio is already in the right folder.

![App screenshot](docs/screenshot.png)

## Features

- **One-key recording:** start and stop with `F9`, with a live level meter and timer.
- **Automatic silence removal:** long pauses are cut as soon as the recording stops, keeping a small margin so words don't sound clipped.
- **Project-based organization:** pick a project folder once and it's remembered. Each take is saved in two places:
  - `originals/take_001.wav`: the untouched recording
  - `trimmed/take_001_trimmed.wav`: the version with silences removed
- **Instant A/B preview:** play the original or the trimmed version without leaving the app.
- **Adjustable detection:** tune the silence threshold, minimum silence length and margin with sliders, then re-trim without re-recording. Originals are never overwritten.
- **Import existing WAV files:** run the same trimming on audio recorded elsewhere.
- **No quality loss:** audio is saved as 24-bit WAV.

## How the trimming works

The audio is split into 10 ms windows and the loudness (RMS, in dB) of each window is measured. Any stretch below the threshold that lasts longer than the minimum silence length is removed, while a short margin is kept at its edges. Shorter pauses are left alone so the speech keeps its natural rhythm.

| Setting | Default | What it does |
|---|---|---|
| Threshold | -40 dB | Anything quieter than this counts as silence |
| Minimum silence | 400 ms | Shorter pauses are kept |
| Margin | 150 ms | Audio kept around each cut |

If it cuts parts of your voice, lower the threshold (for example to -50 dB). If it leaves too much background noise, raise it (for example to -30 dB).

## Download (Windows)

Windows users can download the latest `.zip` from the [Releases](../../releases) page, extract it and run `chao_silence.exe`. No Python installation required.

> Windows may show a SmartScreen warning because the app is unsigned. Click "More info" → "Run anyway".

## Installation from source

Requires Python 3.9 or newer. Tkinter comes bundled with the standard Python installer on Windows.

```bash
git clone https://github.com/AaronDarkNgel/chao_silence.git
cd chao_silence
pip install sounddevice soundfile numpy
```

## Usage

```bash
python chao_silence.py
```

1. Click **Choose folder** and select your video project folder.
2. Select your microphone.
3. Press **Record** (or `F9`), speak, then press it again to stop.
4. Listen to the original and trimmed versions, adjust the sliders if needed, and click **Re-trim**.

To launch it without a console window on Windows, create a `.bat` file:

```bat
@echo off
start "" pythonw "C:\path\to\chao_silence.py"
```

## Built with

- [sounddevice](https://python-sounddevice.readthedocs.io/): audio recording and playback
- [soundfile](https://python-soundfile.readthedocs.io/): reading and writing WAV files
- [NumPy](https://numpy.org/): loudness analysis and silence detection
- Tkinter: user interface

## Roadmap

- [ ] Waveform view showing where cuts were made
- [ ] Export cut markers for video editors
- [ ] Shortcuts to redo or delete the last take
- [ ] Optional stereo recording

## License

Add a license of your choice (MIT is a common default for small tools like this).
