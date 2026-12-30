# 办公楼空调每日建议

**做了什么。** 用一栋真实办公楼公开的数据，给空调工程师每天出一张单子：明天每个区提前几分钟开空调，哪些区一直开得太冷，哪些机器夜里还在转。每一行都要人确认，程序不开关任何设备。

**得到什么。**

- **几点开。** {{headline_body}}
- **太冷。** {{judged_n}} 个区上班时平时的读数全都低于 24 度，其中 {{raise_n}} 个区的大压缩机几乎从不停。这份名单用 8 月底以前的数据定下，到 9 至 12 月还有 {{stayed}} 个在上面。
- **夜里。** {{f1_area}}一个区就用掉全楼空调电的 {{f1_share}}，而且夜里比白天开得多。第一个要问的是它。
- **听懂留言。** 封存的 {{asked_n}} 条说冷说热的留言里，本机小模型弄错或漏掉 {{model_slips}} 条，关键词规则 {{rule_slips}} 条，所以用模型。留言是 AI 助手写的，不是真有人说的。

**最大的局限。** 温度计挂在天花板上，读数不等于座位上的温度；没有人数，数据里也没有现在的设定温度。没有工程师用过这张单子，也没有做过试点。所以这里只说“读数偏低”“压缩机几乎不停”，**不说省了多少电**。

![网页](docs/img/page.png)

**在线打开：<https://luoaini1213.github.io/office-cooling-planner/>**，手机上也能看。下载以后双击 `docs/index.html`，不用联网。

## 几点开

现在这栋楼每天差不多同一时间开（8 点差十几分）。可是有的早上本来就不热，有的早上热得多。比了四种办法，看平均要提前几分钟，才能保证准时凉到 25 度（25 是假设）：

- **全楼一个数**：所有区提前同样多。
- **每个区一个数**：每个区写死一个提前量。这是最强的简单对照。
- **速度规则**：还要降几度，乘上这个区最近降 1 度要几分钟，再加这个区的余量。
- **梯度提升树**：很多棵小决策树接力，每一棵补前面的误差。它拿到的信息比规则多。

写死的数手算一次：某个区定余量的 40 个早上里，39 个在 29 分钟内凉到 25 度，再加保险 2 分钟，天天提前 31 分钟。

速度规则手算一次：6 点半读数 26.3 度，要降 1.3 度；这个区最近降 1 度约 7.1 分钟，估 10 分钟；加这个区的余量 5 分钟，再加保险 2 分钟，提前 17 分钟。

**期末考**

{{exam_block}}

**彩排**（7 到 8 月的午休后重开，{{reh_events}} 次，用来定余量，不算成绩）

{{reh_table}}

{{reh_judged}} 另有一个更省事的对照：只看这个区最近 20 次里最长的那次，再加 2 分钟。它不看读数，已经比写死的数短很多。

**9 到 12 月的早上**（{{seen_events}} 次。开工前的可行性试算已经看过这一段，只能当参考）

{{seen_table}}

{{seen_judged}}

几点要一起看：

- **考试改变了单子。** 彩排和 9 到 12 月的早上，规则都过了线；封存的考题没过。事先说好只认考题，所以单子上用写死的数，按读数算的数只跟在后面当参考。早上的差距更大（{{seen_gap}} 分钟），可是那一段早就看过，不能拿来推翻考试。想换成规则，得用没看过的早上再考一次，这份公开数据里已经没有了。
- **要按读数算，只能等早上 6 点半的读数。** 头天傍晚还不知道第二天早上几度，只能用最近几天的中间值猜，平均要提前 {{seen_evening}} 分钟，和写死的数（{{seen_area}} 分钟）差不多；看了 6 点半的读数再算，才降到 {{seen_rule}} 分钟。
- **写死的数吃亏，一部分是因为保险给得多。** 彩排里把四种办法都拉平到 95% 准时，每个区一个数是 {{level_area}} 分钟，速度规则是 {{level_rule}} 分钟，规则还是短。
- **算的时候当成晚开几分钟不影响降温快慢，这不完全对。** 早上晚开 10 分钟，大约多用 {{later_morning}} 分钟；中午晚开 10 分钟，房间热得快，大约多用 {{later_lunch}} 分钟，刚好把 2 分钟保险用掉。
- **换成 26 度。** 规则比每个区写死一个数，彩排里短 {{gap26_lunch}} 分钟，9 到 12 月的早上短 {{gap26_seen}} 分钟，都比 25 度时少。

## 哪里开得太冷

两个互相独立的迹象。一是**读数**：上班的核心钟点里，开着的时候读数大多低于 24 度。二是**大压缩机几乎不停**：到了设定的温度，压缩机会停一停，只剩风扇转；整天不停，多半是一直没到设定的温度，也可能是机器偏小或者有毛病，所以要先去现场看。第二条不看温度计。

