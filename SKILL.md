---
title: "OCR Pipeline"
summary: "将扫描版 PDF 转化为高质量可拆解文本的完整流水线：格式检测 → OCR 识别 → 章节定位 → 页面合并 → 多 pass 纠错 → 质量验证"
read_when:
  - 需要将扫描版 PDF 转为文本用于书籍拆解
  - OCR 结果需要纠错清理
  - 需要检测 PDF 是否有文本层
  - 需要自动定位 PDF 章节边界
trigger:
  - OCR、文字识别、扫描版 PDF、文本提取、PDF 转文本
  - ocr, text recognition, scanned pdf, text extraction, pdf to text
---

# OCR Pipeline

> 将扫描版 PDF 转化为高质量可拆解文本的六阶段流水线。
> 核心引擎：Tesseract OCR（通过 pytesseract 封装），使用 `chi_sim+eng` 语言包处理中英混排。

## 依赖

### 必需
- Python 3.10+
- Tesseract OCR 引擎（系统安装）+ 中文语言包 `chi_sim`
- Python 包：`pytesseract`, `pypdfium2`, `pdfplumber`, `Pillow`

### 安装
```bash
# Windows (Chocolatey)
choco install tesseract
# 安装后设置 TESSDATA_PREFIX 环境变量指向 tessdata 目录

# Python 依赖
pip install pytesseract pypdfium2 pdfplumber Pillow
```

## 六阶段流水线

```
PDF 输入
  │
  ├─ Stage 0: 格式检测 ──── detect_text_layer.py
  │    有文本层？ ──是──→ 直接提取（pdfplumber）
  │              ──否──→ 进入 Stage 1
  │
  ├─ Stage 1: OCR 识别 ──── ocr_pdf.py
  │    pypdfium2 渲染 2x 位图 → pytesseract 识别
  │    逐页输出 page_XXXX.txt + _progress.json 断点续传
  │
  ├─ Stage 2: 章节定位 ──── find_chapters.py
  │    低分辨率快速扫描 → 正则匹配章节标题 → 输出 page_map.txt
  │
  ├─ Stage 3: 页面合并 ──── merge_chapters.py
  │    按 chapter-map.json 合并 page 文件为 chapter 文件
  │
  ├─ Stage 4: 纠错清理 ──── ocr_cleanup.py
  │    Pass 1: 结构清理（页码标记、孤立数字、乱码符号）
  │    Pass 2: 字符级纠错（自定义字典）
  │    Pass 3: 语义修复（正则模式）
  │    + 自动备份 + 修改日志
  │
  └─ Stage 5: 质量验证 ──── ocr_cleanup.py --verify
       纠错前后对比统计 → 输出质量报告
```

## 使用流程

### 快速开始（全自动）
```bash
# 1. 检测 PDF 类型
python scripts/detect_text_layer.py input.pdf --out output_dir/

# 2. 如果需要 OCR（检测脚本会提示）
python scripts/ocr_pdf.py input.pdf output_dir/ --scale 2.0

# 3. 定位章节
python scripts/find_chapters.py input.pdf --out chapter_map.json

# 4. 合并为章节文件
python scripts/merge_chapters.py output_dir/ chapter_map.json --out chapters/

# 5. 纠错清理
python scripts/ocr_cleanup.py chapters/ --dict references/dictionaries/chinese-marxist.json

# 6. 验证
python scripts/ocr_cleanup.py chapters/ --verify
```

### 有文本层的 PDF（无需 OCR）
```bash
# Stage 0 检测到文本层后，直接提取
python scripts/detect_text_layer.py input.pdf --out output_dir/ --extract
# 输出 page_XXXX.txt + combined.txt
```

## 脚本说明

| 脚本 | 功能 | 关键参数 |
|------|------|---------|
| `detect_text_layer.py` | 检测 PDF 是否有文本层，有则直接提取 | `--extract` 直接提取文本 |
| `ocr_pdf.py` | 通用 OCR，逐页识别 + 断点续传 | `--scale` 渲染倍率（默认 2.0） |
| `find_chapters.py` | 快速扫描定位章节边界 | `--pattern` 自定义章节标题正则 |
| `merge_chapters.py` | 按映射表合并页面为章节 | 接受 JSON 映射文件 |
| `ocr_cleanup.py` | 多 pass 纠错清理 + 质量验证 | `--dict` 自定义纠错字典, `--verify` 仅验证 |

