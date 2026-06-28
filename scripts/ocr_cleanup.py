#!/usr/bin/env python3
"""
Multi-pass OCR cleanup and quality verification tool.

Three-pass cleanup system:
  Pass 1 (structural): Remove page markers, isolated page numbers, garbled symbols, normalize quotes
  Pass 2 (character):  Apply domain-specific character-level corrections from a dictionary file
  Pass 3 (semantic):   Regex-based pattern fixes for complex OCR artifacts

Features:
  - Automatic backup before modification
  - Detailed fix logging (JSON)
  - Quality analysis mode (--verify)
  - Dry-run mode (--dry-run)
  - Custom dictionary support (--dict)

Usage:
  # Cleanup with default dictionary
  python ocr_cleanup.py <text_dir>

  # Cleanup with custom dictionary
  python ocr_cleanup.py <text_dir> --dict my_dictionary.json

  # Verify quality only (no modifications)
  python ocr_cleanup.py <text_dir> --verify

  # Dry run (preview changes without modifying)
  python ocr_cleanup.py <text_dir> --dry-run

Arguments:
  text_dir          Directory containing .txt files to clean
  --dict            Custom correction dictionary JSON file
  --verify          Quality analysis only, no modifications
  --dry-run         Preview changes without writing
  --backup          Backup directory (default: <text_dir>_backup)
  --log             Fix log file (default: ocr_fixes_log.json)
"""

import os
import re
import sys
import json
import glob
import shutil
import argparse
from collections import defaultdict


def load_dictionary(dict_path):
    """Load correction dictionary from JSON file."""
    if not dict_path or not os.path.exists(dict_path):
        return {"char_fixes": {}, "pattern_fixes": [], "quote_fixes": {}}

    with open(dict_path, 'r', encoding='utf-8') as f:
        d = json.load(f)

    # Ensure all keys exist
    d.setdefault("char_fixes", {})
    d.setdefault("pattern_fixes", [])
    d.setdefault("quote_fixes", {})
    return d


def load_default_dictionary():
    """Load the built-in default dictionary."""
    dict_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "references", "dictionaries")
    default_path = os.path.join(dict_dir, "general-chinese.json")
    return load_dictionary(default_path)


# ============================================================
# Pass 1: Structural cleanup
# ============================================================

def pass1_structural(text):
    """Remove structural OCR artifacts: page markers, isolated numbers, garbled symbols."""
    changes = {}

    # Remove page markers (e.g., "—— PDF page 42 ——")
    pattern = r'——.*?(?:PDF|pdf).*?(?:页|page).*?——\n?'
    count = len(re.findall(pattern, text))
    if count:
        text = re.sub(pattern, '', text)
        changes['page_markers_removed'] = count

    # Remove isolated page number lines (1-200 on their own line)
    pattern = r'^\s*\d{1,3}\s*$\n?'
    count = len(re.findall(pattern, text, re.MULTILINE))
    if count:
        text = re.sub(pattern, '', text, flags=re.MULTILINE)
        changes['isolated_numbers_removed'] = count

    # Remove garbled symbols (&[a-z0-9]+, standalone BAR, STAR)
    pattern = r'&[a-z0-9]+'
    count = len(re.findall(pattern, text))
    if count:
        text = re.sub(pattern, '', text)
        changes['garbled_symbols_removed'] = count

    # Remove standalone BAR/STAR (common tesseract artifacts)
    for artifact in ['BAR', 'STAR']:
        pattern = rf'(?<!\w){artifact}(?!\w)'
        count = len(re.findall(pattern, text))
        if count:
            text = re.sub(pattern, '', text)
            changes[f'{artifact.lower()}_removed'] = count

    # Fix backslash-punctuation artifacts
    for wrong, right in [('\\,', ','), ('\\;', ';'), ('\\!', '!'), ('\\?', '?')]:
        count = text.count(wrong)
        if count:
            text = text.replace(wrong, right)
            changes[f'backslash_{right}_fixed'] = count

    # Normalize em-dashes (3+ dashes → 2)
    pattern = r'—{3,}'
    count = len(re.findall(pattern, text))
    if count:
        text = re.sub(pattern, '——', text)
        changes['emdash_normalized'] = count

    # Collapse multiple blank lines
    pattern = r'\n{3,}'
    count = len(re.findall(pattern, text))
    if count:
        text = re.sub(pattern, '\n\n', text)
        changes['blank_lines_collapsed'] = count

    return text, changes


# ============================================================
# Pass 2: Character-level corrections
# ============================================================

