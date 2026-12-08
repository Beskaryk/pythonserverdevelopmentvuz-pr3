"""Создать три MP4 для демонстрации."""

import subprocess

from imageio_ffmpeg import get_ffmpeg_exe

from .settings import load_settings

FREQUENCIES = (440, 550, 660)


def make_sample(path, frequency):
    """Создать короткое видео с заданной частотой звука."""
    subprocess.run([
        get_ffmpeg_exe(), "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=black:s=160x120:r=25",
        "-f", "lavfi", "-i", f"sine=frequency={frequency}",
        "-t", "1", "-c:v", "mpeg4", "-c:a", "aac", str(path),
    ], check=True)


def main():
    directory = load_settings().data_dir / "examples"
    directory.mkdir(parents=True, exist_ok=True)
    for index, frequency in enumerate(FREQUENCIES, start=1):
        path = directory / f"sample-{index}.mp4"
        make_sample(path, frequency)
        print(path)


if __name__ == "__main__":
    main()
