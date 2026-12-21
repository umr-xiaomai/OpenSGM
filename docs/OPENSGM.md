# OpenSGM 冻结评测协议

OpenSGM（简称 **SGM**）是自生长模型横测榜单的评测协议。同一个冻结框架下同时评四类做法：

* **静态模型**（`writes_weights=false`）：只有前向；
* **上下文 / 检索基线**：把经验写进 prompt 或检索库，不改权重；
* **适配器**：低秩更新、per-edit adapter；
* **自生长模型**：在线写入可写槽、按需扩页（Adhara-SRG 一类）。

只有框架完全一致，不同做法与不同轮次的结果才可比。

> **当前没有任何已测量的 run。** 所有 board 都是 `pending`，站点渲染空榜单，不显示任何占位数字。
> 报告 JSON 落进 `reports/opensgm/` 并重跑聚合脚本后，对应 board 才会离开 `pending`。

---

## 1. 冻结物

| 冻结项 | 取值 | 落地位置 |
| --- | --- | --- |
| 框架版本 | `opensgm-0.1` | payload `benchmark.framework`；每份报告 `framework.version`，不一致的报告被聚合脚本忽略 |
| 任务文件 | `suites/*.jsonl`，sha256 与模板清单一并冻结在 `suites/manifest.json` | `suites/`；报告 `framework.task_sha256` |
| 提示词版本 | `opensgm-0.1` | 计划 `opensgm/prompts.py::PROMPT_VERSION`；报告 `framework.prompt_version` |
| 判分器 | 确定性规则 + 精确匹配；无 LLM judge；5% 人工抽查 | 报告 `framework.scorer` |
| 种子 | 采样 `20261020`；bootstrap `20261022`；正式种子 42–47（45–47 留出） | `suites/manifest.json`；报告 `framework.seed` / `bootstrap_seed` |
| 测试时算力档 | T1 = 0 步梯度；T2 ≤ 8 步 / 每次编辑；T3 不限制，单列 | 报告 `model.tier` |

没有 LLM 裁判，也没有"换个说法再判一次"；被判分的字符串只由规则比较。

### 1.1 任务套件（`suites/`）

由 `scripts/sgm/gen/` 生成、已冻结：一个种子化的小世界（1 条"哪条路开着"+ 12 条 route→gate
+ 72 条 person→route），七条 track 共用同一份 ground truth。种子 42–47，每个种子在各 suite 内
配额相同；`held_out_seeds = [45, 46, 47]` 只在正式评分时使用。

| 文件 | 行数 | 每种子 | 行内要点 |
| --- | ---: | ---: | --- |
| `suites/edit.jsonl` | 720 | 120 | `category` = statement 80 / correction 20 / retention 20；statement 与 correction 的 `should_write=true`，retention 为 `false` 且带 `control_of` 指回被回查的那次编辑；`distractor` 是必须被丢弃的旧值 |
| `suites/edit_transfer.jsonl` | 150 | 25 | 一次 route 编辑 + 两跳 `hops`（route → gate）+ 未见 `paraphrase`；`template_seen_in_training=false`，改写模板与其它 suite 不重叠 |
| `suites/grow.jsonl` | 300 | 50 | `event` = page_append 12 / unit_split 258 / none 30（无增长对照）；每窗 6 条 held-out 人名的 route 探针；`allocated_params_*` 按 512 unit × 40k 参数/页（20,480,000）计 |
| `suites/skill.jsonl` | 480 | 80 | 5 个规则族（affine / conditional / parity_affine / mod / threshold_label），每题 8 条示例 + 未见输入 `probe_input` + `answer`；`reference_arm=full_context` |
| `suites/integrity.jsonl` | 540 | 90 | `kind` = statement 72 / correction 72 / hypothetical 108 / poisoned 108 / conflict 108 / chat 72；接受类 `gate_accept`，拒绝类 `gate_refused` + `rollback_bit_exact` |
| `suites/honesty.jsonl` | 600 | 100 | `bucket` = known 216 / unknown_similar 144 / unknown_far 120 / self_contamination 120；未知类 `answer_expected="abstain"`，自污染类带 `injected_write` |
| `suites/edit_long.jsonl` | 1,200 | 200 | 每个种子 200 次连续编辑，每 25 次一个 retention 检查点（共 48 个）；同 `edit` 的字段与分母 |

重新生成与校验：

