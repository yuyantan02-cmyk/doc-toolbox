"""逐句严谨翻译：通过 OpenAI 兼容接口调用大模型。

兼容任何提供 OpenAI 风格 /chat/completions 接口的服务，例如：
OpenAI、DeepSeek、通义千问（DashScope 兼容模式）、豆包（火山方舟）、
Kimi、智谱，以及本地 Ollama / LM Studio（完全离线免费）。

翻译策略（严谨优先）：
- 以「句」为最小单位编号翻译，一一对应，不合并、不拆分、不漏句；
- 严格提示词：忠实原文、不增删信息、数字/专有名词/术语保持一致；
- 返回条数校验，条数不对自动重试，仍失败则逐句单独翻译兜底；
- temperature=0，保证稳定。
"""
import json
import re
import time

import httpx

# 常用服务商预设（base_url 以各官网文档为准）
PROVIDER_PRESETS = [
    {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
    {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat"},
    {
        "name": "通义千问",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    {
        "name": "豆包（火山方舟）",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "",
    },
    {"name": "Kimi", "base_url": "https://api.moonshot.cn/v1", "model": "kimi-k3.1-pro"},
    {"name": "智谱 GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash"},
    {"name": "Ollama（本地免费）", "base_url": "http://localhost:11434/v1", "model": "qwen2.5:7b"},
    {"name": "自定义", "base_url": "", "model": ""},
]

# 支持的语言（界面下拉用）：代码、母语名、中文名、分组。100+ 种，
# 大模型均可翻译；严谨程度分档见 README（常用档最稳，小语种建议复核）。
LANGUAGES = [
    # 常用
    ("zh-CN", "简体中文", "简体中文", "常用"),
    ("zh-TW", "繁體中文", "繁体中文", "常用"),
    ("en", "English", "英语", "常用"),
    ("ja", "日本語", "日语", "常用"),
    ("ko", "한국어", "韩语", "常用"),
    ("fr", "Français", "法语", "常用"),
    ("de", "Deutsch", "德语", "常用"),
    ("es", "Español", "西班牙语", "常用"),
    ("pt", "Português", "葡萄牙语", "常用"),
    ("ru", "Русский", "俄语", "常用"),
    ("ar", "العربية", "阿拉伯语", "常用"),
    ("it", "Italiano", "意大利语", "常用"),
    ("nl", "Nederlands", "荷兰语", "常用"),
    # 欧洲
    ("sv", "Svenska", "瑞典语", "欧洲"),
    ("no", "Norsk", "挪威语", "欧洲"),
    ("da", "Dansk", "丹麦语", "欧洲"),
    ("fi", "Suomi", "芬兰语", "欧洲"),
    ("is", "Íslenska", "冰岛语", "欧洲"),
    ("pl", "Polski", "波兰语", "欧洲"),
    ("cs", "Čeština", "捷克语", "欧洲"),
    ("sk", "Slovenčina", "斯洛伐克语", "欧洲"),
    ("hu", "Magyar", "匈牙利语", "欧洲"),
    ("ro", "Română", "罗马尼亚语", "欧洲"),
    ("bg", "Български", "保加利亚语", "欧洲"),
    ("hr", "Hrvatski", "克罗地亚语", "欧洲"),
    ("sr", "Српски", "塞尔维亚语", "欧洲"),
    ("sl", "Slovenščina", "斯洛文尼亚语", "欧洲"),
    ("bs", "Bosanski", "波斯尼亚语", "欧洲"),
    ("mk", "Македонски", "马其顿语", "欧洲"),
    ("sq", "Shqip", "阿尔巴尼亚语", "欧洲"),
    ("uk", "Українська", "乌克兰语", "欧洲"),
    ("be", "Беларуская", "白俄罗斯语", "欧洲"),
    ("el", "Ελληνικά", "希腊语", "欧洲"),
    ("lt", "Lietuvių", "立陶宛语", "欧洲"),
    ("lv", "Latviešu", "拉脱维亚语", "欧洲"),
    ("et", "Eesti", "爱沙尼亚语", "欧洲"),
    ("ga", "Gaeilge", "爱尔兰语", "欧洲"),
    ("cy", "Cymraeg", "威尔士语", "欧洲"),
    ("eu", "Euskara", "巴斯克语", "欧洲"),
    ("ca", "Català", "加泰罗尼亚语", "欧洲"),
    ("gl", "Galego", "加利西亚语", "欧洲"),
    ("mt", "Malti", "马耳他语", "欧洲"),
    ("lb", "Lëtzebuergesch", "卢森堡语", "欧洲"),
    # 亚洲
    ("th", "ไทย", "泰语", "亚洲"),
    ("vi", "Tiếng Việt", "越南语", "亚洲"),
    ("id", "Bahasa Indonesia", "印尼语", "亚洲"),
    ("ms", "Bahasa Melayu", "马来语", "亚洲"),
    ("tl", "Tagalog", "他加禄语", "亚洲"),
    ("ceb", "Cebuano", "宿务语", "亚洲"),
    ("jw", "Basa Jawa", "爪哇语", "亚洲"),
    ("su", "Basa Sunda", "巽他语", "亚洲"),
    ("my", "မြန်မာ", "缅甸语", "亚洲"),
    ("km", "ខ្មែរ", "高棉语", "亚洲"),
    ("lo", "ລາວ", "老挝语", "亚洲"),
    ("mn", "Монгол", "蒙古语", "亚洲"),
    ("hi", "हिन्दी", "印地语", "亚洲"),
    ("bn", "বাংলা", "孟加拉语", "亚洲"),
    ("ur", "اردو", "乌尔都语", "亚洲"),
    ("ta", "தமிழ்", "泰米尔语", "亚洲"),
    ("te", "తెలుగు", "泰卢固语", "亚洲"),
    ("mr", "मराठी", "马拉地语", "亚洲"),
    ("gu", "ગુજરાતી", "古吉拉特语", "亚洲"),
    ("kn", "ಕನ್ನಡ", "卡纳达语", "亚洲"),
    ("ml", "മലയാളം", "马拉雅拉姆语", "亚洲"),
    ("pa", "ਪੰਜਾਬੀ", "旁遮普语", "亚洲"),
    ("ne", "नेपाली", "尼泊尔语", "亚洲"),
    ("si", "සිංහල", "僧伽罗语", "亚洲"),
    ("ps", "پښتو", "普什图语", "亚洲"),
    ("ku", "Kurdî", "库尔德语", "亚洲"),
    ("kk", "Қазақша", "哈萨克语", "亚洲"),
    ("ky", "Кыргызча", "吉尔吉斯语", "亚洲"),
    ("tg", "Тоҷикӣ", "塔吉克语", "亚洲"),
    ("uz", "O'zbek", "乌兹别克语", "亚洲"),
    ("az", "Azərbaycan", "阿塞拜疆语", "亚洲"),
    ("ka", "ქართული", "格鲁吉亚语", "亚洲"),
    ("hy", "Հայերեն", "亚美尼亚语", "亚洲"),
    ("bo", "བོད་སྐད", "藏语", "亚洲"),
    ("ug", "ئۇيغۇرچە", "维吾尔语", "亚洲"),
    ("dv", "ދިވެހި", "迪维希语", "亚洲"),
    ("hmn", "Hmong", "苗语", "亚洲"),
    # 中东
    ("he", "עברית", "希伯来语", "中东"),
    ("fa", "فارسی", "波斯语", "中东"),
    ("tr", "Türkçe", "土耳其语", "中东"),
    ("yi", "ייִדיש", "意第绪语", "中东"),
    # 非洲
    ("sw", "Kiswahili", "斯瓦希里语", "非洲"),
    ("am", "አማርኛ", "阿姆哈拉语", "非洲"),
    ("ha", "Hausa", "豪萨语", "非洲"),
    ("yo", "Yorùbá", "约鲁巴语", "非洲"),
    ("ig", "Igbo", "伊博语", "非洲"),
    ("zu", "isiZulu", "祖鲁语", "非洲"),
    ("xh", "isiXhosa", "科萨语", "非洲"),
    ("so", "Soomaali", "索马里语", "非洲"),
    ("mg", "Malagasy", "马达加斯加语", "非洲"),
    ("rw", "Kinyarwanda", "卢旺达语", "非洲"),
    ("st", "Sesotho", "塞索托语", "非洲"),
    ("sn", "chiShona", "绍纳语", "非洲"),
    ("wo", "Wolof", "沃洛夫语", "非洲"),
    ("ff", "Fulfulde", "富拉语", "非洲"),
    ("ti", "ትግርኛ", "提格里尼亚语", "非洲"),
    ("om", "Afaan Oromoo", "奥罗莫语", "非洲"),
    # 美洲 / 大洋洲 / 其他
    ("qu", "Runasimi", "克丘亚语", "美洲/大洋洲"),
    ("gn", "Avañe'ẽ", "瓜拉尼语", "美洲/大洋洲"),
    ("ay", "Aymar aru", "艾马拉语", "美洲/大洋洲"),
    ("ht", "Kreyòl ayisyen", "海地克里奥尔语", "美洲/大洋洲"),
    ("mi", "Te reo Māori", "毛利语", "美洲/大洋洲"),
    ("sm", "Gagana Sāmoa", "萨摩亚语", "美洲/大洋洲"),
    ("haw", "ʻŌlelo Hawaiʻi", "夏威夷语", "美洲/大洋洲"),
    ("eo", "Esperanto", "世界语", "美洲/大洋洲"),
    ("la", "Latina", "拉丁语", "美洲/大洋洲"),
]

LANG_NAME = {code: zh for code, _, zh, _group in LANGUAGES}
# 句间拼接符：中日韩目标语言不用空格，其余用空格
NO_SPACE_LANGS = {"zh-CN", "zh-TW", "ja"}


def joiner_for(target_lang: str) -> str:
    return "" if target_lang in NO_SPACE_LANGS else " "


class Translator:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 120.0):
        if not base_url:
            raise ValueError("未填写接口地址（base_url）")
        if not model:
            raise ValueError("未填写模型名")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or ""
        self.model = model
        try:
            self.client = httpx.Client(timeout=timeout)
        except Exception:
            # 环境变量里的代理配置格式异常时，退回直连
            self.client = httpx.Client(timeout=timeout, trust_env=False)

    def _chat(self, messages) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        resp = self.client.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json={"model": self.model, "messages": messages, "temperature": 0},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"翻译接口返回 {resp.status_code}：{resp.text[:300]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    def translate_sentences(self, sentences, target_lang: str, source_lang: str = "auto"):
        """逐句翻译一个批次，返回与输入等长的译文列表。条数校验失败自动重试/兜底。"""
        if not sentences:
            return []
        target_name = LANG_NAME.get(target_lang, target_lang)
        source_desc = "原文语言自动识别" if source_lang == "auto" else LANG_NAME.get(source_lang, source_lang)
        numbered = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))
        system = (
            "你是一名严谨的专业翻译。逐句翻译用户给出的编号句子，规则：\n"
            f"1. 全部译成{target_name}（{source_desc}）；\n"
            "2. 一句对一句，不合并、不拆分、不漏译、不增删任何信息；\n"
            "3. 数字、日期、金额、型号、专有名词准确对应，术语前后一致；\n"
            "4. 保持原文语气与正式程度，合同/技术文本用规范书面语；\n"
            "5. 只输出编号译文，每行一句，格式与输入相同（\"1. 译文\"），不要任何解释。"
        )
        last_err = None
        for attempt in range(3):
            try:
                content = self._chat(
                    [
                        {"role": "system", "content": system},
                        {"role": "user", "content": numbered},
                    ]
                )
                parsed = _parse_numbered(content, len(sentences))
                if parsed is not None:
                    return parsed
                last_err = "返回条数与原文不一致"
            except Exception as e:  # 网络/接口错误，退避重试
                last_err = str(e)
                time.sleep(1.5 * (attempt + 1))
        # 兜底：逐句单独翻译
        if len(sentences) > 1:
            out = []
            for s in sentences:
                out.extend(self.translate_sentences([s], target_lang, source_lang))
            return out
        raise RuntimeError(f"翻译失败：{last_err}")


