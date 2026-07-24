# 如何用這個作品提高履歷價值

這份文件的目標不是教你把 GitHub 放上履歷就結束，而是讓這個專案變成你申請 Operations DS、Supply Chain DS、Decision Science 時可以被追問、也不怕被追問的案例。

## 一、這個專案真正能替你補什麼？

你原本的 Shopee 經驗已經證明：

- 理解物流營運
- 做過 capacity planning
- 能跨部門推動政策
- 能將分析轉成營運決策

這個 GitHub 額外補上：

- Mathematical formulation
- Mixed-integer optimization
- Forecast baseline
- Planning under uncertainty
- Configurable decision-support interface
- Modular pipeline、tests 與 deployment

因此它不是新的虛構故事，而是把真實經驗往 Operations Science 方向翻譯。

## 二、先達到「真的擁有這個專案」的最低標準

在履歷上放之前，你應該能不看程式回答以下問題：

1. Potential NDD demand 怎麼算？
2. 訂單日期為什麼不等於 SOC processing date？
3. Solver 的四種主要 decision variables 是什麼？
4. Processing capacity constraint 怎麼寫？
5. Route capacity 和 active-store coverage 有何不同？
6. 為什麼 Ranking 是 binary variable？
7. OT 如何增加 capacity，又如何增加 cost？
8. Monte Carlo 為什麼可能出現 breach，即使 optimizer 的方案本身可行？
9. 哪些功能沒有做，為什麼？
10. 哪些程式由 AI 協助，你個人 ownership 在哪裡？

答不出來時，不要急著加更多 feature；先讀：

- `assumptions.md`
- `mathematical_formulation.md`
- `flow_mapping.py`
- `optimization.py`
- `presentation.py`

## 三、親手完成三個實驗

這比再 vibe code 十個功能更能提高履歷價值。

### 實驗 A：增加 S SOC sorting capacity

保持其他條件不變：

- S SOC 50K → 60K → 70K

記錄：

- Affected-demand rate
- S SOC utilization
- OT 時數
- 總成本
- 是否仍需 Ranking action

要回答：

> 南倉 capacity 增加到哪個區間後，需求限制才明顯下降？

### 實驗 B：只增加 Dock，不增加 sorting capacity

例如：

- S SOC Dock 25 → 35
- Processing capacity 維持 50K

要觀察：

> 如果結果幾乎不變，代表 sorting 而非 Dock 才是 bottleneck。

這是很好的 sensitivity-analysis 故事。

### 實驗 C：提高 OT 成本

例如：

- NT$100K → 200K → 400K／小時

觀察 optimizer 是否：

- 減少 OT
- 增加 NDD restriction
- 增加 Ranking action

要回答：

> 模型如何在服務可用性與營運成本之間重新取捨？

### 每個實驗留下什麼證據？

每個實驗新增一個 Markdown：

```text
docs/experiments/
├── 01_south_capacity.md
├── 02_dock_bottleneck.md
└── 03_overtime_cost.md
```

每份包含：

- 問題
- 控制變數
- 改變參數
- 結果表
- 一張 Streamlit 截圖
- 3 句 business insight
- 模型限制

## 四、親手改一個小功能

不要再要求 AI 一次重寫整包。自己完成一項：

- 新增 public holiday calendar
- 將 order share 與 store share 拆開
- 新增 Sunday capacity test
- 新增策略 side-by-side table
- 新增一個輸入錯誤提示
- 調整一個 Expected-action rule

操作流程：

1. 找到相關檔案。
2. 先寫一個 test。
3. 修改 code。
4. 跑 `pytest`。
5. 用單獨 commit 推上 GitHub。

這個 commit 是你證明「我不只是收到 AI code」最有力的證據。

## 五、GitHub 頁面應該整理成什麼樣子？

### About 區塊

Description：

```text
Configurable NDD capacity planner using forecasting, MILP optimization, regional LH planning, Monte Carlo validation, and Streamlit.
```

Website：填入 Streamlit live URL。

Topics：

```text
supply-chain
operations-research
operations-data-science
ortools
mixed-integer-programming
monte-carlo
streamlit
forecasting
```

### README 第一屏

應該立即看到：

- 一句話問題
- Live Demo
- App screenshot
- 決策流程
- 三個主要結果
- Data disclaimer

### GitHub Release

建立：

```text
v1.1.0 — Weekly SOC and Regional LH Decision Support
```

Release note 寫：

- redesigned parameter controls
- weekly action tables
- N/S SOC capacity table
- regional LH output
- Traditional Chinese documentation

