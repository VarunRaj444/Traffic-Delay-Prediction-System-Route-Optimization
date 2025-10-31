import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

# Step 1: Load dataset
df = pd.read_csv("C:/Users/Atharva/Downloads/traffic_data_bangalore.csv")

# Step 2: Encode categorical columns
categorical_cols = ['route_name', 'day_of_week', 'weather', 'traffic_level']
encoder = LabelEncoder()

for col in categorical_cols:
    df[col] = encoder.fit_transform(df[col])

# Step 3: Define features (X) and target (y)
X = df[['route_name', 'hour', 'day_of_week', 'temperature_c',
        'humidity_percent', 'weather', 'avg_speed_kmph']]

y = df['delay_minutes']

# Step 4: Split into train/test
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Step 5: Scale numeric features
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# Confirm shapes and processing
print("✅ Preprocessing Completed Successfully!")
print(f"Training Set Shape: {X_train.shape}")
print(f"Testing Set Shape: {X_test.shape}")
print("\nSample of Encoded & Scaled Data:")
print(pd.DataFrame(X_train_scaled, columns=X.columns).head())
