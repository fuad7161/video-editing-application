#!/usr/bin/env python3
import argparse
import re
import subprocess
import sys
from pathlib import Path


TIME_WITH_COLON_RE = re.compile(r"^\d{1,2}:\d{1,2}:\d{1,2}(?:\.\d+)?$")


def parse_time_to_seconds(value: str) -> float:
    value = value.strip()
    if not value:
        raise ValueError("empty time value")

    if TIME_WITH_COLON_RE.match(value):
        parts = value.split(":")
        if len(parts) != 3:
            raise ValueError(f"invalid time format: {value}")
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        if minutes >= 60:
            raise ValueError(f"minutes must be < 60 in {value}")
        if seconds >= 60:
            raise ValueError(f"seconds must be < 60 in {value}")
        return hours * 3600 + minutes * 60 + seconds

    try:
        seconds = float(value)
    except ValueError as exc:
        raise ValueError(f"invalid time value: {value}") from exc

    if seconds < 0:
        raise ValueError(f"time cannot be negative: {value}")
    return seconds


def sanitize_time_for_name(value: str) -> str:
    return value.replace(":", "-").replace(".", "_")


def parse_ranges_file(ranges_path: Path):
    ranges = []
    errors = []

    for line_number, raw_line in enumerate(ranges_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()

        if not line or line.startswith("#"):
            continue

        if "," in line:
            parts = [p.strip() for p in line.split(",", 1)]
        else:
            parts = line.split()

        if len(parts) != 2:
            errors.append(f"Line {line_number}: expected start and end time, got: {raw_line}")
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


def build_ffmpeg_command(video_path: Path, start: str, end: str, output_path: Path, reencode: bool, overwrite: bool):
    cmd = ["ffmpeg"]

    if overwrite:
        cmd.append("-y")
    else:
        cmd.append("-n")

    cmd.extend([
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-ss",
        start,
        "-to",
        end,
    ])

    if reencode:
        cmd.extend(["-c:v", "libx264", "-c:a", "aac"])
    else:
        cmd.extend(["-c", "copy"])

    cmd.append(str(output_path))
    return cmd


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate multiple clips from a video using a text file of start/end times."
    )
    parser.add_argument("--video", required=True, help="Path to input video file")
    parser.add_argument("--ranges", required=True, help="Path to ranges text file")
    parser.add_argument("--output-dir", default="clips", help="Output directory (default: clips)")
    parser.add_argument(
        "--ext",
        default=".mp4",
        help="Output clip extension, for example .mp4 or .mkv (default: .mp4)",
    )
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing clip files")
    parser.add_argument(
        "--reencode",
        action="store_true",
        help="Re-encode for more accurate cut points (slower)",
    )

    args = parser.parse_args()

    video_path = Path(args.video).expanduser().resolve()
    ranges_path = Path(args.ranges).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()

    if not video_path.exists() or not video_path.is_file():
        print(f"Error: video file not found: {video_path}", file=sys.stderr)
        return 1

    if not ranges_path.exists() or not ranges_path.is_file():
        print(f"Error: ranges file not found: {ranges_path}", file=sys.stderr)
        return 1

    ext = args.ext if args.ext.startswith(".") else f".{args.ext}"
    output_dir.mkdir(parents=True, exist_ok=True)

    ranges, errors = parse_ranges_file(ranges_path)
    for err in errors:
        print(err, file=sys.stderr)

    if not ranges:
        print("No valid ranges to process.", file=sys.stderr)
        return 1

    if errors:
        print(f"Continuing with {len(ranges)} valid range(s).", file=sys.stderr)

    ffmpeg_missing = False
    success_count = 0

    for idx, (start, end) in enumerate(ranges, start=1):
        safe_start = sanitize_time_for_name(start)
        safe_end = sanitize_time_for_name(end)
        output_name = f"clip_{idx:03d}_{safe_start}_to_{safe_end}{ext}"
        output_path = output_dir / output_name

        cmd = build_ffmpeg_command(
            video_path=video_path,
            start=start,
            end=end,
            output_path=output_path,
            reencode=args.reencode,
            overwrite=args.overwrite,
        )

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except FileNotFoundError:
            ffmpeg_missing = True
            break

        if result.returncode == 0:
            success_count += 1
            print(f"Created: {output_path}")
        else:
            print(
                f"Failed range {idx} ({start} -> {end}). ffmpeg output: {result.stderr.strip()}",
                file=sys.stderr,
            )

    if ffmpeg_missing:
        print("Error: ffmpeg was not found in PATH.", file=sys.stderr)
        return 1

    print(f"Done. Created {success_count}/{len(ranges)} clip(s) in {output_dir}")
    return 0 if success_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
