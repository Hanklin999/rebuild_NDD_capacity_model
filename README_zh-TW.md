# NDD 隔日到貨 Capacity Decision Support — v1.1.1

[English README](README.md) · [使用說明](docs/USER_GUIDE_zh-TW.md) · [作品集價值提升指南](docs/PORTFOLIO_PLAYBOOK_zh-TW.md)

這是一個把「隔日到貨物流規劃」重建成 Python 決策系統的作品。

你可以把它想成一個物流規劃員每天早上會打開的模擬工具：

1. 輸入未來幾天可能有多少訂單。
2. 設定北倉、南倉、Dock、貨車與路線上限。
3. 模型決定一天能接多少 NDD、要不要加班、要開幾條 LH route。
4. 前端整理成一週的風險與 Expected actions。

> 所有數字、成本、產能與規則皆為合成、匿名或依實務經驗重新建構，不包含任何公司機密資料。

## 線上 Demo 與產品介面

**[開啟 Streamlit 互動式決策工具](https://rebuild-ndd-capacity-model.streamlit.app/)**

以下截圖展示使用重建情境的一週規劃流程，所有數字僅供模型展示，並非公司真實營運成果。

### 1. 情境設定與一週決策儀表板

選擇規劃策略、規劃天數與模擬次數，查看一週 KPI 及每日建議行動。

![情境設定與一週決策儀表板](demo/01ScenarioConfiguration.png)

### 2. 各地區運輸資源配置

依日期與地區查看建議 LH Count、路線容量使用率、主要限制與建議行動。

![各地區 LH 規劃與決策支援](demo/02DecisionSupport.png)

### 3. 產能分析

比較規劃期間的潛在 NDD 需求、各地區需求組成、SOC 處理使用率及各地區 LH Count 趨勢。

![產能與需求分析](demo/03CapacityAnalytics.png)

### 4. Monte Carlo 風險模擬

透過壓力測試與風險指標，評估需求及產能波動下規劃方案的穩健性。

![Monte Carlo 風險模擬](demo/04RiskSimulation.png)

## 這個專案在解決什麼？

SPX 每天可能有大量訂單，其中一部分選擇 NDD。問題是：

- SOC 的分貨量有限。
- Dock 一天只能讓有限車趟進出。
- 貨車與 route 數量有限。
- 賣家不一定收到訂單後立刻寄件。
- 週末與活動日會把包裹集中到特定工作日。

如果接太多 NDD，物流會爆量；如果限制太多，使用者體驗又會變差。

因此模型要在以下選項中做取捨：

- 接受多少 NDD 訂單？
- 是否把 NDD 運送選項調到第二順位？
- N SOC、S SOC 是否需要加班？
- 各地區需要多少 LH Count？
- 哪些需求必須被限制？

## 系統流程

```text
設定需求與活動日
        ↓
預測未來 NDD 訂單
        ↓
換算賣家實際寄件與 SOC 到貨日
        ↓
OR-Tools / MILP 求解 Capacity Plan
        ↓
Monte Carlo 檢查需求與產能波動風險
        ↓
Streamlit 顯示一週行動簡表
```

## v1.1.0 新增了什麼？

### 1. 參數變得比較直觀

前端分成四個部分：

#### ① 需求與日曆

可以調整：

- 一般日 SPX 訂單量
- 一般日與 Spike day 的 NDD 占比
- Spike day 清單
- 每週固定免運日與額外活動日
- 週五晚間需求倍率
- Ranking 調整對 NDD 的影響
- 賣家寄件時點與週末自主寄件比例

每個參數旁邊都有中文小字，說明它代表什麼、會影響哪一段模型。

#### ② SOC、貨車與 LH

可以分別調整 N SOC 與 S SOC：

- 每日處理量
- Dock 數
- IB / OB 輪次
- 可用貨車數
- 每車每日可跑幾趟
- 每日 LH Count 上限
- 加班上限與成本

前端會立即算出：

- IB 車趟上限
- OB 車趟上限
- 貨車車趟上限
- 最終有效 LH 上限

#### ③ 各地區占比

可以自己新增、刪除或調整地區：

- 地區名稱
- 對應 N SOC 或 S SOC
- 訂單占比

所有地區占比必須等於 100%。前端也會預覽推估門市數與一般日 NDD。

#### ④ 成本與風險

可以調整：

- 每條 LH route 成本
- 每張受影響訂單的成本 proxy
- Ranking action 固定成本
- 需求波動
- SOC 處理能力波動
- LH 單趟容量波動

### 2. 結果改成一週行動簡表

#### 每日行動摘要

告訴你每天：

- 潛在 NDD
- 模型可以承接多少
- 多少訂單受影響
- Affected-demand rate
- 全網 LH Count
- SOC 加班時數
- 風險
- Expected actions

#### N SOC / S SOC 表

告訴你每天每座 SOC：

- Expected parcel / processing threshold
- 處理使用率
- Capacity buffer
- LH Count / 上限
- LH 使用率
- OT 時數
- 風險
- Expected actions

#### 各地區 LH Count 表

告訴你每天每個地區：

- Expected parcel / LH capacity
- 模型建議 LH Count
- 因門市覆蓋需要的最低 LH Count
- 因包裹量需要的最低 LH Count
- 哪一個限制正在主導 route 數
- 每趟平均包裹數
- LH 使用率
- 風險與 Expected actions

## 重要名詞

### NDD

Next-Day Delivery，隔日到貨。

### SOC

Sorting / Operations Center，本專案簡化為：

- **N SOC**：北倉
- **S SOC**：南倉

### IB / OB

- **IB（Inbound）**：first-mile 貨車把賣家寄出的包裹送進 SOC。
- **OB（Outbound）**：last-mile 貨車把 SOC 分好的包裹送往目的門市。

### LH Count

本專案裡代表每天安排的 route 趟數。實務名稱可能因公司而異，模型中以 `routes` 表示。

### Processing threshold

當天 SOC 可用的處理門檻：

```text
基礎處理量 + 加班增加的處理量
```

### Affected-demand rate

```text
未被承接的潛在 NDD 訂單 ÷ 潛在 NDD 訂單
```

未被承接可能來自：

- 全平台 Ranking 調整
- 分區 NDD cap

### Capacity buffer

```text
當日可用處理量 − 預估處理包裹
```

越接近 0，代表越接近容量極限。

## 如何在 Windows 執行？

在專案資料夾開啟 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

不需要執行 `Activate.ps1`。

也可以直接雙擊：

1. `scripts/setup_windows.bat`
2. `scripts/run_streamlit_windows.bat`

## 如何執行測試？

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 這個作品可以證明什麼？

比較合理的說法：

- 能把營運問題拆成 inputs、decision variables、constraints 與 objective。
- 能把需求、Seller drop-off、SOC 與 LH 邏輯串成 pipeline。
- 能使用混合整數規劃建立可行的 capacity plan。
- 能用 Monte Carlo 檢查最佳方案在波動下是否仍可靠。
- 能把模型包裝成 planner 可以調參數的介面。

不應過度宣稱：

- 這是正式 production model。
- Forecast 已在真實資料上證明準確。
- 這是完整的 digital twin。
- 模型計算出真實公司的成本節省。
- 所有程式碼都是完全不使用 AI 徒手撰寫。

## AI / Vibe Coding 說明

這個專案使用 AI 輔助開發。你的真正 ownership 應該來自：

- 問題來自真實工作經驗。
- 你定義哪些規則合理、哪些數字矛盾。
- 你選擇 decision variables 與 hard constraints。
- 你決定哪些範圍不做。
- 你能驗證輸出並說明限制。
- 你能親手修改、測試與持續迭代。

AI 幫你加速 coding，不代表你可以完全不懂模型。真正加分的是你能夠回答：

> 為什麼模型做出這個決定？哪一條限制正在生效？參數改變後，結果為什麼跟著變？

## 建議閱讀順序

1. `docs/assumptions.md`：先理解所有假設。
2. `docs/mathematical_formulation.md`：理解變數、限制與目標函數。
3. `src/.../flow_mapping.py`：理解訂單日期不等於 SOC 處理日期。
4. `src/.../optimization.py`：理解 solver 決定什麼。
5. `src/.../presentation.py`：理解風險與 Expected actions 如何產生。
6. `app.py`：理解使用者輸入如何進入 pipeline。

## 模型沒有做什麼？

此版本刻意不做：

- Mid-mile 交換貨
- SLA 計算
- 2,400 間個別門市 routing
- 免運門檻最佳化
- 真實資料庫與排程串接
- 自動執行關閉 NDD 或派車

Expected actions 是提示，不是系統自動下指令。

## 下一步

請閱讀：

- [完整使用說明](docs/USER_GUIDE_zh-TW.md)
- [如何讓這個作品真正提高履歷價值](docs/PORTFOLIO_PLAYBOOK_zh-TW.md)
