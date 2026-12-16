"""AI Reels Studio | Local editing for short spoken videos.
Requires Python 3.9+, FFmpeg (libx264) and ffprobe on PATH.
Run: python reels.py input.mp4 output.mp4 --trim --brighten
Silence detection uses audio volume, not speech recognition.
Review cuts before publishing. Existing files are never overwritten.
"""
import argparse
import re
import subprocess
from pathlib import Path


def segments(source, duration):
    log = subprocess.run(
        ['ffmpeg', '-hide_banner', '-i', source, '-map', '0:a:0',
         '-af', 'silencedetect=noise=-35dB:d=0.75', '-f', 'null', '-'],
        stderr=subprocess.PIPE, text=True, check=True).stderr
    cursor = 0
    start = None
    for event, value in re.findall(r'silence_(start|end): ([-+0-9.eE]+)', log):
        if event == 'start':
            start = float(value)
        elif start is not None:
            # Keep a short margin to avoid clipping syllables.
            if start + 0.15 > cursor:
                yield cursor, min(duration, start + 0.15)
            cursor = float(value) - 0.15
            start = None
    if duration > cursor:
        yield cursor, duration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--trim', action='store_true', help='Shorten quiet pauses')
    parser.add_argument('--brighten', action='store_true', help='Lift brightness slightly')
    args = parser.parse_args()
    source = str(args.source.resolve())
    if args.output.exists() or args.output.suffix.lower() != '.mp4':
        parser.error('Choose a new .mp4 output path')
    video = ('scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,'
             'pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1')
    if args.brighten:
        video += ',eq=brightness=0.04'
    cmd = ['ffmpeg', '-v', 'error', '-n', '-i', source]
    if args.trim:
        length = float(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'csv=p=0', source]))
        cuts = list(segments(source, length))
        if not cuts or sum(b-a for a,b in cuts) < 0.35:
            parser.error('Too little audible content. Retry without --trim.')
        graph = []
        pairs = ''
        for i, (a, b) in enumerate(cuts):
            graph.extend([f'[0:v:0]trim={a}:{b},setpts=PTS-STARTPTS[v{i}]',
                          f'[0:a:0]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}]'])
            pairs += f'[v{i}][a{i}]'
        graph.extend([pairs + f'concat=n={len(cuts)}:v=1:a=1[full][audio]',
                      '[full]' + video + '[out]'])
        cmd += ['-filter_complex', ';'.join(graph), '-map', '[out]', '-map', '[audio]']
    else:
        cmd += ['-vf', video, '-map', '0:v:0', '-map', '0:a:0?']
    subprocess.run(cmd + ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19',
                          '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags',
                          '+faststart', str(args.output.resolve())], check=True)


if __name__ == '__main__':
    main()
