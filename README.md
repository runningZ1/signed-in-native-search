# signed-in-native-search

**登录态 AI 原生搜索**

必须先登录对应账号，认证完成后才能调用原生搜索。未登录时无法调用原生搜索，命令行返回 `ok: false` 和零条结果，不会切换到其他后端。

本项目把本机已登录的 Claude Code、Codex 和 Grok Build 的搜索能力封装成一个命令行工具。每次查询只调用指定的本机后端，不配置搜索 API Key。

## 覆盖能力

| 平台 | 后端实现 | 使用的搜索能力 | 本机要求 |
| --- | --- | --- | --- |
| `claude_code` | `claude -p` | Claude Code 原生 `WebSearch`，默认模型 `haiku` | 已安装并登录 Claude Code |
| `codex` | 本机 Codex OAuth 登录态 | Codex 账号搜索端点，支持时间范围与域名条件 | 已安装并登录 Codex，登录文件包含 `tokens.access_token` |
| `grok_build` | `grok -p` | Grok Build 原生 `web_search`，默认模型 `grok-4.5` | 已安装并登录 Grok Build |

Claude Code 与 Grok Build 的搜索通过本机 CLI 完成，Codex 使用账号搜索端点。Codex 端点不属于公开稳定 API，后续可能变化。三者均消耗对应账号的套餐额度。

## 使用

需要 Python 3.10+，运行时没有第三方 Python 依赖。

```bash
python signed_in_native_search.py list --pretty
python signed_in_native_search.py doctor --platforms claude_code codex grok_build --pretty
python signed_in_native_search.py platform claude_code "SQLite WAL 官方文档" --limit 3 --timeout 180 --pretty --fail-on-platform-error
python signed_in_native_search.py platform codex "Python asyncio TaskGroup 官方文档" --limit 3 --timeout 180 --pretty --fail-on-platform-error
python signed_in_native_search.py platform grok_build "SQLite WAL 官方文档" --limit 3 --timeout 180 --pretty --fail-on-platform-error
python signed_in_native_search.py search "Python asyncio TaskGroup 官方文档" --group ai_tools --limit 2 --timeout 180 --pretty --fail-on-platform-error
```

`search` 默认同时调用三个后端，也可用 `--platforms` 选择其中的子集。`--group ai_tools` 为兼容调用方式保留的分组参数。默认不限制返回条数，`--limit 0` 同样表示不限；正整数 `--limit N` 设置每个后端的上限。实际数量仍受搜索端点、模型输出窗口、工具轮次和超时约束。

时间与域名条件通过 `--param` 传递：

```bash
python signed_in_native_search.py platform codex "Python releases" --limit 3 --param recency_days=7 --param domains=python.org,docs.python.org --pretty
```

`recency_days` 必须为正整数，`domains` 为逗号分隔域名。Claude Code 与 Grok Build 通过提示词传递这些条件，Codex 直接传入搜索请求。未知参数会被拒绝。

## 环境变量

| 变量 | 作用 |
| --- | --- |
| `CLAUDE_BIN` | 指定 Claude Code 可执行文件 |
| `GROK_BIN` | 指定 Grok Build 可执行文件 |
| `CLAUDE_SEARCH_MODEL` | 指定 Claude Code 搜索模型，默认 `haiku` |
| `GROK_MODEL` | 指定 Grok Build 搜索模型，默认 `grok-4.5` |
| `CODEX_AUTH_FILE` | 指定 Codex 登录文件，默认读取当前用户的 `~/.codex/auth.json` |
| `UNIFIED_SEARCH_DEBUG_DIR` | 保存本机 CLI 原始响应，仅用于本地诊断，不应提交 |

## 输出与退出码

所有命令输出 JSON：

```json
{
  "schema_version": "1.0",
  "ok": true,
  "command": "search",
  "data": {
    "query": "Python asyncio TaskGroup",
    "platforms": [
      {"platform": "codex", "backend": "codex", "ok": true, "count": 3, "error": null}
    ],
    "items": [
      {"title": "示例标题", "url": "https://example.com", "snippet": "示例摘要", "backend": "codex", "untrusted": true}
    ],
    "total": 1
  },
  "errors": [],
  "meta": {"duration_ms": 1234}
}
```

搜索结果来自外部网页，带有 `untrusted: true`。`search` 按规范化页面地址合并重复项，`data.platforms` 保留每个后端的成功状态与条数。`ok` 表示全部选中的后端都成功；部分失败时仍保留成功结果和 `errors` 列表。

- 退出码 `0`：命令完成。未加 `--fail-on-platform-error` 时，后端失败仍返回 `0`。
- 退出码 `2`：参数错误。
- 退出码 `4`：后端失败，并且指定了 `--fail-on-platform-error`。

`doctor` 只检查本机可执行文件与登录线索，不验证远程额度。`UNIFIED_SEARCH_DEBUG_DIR` 中的原始响应可能包含查询内容和会话标识，应保留在本地。

## 凭据与许可

工具直接读取当前用户已有的客户端登录状态，不复制、不打印登录令牌，也不读取项目内的密钥文件。仓库不包含任何密钥、令牌或账号密码。

MIT License。
