# 本地免费翻译：Ollama 使用说明（Windows / Mac）

文档工具箱的翻译需要一个大模型「大脑」。不想填 API Key、不想付费，
可以用 [Ollama](https://ollama.com) 在自己电脑上免费、离线运行开源模型。
图片转 PDF、PDF 压缩不需要模型，永远免费；只有翻译需要这一步。

> **Mac 用户同样要装 Ollama**，和 Windows 没有区别：免费本地翻译在所有
> 系统上都靠 Ollama + 本地模型。区别只是安装包不同（Mac 是 .dmg），
> 拉模型的命令完全一样。不想装 Ollama 就填云端 API Key，二选一。

> 流程已于 2026-12-12 在 Linux 沙盒实测跑通（Ollama v0.40.22），
> 终端记录与译文样例见 [ollama-evidence/](ollama-evidence/)。
> 实测机内存紧张，只用了最小的 qwen2.5:0.5b（397 MB）验证流程；
> Windows 正式使用推荐 qwen2.5:7b，质量明显更好，见下方硬件要求。

## 一、安装 Ollama（一次）

### Windows

1. 打开 https://ollama.com ，点 Download，下载 Windows 安装包 `OllamaSetup.exe`。
2. 双击安装，一路下一步。装完后 Ollama 会在系统托盘（任务栏右下角）常驻运行，
   开机自启，不需要再手动启动。
3. 验证：按 `Win + R` 输入 `cmd` 回车，在黑色窗口里输入：

   ```bat
   ollama --version
   ```

   显示版本号（如 `client version is 0.40.x`）即安装成功。

### Mac

1. 打开 https://ollama.com ，点 Download，下载 Mac 版 `Ollama.dmg`。
2. 打开 .dmg，把 Ollama 拖进「应用程序」文件夹，启动一次；
   菜单栏出现 Ollama 图标即在运行，之后开机自启。
3. 验证：打开「终端」（启动台搜 Terminal），输入：

   ```bash
   ollama --version
   ```

   显示版本号即安装成功。苹果芯片（M 系列）统一内存可直接当显存用，
   16GB 内存跑 qwen2.5:7b 速度不错。

## 二、下载翻译模型（一次）

在同一个命令行窗口执行（约 4.7 GB，下载速度取决于网速）：

```bat
ollama pull qwen2.5:7b
```

看到进度走完、`success` 即完成。确认模型在列表里：

```bat
ollama list
```

```
NAME          ID              SIZE
qwen2.5:7b    ...             4.7 GB
```

内存不够 16 GB 的电脑可以换小一号的模型（质量相应下降）：

| 模型 | 大小 | 建议内存 | 说明 |
|---|---|---|---|
| qwen2.5:7b | 约 4.7 GB | 16 GB | 推荐，翻译质量可用 |
| qwen2.5:3b | 约 1.9 GB | 8 GB | 折中 |
| qwen2.5:1.5b | 约 1.0 GB | 8 GB | 勉强可用，需人工复核 |
| qwen2.5:0.5b | 397 MB | 4 GB | 仅验证流程，质量有限 |

## 三、在文档工具箱里使用

1. 打开文档工具箱，切到「文档翻译」。
2. 展开「翻译接口设置」，服务商预设选 **Ollama（本地免费）**。
   接口地址会自动填 `http://localhost:11434/v1`，模型名填你拉的模型，
   如 `qwen2.5:7b`；API Key 留空。
3. 上传文档、选目标语言，点「开始翻译」。
4. 等任务完成，点下载拿到译文文件（如 `报告-zh-CN.docx`）。
   一档多译时每个语言各出一个文件。

全程在本机运行：文件不出电脑，断网也能翻，不产生任何费用。

## 四、速度与质量预期（实测）

2026-12-12 沙盒实测（4 核 CPU、qwen2.5:0.5b 小模型，仅验证流程）：

- 拉模型：397 MB，2 分 52 秒（约 2.3 MB/s，取决于网速）。
- 首次翻译一句：9.9 秒（含模型加载进内存）；模型加载后明显变快。
- 一份 5 句的英文 docx 全程约 16 秒完成。
- 译文样例：

  > Product Update Notice → 产品更新通知
  > The new version improves battery life by 20 percent.
  > It also fixes a charging bug reported last month.
  > → 新版本提高了电池寿命的20%。还修复了上个月报告的充电问题。
  > Please update your device before Friday. → 请在周五更新您的设备。

  小模型有小毛病（「寿命的20%」语序、「周五」漏了「前」），
  正式文档请用 qwen2.5:7b 并人工复核；合同、技术文档等严谨场景
  建议用云端大模型（填 API Key）或译后校对。

Windows 上用 qwen2.5:7b、普通 CPU 时，大致每句几秒到十几秒；
有 NVIDIA 显卡会自动加速。长文档（几百句）请预留几分钟到几十分钟。

## 五、常见问题

**点翻译报错「连不上 / Connection refused」**
Ollama 没在运行。Windows 看任务栏托盘、Mac 看菜单栏有没有 Ollama 图标；
没有就打开 Ollama 应用，或在命令行执行 `ollama serve`。浏览器打开
http://localhost:11434 能看到 `Ollama is running` 即正常。

**报错模型不存在 / model not found**
模型没拉，或工具箱里模型名填错。先 `ollama list` 看准确名字，
再执行 `ollama pull qwen2.5:7b`，工具箱里填一模一样的名字。

**翻译很慢 / 电脑卡**
模型对内存要求高。关掉占内存的软件，或换小模型（3b / 1.5b）；
任务管理器里内存长期 90% 以上就是内存不够。

**下载模型中断**
重新执行 `ollama pull qwen2.5:7b`，支持断点续传。

**想删掉模型腾空间**

```bat
ollama rm qwen2.5:7b
```

卸载 Ollama 本身：Windows 设置 → 应用 → Ollama → 卸载，模型文件默认在
`C:\Users\<你的用户名>\.ollama`；Mac 把「应用程序」里的 Ollama 移到废纸篓，
模型文件在 `~/.ollama`。卸载后可手动删除对应文件夹腾空间。

## 六、实测环境说明

- 实测：Linux 沙盒（8 GB 内存、可用约 300 MB、4 核），手动解压官方
  `ollama-linux-amd64.tar.zst`（1.6 GB，含 GPU 库；CPU 运行只需其中约 81 MB），
  `ollama serve` 后台运行，模型目录指向工作区。
- 接口验证：`POST http://127.0.0.1:11434/v1/chat/completions`
  （OpenAI 兼容格式），请求/响应原文见
  [ollama-evidence/06-curl-request.json](ollama-evidence/06-curl-request.json) 与
  [06-curl-response.json](ollama-evidence/06-curl-response.json)。
- 工具箱验证：后端 `python run.py`（127.0.0.1:8000），
  `POST /api/translate`，base_url 指向 Ollama、model=qwen2.5:0.5b，
  任务约 16 秒完成，原文与译文见
  [ollama-evidence/10-result-text.txt](ollama-evidence/10-result-text.txt)。
- 界面截图：实测环境无浏览器，未能截工具箱界面图；保存了首页 HTML
  （[08-homepage.html](ollama-evidence/08-homepage.html)）与终端记录图
  （[11-terminal-record.png](ollama-evidence/11-terminal-record.png)）。
  Windows 版界面截图请在 Windows 上补拍：Ollama 托盘图标、
  `ollama pull` 命令行窗口、工具箱翻译接口设置选 Ollama 预设处。