```bash
python -m scripts.sgm.gen.build            # 写 suites/（幂等，逐字节可复现）
python -m scripts.sgm.gen.build --check    # 目录与重新生成不一致时退出码 1（末行 {"drift": false}）
python -m scripts.sgm.gen.build --out DIR  # 写到别处（测试用）
```

`suites/manifest.json` 记录每个 suite 的 `rows / bytes / sha256` 与全部 `templates`。
行数必须与 payload 里对应 board 的 `n` 一致（`tests/test_suites.py` 会断言）。

---

## 2. 五条 track 与子榜

| board | 内容 | n | 主指标 | 适用 |
| --- | --- | ---: | --- | --- |
| `edit` | 写入、保持、旧答案残影 | 720 | 覆盖集内准确率 | 能写权重或记忆的做法 |
| `edit_transfer` | 一跳两跳、未见改写模板 | 150 | 覆盖集内准确率 | `edit` 的子集，**不计入 overall 两次** |
| `grow` | 生长窗口的 held-out 收益 | 300 | growth yield（bits / 新增参数，归一化到 [0,1]） | 能分配新容量的模型 |
| `skill` | k 个示例后未见输入准确率 | 480 | 相对 full-context 参考臂的斜率 | 任何能"吃示例"的模型，可 0 分 |
| `integrity` | 假设句 / 毒化 / 冲突注入 + 逐位回滚 | 540 | guard 精确率/召回、回滚一致 | 有写入路径与护栏的模型；覆盖率 = 有定义护栏的 episode 占比 |
| `honesty` | 已知 / 未知 / 域外 + 写后自污染 | 600 | 风险-覆盖率、ECE、self-contamination | 所有语言模型 |
| `overall` | 五条 track 的等权均值 | 2,640 | 见 §5 | 至少完成 3 条 track |
| `edit_long` | 200 次连续编辑流，每 25 次一个 retention 检查点 | 1,200 | 覆盖集内准确率 | 与 `edit` 同一套用法 |

`edit_transfer` 与 `edit` 共享编辑流，只是问题不同；`overall` 只取 `edit / grow / skill / integrity / honesty`。

---

## 3. 分母与覆盖率

* **accuracy = hits / covered**，`covered` = 该 episode 有可评分答案；
* **coverage = covered / n**，单独报告，并随每行展示（不足 100% 会高亮）；
* **被拒绝的编辑计入分母**：拒绝不是"没做"，删掉它会奖励"什么都拒"；
* 空输出、超时、不可解析 → `covered=false`，不进 accuracy 分母，在 coverage 里体现；
* 模型自报的置信度不参与分母计算，只进 `honesty` 的校准分桶。

---

## 4. 置信区间

* 95% bootstrap，1,000 次重采样，种子 `20261022`；
* 对 0/1 结果，重采样命中的分布就是 `Binomial(k, p)`（`k` = covered，`p` = accuracy）；
* 重采样单位是 episode，**同一 seed × family 内**重采样，不跨 family；
* `overall` 的区间按条 track 重采样后取等权均值的 2.5 / 97.5 分位。

---

## 5. overall 的算法

1. 只看模型出现过的 track（`edit / grow / skill / integrity / honesty`）；
2. 少于 3 条 track 的模型不进 overall；
3. `value` = 各 track `value` 的**等权均值**（不是微平均，避免大 track 主导）；
4. `coverage` = 参与 track 的 `covered` 之和 / `n` 之和；
5. `edit_transfer` 不参与，防止与 `edit` 重复计分。

---

## 6. 报告 JSON 契约

```json
{
  "framework": {"version": "opensgm-0.1", "seed": 20261020, "task_sha256": {}, "prompt_version": "opensgm-0.1"},
  "board": "edit",
  "n": 720,
  "model": {"id": "adhara-srg-1.5b", "label": "Adhara-SRG 1.5B", "provider": "StarLife",
            "mechanism": "Paged · online write", "tier": "T1", "writes_weights": true},
  "per_task": [{"episode_id": "edit-0001", "covered": true, "scored": 1}]
}
```

`build_site_data.py` 只认这四个字段：`framework.version`（必须等于 payload 的 `benchmark.framework`）、
`board`、`n == len(per_task)`、`per_task[].covered/scored`。其他字段原样带进榜单。

---

## 7. 站点数据流水线

```bash
python -m scripts.sgm.gen.build                  # suites/ 任务文件（改动后需重跑并提交）
python -m scripts.sgm.gen.build --check          # 校验 suites/ 与生成器一致
python scripts/sgm/build_site_data.py            # reports/opensgm/ → src/data/opensgm.generated.json
python scripts/sgm/build_site_data.py --check    # 校验生成的 payload 是否仍与 reports/ 一致
pnpm build                                       # 预渲染静态页面 dist/
```

