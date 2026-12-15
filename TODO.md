# TODO — 通往“学术可用”的最短路径

**唯一目标：尽快让本项目生成的数据集达到可被论文引用的学术可用标准。**
凡是不在这条路径上的事项，都已移到 [MEMO.md](MEMO.md)（备忘录），需要时再取出。

## 现状（2026-12-15 18:20 核查）

| 学术可用要素 | 状态 |
| :--- | :---: |
| 可复现（seed + 代码版本 + 哈希） | ✅ `releases/1.0.1`：干净工作区构建（commit `b9afcc6`）、10 万条、校验 0 违规、37+10 项保真度检查通过、`SHA256SUMS` 全部校验通过 |
| 数据说明书 + 伦理声明 + 局限披露 | ✅ [docs/DATASET_CARD.md](docs/DATASET_CARD.md) |
| 边缘分布按 2020 官方统计校准 + 证据分级 | ✅ [FIELD_EVIDENCE.md](range_references/FIELD_EVIDENCE.md) |
| 许可证（代码 MIT / 数据 CC BY-NC-SA 4.0） | ✅ 已拆分并随发布附带 |
| **可引用（DOI + 公开归档）** | ❌ **未完成——下面的待办就是为了它** |
| 联合分布经真实数据验证 | ⚠️ 未做；**不是**基准/数据集类论文的硬性门槛（前提：如实声明，见下），已移入备忘录，按需启用 |

> **定位（决定了能否通过评审）**：论文里把它定位为“**按 2020 年官方统计校准边缘分布的合成基准**”，并照
> [DATASET_CARD.md](docs/DATASET_CARD.md) §5–§6 如实披露“联合分布未经真实数据验证”。这样的表述是自洽、可辩护的；
> 若声称“反映真实人群”则不成立。

## 关键路径（按顺序，全部是人工操作）

- [ ] **1. 提交 `releases/1.0.1` 的元数据并打 tag**（数据分片已被 `.gitignore` 忽略，**不要** `git add -f`）：
  ```bash
  git add releases/1.0.1/reports releases/1.0.1/SHA256SUMS releases/1.0.1/RELEASE.json \
          releases/1.0.1/LICENSE releases/1.0.1/data/*_manifest.json
  git commit -m "Release 1.0.1 metadata"
  git tag -a v1.0.1 -m "DateGen 1.0.1"
  git push origin main --tags
  ```
  复核：`cd releases/1.0.1 && shasum -a 256 -c SHA256SUMS` 全部 OK，且 `RELEASE.json` 中 `"draft": false`。**只发布 1.0.1**；1.0.0 缺少许可证文件，仅作内部记录，不要上传。
- [ ] **2. 确认两个小决定**（各约 5 分钟，不确认就别公开）：
  - 版权人：`LICENSE` 第 3 行现为 `Copyright (c) 2026 Vucius`（取自 git 作者名）；`CITATION.cff` 的 `authors` 可补 `affiliation` / `orcid`。
  - 数据许可：保留 CC BY-NC-SA 4.0，还是放宽为 CC BY 4.0（更利于被引用与复用）。若改，见 [LICENSING.md](LICENSING.md)，并告诉 agent 同步修改。
- [ ] **3. 公开前处理第三方原件的版权**——这是**唯一可能让公开发布出问题的法律风险**：`range_references/Archive/` 下的 4 个 `*.pdf` / `*.mhtml`（含有 ISBN 的《心理健康蓝皮书》、信息消费白皮书、两个网页快照）不在 MIT/CC 授权范围内。
  请选一个：确认有再分发权 / 从**公开**仓库移出并只保留自己写的 `.md` 摘要与来源链接 / 放私有存储。（Zenodo 上传包只含 `releases/1.0.1/`，不含这些文件；风险在公开 GitHub 仓库。）
- [ ] **4. 上传到 Zenodo 并取得 DOI**：
  1. <https://zenodo.org> → New upload，上传 `releases/1.0.1/` 全部文件（4 个数据分片 + `reports/` + `LICENSE` + `SHA256SUMS` + `RELEASE.json` + `data/*_manifest.json`）。
  2. Resource type = Dataset；License = 步骤 2 选定的数据许可；Description 粘贴 [DATASET_CARD.md](docs/DATASET_CARD.md) 的范围声明（合成数据；边缘分布按 2020 统计校准；联合分布未经真实数据验证）；Related identifier 填 `https://github.com/Vucius/DateGen_For_Dating_Profile`（is supplemented by）。
  3. 发布，记下 DOI。
- [ ] **5. 把 DOI 写回项目并提交**：`CITATION.cff` 取消注释 `doi:`；`README.md` 与 `docs/DATASET_CARD.md` §11 加引用格式。仓库地址 `repository-code` 已按 `git remote` 填好，请顺手核对。
- [ ] **6. 首次推送后确认 GitHub Actions 全绿**（Python 3.9–3.12）。我只在本机 3.9 上跑过；若有失败，把日志发给 agent。

完成以上 6 项，数据集即具备：**公开归档 + DOI + 可复现哈希 + 数据说明书/伦理声明 + 明确许可 + 诚实的局限披露**。

## 写论文时的对照清单（不是待办，是引用规范）

- 同时写明：`generator 2.3.0`、preset（`general_population`）、seed（`20201101`）、发布版本 `1.0.1` 与 DOI。
- 只对 `general_population` 声称“边缘分布已校准”；城市预设写作“自选择人群的设计值”。
- 对 C/D 级字段（见 `FIELD_EVIDENCE.md`）不要使用“2020 年统计数据”措辞。
- 不要用 `partner_preference`、性别收入差、联合相关性做实质性结论；FL 论文中强调**算法间的相对比较**。
- 联邦划分请同时报告 `partition_manifest.json` 中的异质性指标（JSD）。

其余事项（真实数据验证、待核原表回查、技术改进、各类决定）→ 见 [MEMO.md](MEMO.md)。
