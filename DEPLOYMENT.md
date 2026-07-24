# GitHub + Streamlit Community Cloud deployment

## 1. Test locally on Windows

The batch files avoid PowerShell's `Activate.ps1` execution-policy restriction.

1. Double-click `scripts/setup_windows.bat` once.
2. Double-click `scripts/run_streamlit_windows.bat`.
3. Open the local URL printed in the terminal, normally `http://localhost:8501`.
4. Change parameters, click **Run planning model**, and confirm results appear.

Equivalent PowerShell commands without activating the virtual environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## 2. Create and publish the GitHub repository with GitHub Desktop

1. Extract the v1.1 folder under your local GitHub directory.
2. Open GitHub Desktop.
3. Select **File → Add local repository** and choose the project folder.
4. If GitHub Desktop says it is not a Git repository, choose **create a repository here**.
5. Repository name: `rebuild-NDD-capacity-model`.
6. Confirm `.venv/` is not shown in the Changes list. It is excluded by `.gitignore`.
7. Enter a summary such as `Release v1.1 configurable Streamlit scenario planner`.
8. Click **Commit to main**.
9. Click **Publish repository**.
10. Keep the repository public for a portfolio app, then click **Publish Repository**.

The repository root must contain:

```text
app.py
requirements.txt
config/default.json
src/
.streamlit/config.toml
```

## 3. Deploy on Streamlit Community Cloud

1. Sign in to Streamlit Community Cloud with GitHub.
2. Authorize Streamlit to read the published repository.
3. Click **Create app** or **New app**.
4. Choose:
   - Repository: `<your GitHub username>/rebuild-NDD-capacity-model`
   - Branch: `main`
   - Main file path: `app.py`
5. Open **Advanced settings** and select Python `3.12`.
6. Choose an app URL, for example `hank-ndd-capacity-model`.
7. Click **Deploy**.
8. Wait for dependencies from `requirements.txt` to install and for the app to start.

No secrets are required for v1.1.

## 4. Update the deployed app

1. Edit files locally.
2. Commit the changes in GitHub Desktop.
3. Click **Push origin**.
4. Streamlit Community Cloud will detect the GitHub update and redeploy the app.

## 5. Common deployment failures

### `ModuleNotFoundError`

Confirm the missing library is listed in `requirements.txt`, commit, and push again.

### App cannot find `src`

Deploy with main file path exactly `app.py` from the repository root. The app adds `src/` to Python's import path.

### OR-Tools installation or solver error

Open the app logs in Streamlit Community Cloud. This repository declares `ortools` in `requirements.txt` and also includes a SciPy MILP fallback.

### Build fails after changing Python version

The Python version is selected at deployment. To change it later, delete and redeploy the app with the new version selected in **Advanced settings**.

### Optimization is infeasible

The frontend validates common route-coverage problems. Increase dock turns, truck count, routes per truck, maximum routes, or stores per route; alternatively reduce active-store rate.
