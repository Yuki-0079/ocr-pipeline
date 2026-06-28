#!/usr/bin/env python3
"""
Generic Batch OCR Script for scanned PDFs.
Uses pypdfium2 to render PDF pages as images, then pytesseract for text recognition.
Supports resume via _progress.json.

Usage:
  python ocr_pdf.py <pdf_path> <out_dir> [--scale 2.0] [--lang chi_sim+eng] [--batch-size 20]

Arguments:
  pdf_path          Path to the PDF file
  out_dir           Output directory for page text files
  --scale           Render scale factor (default: 2.0, higher = better quality, slower)
  --lang            Tesseract language pack (default: chi_sim+eng)
  --batch-size      Pages per progress save (default: 20)

Output:
  page_0001.txt, page_0002.txt, ...   Per-page OCR results
  _progress.json                       Resume checkpoint
"""

import os
import sys
import time
import json
import argparse


def main():
    parser = argparse.ArgumentParser(description='Batch OCR for scanned PDFs')
    parser.add_argument('pdf_path', help='Path to the PDF file')
    parser.add_argument('out_dir', help='Output directory for text files')
    parser.add_argument('--scale', type=float, default=2.0, help='Render scale (default: 2.0)')
    parser.add_argument('--lang', default='chi_sim+eng', help='Tesseract language (default: chi_sim+eng)')
    parser.add_argument('--batch-size', type=int, default=20, help='Progress save interval (default: 20)')
    args = parser.parse_args()

    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError as e:
        print(f"Error: Missing dependency: {e}")
        print("Install with: pip install pypdfium2 pytesseract Pillow")
        sys.exit(1)

    if not os.path.exists(args.pdf_path):
        print(f"Error: PDF not found: {args.pdf_path}")
        sys.exit(1)

    os.makedirs(args.out_dir, exist_ok=True)
    progress_file = os.path.join(args.out_dir, "_progress.json")

    # Load progress
    progress = {"completed": [], "current_page": 0}
    if os.path.exists(progress_file):
        with open(progress_file, 'r') as f:
            progress = json.load(f)
        print(f"Resuming: {len(progress.get('completed', []))} pages already done")

    completed_set = set(progress.get("completed", []))

    print(f"OCR: {os.path.basename(args.pdf_path)}")
    print(f"  Output: {args.out_dir}/")
    print(f"  Scale: {args.scale}x")
    print(f"  Language: {args.lang}")
    print(f"  Resume: {len(completed_set)} pages completed")
    print()

    pdf = pdfium.PdfDocument(args.pdf_path)
    total = len(pdf)
    print(f"  Total pages: {total}")

    start_time = time.time()
    batch_count = 0

    for i in range(total):
        if i in completed_set:
            continue

        try:
            page = pdf[i]
            bitmap = page.render(scale=args.scale)
            pil_image = bitmap.to_pil()
            text = pytesseract.image_to_string(pil_image, lang=args.lang)

            out_file = os.path.join(args.out_dir, f"page_{i+1:04d}.txt")
            with open(out_file, 'w', encoding='utf-8') as f:
                f.write(text)

            completed_set.add(i)
            batch_count += 1

            # Save progress periodically
            if batch_count % args.batch_size == 0:
                progress["completed"] = list(completed_set)
                progress["current_page"] = i
                with open(progress_file, 'w') as f:
                    json.dump(progress, f)

                elapsed = time.time() - start_time
                rate = batch_count / elapsed * 60  # pages per minute
                remaining = (total - len(completed_set)) / rate if rate > 0 else 0
                print(f"  {len(completed_set)}/{total} pages ({batch_count} batch) | "
                      f"{rate:.0f} pages/min | ETA {remaining:.0f} min")

        except Exception as e:
            print(f"  WARNING page {i+1}: {e}")
            continue

    pdf.close()

    # Final save
    progress["completed"] = list(completed_set)
    progress["current_page"] = total - 1
    progress["done"] = True
    with open(progress_file, 'w') as f:
        json.dump(progress, f)

    elapsed = time.time() - start_time
    total_size = sum(
        os.path.getsize(os.path.join(args.out_dir, f))
        for f in os.listdir(args.out_dir)
        if f.endswith('.txt')
    )
    print(f"\nDone: {total} pages / {total_size/1024:.0f} KB")
    print(f"  Time: {time.strftime('%H:%M:%S', time.gmtime(elapsed))}")
    print(f"  Output: {args.out_dir}/")


if __name__ == '__main__':
    main()
