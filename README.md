## Video Clip Generator

This project includes a small CLI tool that generates multiple clips from a video file based on a text file of `start` and `end` times.

Generated clips are saved into a `clips` folder (or a custom output folder you choose).

## Desktop App

This project now runs as a native desktop application (Tkinter), not a browser UI.

### Requirements for Desktop App

- Python 3.8+
- `ffmpeg` installed and available in PATH
- Python packages from `requirements.txt`

Install dependencies:

```bash
python3 -m pip install -r requirements.txt
```

### Run Desktop App

```bash
python3 web_ui.py
```

Desktop controls:

- Feature tabs:
  - Video tab (clip generation)
  - Audio tab (YouTube to audio generation)
- In Video tab:
  - YouTube URL input
  - Ranges text input
  - Output Folder Path input (required)
  - Generate button
  - Status button
- In Audio tab:
  - YouTube URL input
  - Audio format selector (`mp3` or `wav`)
  - Output Folder Path input (required)
  - Generate Audio button
  - Status button

If Output Folder Path is not selected, the app shows a warning and does not start generation.

If the YouTube URL format is invalid, the app shows a warning before generation starts.

For each run, a unique folder is created:

```txt
<output_root>/run_<timestamp>_<id>/
  original_video/
    source.<ext>
  clips/
    clip_001_...
    clip_002_...
```

Audio generation creates:

```txt
<output_root>/audio_run_<timestamp>_<id>/
  original_video/
    source.<ext>
  audio/
    audio_001.mp3 or audio_001.wav
```

Example range text:

```txt
# start,end
00:00:02,00:00:08
00:00:10 00:00:16
25.5,32
```

Outputs are stored under your selected output root.

## Build Executable Binary

Build a standalone binary with PyInstaller:

```bash
chmod +x build_binary.sh
./build_binary.sh
```

Binary output:

```txt
dist/video-clip-splitter
```

Run binary:

```bash
./dist/video-clip-splitter
```

## Install App Icon And Search Launcher (Linux)

After building the binary, install a desktop launcher so you can open it from app search/menu.

```bash
chmod +x install_launcher.sh
./install_launcher.sh
```

This installs:

- binary to `~/.local/bin/video-clip-splitter`
- icon to `~/.local/share/icons/hicolor/scalable/apps/video-clip-splitter.svg`
- desktop launcher to `~/.local/share/applications/video-clip-splitter.desktop`

Then search your app menu for:

```txt
Video Clip Splitter
```

Important portability note:

- You must build once per target OS/architecture (Linux, macOS, Windows each need their own build).
- `ffmpeg` still needs to be installed on the target machine.

## Requirements

- Python 3.8+
- ffmpeg installed and available in your PATH

Check ffmpeg:

```bash
ffmpeg -version
```

## Input Time File Format

Create a text file (for example `ranges.txt`) with one clip range per line.

Supported formats per line:

- `start,end`
- `start end`

You can use times like:

- `HH:MM:SS`
- `HH:MM:SS.mmm`
- seconds as number (example: `12.5`)

Example (`ranges.txt`):

```txt
# start,end
00:00:02,00:00:08
00:00:10 00:00:16
25.5,32
```

## Run

```bash
python3 clip_generator.py --video input.mp4 --ranges ranges.txt
```

By default clips are created in `./clips`.

## Useful Options

Set output folder:

```bash
python3 clip_generator.py --video input.mp4 --ranges ranges.txt --output-dir my_clips
```

Force overwrite existing files:

```bash
python3 clip_generator.py --video input.mp4 --ranges ranges.txt --overwrite
```

Re-encode for more accurate cut points (slower):

```bash
python3 clip_generator.py --video input.mp4 --ranges ranges.txt --reencode
```

Custom clip extension:

```bash
python3 clip_generator.py --video input.mp4 --ranges ranges.txt --ext .mp4
```

## Output

- Clips are named like `clip_001_00-00-02_to_00-00-08.mp4`
- Invalid lines are reported with line numbers
- If `--overwrite` is not set, existing files are skipped

