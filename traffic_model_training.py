import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
import joblib

# Step 1: Load dataset
df = pd.read_csv("C:/Users/Atharva/Downloads/traffic_data_bangalore.csv")

# Step 2: Encode categorical columns
categorical_cols = ['route_name', 'day_of_week', 'weather', 'traffic_level']
encoder = LabelEncoder()
for col in categorical_cols:
    df[col] = encoder.fit_transform(df[col])

# Step 3: Define features and target
X = df[['route_name', 'hour', 'day_of_week', 'temperature_c',
        'humidity_percent', 'weather', 'avg_speed_kmph']]
y = df['delay_minutes']

# Step 4: Train/test split
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# Step 5: Scale features
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# Step 6: Train Random Forest model
rf = RandomForestRegressor(n_estimators=200, random_state=42)
rf.fit(X_train_scaled, y_train)

# Step 7: Evaluate model
y_pred = rf.predict(X_test_scaled)
mae = mean_absolute_error(y_test, y_pred)
r2 = r2_score(y_test, y_pred)

print("✅ Model Trained Successfully!")
print(f"Mean Absolute Error: {mae:.2f} minutes")
print(f"R² Score: {r2:.2f}")

# Step 8: Save model & scaler for later use in backend
joblib.dump(rf, "traffic_delay_model.pkl")
joblib.dump(scaler, "traffic_scaler.pkl")
print("📁 Model and Scaler saved successfully!")
