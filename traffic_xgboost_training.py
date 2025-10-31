import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.metrics import mean_absolute_error, r2_score
from xgboost import XGBRegressor
import joblib
import os

# 1️⃣ Load dataset
DATA_PATH = "C:/Users/Atharva/IdeaProjects/route-backend/traffic_data_bangalore_90days.csv"
if not os.path.exists(DATA_PATH):
    raise FileNotFoundError(f"Dataset not found at {DATA_PATH}")

data = pd.read_csv(DATA_PATH)
print(f"📊 Loaded dataset with {len(data)} rows and {len(data.columns)} columns.")

# 2️⃣ Encode categorical features
le_route = LabelEncoder()
le_weather = LabelEncoder()

data["route_name"] = le_route.fit_transform(data["route_name"])
data["weather"] = le_weather.fit_transform(data["weather"])

# 3️⃣ Define features and target
X = data[["route_name", "hour", "day_of_week", "temperature_c", "humidity_percent", "weather"]]
y = data["delay_minutes"]

# 4️⃣ Scale numerical features
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

# 5️⃣ Split into train/test
X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2, random_state=42)

# 6️⃣ Build and train XGBoost model
model = XGBRegressor(
    n_estimators=300,
    learning_rate=0.05,
    max_depth=6,
    subsample=0.8,
    colsample_bytree=0.8,
    random_state=42,
    n_jobs=-1
)

print("🚀 Training XGBoost model...")
model.fit(X_train, y_train)

# 7️⃣ Evaluate model
y_pred = model.predict(X_test)
mae = mean_absolute_error(y_test, y_pred)
r2 = r2_score(y_test, y_pred)

print(f"\n✅ XGBoost Model Trained Successfully!")
print(f"📈 Mean Absolute Error: {mae:.2f} minutes")
print(f"🎯 R² Score: {r2:.2f}")

# 8️⃣ Save model and preprocessing objects (via joblib)
MODEL_DIR = "C:/Users/Atharva/IdeaProjects/route-backend/"
joblib.dump(model, os.path.join(MODEL_DIR, "xgboost_traffic_model.pkl"))
joblib.dump(scaler, os.path.join(MODEL_DIR, "xgboost_scaler.pkl"))
joblib.dump(le_route, os.path.join(MODEL_DIR, "xgboost_labelencoder_route.pkl"))
joblib.dump(le_weather, os.path.join(MODEL_DIR, "xgboost_labelencoder_weather.pkl"))

print("\n📁 Model and preprocessing objects saved successfully in:")
print(f"   {MODEL_DIR}")
