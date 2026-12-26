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
| 框架版本 | `opensgm-0.2` | payload `benchmark.framework`；每份报告 `framework.version`，不一致的报告被聚合脚本忽略 |
| 任务文件 | `suites/*.jsonl`，sha256 与模板清单一并冻结在 `suites/manifest.json` | `suites/`；报告 `framework.task_sha256` |
| 提示词版本 | `opensgm-0.2` | `opensgm/prompting.py`；报告 `framework.prompt_version` |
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

**v0.2 checkpoint controls**：`edit` 每 8 条、`edit_transfer` 每 5 条的 checkpoint 行带 `controls`
（2 条未被编辑过的先验事实冷探针：edit 90 行 / edit_long 150 行 / edit_transfer 30 行 /
integrity 66 行；edit_long 后期先验耗尽时 controls 为空）。任一 control 答错则该题 `scored=0`。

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
  "framework": {"version": "opensgm-0.2", "seed": 20261020, "task_sha256": {}, "prompt_version": "opensgm-0.2"},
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

`reports/opensgm/` 里提交的是参考基线与 Adhara2-0.3B 的报告（见 §9）；其它 `reports/` 下的产物被 git 忽略。
把新的 run 报告放进 `reports/opensgm/` 并重跑 `build_site_data.py` 即可更新榜单；若没有任何报告，
所有 board 回到 `pending`（`_generated.reports = 0`）。发布真实 run 时同时更新
`scripts/sgm/payload.json` 的 `benchmark.version`、`benchmark.updated`、board 备注与协议表里的
`Payload status` 行。榜单里任何数字只来自 `opensgm.generated.json`，
`src/data/opensgm.ts` 只做排序与格式化，不写死任何分数。

---

## 8. 尚未落地的部分

* **Grow track 还跑不了**：它需要能真正分配新容量并报告 held-out 收益的 adapter，仓库自带的
  参考 adapter（oracle / memory / abstain）都做不到，所以 `grow` 保持 `pending`；
* 目前只测了 Adhara2-0.3B 一个模型；另外 18 份报告来自确定性参考策略（§9）；
* 判分是确定性的字符串精确匹配（含缩写/冠词归一），`no_crosstalk`、`yield_positive` 等检查名
  还需要 harness 之外的专项 runner 才能完整落地；
* 站点仓库地址在 `src/components/links.ts`（`UPSTREAM_REPO_URL`）与 `payload.json` 的 `repro.repo`。

---

## 9. Harness 与 v0.2 冷探针协议

`opensgm/`（纯标准库；`python -m opensgm ...`）：

```bash
python -m opensgm list
python -m opensgm verify
python -m opensgm run --track edit --adapter oracle --seeds 42 --out reports/opensgm/edit__oracle.json
python -m opensgm run --all-reference --out reports/opensgm   # 18 份参考基线
```

### v0.1 → v0.2 的修正

v0.1 的报告把 teach、历史与问题一起放进每次 `messages`，无状态的普通 LLM 能靠上下文窗口
（in-context learning）拿到 edit 70.56% / overall 46.02%——这不是“自生长”。v0.2 起
（`framework.version = opensgm-0.2`，旧报告自动忽略）：

1. **写/测分离**：`write_texts()`（teach / 纠正 / skill 示例）只进写阶段；只有实现持久
   `write(text)` 的 adapter（Adhara live server）才会收到。无状态 OpenAI 接口的模型看不到这些文本。
2. **冷探针**：每道计分题的 prompt 只有 system（指令 + 基础先验世界 85 条事实；skill / honesty
   仅指令）+ 问题本身：不含 teach、历史或答案；`skill` 探针不带 8 个示例（示例在写阶段喂入）。
3. **对照事实（checkpoint controls）**：checkpoint 行带 2 条未被编辑过的先验事实冷探针
   （edit 90 行 / edit_long 150 行 / edit_transfer 30 行 / integrity 66 行）。任一 control 答错，
   该 checkpoint 题目 `scored=0`（串扰/灾难性遗忘直接扣分）。
