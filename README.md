# 🛣 Traffic Congestion Prediction & Route Optimization with Weather Integration

A Flask-based machine learning application that predicts travel delays and congestion levels based on
route, time, and weather conditions. Built using XGBoost and real/simulated traffic data of Bengaluru routes.

### 🔍 Features
- Predicts delay and congestion level for top Bengaluru routes.
- Uses weather, humidity, and time features for prediction.
- XGBoost model with 95% R² accuracy.
- REST API endpoint for real-time predictions.

### 🧠 Tech Stack
- Python (Flask, XGBoost, Pandas, Scikit-learn)
- REST API
- Synthetic traffic dataset (90 days)
- JSON API integration for route inputs

### 🚀 Run Locally
```bash
pip install -r requirements.txt
python app_with_XGBoost.py