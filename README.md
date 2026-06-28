# OCR Pipeline

> 将扫描版 PDF 转化为高质量可拆解文本的六阶段流水线。
> 核心引擎：Tesseract OCR（pytesseract 封装）+ pypdfium2 渲染 + pdfplumber 文本层检测。

## 功能

- **格式检测**：自动判断 PDF 是否有文本层，有则直接提取，无则走 OCR
- **OCR 识别**：pypdfium2 渲染 + Tesseract `chi_sim+eng` 中英混排识别，支持断点续传
- **章节定位**：低分辨率快速扫描，正则匹配章节标题，自动生成章节映射
- **页面合并**：按章节映射将逐页文件合并为章节文件
- **多 pass 纠错**：结构清理 → 字符级纠错（自定义字典）→ 语义正则修复
- **质量验证**：纠错前后对比统计，输出健康度报告

## 六阶段流水线

```
PDF 输入
  ├─ Stage 0: 格式检测 ──── detect_text_layer.py
  ├─ Stage 1: OCR 识别 ──── ocr_pdf.py
  ├─ Stage 2: 章节定位 ──── find_chapters.py
  ├─ Stage 3: 页面合并 ──── merge_chapters.py
  ├─ Stage 4: 纠错清理 ──── ocr_cleanup.py
  └─ Stage 5: 质量验证 ──── ocr_cleanup.py --verify
```

## 快速开始

```bash
# 安装依赖
pip install pytesseract pypdfium2 pdfplumber Pillow
# 安装 Tesseract OCR 引擎 + 中文语言包 chi_sim

# 1. 检测 PDF 类型
python scripts/detect_text_layer.py input.pdf --out output/

# 2. OCR（如果需要）
python scripts/ocr_pdf.py input.pdf output/ --scale 2.0

# 3. 定位章节
python scripts/find_chapters.py input.pdf --out chapter_map.json

# 4. 合并章节
python scripts/merge_chapters.py output/ chapter_map.json --out chapters/

# 5. 纠错清理
python scripts/ocr_cleanup.py chapters/ --dict references/dictionaries/chinese-marxist.json

# 6. 验证
python scripts/ocr_cleanup.py chapters/ --verify
```

## 纠错字典

内置两套字典：

| 字典 | 适用领域 | 条目数 |
|------|---------|-------|
| `general-chinese.json` | 通用中文 OCR | 10+ |
| `chinese-marxist.json` | 中文马克思主义文献 | 30+ |

自定义字典指南见 `references/dictionary-design.md`。

## 与 book-deconstruction 的关系

本 skill 是 [book-deconstruction](https://github.com/Yuki-0079/book-deconstruction) 的前置依赖：

```
ocr-pipeline                    book-deconstruction
PDF → 清洁文本 ──────────────→  文本 → 知识条目 → 知识库 skill
```

## 目录结构

```
ocr-pipeline/
├── SKILL.md                          # 主编排文件
├── README.md                         # 本文件
├── scripts/
│   ├── detect_text_layer.py          # Stage 0: 格式检测
│   ├── ocr_pdf.py                    # Stage 1: OCR 识别
│   ├── find_chapters.py              # Stage 2: 章节定位
│   ├── merge_chapters.py             # Stage 3: 页面合并
│   ├── ocr_cleanup.py                # Stage 4-5: 纠错 + 验证
│   └── requirements.txt              # 依赖说明
└── references/
    ├── ocr-workflow.md               # 完整工作流规范
    ├── dictionary-design.md          # 纠错字典设计指南
    └── dictionaries/
        ├── general-chinese.json      # 通用中文字典
        └── chinese-marxist.json      # 马克思主义文献字典
```

## 技术栈

| 组件 | 作用 |
|------|------|
| [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) | 文字识别引擎 |
| [pytesseract](https://github.com/madmaze/pytesseract) | Tesseract 的 Python 封装 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | PDF 页面渲染为位图 |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | PDF 文本层检测与提取 |
| [Pillow](https://python-pillow.org/) | 图像处理 |

## 版本历史

- v1.0 (2026-06-28): 初始版本，从 OpenCode 书籍拆解工作流中提取并通用化
