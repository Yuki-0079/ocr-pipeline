#!/usr/bin/env python3
"""
Merge per-page text files into chapter-based text files.
Uses a chapter map JSON file (from find_chapters.py or manually created).

Usage:
  python merge_chapters.py <pages_dir> <chapter_map.json> [--out <output_dir>]

Arguments:
  pages_dir         Directory containing page_XXXX.txt files
  chapter_map.json  JSON file with chapter mapping
  --out             Output directory (default: chapters/)
"""

import os
import sys
import json
import argparse


def merge_chapter(pages_dir, start_page, end_page, out_path):
    """Merge page files within range into one chapter file."""
    pages = []
    for p in range(start_page, end_page + 1):
        fpath = os.path.join(pages_dir, f'page_{p:04d}.txt')
        if os.path.exists(fpath):
            with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                text = fp.read()
            if text.strip():
                pages.append(f'\n\n—— PDF page {p} ——\n\n' + text)

    if not pages:
        return False

    content = ''.join(pages)
    with open(out_path, 'w', encoding='utf-8') as fp:
        fp.write(content)
    return True


def main():
    parser = argparse.ArgumentParser(description='Merge page files into chapter files')
    parser.add_argument('pages_dir', help='Directory containing page_XXXX.txt files')
    parser.add_argument('chapter_map', help='JSON file with chapter mapping')
    parser.add_argument('--out', default='chapters', help='Output directory (default: chapters)')
    args = parser.parse_args()

    if not os.path.isdir(args.pages_dir):
        print(f"Error: Pages directory not found: {args.pages_dir}")
        sys.exit(1)

    if not os.path.exists(args.chapter_map):
        print(f"Error: Chapter map not found: {args.chapter_map}")
        sys.exit(1)

    with open(args.chapter_map, 'r', encoding='utf-8') as f:
        chapters = json.load(f)

    os.makedirs(args.out, exist_ok=True)

    print(f"Merging {len(chapters)} chapters...")
    print(f"  Pages dir: {args.pages_dir}")
    print(f"  Output: {args.out}/")
    print()

    total_chars = 0
    success_count = 0

    for ch in chapters:
        filename = ch['filename']
        start = ch['start_page']
        end = ch['end_page']
        title = ch.get('title', '')

        out_path = os.path.join(args.out, filename)
        success = merge_chapter(args.pages_dir, start, end, out_path)

        if success and os.path.exists(out_path):
            size = os.path.getsize(out_path)
            total_chars += size
            success_count += 1
            print(f"  {filename} (pages {start}-{end}): {size // 1024} KB - {title}")
        else:
            print(f"  {filename} (pages {start}-{end}): EMPTY - {title}")

    print(f"\nDone: {success_count}/{len(chapters)} chapters")
    print(f"  Total: {total_chars // 1024} KB ({total_chars / 1024 / 1024:.1f} MB)")
    print(f"  Output: {args.out}/")


if __name__ == '__main__':
    main()
