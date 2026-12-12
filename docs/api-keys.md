# 自带 API Key 翻译：申请与填写说明

文档工具箱的翻译兼容所有 OpenAI 风格接口。选一家服务商申请 API Key，
填进工具箱就能用云端大模型翻译，质量最好。也可以不花钱：
本地 Ollama 免费离线（见 [ollama.md](ollama.md)），或 Muse 空间版免费翻译（见 [../PROMPT.md](../PROMPT.md)）。

> 价格与免费额度核实于 2026-12-12，变化很快，**以各官网/控制台当前显示为准**。

## 在工具箱里填 Key（四步）

1. 在服务商网站注册并创建 API Key（入口见下表），复制那串 `sk-` 开头的密钥。
2. 打开工具箱「文档翻译」页，展开「翻译接口设置」。
3. 选服务商预设：接口地址和模型名自动填好；把 Key 粘进去（豆包还要把模型名改成你的推理接入点 ID）。
4. 上传文件点「开始翻译」。设置存在浏览器里，下次不用重填。

**隐私**：Key 只保存在你的浏览器（localStorage），经本机后端转发给服务商；
翻译时原文句子发送到你选的服务商。Key 不经过作者的任何服务器，请勿把 Key 发给任何人或写进公开代码。

## 各服务商一览

| 服务商 | 申请入口 | 工具箱预设（接口地址 / 模型） | 免费额度（核实于 2026-12-12） | 计费方式 |
|---|---|---|---|---|
| DeepSeek | platform.deepseek.com | `https://api.deepseek.com/v1` / `deepseek-chat` | 无免费额度说明，充值后按量用（以官网为准） | 按 token：约 $0.30/百万输入、$1.20/百万输出（高峰价，闲时半价） |
| 通义千问（阿里云百炼） | bailian.console.aliyun.com | `https://dashscope.aliyuncs.com/compatible-mode/v1` / `qwen-plus` | 新用户大额免费 token（第三方记录约 7000 万、90 天有效，需实名认证，以控制台为准） | 按 token：qwen-plus 约 ¥2/百万输入、¥6/百万输出（以官网为准） |
| 豆包（火山方舟） | console.volcengine.com/ark | `https://ark.cn-beijing.volces.com/api/v3` / 填推理接入点 ID（ep-…） | 新用户每模型约 50 万 token 体验额度（需手动开启安心体验，以控制台为准） | 按 token：主力模型输入约 ¥3–6/百万、输出约 ¥15–30/百万（以官网为准） |
| Kimi（月之暗面） | platform.kimi.com（国内） | `https://api.moonshot.cn/v1` / `kimi-k3.1-pro` | 无免费额度，需先充值（最低约 $1/等值人民币，累计充值达 $5 送 $5 券，以官网为准） | 按 token：kimi-k3.1-pro 约 ¥13/百万输入、¥68/百万输出（以官网为准） |
| 智谱 GLM | open.bigmodel.cn | `https://open.bigmodel.cn/api/paas/v4` / `glm-4-flash` | glm-4-flash 等 Flash 模型官方定价页标「免费」长期可用（有并发限制，以官网为准） | 免费模型 0 元；付费模型按 token（如 GLM-4-Plus 约 ¥5/百万输入、¥15/百万输出） |
| OpenAI | platform.openai.com | `https://api.openai.com/v1` / `gpt-4o-mini` | 无长期免费额度，预付费按量用 | 按 token：gpt-4o-mini $0.15/百万输入、$0.60/百万输出 |

## 怎么选

- **想零成本先试**：智谱 glm-4-flash（免费）或通义千问新用户免费额度；或本地 Ollama。
- **便宜量大**：DeepSeek，一份几页的文档通常几分钱量级。
- **质量优先 / 合同技术文档**：通义 qwen-plus 以上、豆包主力模型、OpenAI，或 Muse 空间版。
- 注意各家免费额度多为限时/一次性，额度用完可能自动转按量付费，
  建议在控制台开启「额度用完即停」或设置消费上限，避免意外账单。

## 常见问题

**报错 401 / 鉴权失败**：Key 填错、或 Key 与接口地址不匹配（各家 Key 不能混用，Kimi 国内/国际平台的 Key 也不互通）。
**报错模型不存在**：模型名填错或已下线，到服务商控制台看当前模型列表，改成准确名字。
**翻译中途失败**：多为余额不足或限流；查控制台余额与用量，稍后重试。
