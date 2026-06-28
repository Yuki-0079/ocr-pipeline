#!/usr/bin/env python3
"""
Find chapter boundaries in a PDF by OCR-scanning page headers.
Uses low-resolution rendering for speed, only scans the top portion of each page.

Usage:
  python find_chapters.py <pdf_path> [--out <chapter_map.json>] [--scale 0.8] [--pattern <regex>]

Arguments:
  pdf_path          Path to the PDF file
  --out             Output JSON file (default: chapter_map.json)
  --scale           Render scale for scanning (default: 0.8, low = fast)
  --pattern         Regex for chapter headings (default: Chinese chapter pattern)
  --full-scan       Full page OCR instead of top-crop (slower but more accurate)

Output:
  chapter_map.json  JSON array of {filename, start_page, end_page, title}
  page_map.txt      Human-readable page-by-page first-line report
"""

import os
import sys
import json
import re
import argparse


def default_pattern():
    """Default regex for Chinese chapter headings."""
    return r'第[一二三四五六七八九十百千\d]+[篇章]|序言|序\s*$|说明|前言|附录|索引|名目|目录|后记|跋'


def scan_pdf(pdf_path, scale, pattern_str, full_scan):
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError as e:
        print(f"Error: Missing dependency: {e}")
        print("Install with: pip install pypdfium2 pytesseract Pillow")
        sys.exit(1)

    pattern = re.compile(pattern_str)
    pdf = pdfium.PdfDocument(pdf_path)
    total = len(pdf)
    results = []

    print(f"Scanning {total} pages for chapter boundaries...")
    print(f"  Scale: {scale}x | Pattern: {pattern_str}")
    print(f"  Mode: {'full page' if full_scan else 'top-crop'}")
    print()

    for i in range(total):
        page = pdf[i]
        bitmap = page.render(scale=scale)
        pil_image = bitmap.to_pil()

        if not full_scan:
            # Only OCR top 1/3 of page (where chapter headers are)
            w, h = pil_image.size
            crop = pil_image.crop((w // 4, 0, w * 3 // 4, h // 3))
            text = pytesseract.image_to_string(crop, lang='chi_sim+eng')
        else:
            text = pytesseract.image_to_string(pil_image, lang='chi_sim+eng')

        lines = [l.strip() for l in text.strip().split('\n') if l.strip()]
        first_line = lines[0][:80] if lines else '(empty)'

        is_chapter = bool(pattern.search(first_line[:30]))
        marker = ">>>" if is_chapter else "   "

        results.append({
            "page": i + 1,
            "first_line": first_line,
            "is_chapter_start": is_chapter,
        })

        if is_chapter:
            print(f"  {marker} Page {i+1}: {first_line}")
        elif (i + 1) % 50 == 0:
            print(f"     Scanned {i+1}/{total} pages...")

    pdf.close()
    return results


def build_chapter_map(scan_results):
    """Convert scan results into chapter mapping."""
    chapter_starts = [r for r in scan_results if r["is_chapter_start"]]

    if not chapter_starts:
        print("\nWARNING: No chapter boundaries detected.")
        print("  Try using --full-scan or adjusting --pattern")
        return []

    chapters = []
    for idx, start in enumerate(chapter_starts):
        start_page = start["page"]
        end_page = chapter_starts[idx + 1]["page"] - 1 if idx + 1 < len(chapter_starts) else scan_results[-1]["page"]
        title = start["first_line"][:60]
        filename = f"{idx:04d}_ch{idx+1:02d}.txt"
        chapters.append({
            "filename": filename,
            "start_page": start_page,
            "end_page": end_page,
            "title": title,
        })

    return chapters


def main():
    parser = argparse.ArgumentParser(description='Find chapter boundaries in PDF')
    parser.add_argument('pdf_path', help='Path to the PDF file')
    parser.add_argument('--out', default='chapter_map.json', help='Output JSON file')
    parser.add_argument('--scale', type=float, default=0.8, help='Scan scale (default: 0.8)')
    parser.add_argument('--pattern', default=None, help='Custom regex for chapter headings')
    parser.add_argument('--full-scan', action='store_true', help='Full page OCR (slower but more accurate)')
    args = parser.parse_args()

    if not os.path.exists(args.pdf_path):
        print(f"Error: PDF not found: {args.pdf_path}")
        sys.exit(1)

    pattern_str = args.pattern if args.pattern else default_pattern()

    scan_results = scan_pdf(args.pdf_path, args.scale, pattern_str, args.full_scan)

    # Write human-readable report
    report_file = args.out.replace('.json', '_report.txt')
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write("Page | First Line | Chapter?\n")
        f.write("-----|------------|--------\n")
        for r in scan_results:
            marker = ">>>" if r["is_chapter_start"] else "   "
            f.write(f"{marker} {r['page']:4d} | {r['first_line']}\n")

    print(f"\nPage report: {report_file}")

    # Build chapter map
    chapters = build_chapter_map(scan_results)

    if chapters:
        with open(args.out, 'w', encoding='utf-8') as f:
            json.dump(chapters, f, ensure_ascii=False, indent=2)

        print(f"Chapter map: {args.out}")
        print(f"  {len(chapters)} chapters detected:")
        for ch in chapters:
            print(f"    {ch['filename']}: pages {ch['start_page']}-{ch['end_page']} ({ch['title']})")
    else:
        print("\nNo chapter map generated. Check the page report manually.")


if __name__ == '__main__':
    main()