def pass2_character_level(text, dictionary):
    """Apply domain-specific character-level corrections."""
    char_fixes = dictionary.get("char_fixes", {})
    quote_fixes = dictionary.get("quote_fixes", {})
    changes = []

    # Character fixes
    for wrong, correct in char_fixes.items():
        if wrong in text and wrong != correct:
            count = text.count(wrong)
            if count > 0:
                changes.append({"wrong": wrong, "correct": correct, "count": count})
                text = text.replace(wrong, correct)

    # Quote fixes (unicode escapes in JSON are automatically decoded)
    for wrong, correct in quote_fixes.items():
        if wrong in text:
            count = text.count(wrong)
            if count > 0:
                changes.append({"wrong": wrong, "correct": correct, "count": count})
                text = text.replace(wrong, correct)

    return text, changes


# ============================================================
# Pass 3: Semantic pattern fixes
# ============================================================

def pass3_semantic(text, dictionary):
    """Apply regex-based pattern fixes."""
    pattern_fixes = dictionary.get("pattern_fixes", [])
    changes = []

    for fix in pattern_fixes:
        pattern = fix.get("pattern", "")
        replacement = fix.get("replacement", "")
        if pattern:
            try:
                matches = len(re.findall(pattern, text))
                if matches > 0:
                    text = re.sub(pattern, replacement, text)
                    changes.append({"pattern": pattern, "matches": matches})
            except re.error:
                pass  # Skip invalid regex patterns

    # General whitespace normalization
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)

    # Fix spacing around punctuation
    text = re.sub(r'\s+,', ',', text)
    text = re.sub(r',\s+', ', ', text)
    text = re.sub(r'\s+\.', '.', text)

    return text, changes


# ============================================================
# Quality analysis
# ============================================================

def analyze_quality(text_dir):
    """Analyze OCR quality across all text files."""
    files = sorted(glob.glob(os.path.join(text_dir, '*.txt')))
    if not files:
        print("No .txt files found.")
        return {}

    stats = {
        'files': len(files),
        'total_chars': 0,
        'page_markers': 0,
        'garbled_symbols': 0,
        'line_no_artifacts': 0,
        'smart_quotes': 0,
        'backslash_punctuation': 0,
    }

    for f in files:
        with open(f, 'r', encoding='utf-8', errors='replace') as fp:
            text = fp.read()

        stats['total_chars'] += len(text)
        stats['page_markers'] += len(re.findall(r'——.*?(?:PDF|pdf).*?(?:页|page).*?——', text))
        stats['garbled_symbols'] += len(re.findall(r'&[a-z0-9]+', text))
        stats['smart_quotes'] += len(re.findall(r'[\u201c\u201d\u2018\u2019]', text))
        stats['backslash_punctuation'] += len(re.findall(r'\\[,;!?]', text))

        # Isolated line numbers
        for line in text.split('\n'):
            stripped = line.strip()
            if stripped.isdigit() and 1 <= int(stripped) <= 200:
                stats['line_no_artifacts'] += 1

    stats['avg_chars_per_file'] = stats['total_chars'] // max(stats['files'], 1)

    return stats


def print_quality_report(stats):
    """Print a formatted quality report."""
    print("\n" + "=" * 60)
    print("OCR Quality Report")
    print("=" * 60)
    print(f"  Files analyzed:       {stats['files']}")
    print(f"  Total characters:     {stats['total_chars']:,}")
    print(f"  Avg chars per file:   {stats['avg_chars_per_file']:,}")
    print()
    print(f"  Page markers:         {stats['page_markers']}")
    print(f"  Garbled symbols:      {stats['garbled_symbols']}")
    print(f"  Line no. artifacts:   {stats['line_no_artifacts']}")
    print(f"  Smart quotes:         {stats['smart_quotes']}")
    print(f"  Backslash punct:      {stats['backslash_punctuation']}")
    print()

    # Health assessment
    issues = []
    if stats['page_markers'] > 0:
        issues.append("page markers found (run cleanup)")
    if stats['garbled_symbols'] > 5:
        issues.append(f"{stats['garbled_symbols']} garbled symbols (run cleanup)")
    if stats['smart_quotes'] > 0:
        issues.append("smart quotes not normalized (run cleanup)")

    if issues:
        print("  Status: NEEDS CLEANUP")
        for issue in issues:
            print(f"    - {issue}")
    else:
        print("  Status: CLEAN")

    print("=" * 60)


# ============================================================
# Main processing
# ============================================================

