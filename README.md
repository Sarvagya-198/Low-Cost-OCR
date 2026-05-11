# Low-Cost-OCR

AI-powered OCR system for detecting errors in handwritten government forms.

---

## Project Overview

This project is a low-cost OCR web application that scans hand-filled government forms and detects errors automatically using AI and image processing.

The system extracts handwritten text from uploaded forms and validates important fields such as:

- Name
- Father Name
- Date of Birth
- Address
- Mobile Number

The project helps reduce manual verification work and improves form accuracy.

---

## Features

- Upload handwritten government forms
- AI-based OCR using EasyOCR
- Image preprocessing using OpenCV
- Detect missing fields
- Detect invalid mobile numbers
- Detect invalid DOB values
- Simple web interface using Flask
- Multiple form support

---

## Technologies Used

### Frontend
- HTML
- CSS

### Backend
- Flask (Python)

### AI / OCR
- EasyOCR
- OpenCV
- Regex Validation

---

## Project Structure

```bash
form-ai-website
│
├── app.py
├── requirements.txt
│
├── templates
│   ├── index.html
│   ├── upload.html
│   └── result.html
│
├── static
│   └── style.css
│
├── uploads
│
├── ai
│   ├── ocr_engine.py
│   └── error_detector.py
│
└── forms
    └── form_config.json
```

---

## Installation

Clone the repository:

```bash
git clone https://github.com/Sarvagya-198/Low-Cost-OCR.git
```

Go to project folder:

```bash
cd Low-Cost-OCR
```

Create virtual environment:

```bash
python -m venv venv
```

Activate virtual environment:

### Windows

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## Run the Project

```bash
python app.py
```

Open browser:

```bash
http://127.0.0.1:5000
```

---

## Example Workflow

1. Select government form
2. Upload hand-filled form image
3. OCR extracts text
4. System validates fields
5. Errors displayed on screen

---

## Example Errors Detected

- Missing field
- Invalid phone number
- Invalid DOB
- Empty field

---

## Future Improvements

- Field detection using YOLO
- Highlight errors directly on form image
- OCR confidence score
- Signature verification
- Document AI integration

---

## Author

Sarvagya Singh

---
