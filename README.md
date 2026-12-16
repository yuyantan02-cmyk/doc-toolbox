# 文档工具箱 Doc Toolbox

> A local-first document toolbox: rigorous sentence-by-sentence translation (PDF / Word / Excel, 100+ languages, one file to many languages), image-to-PDF, scan-to-PDF with stackable enhancement filters, PDF merging, and lossless PDF compression. Files are processed on your own machine.

一个本地运行的文档处理工具：**逐句严谨翻译**（PDF / Word / Excel，100+ 语言、一档多译）、**图片转 PDF**、**扫描 PDF**（四滤镜可叠加）、**PDF 合并**、**PDF 无损压缩**。
文件只在本机处理，不上传到任何服务器（翻译时原文句子发送到你自己配置的大模型接口）。

## 功能

### 🌐 文档翻译
- 支持 **PDF / Word(.docx) / Excel(.xlsx)**，100+ 种语言互译（常用档最稳，小语种建议复核）
- **一档多译**：一份文件同时选最多 5 个目标语言，每种语言导出一份独立文件（文件名带语言代码，如 `报告-译文-en.pdf`）
- **逐句翻译**：以句为单位编号翻译、一一对应，不合并、不漏句；数字、术语、专有名词保持一致
- **保留版式**：PDF 原位替换译文（字号自动适配）；Word 保留样式与表格；Excel 只翻文字，公式与数字不动
- 单文件上限 70MB

### 🖼️ 图片转 PDF
- 多图拖拽上传、缩略图预览、排序，每图一页合并为一个 PDF
- 图片**原样嵌入、不重新压缩**，画质零损失
- 页面尺寸可选原图尺寸或 A4 适配；最多 50 张，全部图片合计不超过 70MB

### 📷 扫描 PDF
- 文档照片多图上传、缩略图预览、排序，每张一页合成扫描 PDF
- 四个增强滤镜**可任意叠加多选**（对比增强 / 灰度提升 / 黑白强化 / 边缘锐化），
  按固定顺序依次生效，界面实时预览就是最终效果
- 页面尺寸可选 A4 适配或原图尺寸；最多 50 张，全部照片合计不超过 70MB

### 🧩 PDF 合并
- 2–20 个 PDF 按列表顺序合并成一个，箭头调整顺序，页面内容原样保留
- 全部文件合计不超过 70MB；加密或损坏的文件会明确报出文件名

### 🗜️ PDF 压缩
- 单文件上限 70MB
- **无损压缩**（默认）：不降低图片分辨率、不有损重编码，图片逐字节不变，绝不变马赛克；
  只清理冗余对象、优化流压缩、子集化字体
- **均衡压缩**（可选）：图片适度重编码，体积更小，画质轻微影响、肉眼基本看不出
- 诚实说明：无损能压多少取决于原文件本身，已优化过的文件降幅较小；结果永不比原文件大

## 三种用法

翻译需要一个大模型「大脑」，图片转 PDF、扫描 PDF、PDF 合并和 PDF 压缩不需要、永远免费。三种用法区别只在翻译的大脑从哪来：

| | ① Muse 内部署 | ② 本地 Ollama | ③ 自带 API Key |
|---|---|---|---|
| 形态 | Muse 空间版（网页界面） | 本地软件 / 源码运行 | 本地软件 / 源码运行 |
| 翻译费用 | 免费，不用 Key | 免费、离线 | 按量付费或用免费额度 |
| 翻译质量 | 高（Muse 逐句翻译） | 取决于本地模型（7b 可用） | 高（云端大模型） |
| 需要准备 | Muse 账号 | 装 Ollama + 下载模型 | 申请服务商 API Key |
| 说明文档 | [PROMPT.md](PROMPT.md) | [docs/ollama.md](docs/ollama.md) | [docs/api-keys.md](docs/api-keys.md) |

- **① Muse 内部署**：把 [PROMPT.md](PROMPT.md) 整段复制进 Muse，它会为你生成同款空间版，上传文件在空间内自动翻译、直接下载。
- **② 本地 Ollama**：完全免费离线，文件不出电脑。Windows / Mac 都要装 Ollama，见 [docs/ollama.md](docs/ollama.md)；界面里有「检测我的电脑」按钮，自动推荐适合你内存的模型档位。
- **③ 自带 API Key**：兼容所有 OpenAI 风格接口——DeepSeek、通义千问、豆包、Kimi、智谱、OpenAI 等，申请与费用见 [docs/api-keys.md](docs/api-keys.md)。

## 快速开始

### Windows 软件版（推荐普通用户）

