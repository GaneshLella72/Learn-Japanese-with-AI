
import joblib
from modules.text_preprocessing import preprocess_text

# Load the trained model and TF-IDF vectorizer
model = joblib.load("models/intent_model.pkl")
vectorizer = joblib.load("models/vectorizer.pkl")

# Initial confidence threshold
# We will tune this after testing.
MIN_CONFIDENCE = 0.30

print("Nihongo AI - Intent Predictor")
print("--------------------------------")
print("Type 'exit' to stop.")

while True:
    sentence = input("\nEnter a Japanese sentence: ")

    if sentence.lower().strip() == "exit":
        print("Goodbye!")
        break

    if not sentence.strip():
        print("Please enter a sentence.")
        continue

    # Step 1: Preprocess Japanese text
    processed = preprocess_text(sentence)

    # Step 2: Convert text into TF-IDF features
    features = vectorizer.transform([processed])

    # Step 3: Predict intent
    prediction = model.predict(features)[0]

    # Step 4: Calculate confidence
    probabilities = model.predict_proba(features)[0]
    confidence = max(probabilities) * 100

    # Step 5: Unknown-intent detection
    print("\nOriginal sentence:", sentence)
    print("Processed sentence:", processed)

    if confidence < MIN_CONFIDENCE * 100:
        print("Predicted intent: unknown")
        print("Tutor: すみません、よくわかりません。")
        print("English: Sorry, I don't understand clearly.")
    else:
        print("Predicted intent:", prediction)
        print("Model confidence:", round(confidence, 2), "%")
