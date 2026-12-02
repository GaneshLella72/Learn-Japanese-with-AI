
import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer

from modules.text_preprocessing import preprocess_text


# Load Japanese dataset
df = pd.read_csv("dataset/japanese_conversations.csv")

# Get Japanese sentences
sentences = df["japanese"].fillna("").tolist()

# Apply NLP preprocessing
processed_sentences = [
    preprocess_text(sentence)
    for sentence in sentences
]

# Create TF-IDF vectorizer
vectorizer = TfidfVectorizer(
    tokenizer=str.split,
    token_pattern=None,
    lowercase=False
)

# Extract numerical features
X = vectorizer.fit_transform(processed_sentences)

# Display results
print("\nTotal sentences:", len(sentences))

print("Number of features:", len(vectorizer.get_feature_names_out()))

print("\nProcessed sentence:")
print(processed_sentences[0])

print("\nTF-IDF feature matrix shape:")
print(X.shape)

print("\nSample vocabulary:")
print(vectorizer.get_feature_names_out()[:15])

print("\nNLP preprocessing completed!")