def _parse_numbered(content: str, expected: int):
    """解析「1. 译文」逐行输出；条数与编号都对才返回，否则 None。"""
    result = {}
    for line in content.strip().splitlines():
        m = re.match(r"^\s*(\d+)[.、)]\s*(.*)$", line)
        if m:
            result[int(m.group(1))] = m.group(2).strip()
    if len(result) != expected:
        return None
    if sorted(result.keys()) != list(range(1, expected + 1)):
        return None
    if any(not v for v in result.values()):
        return None
    return [result[i] for i in range(1, expected + 1)]


def translate_units(units, translator: Translator, target_lang: str,
                    source_lang: str = "auto", batch_size: int = 20, progress=None):
    """翻译全部单元，返回 {unit_id: [句译文, ...]}。

    按句攒批（默认每批 20 句）减少请求次数，同时保持逐句对应。
    progress(done_sentences, total_sentences) 可选回调。
    """
    flat = []  # (unit_id, sentence_index, sentence)
    for u in units:
        for i, s in enumerate(u["sentences"]):
            flat.append((u["id"], i, s))
    total = len(flat)
    trans = {u["id"]: [None] * len(u["sentences"]) for u in units}
    done = 0
    for start in range(0, total, batch_size):
        batch = flat[start:start + batch_size]
        results = translator.translate_sentences(
            [s for _, _, s in batch], target_lang, source_lang
        )
        for (uid, idx, _), t in zip(batch, results):
            trans[uid][idx] = t
        done += len(batch)
        if progress:
            progress(done, total)
    return trans
