# TODO — 需要项目负责人手动完成的事项

> 本清单只列**必须由你（人）来做**或**需要你做决定**的事。凡是能由代码完成的工作，在 §F 单独列出，随时可以交给 agent。
> 勾选后请保留本文件作为发布记录。

## A. 发布前必做（按顺序）

- [ ] **A1. 提交当前所有改动**（你已提交到 `816755e`；其后新增/修改的未提交内容仍需提交）。`git status` 查看；包括：许可证拆分（`LICENSE`、`LICENSE-DATA`、`LICENSING.md`、SPDX 头）、保真度/联邦划分/发布脚本、文档、CI、`CITATION.cff`、`requirements.txt`、`TODO.md`。
  正式发布构建要求工作区干净，否则 `build_release.py` 会拒绝运行（保证 `RELEASE.json` 里的 commit 真的对应产出数据的代码）。
- [ ] **A2. 确认版权人姓名与年份**：`LICENSE` 第 3 行目前是 `Copyright (c) 2026 Vucius`（取自 git 作者名）。如需写真实姓名/单位，请修改；`CITATION.cff` 的 `authors` 同理（建议补 `affiliation`、`orcid`）。
- [ ] **A3. 确认许可证选择**（见 [LICENSING.md](LICENSING.md)）：
  - 代码 **MIT**（已按你的要求设置；若更想要专利授权条款可改 Apache-2.0，需要替换 `LICENSE` 全文并同步 SPDX 头与 `CITATION.cff`）。
  - 数据 **CC BY-NC-SA 4.0**（保留）。注意：*NC（非商业）* 与 *SA（相同方式共享）* 会限制企业和部分期刊/平台的再使用；若希望最大化学术复用，可改为 CC BY 4.0，需替换 `LICENSE-DATA` 并同步 `LICENSING.md`、`CITATION.cff`、`build_release.py` 的 `license` 字段与测试。
- [ ] **A4. 处理第三方原件的版权**（`range_references/Archive/` 中的 `*.pdf`、`*.mhtml`：信息消费白皮书、心理健康蓝皮书（有 ISBN 的出版物）、两个网页快照）。它们不在 MIT/CC 授权范围内，公开仓库/Zenodo 再分发可能侵权。请决定：保留（确认有再分发权）／从公开仓库移除并只保留自己写的 `.md` 摘要与来源链接／放入私有存储。**我没有替你删除任何文件。**
- [ ] **A5. 构建/确认正式发布版**（A1 完成后）。
  > **现状（2026-12-15 11:30 左右你已构建过一次）**：`releases/1.0.0/` 存在——commit `816755e`、工作区干净、10 万条、审计 0 违规、保真度全部通过、`SHA256SUMS` 校验通过。
  > 但它构建于**许可证拆分之前**：目录里没有 `LICENSE`，`RELEASE.json` 也没有 `license` 字段。代码与数据行为未变（此后对生成器只增加了一行 SPDX 注释），所以数据可复现。我**没有改动或删除** `releases/1.0.0/`。请二选一：
  > - **(推荐) 先完成 A1 提交，再构建 `1.0.1`**：`python3 scripts/build_release.py --version 1.0.1`。新版会自动把 `LICENSE`（CC BY-NC-SA 4.0）放进发布目录并在 `RELEASE.json` 写入 `license`；`1.0.0` 留作未发布的内部版本即可（Zenodo 只上传 1.0.1）。
  > - 或者保留 `1.0.0`：上传到 Zenodo 时在元数据里选 CC BY-NC-SA 4.0，并把仓库根目录的 `LICENSE-DATA` 作为额外文件上传（它不在 `SHA256SUMS` 内，需要在描述里说明）。
  > - 若确认 `1.0.0` 从未对外发布且想原地重建，需要你**亲自**删除 `releases/1.0.0/` 后重跑（构建器会拒绝覆盖非空目录）。

  通用复核：`cd releases/<版本> && shasum -a 256 -c SHA256SUMS`，确认 `RELEASE.json` 中 `"draft": false`。构建失败（审计有违规或保真度检查失败）时不要手动绕过，把报错发给 agent 排查。
- [ ] **A6. 提交 `releases/1.0.0/` 中的小文件并打 tag**（数据分片已被 `.gitignore` 忽略，**不要**强行 `git add -f`）：
  ```bash
  git add releases/<版本>/reports releases/<版本>/SHA256SUMS releases/<版本>/RELEASE.json releases/<版本>/LICENSE \
          releases/<版本>/data/*_manifest.json
  git commit -m "Release <版本> metadata"
  git tag -a v<版本> -m "DateGen <版本>"
  git push origin main --tags
  ```
- [ ] **A7. 上传到 Zenodo（或同类带 DOI 的平台）**：
  1. 登录 <https://zenodo.org>，新建 Upload，上传 `releases/<版本>/` 下的全部文件（数据分片 + 报告 + `SHA256SUMS` + `RELEASE.json` + `LICENSE`）。
  2. 元数据：Resource type = Dataset；License 选与 `LICENSE-DATA` 一致的 CC BY-NC-SA 4.0（或你在 A3 改后的许可）；Title/Description 引用 `docs/DATASET_CARD.md` 的范围声明（**合成数据；边缘分布按 2020 统计校准；联合分布未经真实数据验证**）；Related identifiers 填 GitHub 仓库 `https://github.com/Vucius/DateGen_For_Dating_Profile`（is supplemented by）。
  3. 发布后取得 DOI（可先 “Reserve DOI” 再发布）。
  - 也可启用 Zenodo–GitHub 集成，在 GitHub 创建 Release 时自动归档代码；数据分片仍需手动上传。
