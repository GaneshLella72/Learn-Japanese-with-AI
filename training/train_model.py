
import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

from modules.text_preprocessing import preprocess_text


# 1. Load dataset
df = pd.read_csv("dataset/japanese_conversations.csv")

# Remove missing and empty records
df = df.dropna(subset=["japanese", "intent"])
df = df[
    (df["japanese"].str.strip() != "") &
    (df["intent"].str.strip() != "")
]

# 2. Preprocess Japanese sentences
X_text = df["japanese"].apply(preprocess_text)
y = df["intent"]

# 3. Split training and testing data
X_train, X_test, y_train, y_test = train_test_split(
    X_text,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

# 4. Extract TF-IDF features
vectorizer = TfidfVectorizer(
    tokenizer=str.split,
    token_pattern=None,
    lowercase=False
)

X_train_tfidf = vectorizer.fit_transform(X_train)
X_test_tfidf = vectorizer.transform(X_test)

# 5. Train Logistic Regression model
model = LogisticRegression(
    max_iter=1000,
    random_state=42
)

model.fit(X_train_tfidf, y_train)

# 6. Make predictions
y_pred = model.predict(X_test_tfidf)

# 7. Evaluate model
accuracy = accuracy_score(y_test, y_pred)

print("\n========== MODEL RESULTS ==========")

print("Training sentences:", len(X_train))
print("Testing sentences:", len(X_test))

print("Accuracy:", round(accuracy * 100, 2), "%")

print("\nClassification Report:")

print(
    classification_report(
        y_test,
        y_pred,
        zero_division=0
    )
)

print("\nConfusion Matrix:")

print(
    confusion_matrix(
        y_test,
        y_pred,
        labels=model.classes_
    )
)

# 8. Save trained model and vectorizer
joblib.dump(model, "models/intent_model.pkl")

joblib.dump(
    vectorizer,
    "models/vectorizer.pkl"
)

print("\nModel saved successfully!")
print("Intent model: models/intent_model.pkl")
print("Vectorizer: models/vectorizer.pkl")