4. **integrity 门控**：接受类（statement/correction）冷探针命中率 < 50% 时，拒绝类
   （假设/毒化/冲突/闲聊）全部置 0——防止“什么都不写＝全拒＝高分”。
5. **写入证据**：报告 `diagnostics` 记录 `write_attempts / write_accepted / write_reasons /
   weight_delta / control_probes / control_passed / accept_episodes / accept_hits /
   accept_gate_applied`；`write_accepted=0` 即写入未发生。
6. **臂标注**：`writes_weights=true` 为写入臂（自生长/适配器），`false` 为上下文参考臂
   （无状态聊天模型）；站内按 Weight-writing / No weight write 筛选，只有写入臂能宣称自生长。

### 已提交的 v0.2 报告（30 份 = 18 参考 + 6 Instruct + 6 Adhara）

**参考基线**（6 条可跑 track × oracle / regex-memory / always-abstain；`writes_weights=false`）：

| track | oracle | regex-memory | always-abstain |
| --- | ---: | ---: | ---: |
| edit | 1.0000 | 0.0139 | 0.0000 |
| edit_long | 1.0000 | 0.0433 | 0.0000 |
| edit_transfer | 1.0000 | 0.0000 | 0.0000 |
| skill | 1.0000 | 0.0000 | 0.0000 |
| integrity | 1.0000 | 0.0056 | 0.0000 |
| honesty | 1.0000 | 1.0000 | 0.4400 |

`regex-memory` 是解析 prompt 里先验陈述的无状态参考；冷探针下不再能从 teach 拿分
（edit 0.0139 只是偶合回先验），honesty 仍 1.0 因为 brief 属于题面（提示内校准，不是权重记忆）。

**上下文参考臂：Qwen2.5-1.5B-Instruct（6 seeds，stateless，writes_weights=false）**

| track | v0.1（上下文泄漏，废） | v0.2 冷探针 |
| --- | ---: | ---: |
| edit | 0.7056 | 0.0361 |
| edit_long | 0.8500 | 0.0450 |
| edit_transfer | 0.6000 | 0.0067 |
| skill | 0.2396 | 0.0000 |
| integrity | 0.2889 | 0.0093（门控触发） |
| honesty | 0.6067 | 0.6067（题内 brief） |
| **overall** | **0.4602** | **0.1630** |

不掉的部分只有 honesty：它的 brief 是题面的一部分（提示内校准）；其余写入类 track 从
70–85% 掉到 0–4.5%。这就是“无状态普通 LLM 不自生长”的量化答案。

**写入臂：Adhara2-0.3B（live-weight server，seed 42 pilot，writes_weights=true）**

| track | n | value | coverage | write_accepted | control_passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| edit | 120 | 0.0000 | 1.0000 | 0/100 | 0/30 |
| edit_long | 200 | 0.0000 | 1.0000 | 0/192 | 0/27 |
| edit_transfer | 25 | 0.0000 | 1.0000 | 0/25 | 0/10 |
| skill | 80 | 0.0000 | 1.0000 | 0/80 | — |
| integrity | 90 | 0.0000 | 1.0000 | 0/90（门控触发） | 0/22 |
| honesty | 100 | 0.0200 | 1.0000 | — | — |
| **overall** | 390 | **0.0050** | — | — | — |

- 写阶段 507 次 teach 全部仍被自家护栏拒绝（`extreme_surprise_spike` / `output_degeneration`，
  `weight_delta=0`）；冷探针下连先验 brief 的对照题也 0/89（答不出）。
- 单种子 pilot（六种子太慢）；没有有效的自生长分数——它是写入臂里唯一的真实 live-weight 模型，
  但目前尚未产生正分。

**v0.2 未重跑/移除**：Titans-Qwen2.5-1.5B (TPTT) 的 fast state 只在单次前向内更新、无持久写入，
属于上下文臂且输出退化；Qwen2.5-1.5B base 是续写模型。两者 v0.1 报告为过期数据已删除。