## 纠错字典系统

纠错字典是 Stage 4 的核心，采用 JSON 格式，分三类：

```json
{
  "char_fixes": {
    "思格斯": "恩格斯",
    "马克恩": "马克思",
    "次本家": "资本家"
  },
  "pattern_fixes": [
    {"pattern": "&[a-z0-9]+", "replacement": ""},
    {"pattern": "——.*?PDF.*?——", "replacement": ""}
  ],
  "quote_fixes": {
    "\\u201c": "'",
    "\\u201d": "'"
  }
}
```

### 内置字典

| 字典文件 | 适用领域 | 条目数 | 典型纠错 |
|---------|---------|-------|---------|
| `chinese-marxist.json` | 中文马克思主义文献 | 15+ | 资→次/卖/姿, 恩→思, 币→布 |
| `general-chinese.json` | 通用中文 OCR | 10+ | 常见形近字 |

### 自定义字典

针对新书的 OCR 错误模式，建议流程：
1. 先用 `--verify` 模式扫描，查看常见错误
2. 采样检查 5-10 页，人工识别系统性错误
3. 构建字典 JSON 文件
4. 运行 `--dry-run` 预览纠错效果
5. 确认后执行实际纠错

## 断点续传机制

`ocr_pdf.py` 通过 `_progress.json` 实现断点续传：

```json
{
  "completed": [0, 1, 2, ..., 199],
  "current_page": 199,
  "done": false
}
```

每 20 页自动保存进度。中断后重新运行同一命令即可从断点继续。

## 章节定位策略

`find_chapters.py` 采用两阶段策略：

1. **快速扫描**：低分辨率（0.8x）渲染，只 OCR 页面顶部 1/3 区域（章节标题通常在此），用正则 `第[一二三四五六七八九十\d]+[篇章]` 检测
2. **精确验证**：对检测到的章节边界页，全页 OCR 确认

输出 `chapter_map.json`：
```json
[
  {"filename": "0000_preface.txt", "start_page": 14, "end_page": 48, "title": "序言"},
  {"filename": "0001_ch01.txt", "start_page": 48, "end_page": 100, "title": "第一章 货币资本的循环"}
]
```

## 质量验证指标

`ocr_cleanup.py --verify` 输出以下指标：

| 指标 | 说明 | 健康阈值 |
|------|------|---------|
| `page_markers` | 残留页码标记数 | 0 |
| `garbled_symbols` | 乱码符号数 | < 5 |
| `line_no_artifacts` | 孤立行号数 | < 10 |
| `smart_quotes` | 残留智能引号数 | 0 |
| `avg_chars_per_page` | 每页平均字数 | 300-1500 |

## 与 book-deconstruction skill 的衔接

本 skill 是 `book-deconstruction` 的前置依赖：

```
ocr-pipeline（本 skill）          book-deconstruction
  PDF → 文本文件 ──────────────→ 文本 → 知识条目 → 知识库 skill
                                  Phase 0: 文本获取（调用本 skill）
                                  Phase 1-4: 拆解流水线
```

在 `book-deconstruction` 的 Phase 0（文本获取）中，如果输入是扫描版 PDF，应先调用本 skill 完成文本数字化，再进入拆解流程。

## 边缘情况

| 情况 | 处理 |
|------|------|
| PDF 既有文本层又有扫描页 | 混合模式：文本层页面直接提取，扫描页走 OCR |
| PDF 页面旋转 | pypdfium2 自动处理旋转，无需额外操作 |
| 竖排古文 | Tesseract 不支持竖排，需先旋转或使用专用引擎 |
| 图表/公式密集 | OCR 质量会下降，建议人工校对关键页面 |
| 超长 PDF（1000+页） | 断点续传机制确保可中断恢复，建议分批处理 |
| 多栏排版 | Tesseract 可能混淆栏序，需人工检查 |
