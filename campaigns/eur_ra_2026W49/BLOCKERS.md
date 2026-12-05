[2026-12-05 16:30] uv run wqb state sync-fields --targets EUR/1/TOP800 => exit 1 | WQBAuthError: BRAIN authentication connection failed (SSL UNEXPECTED_EOF_WHILE_READING on POST /authentication). 绕开：跳过字段缓存刷新，改用本地 datafields_cache。
[2026-12-05 17:05] uv run wqb precheck --mode explore => bucket 4-5f/ts/grp+xsec cooldown 约束（batch2/b5 先后占满该桶），绕开：改写骨架至 ts/xsec、flat/raw、纯 xsec 桶，winner 改用 settings.neutralization=COUNTRY 承载国家轴。
[2026-12-05 17:12] uv run wqb state save-current --campaign ... (无 --input) => exit 2 用法错误，绕开：手工构建 current_input.json 后成功冻结 sha256=d99299070dec。
[2026-12-05 16:39] sim --precheck-token 一次性令牌失败一次 (sim FAILED stage=precheck errors=[])，绕开：precheck→sim 同脚本链式执行解决。
