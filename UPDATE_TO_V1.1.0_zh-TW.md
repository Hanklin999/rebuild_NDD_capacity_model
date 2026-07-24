# 將目前 GitHub 更新到 v1.1.0

## 1. 先備份本機資料夾

將目前資料夾複製一份，例如：

```text
rebuild_NDD_capacity_model_backup
```

## 2. 複製新版檔案

將 v1.1.0 ZIP 解壓後，把內容複製到既有 repository：

```text
C:\Users\chihh\OneDrive\文件\GitHub\rebuild_NDD_capacity_model
```

選擇取代同名檔案。

不要刪除原本隱藏的 `.git` 資料夾。

## 3. 重新安裝套件

```powershell
cd "C:\Users\chihh\OneDrive\文件\GitHub\rebuild_NDD_capacity_model"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

若 `.venv` 不存在：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

## 4. 跑測試

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

應看到所有 tests passed。

## 5. 本機開啟 Streamlit

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

檢查：

- 四個參數分頁可操作
- 一週 Daily actions 表正常
- N/S SOC 表正常
- 各地區 LH Count 表正常
- CSV 可以下載

## 6. GitHub Desktop

Commit summary：

```text
Release v1.1.0 weekly SOC and regional LH planner
```

Commit description：

```text
Redesign parameter controls, add weekly action tables, regional LH outputs, Chinese documentation, and portfolio playbook.
```

接著：

```text
Commit to main → Push origin
```

## 7. Streamlit Cloud

Push 後通常會自動重新部署。

若沒有更新：

1. 打開 Streamlit Community Cloud。
2. 進入 App settings。
3. 點 Reboot app。
4. 查看 Logs 是否有套件或 Python 版本錯誤。

## 8. GitHub Release

建立 Tag：

```text
v1.1.0
```

Release title：

```text
v1.1.0 — Weekly SOC and Regional LH Decision Support
```