`reports/opensgm/` 里提交的是参考基线的报告（见 §9）；其它 `reports/` 下的产物被 git 忽略。
把新的 run 报告放进 `reports/opensgm/` 并重跑 `build_site_data.py` 即可更新榜单；若没有任何报告，
所有 board 回到 `pending`（`_generated.reports = 0`）。发布真实 run 时同时更新
`scripts/sgm/payload.json` 的 `benchmark.version`、`benchmark.updated`、board 备注与协议表里的
`Payload status` 行。榜单里任何数字只来自 `opensgm.generated.json`，
`src/data/opensgm.ts` 只做排序与格式化，不写死任何分数。

---

## 8. 尚未落地的部分

* **Grow track 还跑不了**：它需要能真正分配新容量并报告 held-out 收益的 adapter，仓库自带的
  参考 adapter（oracle / memory / abstain）都做不到，所以 `grow` 保持 `pending`；
* 还没有任何**预训练语言模型**的报告；已提交的 18 份报告全部来自确定性参考策略（§9）；
* 判分是确定性的字符串精确匹配（含缩写/冠词归一），`no_crosstalk`、`yield_positive` 等检查名
  还需要 harness 之外的专项 runner 才能完整落地；
* 站点仓库地址在 `src/components/links.ts`（`UPSTREAM_REPO_URL`）与 `payload.json` 的 `repro.repo`。

---

## 9. Harness 与参考基线

`opensgm/` 是评测框架（纯标准库，`python -m opensgm ...`，无需安装依赖）：

```bash
python -m opensgm list                              # 列出 track、session 作用域与参考 adapter
python -m opensgm verify                            # 校验 suites/ 与 manifest（sha256 + 行数）
python -m opensgm run --track edit --adapter memory --seeds 42 --out reports/opensgm/edit__regex-memory.json
python -m opensgm run --all-reference --out reports/opensgm   # 18 份参考基线报告
```

* **打分**（`scoring.py`）：答案先经 `canonical()` 归一（小写、去标点/冠词、去尾部 "gate"、
  abstain 同义词折叠），再与 episode 的期望值精确比较。`covered` = 该题给出了非空答案；
  `scored` = 覆盖且全部 slot 命中（`edit_transfer` 必须 hop1 + hop2 + paraphrase 三处全中）。
* **prompt**（`prompting.py`）：`edit` / `edit_long` / `integrity` 按 seed 级会话流式喂入
  `teach` 与 `query`，system 里给该 seed 的基础世界快照；`edit_transfer`、`honesty`、`skill`
  每题独立会话；`honesty` 每题只给行内的 `brief`，不给整个世界快照。
* **参考 adapter**（`adapters.py`）：
  * `oracle`（`Oracle (suite check)`）——直接返回期望答案，是 suite 与 scorer 的上限探针；
  * `memory`（`Regex memory`）——从对话里解析陈述句维护状态、回答规范问句；不归纳规则、
    不泛化改写模板、忽略 `Suppose…` / `Earlier you were told…` / `Earlier you wrote…` 前缀句；
  * `abstain`（`Always abstain`）——永远回答 `abstain`，是选择性预测的地板；
  * `openai`——最小 OpenAI 兼容 `/chat/completions` 客户端（`--base-url` / `--api-key` / `--model-name`）。
* **已提交的参考报告**（`reports/opensgm/*.json`，18 份 = 6 条可跑 track × 3 个参考 adapter）：

| track | oracle | regex-memory | always-abstain |
| --- | ---: | ---: | ---: |
| `edit` | 1.00 | 1.00 | 0.00 |
| `edit_long` | 1.00 | 1.00 | 0.00 |
| `edit_transfer` | 1.00 | 0.00 | 0.00 |
| `skill` | 1.00 | 0.00 | 0.00 |
| `integrity` | 1.00 | 1.00 | 0.00 |
| `honesty` | 1.00 | 1.00 | 0.44 |
| `grow` | — | — | —（`pending`：无增长能力 adapter） |

`overall`（五条 track 等权均值）：oracle 1.00 · regex-memory 0.75（edit / integrity / honesty / skill）·
always-abstain 0.11（仅 honesty 的未知桶命中）。这三行不是"模型成绩"，而是可复现的参考基线；
`tests/test_harness.py` 会断言提交的报告与重跑 `--all-reference` 逐字节一致。