## 六、履歷怎麼寫？

### Operations / Supply Chain DS 版

> Rebuilt a nationwide next-day-delivery planning framework as a configurable Python decision-support application, integrating calendar-based demand forecasting, mixed-integer capacity optimization, regional LH planning, and Monte Carlo validation across two SOCs and six geographic clusters.

> Translated processing, dock, truck, store-coverage, and route-capacity rules into testable constraints and weekly operating recommendations, including NDD restrictions, overtime, SOC risk, and regional route counts.

### 比較保守、誠實揭露 AI 的版本

> Led the problem formulation and AI-assisted development of a supply-chain planning application, converting real fulfillment rules into configurable demand, capacity, route, and uncertainty scenarios using fully synthetic data.

### 不要寫

- Developed a novel optimization algorithm.
- Built a production-grade Amazon-style planning system.
- Generated verified savings of NT$X.
- Independently coded the full platform from scratch.

## 七、LinkedIn Project 欄位

### Title

```text
NDD Capacity Decision Support — Forecasting, Optimization & Simulation
```

### Description

```text
Reconstructed a real-world next-day-delivery capacity-planning problem as a configurable Python and Streamlit application using fully synthetic data.

The system maps platform demand and seller drop-off timing into SOC workload, solves accepted NDD volume, overtime, and regional LH counts with mixed-integer optimization, and stress-tests the plan under demand and capacity uncertainty.

My ownership focused on operational assumptions, mathematical formulation, scope decisions, validation logic, and planner-facing product requirements, with AI-assisted software development.
```

附上：

- GitHub URL
- Streamlit URL
- 一張一週 SOC／LH 結果截圖

## 八、三分鐘 Demo Script

### 0:00–0:30：問題

> SPX 正常日約有 80 萬訂單，其中約 25% 是潛在 NDD，但 N/S SOC 合計基礎處理量低於需求，因此團隊必須持續做限量、加班與車趟規劃。

### 0:30–1:10：模型

> 我先將訂單日期透過 seller drop-off behavior 轉換成 SOC processing date，再把接受量、Ranking、OT 與 regional LH count 定義成 decision variables。Processing、Dock、Truck、Route capacity 和 active-store coverage 都是 hard constraints。

### 1:10–1:50：操作前端

調整：

- Spike day demand
- S SOC capacity
- OT cost

然後執行模型。

### 1:50–2:30：解讀結果

展示：

- Daily actions
- N/S SOC expected parcel vs threshold
- Regional LH count
- Binding route constraint

### 2:30–3:00：限制與下一步

> 現在是 synthetic decision-science reconstruction，尚未處理 mid-mile、SLA 和 individual-store routing。下一步會先拆分 store share 與 order share，並加入 public-holiday processing rules。

## 九、面試常見追問

### 為什麼用 MILP？

因為決策同時包含：

- 連續接受量
- 0/1 Ranking action
- 整數 OT 小時
- 整數 route count

而且必須同時滿足多個 capacity constraints。

### 為什麼不是純 forecast？

Forecast 只回答需求可能是多少；營運還需要決定在有限資源下如何承接與配置。

### 為什麼需要 Monte Carlo？

Optimizer 的 nominal plan 只對一組預測值可行。實務中的需求與產能都有波動，因此要檢查 breach probability 和 P95 backlog。

### 為什麼 LH Count 可能很多但 utilization 很低？

因為 route 除了要裝得下包裹，也要覆蓋足夠 active stores。此時主要限制是 geographic coverage，而不是 parcel volume。

### 都是 AI 寫的嗎？

建議回答：

> I used AI-assisted coding to accelerate implementation. I personally owned the operational reconstruction, assumptions, mathematical formulation, constraint validation, model scope, result interpretation, and product requirements. I also validate changes through tests and scenario experiments.

然後展示一個你親手完成的 commit。

## 十、你接下來最有效率的行動

### 本週

1. 部署 v1.1.0。
2. 補一張首頁截圖。
3. 做 S SOC capacity experiment。
4. 親手新增一個 test。
5. 練三分鐘 demo。

### 履歷投遞前

1. README 放 Live Demo。
2. 建立 GitHub Release。
3. 完成三個 sensitivity experiments。
4. 將專案放在履歷 Projects 第一或第二個。
5. 準備 10 個技術與 business 追問。

做到這裡，專案的價值才會從「一個 AI 生成的網站」升級為：

> 你能把真實供應鏈營運問題，轉譯成可求解、可驗證、可操作、也能清楚說明限制的決策系統。
