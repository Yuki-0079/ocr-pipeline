#!/usr/bin/env python3
"""
Detect whether a PDF has a text layer. If it does, optionally extract text directly.
If not, the PDF is scanned and needs OCR (use ocr_pdf.py).

Usage:
  python detect_text_layer.py <pdf_path> [--out <output_dir>] [--extract] [--sample <N>]

Arguments:
  pdf_path          Path to the PDF file
  --out             Output directory (default: ./output)
  --extract         Extract text directly if text layer exists
  --sample          Number of pages to sample for detection (default: 3)
"""

import sys
import os
import argparse

def detect_and_extract(pdf_path, out_dir, do_extract, sample_pages):
    try:
        import pdfplumber
    except ImportError:
        print("Error: pdfplumber not installed. Run: pip install pdfplumber")
        sys.exit(1)

    if not os.path.exists(pdf_path):
        print(f"Error: PDF not found: {pdf_path}")
        sys.exit(1)

    pdf = pdfplumber.open(pdf_path)
    total = len(pdf.pages)

    # Sample first N pages to detect text layer
    has_text = False
    sample_count = min(sample_pages, total)
    for i in range(sample_count):
        text = pdf.pages[i].extract_text() or ''
        if len(text.strip()) > 50:
            has_text = True
            break

    if has_text:
        print(f"TEXT_LAYER: YES ({total} pages)")
        print(f"  Sampled {sample_count} pages, text found on page {i+1}")
        print(f"  Recommendation: Direct extraction (no OCR needed)")

        if do_extract:
            os.makedirs(out_dir, exist_ok=True)
            all_text = []
            for i in range(total):
                text = pdf.pages[i].extract_text() or ''
                page_file = os.path.join(out_dir, f'page_{i+1:04d}.txt')
                with open(page_file, 'w', encoding='utf-8') as f:
                    f.write(text)
                all_text.append(text)

                if (i + 1) % 50 == 0:
                    print(f"  Extracted {i+1}/{total} pages")

            combined_file = os.path.join(out_dir, 'combined.txt')
            with open(combined_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(all_text))

            total_chars = sum(len(t) for t in all_text)
            print(f"  Done: {total} pages, {total_chars} chars")
            print(f"  Output: {out_dir}/")
    else:
        print(f"TEXT_LAYER: NO ({total} pages)")
        print(f"  Sampled {sample_count} pages, no text found")
        print(f"  Recommendation: Use OCR (run ocr_pdf.py)")

    pdf.close()
    return has_text


def main():
    parser = argparse.ArgumentParser(description='Detect PDF text layer and optionally extract text')
    parser.add_argument('pdf_path', help='Path to the PDF file')
    parser.add_argument('--out', default='output', help='Output directory (default: output)')
    parser.add_argument('--extract', action='store_true', help='Extract text if text layer exists')
    parser.add_argument('--sample', type=int, default=3, help='Pages to sample for detection (default: 3)')
    args = parser.parse_args()

    detect_and_extract(args.pdf_path, args.out, args.extract, args.sample)


if __name__ == '__main__':
    main()
