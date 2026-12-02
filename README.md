# 🐧 Pingo AI – Japanese Learning Assistant

Pingo AI is an AI-powered Japanese learning application designed to help learners study Japanese through interactive learning, voice-based conversation, and JLPT-level learning resources.

The application combines AI-powered conversation with Japanese learning materials to provide an engaging learning experience.

## 📌 Project Overview

Learning Japanese can be challenging for beginners because of its writing systems, vocabulary, grammar, and speaking practice.

Pingo AI aims to make Japanese learning easier by providing an interactive learning environment where users can practice Japanese and communicate with an AI tutor.

## 🎯 Objectives

- Make Japanese learning interactive and accessible.
- Help learners practice Japanese conversation.
- Provide Japanese learning materials organized by JLPT levels.
- Support vocabulary, sentence, and writing-system learning.
- Provide AI-powered explanations and conversation support.

## ✨ Features

- **AI Japanese Tutor:** Interact with Pingo AI for Japanese learning.
- **Voice Conversation:** Communicate with the AI tutor using microphone input.
- **Japanese Conversation Practice:** Practice Japanese through interactive conversations.
- **JLPT Learning Resources:** Access vocabulary, kanji, grammar, and sentence materials.
- **Vocabulary Learning:** Study Japanese vocabulary according to JLPT levels.
- **Sentence Practice:** Learn and practice Japanese sentences.
- **Script Learning:** Practice Hiragana and Katakana.
- **User Profile:** Maintain learning preferences and JLPT level.
- **Learning Support:** Get explanations and translations to support Japanese learning.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Streamlit | Web application interface |
| Google Gemini API | AI-powered Japanese tutoring |
| Gemini Live API | Real-time AI voice conversation |
| PyAudio | Microphone audio input and audio playback |
| SQLite | User profile and application data storage |
| Pandas | Dataset handling and processing |
| JLPT Dataset | Japanese learning resources |

## 📚 Dataset

The project uses Japanese learning resources organized by JLPT levels:

- N5
- N4
- N3
- N2
- N1

The dataset contains learning materials such as:

- Japanese-English sentence pairs
- Vocabulary
- Kanji
- Grammar

The dataset is used to support Japanese learning activities in the application.

**Note:** The large `train.csv` dataset file is not included in this GitHub repository because it exceeds GitHub's individual file size limit. Keep the original dataset locally and place it in the corresponding dataset folder when running the application.

## 🏗️ Project Structure

```text
Nihongo-AI/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
│
├── components/
│   └── push_to_talk/
│
├── modules/
│   ├── auth_manager.py
│   ├── live_conversation.py
│   ├── profile_manager.py
│   ├── script_learning.py
│   ├── sentence_practice.py
│   ├── speech_to_text.py
│   ├── text_preprocessing.py
│   ├── text_to_speech.py
│   ├── translator.py
│   └── vocabulary.py
│
├── dataset/
│   └── jlpt_kaggle/
│       ├── grammar/
│       ├── kanji/
│       ├── sentences/
│       └── vocabulary/
│
└── training/
```

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/GaneshLella72/Learn-Japanese-with-AI.git
```

### 2. Navigate to the project directory

```bash
cd Learn-Japanese-with-AI
```

### 3. Create a virtual environment

```bash
python -m venv .venv
```

### 4. Activate the virtual environment

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 6. Configure the Gemini API

Configure your Google Gemini API key using the method expected by the application.

Do not upload your API key or secret configuration files to GitHub.

### 7. Run the application

```bash
python -m streamlit run app.py
```

The application will open in your browser.

## 🧠 AI Implementation

Pingo AI uses Google's pretrained Gemini models through the Gemini API.

The application uses the Gemini Live API for voice-based interaction and AI conversation.

The project does not train or fine-tune the Gemini model. Gemini provides the AI capabilities through the API, while the application manages the learning interface, user interaction, and Japanese learning resources.

## 🧪 Testing and Evaluation

The application can be evaluated through functional testing of its main features:

- User authentication and profile management
- Japanese learning content
- Vocabulary and sentence practice
- Microphone input
- AI voice conversation
- Application navigation

## 🚀 Future Enhancements

- Personalized Japanese learning plans
- Improved pronunciation feedback
- Progress tracking and learning analytics
- Additional JLPT practice activities
- Enhanced conversation-based learning

## 👨‍💻 Project Information

**Project Name:** Pingo AI – Japanese Learning Assistant

**Domain:** Natural Language Processing (NLP) / Artificial Intelligence

**Platform:** Python-based web application

**GitHub Repository:**  
https://github.com/GaneshLella72/Learn-Japanese-with-AI

## 📄 License

This project was developed for academic purposes.