{{cold_table}}

- 读数偏低的不是几个区，是全部 {{judged_n}} 个区。2019 年有温度读数的那些月份，空调用电有 {{below24}} 是在读数已经低于 24 度时用的，{{below22}} 是在低于 22 度时用的。所以真正分出先后的是第二个迹象。
- 两个都有的 {{raise_n}} 个区写“建议调高 1 度”。这些区多半一直没到设定的温度，设定很可能比读数还低，**先调 1 度可能看不出变化**，要一天一度地往上走，走到压缩机开始停。2楼2区可能是设备间，先问清楚再调；它有很多台小机器，这里只看了最大的一台。
- 只有读数低的 {{look_n}} 个区（{{look_areas}}）写“先去看一眼”。它们的压缩机会停，说明已经到了设定的温度，多半是设定本身就低。
- 名单稳不稳：{{stayed_of}} 个区里 {{stayed}} 个（{{stayed_share}}）在 9 到 12 月用同一套界线算出来还在，过了事先定的 80%。不过名单本来就占了大多数，随便抽也能对上 {{by_luck}}。更有说服力的是另一头：当时不在名单上的 {{others}} 个区，后来 {{others_out}} 个都没进来。掉出去的是{{left}}。
- 温度计之间对得上：早上 5 点空调关着的时候，各区平时的读数在 {{open_low}} 到 {{open_high}} 度。可是空调一开，读数会受冷风影响，偏低多少不知道。所以**调之前先拿温度计在座位边量一次**。

## 夜里还在转的机器

{{night_table}}

（到 2019 年 8 月 29 日为止的 28 晚。）2楼2区可能是设备间，这是开工前就知道的。数据里更大的一件是**{{f1_area}}的 {{f1_unit}}**：28 晚里转了 {{f1_nights}} 晚，每晚约 {{f1_kwh}} 千瓦时。3 到 8 月，这个区用掉全楼空调电的 {{f1_share}}；全楼夜里的空调电，{{f1_night_share}} 是它用的。它没有温度计，夜里平均 {{f1_night_kw}} 千瓦，工作日上班时间平均 {{f1_office_kw}} 千瓦，是反着开的。数据看不出那里是什么地方、为什么这样。第一个要问的就是它，问清楚之前不要关。

## 每天能改多少

写在 `cooling/limits.py` 里，不经过模型：设定温度一天最多改 1 度，只往 24 到 27 度里走；同一个区有人说冷有人说热，或者平时读数偏低却有人说热，都不改，交给工程师。数据里没有现在的设定温度，要由工程师填。

## 试点要多大才看得出来

只有计划，没有做。用过去真实的每周用电，抽 6 个区假装用电少了几成，看十次里有几次看得出来：6 个区调、6 个区不动、前后各四周，要用电少 **{{trial_visible}}%** 才有八成把握看出来，真少 10% 时只有 {{trial_10}} 的机会看出来。开工前粗估的 10% 太乐观。把 {{judged_n}} 个区全用上也要 {{trial_all}}%。更好的办法是**两组对调**：前四周第一组调高，后四周换第二组，同样 12 个区、8 周，{{trial_swap}}% 就看得出来。见 [docs/trial-plan.md](docs/trial-plan.md)。

## 听懂留言

{{comment_block}}

## 数据里的坑

- 2018 年 9 月中到 2019 年 3 月 6 日温度计被拆走，最早 8 月下旬就有一个区没了读数。
- 装回来以后和拆走以前不好比：中午停机 30 分钟后读数还不高于 26 度的，2019 年 3 到 8 月有 {{lunch26_2019}}，连 2018 年一起算只有 {{lunch26_all}}。是温度计换了位置，还是空调用法变了，看不出来。所以太冷名单只用 2019 年的读数。
- 2019 年 6 楼的文件在 10 月 22 日断掉，最后一行是坏的，读的时候丢掉并记下来。
- 5楼1区开着时读数只有 15 度左右，凡是说温度的地方都不算它。
- 1 楼没有温度计。早上灯先亮、空调后开，开灯的可能是保洁，所以不当成“员工到了”。
- 有的区开机后先吹半小时以上的风，压缩机才转。这种不算制冷开始。

## 文件在哪

