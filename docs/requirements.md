# 唯品会商品经营看板｜需求规格

首版为运营和管理层提供同一套只读看板。本地新版 HTML `唯品商品经营看板.html` 是页面基准。驾驶舱和拒退页按布蕾的补充更新。[统一看板确认](https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=11) · [驾驶舱补充](https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=16) · [拒退页补充](https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=15)

## 五页规格

| 页面 | 功能 | 数据来源 | 计算口径 | 验收标准 |
| --- | --- | --- | --- | --- |
| **01 经营驾驶舱** | 日期筛选、日趋势、月度同比。展示销售额、销量、客户数、转化率、客单价，另列不含拒退的销售额和销量、拒退件数和率、OTD 推广花费和产出。展示前台可售、后台 SKU 数、上线／部分上线商品数、补货表覆盖款数和 SKU 数、童装／童鞋授权方销售。 | [飞书唯品日数据表][daily]取全店指标。RPA 商品常态表取可售、状态和条码，补货覆盖数取第 05 页商品总表。商品经营表按款汇总授权方销售。 | 销售额、件数及 OTD 金额按日期加总。含／不含拒退各用源表对应列。单日客户数、转化率、客单价用源值。销售同比＝本期÷去年同期−1。商品数按商品 ID、款数按款号、SKU 数按条码去重。 | 对 **2026-11-26** 日表逐项核对。切换近 7 天和自定义日期，检查日趋势及同期。抽查一个多尺码的部分上线商品只计一次。 |
| **02 品类分析** | 展示一、二级品类款数、销售额、销量、占比和 TOP 款。 | [商品经营数仓表][sales]＋[唯品品类维护表][category]。 | 按款号匹配类目，分析范围为所选期间 TOP20＋新品，同款计一次。品类占比＝品类销售额÷范围内总销售额。TOP 款占比＝该款销售额÷本品类销售额。 | 任选一个类目核对合计、占比和第一名。一个同时入选 TOP20 和新品的款只计一次。 |
| **03 单品详情** | 按款号、负责人、TOP20／新品筛选。详情展示主图、商品链接、目标和跟单负责人、销售流量、同比、拒退及库存。 | 复用第 02、04、05 页数据。目标负责人读[唯品分款表][owner]，商品链接读[商品经营数仓表][sales]。 | TOP20 按区间销售额排，新品按唯品售龄 ≤30 天。UV 价值＝同区间销售额÷商详 UV。款级 UV 和转化率按同窗口的款级口径。 | 抽一个多 SKU 的款核对销售、负责人、库存和商品链接。测售龄 30 天入选、31 天不入选。 |
| **04 退货率分析** | 选择统计期和对比期。看超红线款数、最高拒退率和拒退件数合计。按款展示销量、拒退件数、金额、数量与金额拒退率。点击查看一级、二级原因及件数、占比、拒退率和金额。按风险给出调整提示。 | [商品经营数仓表][sales]取汇总，RPA 商品拒退明细取原因。与[魔方拒退商品分析][return]对齐。 | 数量拒退率＝拒退件数÷销量。原因件数占比＝该原因件数÷全部拒退件数。原因拒退率＝该原因件数÷销量。金额拒退率按魔方同窗口口径。原型红线默认 30%。 | 用 `K63066`、**2026-10-21 至 11-19** 对[布蕾的魔方截图][reject-example]，核对销量、拒退件数和比率，以及首个原因的件数、占比和拒退率。切换对比期后独立核对两期。 |
| **05 库存补货** | 展示总库存、唯品仓实物、前台可售、补货可用数、近 7 天销量、安全线、建议补货量及调拨／低动销提示。 | [聚水潭库存快照][stock]取实物，前台可售复用第 01 页。近 7 天销量、补货可用数、建议量取影刀《唯品补货表格.xlsx》「商品总表」。 | 实物库存用同日快照。补货可用数用表内结果，口径为主仓数量−天猫锁库。安全线＝近 7 天销量÷7×安全天数，默认 5 天。建议量用最新成功批次，按条码汇总到款。 | 选同一批次的一个多 SKU 款，核对仓库快照和 Excel 的逐条及款级合计。影刀结果缺失时显示「待同步」。 |

- **RPA 源表**位于数据魔方的 `KK树RPA-pg`。商品常态表 `wph_regular_product_list`，商品拒退明细 `wph_product_rejection_return_detail`。[数据魔方][warehouse]
- **影刀文件** `Z:\市场部\平台运营\国内小组\唯品会\活动表\1-活动总表\唯品补货表格.xlsx`，按「商品总表」中的条码和「补货数量」取结果。[文件位置][replenishment]

## 待确认

| 范围 | 待确认事项 |
| --- | --- |
| 01–03 | 销售排名和同比使用的销售额主口径。跨日客户数、转化率及客单价的权威口径。童装／童鞋授权方款号归属和活动标记来源。 |
| 02–03 | 四级品类、唯品售龄、主图、跟单负责人和款级 UV、转化率的正式字段。单品弹窗展示件单价还是客单价。 |
| 04 | 自定义对比期及全生命周期的历史覆盖。同行／竞品对标字段待核。 |
| 05 | 公司总库存的纳入仓库范围。低动销阈值和影刀生产结果表。 |

[daily]: https://kocotree.feishu.cn/base/NpKMbYYRFaPFL7s9xa9cNQr9n2L?table=tbldBMIObdhfG2N0
[sales]: https://bi.kktree.cn/#/data_source?tableId=lb4MFGWrtW
[category]: https://kocotree.feishu.cn/base/NpKMbYYRFaPFL7s9xa9cNQr9n2L?table=tblFafL3rvlUgoOv
[owner]: https://kocotree.feishu.cn/base/NpKMbYYRFaPFL7s9xa9cNQr9n2L?table=tblvZHJGxwvForpI
[return]: https://compass.vip.com/frontend/index.html#/rejectionAnalysis/index
[reject-example]: https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=15
[stock]: https://bi.kktree.cn/#/data_source?tableId=M36DmBym0S
[warehouse]: https://bi.kktree.cn/#/data_source
[replenishment]: https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=6
