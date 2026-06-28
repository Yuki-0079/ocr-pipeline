# OCR 工作流完整规范

> 本文档是 OCR 管线的完整操作手册，从 PDF 输入到可拆解文本输出的每一步。

## 前提条件

### 系统依赖

1. **Tesseract OCR 引擎**
   - Windows: `choco install tesseract` 或从 [UB-Mannheim Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) 安装
   - 安装后需设置 `TESSDATA_PREFIX` 环境变量指向 tessdata 目录
   - 确认中文语言包已安装：`tesseract --list-langs` 应包含 `chi_sim`

2. **Python 3.10+**
   - `pip install pytesseract pypdfium2 pdfplumber Pillow`

### 验证安装
```bash
python -c "import pytesseract; print(pytesseract.get_tesseract_version())"
python -c "import pypdfium2; print('pypdfium2 OK')"
python -c "import pdfplumber; print('pdfplumber OK')"
```

## 阶段详解

### Stage 0: 格式检测

**目标**：判断 PDF 是否有文本层，决定走直接提取还是 OCR 路径。

**原理**：用 pdfplumber 尝试提取前 3 页文本，若任意一页提取文本 > 50 字符，判定有文本层。

```bash
python scripts/detect_text_layer.py input.pdf --out output/
# 输出: TEXT_LAYER: YES/NO
```

**有文本层** → 直接提取：
```bash
python scripts/detect_text_layer.py input.pdf --out output/ --extract
# 输出: page_XXXX.txt + combined.txt
```

**无文本层** → 进入 Stage 1。

**边缘情况**：
- 混合 PDF（部分页有文本层，部分是扫描）：Stage 0 可能误判。如果 OCR 结果某些页明显比其他页好，检查是否混合 PDF。
- 加密 PDF：需先解密 `qpdf --decrypt input.pdf output.pdf`

### Stage 1: OCR 识别

**目标**：逐页识别扫描版 PDF，输出文本文件。

**技术栈**：pypdfium2（渲染位图）→ pytesseract（文字识别）

**关键参数**：
- `--scale 2.0`：渲染倍率。2x 是质量与速度的平衡点。1.5x 更快但质量下降，3x 质量更好但慢 2.25 倍。
- `--lang chi_sim+eng`：中英混排识别。纯英文书可用 `--lang eng`。
- `--batch-size 20`：每 20 页保存一次进度。

```bash
python scripts/ocr_pdf.py input.pdf output/ --scale 2.0
```

**断点续传**：中断后重新运行同一命令，自动从 `_progress.json` 恢复。

**输出**：`page_0001.txt`, `page_0002.txt`, ..., `_progress.json`

**性能参考**（2x scale, chi_sim+eng）：
- 100 页：~15 分钟
- 500 页：~75 分钟
- 1000 页：~2.5 小时

### Stage 2: 章节定位

**目标**：自动检测 PDF 的章节边界，生成章节映射表。

**策略**：低分辨率（0.8x）渲染，只 OCR 页面顶部 1/3 区域，用正则匹配章节标题。

```bash
python scripts/find_chapters.py input.pdf --out chapter_map.json
```

**默认正则**：`第[一二三四五六七八九十百千\d]+[篇章]|序言|序\s*$|说明|前言|附录|索引|名目|目录|后记|跋`

**自定义正则**（适用于非中文章节格式）：
```bash
# 英文书籍
python scripts/find_chapters.py input.pdf --pattern "Chapter\s+\d+|Preface|Introduction|Appendix"

# 全页扫描模式（更准确但更慢）
python scripts/find_chapters.py input.pdf --full-scan
```

**输出**：
- `chapter_map.json`：机器可读的章节映射
- `chapter_map_report.txt`：人工审阅的逐页报告

**人工校对**：自动检测不可能 100% 准确，务必检查 `chapter_map_report.txt` 中标记为 `>>>` 的页面，手动修正 `chapter_map.json` 中的页码。

### Stage 3: 页面合并

**目标**：按章节映射将逐页文件合并为章节文件。

```bash
python scripts/merge_chapters.py output/ chapter_map.json --out chapters/
```

**输入**：Stage 1 的 `page_XXXX.txt` + Stage 2 的 `chapter_map.json`

**输出**：`0000_ch00.txt`, `0001_ch01.txt`, ...

### Stage 4: 纠错清理

**目标**：系统性地修复 OCR 系统性错误。

**三 pass 架构**：

| Pass | 名称 | 修复内容 | 数据来源 |
|------|------|---------|---------|
| 1 | 结构清理 | 页码标记、孤立数字、乱码符号、破折号、空行 | 内置规则 |
| 2 | 字符纠错 | 形近字、人名、术语 | 纠错字典 JSON |
| 3 | 语义修复 | 正则模式、标点间距、章节标题换行 | 字典 + 内置规则 |

**使用内置字典**：
```bash
# 通用中文字典
python scripts/ocr_cleanup.py chapters/

# 马克思主义文献专用字典
python scripts/ocr_cleanup.py chapters/ --dict references/dictionaries/chinese-marxist.json
```

