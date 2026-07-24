# Changelog

## v1.1.1

- Fixed Streamlit Cloud crash when the additional free-shipping-date table starts empty.
- Explicitly sets the MM-DD editor column to pandas string dtype and supplies an empty text default.

## v1.1.0

### Frontend

- Reorganized parameters into four guided Traditional Chinese sections.
- Replaced raw SOC editing with separate N/S SOC control panels.
- Added calculated IB, OB, truck, and effective LH limits.
- Added editable spike-day and additional free-shipping-day tables.
- Added live regional store and normal-day NDD previews.
- Added Traditional Chinese captions and parameter explanations.

### Results

- Added a seven-day daily action summary.
- Added N/S SOC expected-parcel-versus-threshold tables.
- Added regional LH count tables.
- Added risk levels and expected-action interpretations.
- Added store-coverage and parcel-volume route requirements.
- Added binding route-constraint labels.

### Pipeline

- Added `regional_operations_plan.csv`.
- Added `presentation.py` for weekly views, risk levels, and expected actions.
- Expanded tests for regional capacity and weekly result construction.

### Documentation

- Rewritten English README.
- Added a beginner-friendly Traditional Chinese README.
- Added a detailed Traditional Chinese user guide.
- Added a portfolio and interview playbook.