到 [Releases](https://github.com/yuyantan02-cmyk/doc-toolbox/releases) 下载 `doc-toolbox.exe`，双击运行，浏览器会自动打开工具箱界面。无需安装 Python。
（exe 由 GitHub Actions 云端自动打包，见 `.github/workflows/build-windows.yml`。）
首次双击若被 Windows SmartScreen 拦截，点「更多信息」→「仍要运行」即可（软件未签名）。
退出：关闭浏览器不会退出程序，请在任务管理器结束 `doc-toolbox.exe`。

### 源码运行

需要 Python 3.10+。

```bash
git clone https://github.com/yuyantan02-cmyk/doc-toolbox.git
cd doc-toolbox
pip install -r requirements.txt
python run.py
```

浏览器打开 http://localhost:8000 即可使用。

### Docker

```bash
docker build -t doc-toolbox .
docker run -p 8000:8000 doc-toolbox
```

Docker 镜像内置 Noto CJK 字体，PDF 中文译文开箱可用。想部署成公开网站见 [docs/render.md](docs/render.md)。

### 配置翻译接口

在界面「翻译接口设置」里选服务商预设、填 API Key 即可（Ollama 本地版 Key 留空）。
各服务商的申请入口、免费额度与价格见 [docs/api-keys.md](docs/api-keys.md)。

### PDF 中文译文字体

PDF 译文含中日韩文字时需要 CJK 字体，程序按顺序查找：
环境变量 `DOC_TOOLBOX_FONT` → 项目 `fonts/` 目录 → 系统字体（Windows 微软雅黑 / macOS 苹方 / Linux Noto）。
Windows 软件版直接用系统微软雅黑，无需额外准备。找不到时，把 [Noto Sans CJK](https://github.com/notofonts/noto-cjk) 的 TTF 放进 `fonts/` 即可。

## 命令行用法

```bash
# 翻译（接口参数也可走环境变量 DOC_TOOLBOX_BASE_URL / DOC_TOOLBOX_API_KEY / DOC_TOOLBOX_MODEL）
python -m app.cli translate 合同.pdf --to en \
  --base-url https://api.deepseek.com/v1 --api-key sk-xxx --model deepseek-chat

# 图片转 PDF
python -m app.cli image2pdf 1.jpg 2.png -o 合并.pdf        # 加 --a4 为 A4 页面

# PDF 压缩（默认无损，--balanced 为均衡）
python -m app.cli compress 大文件.pdf

# 扫描 PDF（滤镜可叠加：contrast,grayscale,bw,sharpen；默认 A4，--original 为原图尺寸）
python -m app.cli scan 照片1.jpg 照片2.jpg --filters contrast,bw,sharpen

# PDF 合并（按顺序）
python -m app.cli merge 1.pdf 2.pdf 3.pdf -o 合并.pdf
```

## 更新提醒

软件打开时会自动查一次 GitHub 最新 Release（当前版本 v1.1.0）：有新版会在页面顶部显示横幅，点一下跳到 GitHub 下载新版 exe 覆盖即可。无网或查询失败时静默跳过，不影响使用；检查只向 GitHub 发一个公开请求，不上传任何文件和数据。Muse 空间版同理：有新版时横幅提醒去 GitHub 复制新版 PROMPT 重新生成。

## 限制说明

- 文档翻译、PDF 压缩：单文件上限 70MB；图片转 PDF / 扫描 PDF：最多 50 张、全部合计不超过 70MB；PDF 合并：2–20 个、全部合计不超过 70MB
- 一档多译一次最多 5 个目标语言
- 扫描版 PDF（纯图片、无文字层）暂不支持翻译，需要先 OCR
- PDF 译文为阿拉伯语 / 希伯来语（RTL）、泰语、印地语等文字时，版式支持有限，建议译成 Word 再处理
- Word 段落内混合格式（局部加粗等）会统一为段落首个 run 的格式
- 任务保存在内存中，重启服务后任务列表清空（本地单机工具定位）

## 隐私说明

- 文件只在本机处理：图片转 PDF、扫描 PDF、PDF 合并、PDF 压缩全程离线；翻译时只有原文句子发送到**你自己配置**的大模型接口（云端服务商或本地 Ollama）
- API Key 只保存在你的浏览器（localStorage）里，经本机后端转发给服务商，不落盘、不经过作者的任何服务器
- 本项目不收集账号、统计或遥测数据

## 需要 Muse？

空间版（免费翻译、不用 API Key）是在 [Muse](https://muse.ai) 里使用的：
把 [PROMPT.md](PROMPT.md) 复制进 Muse 即可生成同款工具。
需要 Muse 或部署协助，可以通过抖音私信联系作者：【抖音号待填】

## 反馈与技术支持

问题、建议、bug 请到 [GitHub Issues](https://github.com/yuyantan02-cmyk/doc-toolbox/issues) 提，
附上截图和报错信息处理更快。

## 项目结构

```
doc-toolbox/
├── run.py               # 源码启动入口
├── desktop.py           # Windows 软件版入口（打包用）
├── doc-toolbox.spec     # PyInstaller 打包配置
├── app/
│   ├── main.py          # FastAPI 后端（任务接口、电脑检测）
│   ├── engine.py        # 文档提取 / 译文回填引擎
│   ├── translator.py    # 逐句翻译（OpenAI 兼容接口）
│   ├── pdftools.py      # 图片转 PDF / 扫描增强 / PDF 合并 / PDF 压缩
│   └── cli.py           # 命令行
├── static/index.html    # 前端界面（无外部依赖，离线可用）
├── docs/                # Ollama / API Key / Render 说明
├── fonts/               # 可放 CJK 字体
└── tests/smoke_test.py  # 冒烟测试（含模拟翻译接口）
```

## 测试

```bash
python tests/smoke_test.py
```

用本地模拟的 OpenAI 兼容接口跑通翻译全流程，并验证无损压缩后图片逐字节不变、扫描四滤镜叠加、PDF 合并页序（共 24 项检查）。

## 协议

[MIT](LICENSE)