**预览模式**（不修改文件）：
```bash
python scripts/ocr_cleanup.py chapters/ --dry-run
```

**自定义字典构建流程**：

1. 先用通用字典清理一遍
2. 用 `--verify` 查看残留问题
3. 采样检查 5-10 页，人工识别系统性错误
4. 创建自定义字典 JSON：
```json
{
  "char_fixes": {
    "错字1": "正确字1",
    "错字2": "正确字2"
  },
  "pattern_fixes": [
    {"pattern": "正则表达式", "replacement": "替换文本"}
  ],
  "quote_fixes": {
    "\u201c": "'"
  }
}
```
5. 用自定义字典运行清理
6. 再次 `--verify` 确认

**安全机制**：
- 自动备份到 `<text_dir>_backup/`
- 修改日志记录到 `ocr_fixes_log.json`
- 每个 pass 的修改独立统计

### Stage 5: 质量验证

```bash
python scripts/ocr_cleanup.py chapters/ --verify
```

**输出指标**：

| 指标 | 说明 | 健康阈值 |
|------|------|---------|
| `page_markers` | 残留页码标记 | 0 |
| `garbled_symbols` | 乱码符号 | < 5 |
| `line_no_artifacts` | 孤立行号 | < 10 |
| `smart_quotes` | 残留智能引号 | 0 |
| `backslash_punctuation` | 反斜杠标点 | 0 |
| `avg_chars_per_file` | 每文件平均字数 | 300-1500 |

**状态判定**：
- `CLEAN`：所有指标在健康阈值内
- `NEEDS CLEANUP`：有指标超标，需要运行清理

## 完整示例：处理一本新书

```bash
# 0. 检测格式
python scripts/detect_text_layer.py "资本论第二卷.pdf" --out dk2_pages/

# 1. OCR（如果 Stage 0 报告 NO）
python scripts/ocr_pdf.py "资本论第二卷.pdf" dk2_pages/ --scale 2.0

# 2. 定位章节
python scripts/find_chapters.py "资本论第二卷.pdf" --out dk2_chapter_map.json
# 人工检查 dk2_chapter_map_report.txt，修正 dk2_chapter_map.json

# 3. 合并章节
python scripts/merge_chapters.py dk2_pages/ dk2_chapter_map.json --out dk2_chapters/

# 4. 纠错清理
python scripts/ocr_cleanup.py dk2_chapters/ --dict references/dictionaries/chinese-marxist.json

# 5. 验证
python scripts/ocr_cleanup.py dk2_chapters/ --verify

# 现在 dk2_chapters/ 中的文本可以交给 book-deconstruction skill 拆解
```

## Tesseract OCR 错误模式参考

### 中文形近字错误（最高频）

| OCR 错误 | 正确 | 错误原因 |
|---------|------|---------|
| 思 → 恩 | 恩格斯 | 字形相似 |
| 恩 → 思 | 思想 | 字形相似 |
| 次 → 资 | 资本 | 左偏旁混淆 |
| 卖 → 资 | 资本 | 上半部分相似 |
| 姿 → 资 | 资本 | 上半部分相似 |
| 布 → 币 | 货币 | 下半部分相似 |
| 俊 → 值 | 价值 | 右半部分相似 |
| 相 → 租 | 地租 | 左偏旁混淆 |
| 广 → 产 | 生产 | 上半部分相似 |
| 迥 → 通 | 流通 | 字形相似 |
| 砷 → 础 | 基础 | 右半部分相似 |
| 彤 → 态 | 意识形态 | 字形相似 |
| 取 → 政 | 专政 | 右半部分相似 |
| 勿 → 物 | 唯物主义 | 字形相似 |
| 救 → 教 | 拜物教 | 右半部分相似 |

### 结构性错误

| 类型 | 表现 | 修复方法 |
|------|------|---------|
| 页码标记 | `—— PDF第42页 ——` | 正则删除 |
| 孤立数字 | 行首单独的数字 | 正则删除 |
| 乱码符号 | `&3`, `&al`, `BAR` | 正则删除 |
| 公式引号 | `W"` `G"` 应为 `W'` `G'` | 字符替换 |
| 智能引号 | `""''` | 统一为直引号 |
| 破折号 | `———` `----` | 统一为 `——` |

## 与 book-deconstruction skill 的衔接

```
ocr-pipeline                    book-deconstruction
─────────────                   ───────────────────
  Stage 0-5                       Phase 0: 文本获取
  PDF → 清洁文本 ──────────────→   Phase 1: 总览提取
                                  Phase 2: 章节提取
                                  Phase 3: 深度分析
                                  Phase 4: 技能组装
```

`book-deconstruction` 的 Phase 0 检测到扫描版 PDF 时，调用本 skill 完成文本数字化，输出清洁的章节文本文件，然后进入 Phase 1 总览提取。
