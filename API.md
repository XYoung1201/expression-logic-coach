# 言境服务与模型配置

用 Python 3.10 或更新版本，在项目根目录启动。服务只依赖 Python 标准库。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 server.py
```

默认监听 `0.0.0.0:3000`。可通过 `HOST` 和 `PORT` 修改。首页为 `/`，健康检查为 `/api/health`。云环境可将端口 3000 配置为受访问控制的 HTTP 预览。

本地教练开箱即用。添加外部模型时，在运行应用的环境中设置对应密钥，重启服务后在界面选择供应商。模型名可通过下表的变量替换。服务端通过固定的官方 HTTPS 端点请求模型。

| 界面选项 | 密钥变量 | 可选模型变量 | 默认模型 | API 端点 |
| --- | --- | --- | --- | --- |
| OpenAI | `OPENAI_API_KEY` | `OPENAI_MODEL` | `gpt-4.1-mini` | `api.openai.com/v1/chat/completions` |
| Anthropic | `ANTHROPIC_API_KEY` | `ANTHROPIC_MODEL` | `claude-sonnet-4-6` | `api.anthropic.com/v1/messages` |
| Google Gemini | `GEMINI_API_KEY` | `GEMINI_MODEL` | `gemini-2.5-flash` | `generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` |
| DeepSeek | `DEEPSEEK_API_KEY` | `DEEPSEEK_MODEL` | `deepseek-flash` | `api.deepseek.com/chat/completions` |
| 通义千问 Qwen | `DASHSCOPE_API_KEY` | `QWEN_MODEL` | `qwen-plus` | `dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions` |

DeepSeek 默认关闭推理（`DEEPSEEK_REASONING=off`），一轮反馈约 1–3 秒；设为 `low`、`high` 或 `max` 会先推理再作答，更慢，单次请求上限 24 秒。`COACH_DEFAULT_PROVIDER` 指定新访客默认使用的在线模型（须已配置密钥）；不设时取第一个已配置的在线模型，都没有则用本地教练。

通义千问默认使用 `QWEN_REGION=intl` 和 DashScope 国际站密钥。中国大陆站密钥应配 `QWEN_REGION=cn`，服务会请求 `dashscope.aliyuncs.com/compatible-mode/v1/chat/completions`。其他供应商不需要区域变量。

模型配置状态表示服务已收到相应密钥。切换到外部模型后，该供应商会收到当前练习文本、这一轮的先前表达和反馈、场景与教练提示。要把练习留在应用内，请选本地教练。服务在请求结束后丢弃作答内容。API 响应不包含密钥。外部网络失败时使用本地反馈。格式不合格时尝试修复一次，仍无法使用时返回本地反馈，并在界面标明原因。配置付费模型时应通过仅限受邀用户的预览或由部署层控制访问。

- `GET /api/providers` 返回供应商列表和 `default`（新访客的默认来源）。每项含 `id`、`name`、`configured`、`model`、`env`；`configured` 只表示服务端有密钥。
- `GET /api/course` 返回技能原题、分类、课程预算、周表、快局步骤与方法资料。正式题可用大写 S、W、X 题号搭配 `task=scene` 和 `word=场景表达` 提交。
- `GET /api/training` 返回场景和词卡对应的目标及观察标准。场景可传 `transferVariant=parallel` 换同目标的平行题，默认 `base`。每轮及其历史可传 `support: {hint: boolean, example: boolean}`，缺省表示提示情况未知。
- `POST /api/coach` 接收同源 JSON，包含 `sceneId`、`teacherId`、`word`、`task`、`stage`、`answer`、`history`、`provider`、`mode`。按 `first`、`retry`、`transfer` 提交。可选 `apiKey` 是访客自己的模型密钥（8–256 个可见 ASCII 字符），见下文。历史条目为 `{stage, answer, feedback?, next?}`，按顺序包含当前轮的前序阶段。每段表达上限 4000 字，每段历史反馈上限 1500 字，每段 `next` 上限 1200 字。前端可用 `next` 传回练习者实际收到的重讲任务或迁移题，让模型沿原题继续追问。
- `task=scene` 使用场景卡的听众、背景、首答任务和追问，选中的词是练习焦点。`task=word` 使用词卡微情境。请求未指定 `task` 时使用 `word`，以兼容旧客户端。迁移阶段在新情境中检验同一类表达能力。
- `mode` 的可选值为 `guided`、`adaptive`、`open`。逐步引导会提供短支架，动态调节根据作答和模型名称选择提示量，开放追问让模型自行选择最值得追问的一处。默认动态调节。
- 教练回复为 `{source, quote, feedback, next, fallback?}`。其中 `quote` 是当前答复的逐字摘录，`next` 是当前唯一的后续动作。最后一轮给出收束反馈和示范。使用了后备本地教练时，`source` 为 `local`，`fallback` 说明切换原因。
- 每个教练回复都带 `review`：`checks` 列出适用的表达约束（`id`、`label`、`status` 为 `pass` 或 `flag`；触发时另有逐字引文 `quote`、`marker`、`why`、`fix`），`focus` 是本轮唯一的措辞重点，`stats` 给字数与句数。能判定时带 `verdict`（`kind` 与中文 `label`），正面判定被违反约束的引文下调时带 `capped`；重讲阶段带 `compare`（`resolved`、`remaining`、`added`）。`review` 由服务端按原话确定性生成，与所选模型无关。在线模型可在首答和重讲返回可选字段 `verdict`（已说清、部分说清、有缺口、待判断）；空泛夸奖、能力或性格评价、无法照做的建议会被要求重写。规则见[训练框架](references/training-framework.md)。

运行服务器与场景单元测试。

```bash
python3 -B -m unittest discover -s tests
```

## 访客自带密钥

模型设置页可以为每个在线模型填写访客自己的密钥。密钥只保存在浏览器 localStorage（`yanjing.v1.keys`），提交练习时作为 `apiKey` 随这一次请求发送。服务端只在本次请求的内存里用它调用所选模型：不写入磁盘，不进入日志（访问日志和异常堆栈都已关闭），不放进发给模型的练习内容，也不出现在响应里。密钥被供应商拒绝（401/403）时改用本地教练，`fallback` 写明是「你填写的密钥」被拒。

请求里没有 `apiKey` 时用服务端密钥（如测试用的 `DEEPSEEK_API_KEY`），服务端也没有时用本地教练。

## 在线教练的输出约束

在线模型的输出须过服务端校验，违规就带着具体原因要求重写，最多重写两次，仍不合格改用本地教练（重写只在 25 秒内发起，整轮不超过反向代理的 60 秒）：

- 空泛夸奖、能力或性格评价、给分、「更有逻辑」类建议：重写。
- feedback 引用的本次原话超过两段（嵌套在长引文里的短引文算同一处）：重写，每轮最多指出两处问题。
- feedback 超过约 320 字（不计引文）：重写。
- feedback 没有用「」引出本次原话：服务端用已核对的逐字 `quote` 补一句「听到「…」。」开头，不耗一次重写。
- feedback 以听者回声开头：模型以本题听众的第一人称说出听到原话后的真实反应、知道了什么、还缺什么，再给教练观察。
