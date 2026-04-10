#!/usr/bin/env python3
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Optional
from urllib.parse import urlparse
from uuid import uuid4

import yt_dlp

from clip_generator import build_ffmpeg_command, parse_time_to_seconds, sanitize_time_for_name


BASE_OUTPUT_DIR = Path("ui_outputs")
AUDIO_FORMATS = ("mp3", "wav")


def is_valid_youtube_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False

    if parsed.scheme not in {"http", "https"}:
        return False

    hostname = (parsed.netloc or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]

    if hostname == "youtu.be":
        return bool(parsed.path and parsed.path != "/")

    if hostname == "youtube.com" or hostname.endswith(".youtube.com"):
        return True

    return False


def download_youtube_video(url: str, download_dir: Path) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)
    output_template = download_dir / "source.%(ext)s"

    ydl_opts = {
        "noplaylist": True,
        "format": "bv*+ba/b/best",
        "outtmpl": str(output_template),
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            requested_downloads = info.get("requested_downloads") or []
            if requested_downloads and requested_downloads[0].get("filepath"):
                downloaded_path = Path(requested_downloads[0]["filepath"])
                if downloaded_path.exists():
                    return downloaded_path
            prepared = Path(ydl.prepare_filename(info))
            if prepared.exists():
                return prepared
    except Exception as exc:
        raise RuntimeError(f"YouTube download failed: {exc}") from exc

    videos = sorted(download_dir.glob("source.*"), key=lambda item: item.stat().st_mtime, reverse=True)
    if not videos:
        raise RuntimeError("Download reported success but no video file was created.")
    return videos[0]


def parse_ranges_text(ranges_text: str):
    ranges = []
    errors = []

    for line_number, raw_line in enumerate(ranges_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if "," in line:
            parts = [part.strip() for part in line.split(",", 1)]
        else:
            parts = line.split()

        if len(parts) != 2:
            errors.append(f"Line {line_number}: expected start and end time")
            continue

        start, end = parts

        try:
            start_seconds = parse_time_to_seconds(start)
            end_seconds = parse_time_to_seconds(end)
            if end_seconds <= start_seconds:
                raise ValueError("end must be greater than start")
        except ValueError as exc:
            errors.append(f"Line {line_number}: {exc}")
            continue

        ranges.append((start, end))

    return ranges, errors


def split_video(video_path: Path, ranges_text: str, clips_dir: Path):
    ranges, errors = parse_ranges_text(ranges_text)
    if not ranges:
        return [], errors if errors else ["No valid time ranges found in range input."]

    clips_dir.mkdir(parents=True, exist_ok=True)
    generated = []

    for index, (start, end) in enumerate(ranges, start=1):
        safe_start = sanitize_time_for_name(start)
        safe_end = sanitize_time_for_name(end)
        output_name = f"clip_{index:03d}_{safe_start}_to_{safe_end}.mp4"
        output_path = clips_dir / output_name

        cmd = build_ffmpeg_command(
            video_path=video_path,
            start=start,
            end=end,
            output_path=output_path,
            reencode=False,
            overwrite=True,
        )

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except FileNotFoundError as exc:
            raise RuntimeError("ffmpeg is not installed or not available in PATH.") from exc

        if result.returncode == 0 and output_path.exists():
            generated.append(output_path)
        else:
            ffmpeg_message = result.stderr.strip() or result.stdout.strip() or "Unknown ffmpeg error"
            errors.append(f"Range {index} ({start} -> {end}) failed: {ffmpeg_message}")

    return generated, errors


def extract_audio(video_path: Path, output_path: Path, audio_format: str):
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vn",
    ]

    if audio_format == "mp3":
        cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
    elif audio_format == "wav":
        cmd.extend(["-c:a", "pcm_s16le"])
    else:
        return False, f"Unsupported audio format: {audio_format}"

    cmd.append(str(output_path))

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        return False, f"ffmpeg is not installed or not available in PATH: {exc}"

    if result.returncode == 0 and output_path.exists():
        return True, ""

    ffmpeg_message = result.stderr.strip() or result.stdout.strip() or "Unknown ffmpeg error"
    return False, ffmpeg_message


def generate_clips(youtube_url: str, ranges_text: str, output_root_input: str):
    if not youtube_url or not youtube_url.strip():
        return False, "Please enter a YouTube URL"

    if not is_valid_youtube_url(youtube_url):
        return False, "Please enter a valid YouTube URL"

    if not ranges_text or not ranges_text.strip():
        return False, "Please enter ranges text"

    if not output_root_input or not output_root_input.strip():
        return False, "Please select an output folder first"

    output_root = Path(output_root_input).expanduser()
    if not output_root.exists() or not output_root.is_dir():
        return False, "Please select a valid output folder"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    unique_name = f"run_{timestamp}_{uuid4().hex[:6]}"
    run_root = output_root / unique_name
    original_video_dir = run_root / "original_video"
    clips_dir = run_root / "clips"

    try:
        original_video_dir.mkdir(parents=True, exist_ok=False)
        clips_dir.mkdir(parents=True, exist_ok=False)
    except Exception as exc:
        return False, f"Cannot create run folders: {exc}"

    try:
        video_path = download_youtube_video(youtube_url.strip(), original_video_dir)
    except FileNotFoundError:
        return False, "yt-dlp not found"
    except Exception as exc:
        return False, str(exc)

    try:
        generated_clips, errors = split_video(
            video_path=video_path,
            ranges_text=ranges_text,
            clips_dir=clips_dir,
        )
    except Exception as exc:
        return False, str(exc)

    if not generated_clips:
        message = "No clips were generated."
        if errors:
            message += "\n\n" + "\n".join(errors)
        return False, message

    status = f"Great! Generated {len(generated_clips)} clip(s) in {clips_dir}."
    if errors:
        status += " Some ranges failed."

    return True, status


def generate_audio(youtube_url: str, audio_format: str, output_root_input: str):
    if not youtube_url or not youtube_url.strip():
        return False, "Please enter a YouTube URL"

    if not is_valid_youtube_url(youtube_url):
        return False, "Please enter a valid YouTube URL"

    if audio_format not in AUDIO_FORMATS:
        return False, "Please select a valid audio format"

    if not output_root_input or not output_root_input.strip():
        return False, "Please select an output folder first"

    output_root = Path(output_root_input).expanduser()
    if not output_root.exists() or not output_root.is_dir():
        return False, "Please select a valid output folder"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    unique_name = f"audio_run_{timestamp}_{uuid4().hex[:6]}"
    run_root = output_root / unique_name
    original_video_dir = run_root / "original_video"
    audio_dir = run_root / "audio"

    try:
        original_video_dir.mkdir(parents=True, exist_ok=False)
        audio_dir.mkdir(parents=True, exist_ok=False)
    except Exception as exc:
        return False, f"Cannot create run folders: {exc}"

    try:
        video_path = download_youtube_video(youtube_url.strip(), original_video_dir)
    except FileNotFoundError:
        return False, "yt-dlp not found"
    except Exception as exc:
        return False, str(exc)

    output_audio_path = audio_dir / f"audio_001.{audio_format}"
    ok, message = extract_audio(video_path, output_audio_path, audio_format)
    if not ok:
        return False, f"Audio extraction failed: {message}"

    return True, f"Great! Generated audio in {output_audio_path}."


class VideoSplitterDesktopApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Video Clip Splitter")
        self.root.geometry("860x660")
        self.root.minsize(700, 560)
        self.root.configure(bg="#eef4ff")

        self.video_worker: Optional[threading.Thread] = None
        self.audio_worker: Optional[threading.Thread] = None

        self._configure_styles()
        self._build_layout()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure("Root.TFrame", background="#eef4ff")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Title.TLabel", background="#eef4ff", foreground="#0f172a", font=("Segoe UI", 18, "bold"))
        style.configure("Subtitle.TLabel", background="#eef4ff", foreground="#334155", font=("Segoe UI", 10))
        style.configure("Field.TLabel", background="#ffffff", foreground="#1e293b", font=("Segoe UI", 10, "bold"))
        style.configure("Hint.TLabel", background="#ffffff", foreground="#64748b", font=("Segoe UI", 9))

        style.configure("Feature.TNotebook", background="#eef4ff", borderwidth=0)
        style.configure("Feature.TNotebook.Tab", padding=(16, 8), font=("Segoe UI", 10, "bold"))
        style.map(
            "Feature.TNotebook.Tab",
            background=[("selected", "#2563eb"), ("!selected", "#dbeafe")],
            foreground=[("selected", "#ffffff"), ("!selected", "#1e3a8a")],
        )

        style.configure("Action.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("Browse.TButton", padding=(10, 6))
        style.configure(
            "Input.TEntry",
            fieldbackground="#f8fafc",
            foreground="#0f172a",
            insertcolor="#0f172a",
            bordercolor="#bfdbfe",
            lightcolor="#bfdbfe",
            darkcolor="#bfdbfe",
        )
        style.configure("Input.TCombobox", fieldbackground="#f8fafc", foreground="#0f172a")

    def _build_layout(self) -> None:
        root_frame = ttk.Frame(self.root, style="Root.TFrame", padding=16)
        root_frame.pack(fill="both", expand=True)

        ttk.Label(root_frame, text="Video Clip Studio", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            root_frame,
            text="Create video clips and audio from YouTube in one app.",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 10))

        notebook = ttk.Notebook(root_frame, style="Feature.TNotebook")
        notebook.pack(fill="both", expand=True)

        video_tab = ttk.Frame(notebook, style="Root.TFrame", padding=6)
        audio_tab = ttk.Frame(notebook, style="Root.TFrame", padding=6)

        notebook.add(video_tab, text="Video")
        notebook.add(audio_tab, text="Audio")

        self._build_video_tab(video_tab)
        self._build_audio_tab(audio_tab)

    def _build_video_tab(self, parent: ttk.Frame) -> None:
        panel = ttk.Frame(parent, style="Card.TFrame", padding=16)
        panel.pack(fill="both", expand=True)

        ttk.Label(panel, text="YouTube URL", style="Field.TLabel").pack(anchor="w", pady=(0, 6))
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(panel, textvariable=self.url_var, width=90, style="Input.TEntry")
        self.url_entry.pack(fill="x", pady=(0, 12))

        ttk.Label(panel, text="Ranges", style="Field.TLabel").pack(anchor="w", pady=(0, 6))
        ttk.Label(
            panel,
            text="One range per line. Example: 00:00:02,00:00:08",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        self.ranges_text = tk.Text(
            panel,
            height=12,
            bg="#f8fafc",
            fg="#0f172a",
            insertbackground="#0f172a",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#bfdbfe",
            highlightcolor="#60a5fa",
        )
        self.ranges_text.insert("1.0", "# one range per line\n00:00:02,00:00:08\n00:00:10 00:00:16")
        self.ranges_text.pack(fill="both", expand=True, pady=(0, 12))

        ttk.Label(panel, text="Output Folder Path", style="Field.TLabel").pack(anchor="w", pady=(0, 6))
        output_row = ttk.Frame(panel, style="Card.TFrame")
        output_row.pack(fill="x", pady=(0, 14))

        self.output_var = tk.StringVar(value="")
        self.output_entry = ttk.Entry(output_row, textvariable=self.output_var, style="Input.TEntry")
        self.output_entry.pack(side="left", fill="x", expand=True)

        self.browse_button = ttk.Button(output_row, text="Browse", command=self._browse_output_folder, style="Browse.TButton")
        self.browse_button.pack(side="left", padx=(8, 0))

        controls = ttk.Frame(panel, style="Card.TFrame")
        controls.pack(fill="x")

        self.generate_button = ttk.Button(
            controls,
            text="Generate Video Clips",
            style="Action.TButton",
            command=self._start_generation,
        )
        self.generate_button.pack(side="left")

        self.status_button = tk.Button(
            controls,
            text="Status: Ready when you are",
            state="disabled",
            bg="#0ea5e9",
            fg="#ffffff",
            disabledforeground="#ffffff",
            activebackground="#0ea5e9",
            activeforeground="#ffffff",
            relief="flat",
            padx=14,
            pady=8,
        )
        self.status_button.pack(side="left", fill="x", expand=True, padx=(10, 0))

    def _build_audio_tab(self, parent: ttk.Frame) -> None:
        panel = ttk.Frame(parent, style="Card.TFrame", padding=16)
        panel.pack(fill="both", expand=True)

        ttk.Label(panel, text="YouTube To Audio", style="Field.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(
            panel,
            text="Generate high quality audio from a YouTube link.",
            style="Hint.TLabel",
            wraplength=740,
            justify="left",
        ).pack(anchor="w")

        ttk.Label(panel, text="YouTube URL", style="Field.TLabel").pack(anchor="w", pady=(14, 6))
        self.audio_url_var = tk.StringVar()
        self.audio_url_entry = ttk.Entry(panel, textvariable=self.audio_url_var, width=90, style="Input.TEntry")
        self.audio_url_entry.pack(fill="x", pady=(0, 12))

        format_row = ttk.Frame(panel, style="Card.TFrame")
        format_row.pack(fill="x", pady=(0, 12))

        ttk.Label(format_row, text="Audio Format", style="Field.TLabel").pack(side="left")
        self.audio_format_var = tk.StringVar(value="mp3")
        self.audio_format_combo = ttk.Combobox(
            format_row,
            state="readonly",
            values=list(AUDIO_FORMATS),
            textvariable=self.audio_format_var,
            width=10,
            style="Input.TCombobox",
        )
        self.audio_format_combo.pack(side="left", padx=(10, 0))

        ttk.Label(panel, text="Output Folder Path", style="Field.TLabel").pack(anchor="w", pady=(0, 6))
        audio_output_row = ttk.Frame(panel, style="Card.TFrame")
        audio_output_row.pack(fill="x", pady=(0, 14))

        self.audio_output_var = tk.StringVar(value="")
        self.audio_output_entry = ttk.Entry(audio_output_row, textvariable=self.audio_output_var, style="Input.TEntry")
        self.audio_output_entry.pack(side="left", fill="x", expand=True)

        self.audio_browse_button = ttk.Button(
            audio_output_row,
            text="Browse",
            command=self._browse_audio_output_folder,
            style="Browse.TButton",
        )
        self.audio_browse_button.pack(side="left", padx=(8, 0))

        audio_controls = ttk.Frame(panel, style="Card.TFrame")
        audio_controls.pack(fill="x")

        self.generate_audio_button = ttk.Button(
            audio_controls,
            text="Generate Audio",
            style="Action.TButton",
            command=self._start_audio_generation,
        )
        self.generate_audio_button.pack(side="left")

        self.audio_status_button = tk.Button(
            audio_controls,
            text="Status: Ready when you are",
            state="disabled",
            bg="#0ea5e9",
            fg="#ffffff",
            disabledforeground="#ffffff",
            activebackground="#0ea5e9",
            activeforeground="#ffffff",
            relief="flat",
            padx=14,
            pady=8,
        )
        self.audio_status_button.pack(side="left", fill="x", expand=True, padx=(10, 0))

    def _browse_output_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select output folder")
        if chosen:
            self.output_var.set(chosen)

    def _browse_audio_output_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select output folder")
        if chosen:
            self.audio_output_var.set(chosen)

    def _set_status(self, message: str, color: str) -> None:
        self.status_button.configure(
            text=f"Status: {message}",
            bg=color,
            activebackground=color,
        )

    def _set_audio_status(self, message: str, color: str) -> None:
        self.audio_status_button.configure(
            text=f"Status: {message}",
            bg=color,
            activebackground=color,
        )

    def _start_generation(self) -> None:
        if self.video_worker and self.video_worker.is_alive():
            return

        youtube_url = self.url_var.get().strip()
        ranges_text = self.ranges_text.get("1.0", "end").strip()
        output_root = self.output_var.get().strip()

        if not output_root:
            self._set_status("Please select output folder first", "#b91c1c")
            return

        if not is_valid_youtube_url(youtube_url):
            self._set_status("Please enter a valid YouTube URL", "#b91c1c")
            return

        if not ranges_text:
            self._set_status("Please enter ranges text", "#b91c1c")
            return

        self.generate_button.configure(state="disabled")
        self._set_status("Generating clips...", "#2563eb")

        self.video_worker = threading.Thread(
            target=self._run_generation,
            args=(youtube_url, ranges_text, output_root),
            daemon=True,
        )
        self.video_worker.start()

    def _run_generation(self, youtube_url: str, ranges_text: str, output_root: str) -> None:
        success, message = generate_clips(youtube_url, ranges_text, output_root)
        self.root.after(0, lambda: self._on_generation_done(success, message))

    def _on_generation_done(self, success: bool, message: str) -> None:
        color = "#16a34a" if success else "#b91c1c"
        self._set_status(message, color)
        self.generate_button.configure(state="normal")

    def _start_audio_generation(self) -> None:
        if self.audio_worker and self.audio_worker.is_alive():
            return

        youtube_url = self.audio_url_var.get().strip()
        output_root = self.audio_output_var.get().strip()
        audio_format = self.audio_format_var.get().strip().lower()

        if not output_root:
            self._set_audio_status("Please select output folder first", "#b91c1c")
            return

        if not is_valid_youtube_url(youtube_url):
            self._set_audio_status("Please enter a valid YouTube URL", "#b91c1c")
            return

        self.generate_audio_button.configure(state="disabled")
        self._set_audio_status("Generating audio...", "#2563eb")

        self.audio_worker = threading.Thread(
            target=self._run_audio_generation,
            args=(youtube_url, audio_format, output_root),
            daemon=True,
        )
        self.audio_worker.start()

    def _run_audio_generation(self, youtube_url: str, audio_format: str, output_root: str) -> None:
        success, message = generate_audio(youtube_url, audio_format, output_root)
        self.root.after(0, lambda: self._on_audio_generation_done(success, message))

    def _on_audio_generation_done(self, success: bool, message: str) -> None:
        color = "#16a34a" if success else "#b91c1c"
        self._set_audio_status(message, color)
        self.generate_audio_button.configure(state="normal")


if __name__ == "__main__":
    root = tk.Tk()
    app = VideoSplitterDesktopApp(root)
    root.mainloop()
