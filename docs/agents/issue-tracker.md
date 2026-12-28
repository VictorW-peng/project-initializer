# Issue tracker: Local Markdown

## 规格与工单

- 每个功能使用 `.scratch/<feature-slug>/`，规格写入该目录的 `spec.md`。
- 每张实施工单单独写入 `issues/<NN>-<slug>.md`，在功能内从 `01` 依次编号。
- 发布时按上述路径创建对应文件，必要时创建目录。读取时按路径或功能内编号定位，编号跨目录重复时先确认所属功能。
- 在工单顶部用 `Status:` 记录[分诊标签](triage-labels.md)。历史工单缺少该字段时保留原文，实际分诊时再补。
- 评论和讨论按时间顺序追加到文件末尾的 `## Comments` 下。

## Wayfinder

- 在 `.scratch/<effort>/map.md` 维护 `Notes`、`Decisions-so-far` 和 `Fog`。
- 每个问题写入同目录下的 `issues/<NN>-<slug>.md`，从 `01` 编号。正文写明问题，`Type:` 取 `research`、`prototype`、`grilling` 或 `task`。
- 子工单使用独立的进度状态。用 `Blocked by: 01, 02` 列出前置编号，所有前置工单均为 `resolved` 后解除阻塞。
- 按编号选择第一张未解决、未阻塞且未认领的子工单，先写入 `Status: claimed` 并保存，再开始工作。
- 完成时在 `## Answer` 下追加答案，设置 `Status: resolved`，再将摘要和工单链接追加到地图的 `Decisions-so-far`。