| 位置 | 内容 |
|---|---|
| [docs/design.md](docs/design.md) | 算结果以前写好的考法和及格线，后来改了什么 |
| [docs/requirement.md](docs/requirement.md) | 一页产品需求，带停用规则 |
| [docs/manager-one-page.md](docs/manager-one-page.md) | 给物业经理的一页 |
| [docs/metrics.md](docs/metrics.md) | 每个指标怎么算，对应哪条 SQL |
| [docs/trial-plan.md](docs/trial-plan.md) | 一页试点计划 |
| `checks/recount.py` | 考完以后的复算：不用项目里的代码，从原始文件重算一遍 |
| `sql/` | 15 条查询：挑主机、找开机、量降温、太冷名单、夜间机器、用电 |
| `cooling/` | Python 代码：读数据、四种办法、打分、限制、留言 |
| `results/` | 全部结果。说明和网页里的数都从这里写进去 |

## 怎么运行

需要 Python 3.12，约 1.2 GB 磁盘。数据放在环境变量 `COOLING_DATA` 指的文件夹里，没设就放 `data/`。

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Linux 和 Mac 用 .venv/bin/python
python scripts/run_all.py            # 下载约 733 MB，核对校验码，重算全部结果，4 核笔记本约 4 分钟（不算下载）
python scripts/make_plan.py 2019-08-30   # 打印某一天的单子
python scripts/read_comments.py dev  # 重读练手的留言，要先用 Ollama 装好 qwen3.5:4b
python -m pytest                     # 测试，不需要下载数据
python scripts/mutation_check.py     # 故意改坏代码，看测试会不会变红
python checks/recount.py             # 从原始文件另算一遍，要另装 pandas
```

测试 {{tests}} 项。故意改坏代码 {{mutants}} 处，{{caught}} 处被测试发现。

## 谁核对过

冻结以后，另一个没参与开发的 AI 助手做了三件事：

- 跑考试，只跑一次，成绩照实写。
- 用自己写的代码（`checks/recount.py`）从原始文件重算：{{recount_starts}} 次开机一次不多一次不少，降温分钟数全部一样；考题里写死的数和速度规则的提前量、准时比例也一样。
- 另外改坏 {{new_faults}} 处新的地方。冻结时的测试只发现了 {{new_caught}} 处，漏掉的补了测试，现在全都能发现。

考完以后改了什么，都记在 [docs/design.md](docs/design.md) 最后一节。考试用的规则、提示词和界线没有动。

## 没做到的

- 封存的考题是午休后重开，单子管的是早上开机，两种时候不一样热。早上的数据在试算时都看过，没有没看过的可以考。
- 只有一栋楼，在曼谷，全年都热。换到有冬天的地方，要重新定余量。
- 没有室外温度，没有人数，没有设定温度。
- 25 度算不算凉、8 点半要不要凉下来，都是假设，要由用的人定。
- 60 分钟还降不到 25 度的时候，早几分钟开没有用，单子不会提醒是不是设备有毛病。
- 试点、停用规则里的数是建议，没有在楼里试过。

## 许可和来源

代码是 MIT 许可。数据来自 CU-BEMS：Pipattanasomporn, M., Chitalia, G., Songsiri, J., Aswakul, C., Pora, W., Suwankawin, S., Audomvongseree, K., Hoonchareon, N.，[figshare](https://doi.org/10.6084/m9.figshare.11726517)，论文见 *Scientific Data* 7, 241（2020），<https://doi.org/10.1038/s41597-020-00582-3>，许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)（2026-12-29 在 DOI 登记处查看）。原始数据不放进本仓；`results/` 和网页里的数是按分钟读数重新汇总的。

另有一个相关的仓：[园区用能监控](https://github.com/LUOaini1213/campus-energy-watch)，看的是整栋楼的电表，这里看的是楼里每个区的空调。

这是 Wenjie Luo 的个人学习项目，写代码和文字时用了 AI 编程工具。

## In English

A daily list for the engineer who runs an office building's air conditioning: how many minutes early to start each area tomorrow, which areas are kept too cold, and which units ran at night. It uses public one-minute data from a seven-storey office building in Bangkok (CU-BEMS, July 2018 to December 2019). A person confirms every line; nothing is switched automatically.

{{headline_en}} All {{judged_n}} areas with a usable sensor read below 24 °C during working hours; in {{raise_n}} of them the main compressor hardly ever paused, and {{stayed}} of those {{stayed_of}} met the same criteria again in September to December. One area on floor 1, which has no temperature sensor, used {{f1_share}} of the building's cooling electricity and ran more at night than by day; that is the first thing to ask about. For reading short comments about feeling cold or hot, a small local model made {{model_slips}} direction errors in {{asked_n}} sealed test messages against {{rule_slips}} for keyword rules, so the page uses the model; the messages were written by an AI assistant, not by people in the building.

Sensors hang from the ceiling, so readings are not desk temperatures. There are no occupancy counts and no thermostat settings, no engineer has used the list, and no trial has been run, so no energy saving is claimed.