def process_file(filepath, dictionary, dry_run=False):
    """Apply all three passes to a single file."""
    with open(filepath, 'r', encoding='utf-8', errors='replace') as fp:
        text = fp.read()
    original_len = len(text)

    # Pass 1: Structural
    text, struct_changes = pass1_structural(text)

    # Pass 2: Character-level
    text, char_changes = pass2_character_level(text, dictionary)

    # Pass 3: Semantic
    text, sem_changes = pass3_semantic(text, dictionary)

    final_len = len(text)

    if not dry_run and text != '':
        with open(filepath, 'w', encoding='utf-8') as fp:
            fp.write(text)

    return {
        'file': os.path.basename(filepath),
        'chars_before': original_len,
        'chars_after': final_len,
        'chars_removed': original_len - final_len,
        'structural_changes': struct_changes,
        'char_fixes': char_changes,
        'semantic_changes': sem_changes,
    }


def main():
    parser = argparse.ArgumentParser(description='Multi-pass OCR cleanup and quality verification')
    parser.add_argument('text_dir', help='Directory containing .txt files')
    parser.add_argument('--dict', default=None, help='Custom correction dictionary JSON')
    parser.add_argument('--verify', action='store_true', help='Quality analysis only, no modifications')
    parser.add_argument('--dry-run', action='store_true', help='Preview changes without writing')
    parser.add_argument('--backup', default=None, help='Backup directory')
    parser.add_argument('--log', default='ocr_fixes_log.json', help='Fix log file')
    args = parser.parse_args()

    if not os.path.isdir(args.text_dir):
        print(f"Error: Directory not found: {args.text_dir}")
        sys.exit(1)

    files = sorted(glob.glob(os.path.join(args.text_dir, '*.txt')))
    if not files:
        print(f"Error: No .txt files in {args.text_dir}")
        sys.exit(1)

    # Verify mode: analysis only
    if args.verify:
        stats = analyze_quality(args.text_dir)
        print_quality_report(stats)
        return

    # Load dictionary
    if args.dict:
        dictionary = load_dictionary(args.dict)
        print(f"Using dictionary: {args.dict}")
    else:
        dictionary = load_default_dictionary()
        print("Using default dictionary: general-chinese.json")

    # Backup
    backup_dir = args.backup or (args.text_dir.rstrip('/\\') + '_backup')
    os.makedirs(backup_dir, exist_ok=True)
    print(f"Backing up {len(files)} files to {backup_dir}/...")
    for f in files:
        shutil.copy2(f, os.path.join(backup_dir, os.path.basename(f)))

    # Process
    dry = args.dry_run
    mode_str = "DRY RUN" if dry else "CLEANUP"
    print(f"\n{'=' * 60}")
    print(f"OCR {mode_str} - Processing {len(files)} files")
    print(f"{'=' * 60}")

    all_stats = []
    total_char_fixes = 0

    for f in files:
        stats = process_file(f, dictionary, dry_run=dry)
        all_stats.append(stats)

        n_fixes = sum(c['count'] for c in stats['char_fixes'])
        total_char_fixes += n_fixes

        if stats['chars_removed'] > 0 or n_fixes > 0:
            print(f"  {stats['file']}: -{stats['chars_removed']} chars, {n_fixes} fixes")

    # Log
    if not dry:
        log_path = os.path.join(os.path.dirname(args.text_dir), args.log)
        with open(log_path, 'w', encoding='utf-8') as f:
            json.dump(all_stats, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"{mode_str} Complete!")
    print(f"  Total char fixes:     {total_char_fixes}")
    print(f"  Total chars removed:  {sum(s['chars_removed'] for s in all_stats)}")
    if not dry:
        print(f"  Fix log:              {log_path}")
        print(f"  Backup:               {backup_dir}/")

    # Summary of fixes
    fix_summary = defaultdict(int)
    for s in all_stats:
        for c in s['char_fixes']:
            fix_summary[c['wrong']] += c['count']

    if fix_summary:
        print(f"\nCharacter fixes applied:")
        for wrong, count in sorted(fix_summary.items(), key=lambda x: -x[1]):
            # Find the correct version
            correct = next((c['correct'] for s in all_stats for c in s['char_fixes'] if c['wrong'] == wrong), '?')
            print(f"  '{wrong}' -> '{correct}': {count}x")

    # Post-cleanup quality check
    if not dry:
        print(f"\n{'=' * 60}")
        print("Post-cleanup quality check:")
        stats = analyze_quality(args.text_dir)
        print_quality_report(stats)


if __name__ == '__main__':
    main()