- [ ] **A8. 把 DOI 写回项目**：
  - `CITATION.cff`：取消注释并填写 `doi:`（仓库地址 `repository-code` 已按 `git remote` 填好，请核对是否正确）。
  - `README.md`、`docs/DATASET_CARD.md` §11：加上 DOI 徽章/引用格式。
  - 再提交一次（此次改动只涉及文档，不影响数据哈希）。
- [ ] **A9. 首次推送后检查 GitHub Actions**（`.github/workflows/tests.yml`）：矩阵 Python 3.9–3.12 全部变绿。**我只在本机 3.9 上跑过**，3.10–3.12 未验证；若有失败，把日志发给 agent。

## B. 需要你申请/获取的外部数据（agent 无法代办）

- [ ] **B1. 申请真实微观数据**以验证联合分布（目前**完全没有**）。均为学术免费，但需注册并签署数据使用协议：
  - CGSS（中国综合社会调查）<http://cgss.ruc.edu.cn>
  - CFPS（中国家庭追踪调查）<https://opendata.pku.edu.cn/dataverse/CFPS>
  - CHARLS（中国健康与养老追踪调查，适合 45+）<https://charls.pku.edu.cn>
- [ ] **B2. 拿到数据后**：按 [docs/FIDELITY.md](docs/FIDELITY.md) §2 重编码为本项目字段，运行 `fidelity_report.py --reference`。（重编码脚本可让 agent 针对你拿到的具体数据文件编写；注意不得把原始微观数据提交进公开仓库。）
- [ ] **B3. 回查一手原始表格**（目前只有二次转载，标记为 `[待核原表]`；见 `range_references/Archive/2020年基准替代来源补充核验.md`）：
  - 《中国人口普查年鉴-2020》表 5-1：未婚/有配偶/离婚/丧偶占比——归档要点 1.38% 与二手 2%–3% **相互冲突**，需要原表裁决，当前校准检查仅为 `warn`。
  - 第五次国民体质监测公报原文：20–24 岁身高 172.6/160.6 cm、分省腰围/臀围。
  - 《中国人的性》原书表格：2015 年自认同性恋 4.4%。
  - 2020 年男/女吸烟率（疾控中心原文），目前用 2018 年结构推算。
  - 2020 年性别收入比：第四期妇女地位调查未公布；若能找到权威口径，更新 `GENDER_INCOME_MULT` 与 `calibration_targets.json`。

## C. 需要你做的决定

- [ ] **C1. 城市预设的定位**：`urban_dating` / `tier1_elite` 没有任何统计依据（设计先验）。论文中是（a）明确写为“自选择人群设计值”，还是（b）找一份真实相亲平台公开统计来校准？
- [ ] **C2. 联邦学习实验的标签字段与客户端划分方案**（例如以 `education`/`marital_status`/`health_status` 为伪标签；按省份分组 or Dirichlet α=？）。需要在论文方法部分固定并报告 `partition_manifest.json`。
- [ ] **C3. 是否需要“匹配/推荐”任务**。当前 `partner_preference` 是本人属性的确定性函数，且没有“想找的性别”字段，**不能当独立匹配标签**。若实验需要，需要先设计偏好/交互生成机制（见 §F）。
- [ ] **C4. 伦理/合规**：数据完全合成、无人类受试者，但含性取向、宗教、政治、健康、毒品、征信等敏感属性。按所在机构政策确认是否需要伦理豁免声明；投稿时附上 `docs/DATASET_CARD.md` §8 的说明。
- [ ] **C5. 发布位置**：仅 Zenodo，还是同时 Hugging Face Datasets / 其他？（如需 HF，需要 dataset card 元数据头与 loader，可交给 agent。）

## D. 日常维护提醒

- [ ] 每次修改会改变采样结果的生成逻辑，都要提升 `GENERATOR_VERSION`、更新 `FIELD_EVIDENCE.md` 与补充核验 §11，并重新构建发布版；**已发布版本的数据文件不得原地改动**（版本号即哈希）。
- [ ] 论文/README 引用时务必同时写明：生成器版本、seed、preset、`RELEASE.json` 哈希；对 C/D 级字段不要用“2020 年统计数据”措辞（见 `range_references/FIELD_EVIDENCE.md`）。
- [ ] 本地仍有未跟踪的 `.DS_Store` 等系统文件已被 `.gitignore` 排除，无需处理。

## E. 已知局限（写论文时必须披露，不是待办但需要你知悉）

联合分布未验证；城市预设为设计先验；`partner_preference`/`hobbies` 等为规则或模板派生；缺失仅 MCAR；性别收入差、1980 年前独生子女率等为建模假设（D 级）。完整列表见 [docs/DATASET_CARD.md](docs/DATASET_CARD.md) §6。

## F. 可以交给 agent 继续做的技术工作（不需要你亲自动手，但需要你下指令）

- [ ] 为 CGSS/CFPS/CHARLS 编写重编码脚本（依赖 B1）。
- [ ] 解耦 `partner_preference`：引入独立的偏好噪声，并增加“想找的性别”字段（需同步 schema、字典、校验器、测试）。
- [ ] 为缺失机制增加 MAR/MNAR 选项（`--missing-mechanism`）。
- [ ] 增加省级收入/吸烟等地区梯度（需要先有 B3 的权威分省数据）。
- [ ] 提供 TSTR/TRTR 评估示例脚本（可选依赖 scikit-learn，放在 `examples/`，不进入核心零依赖路径）。
- [ ] Hugging Face 打包（见 C5）。
