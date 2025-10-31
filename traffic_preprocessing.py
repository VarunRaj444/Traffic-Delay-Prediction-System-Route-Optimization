import pandas as pd

# Load your dataset
df = pd.read_csv("C:/Users/Atharva/Downloads/traffic_data_bangalore.csv")   # replace with your exact filename

# Basic info
print("✅ Dataset Loaded Successfully!")
print("Shape:", df.shape)
print("\nColumns:\n", df.columns)
print("\nSample Data:\n", df.head())

# Check for missing values
print("\nMissing Values:\n", df.isnull().sum())
