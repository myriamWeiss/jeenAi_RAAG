import os
import re
import argparse
from pathlib import Path
from typing import List

import psycopg
from dotenv import load_dotenv
from google import genai
from pypdf import PdfReader
from docx import Document


# -----------------------------
# Environment
# -----------------------------
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
POSTGRES_URL = os.getenv("POSTGRES_URL")

if not GEMINI_API_KEY:
    raise ValueError("Missing GEMINI_API_KEY in .env")

if not POSTGRES_URL:
    raise ValueError("Missing POSTGRES_URL in .env")


# -----------------------------
# Gemini client
# -----------------------------
client = genai.Client(api_key=GEMINI_API_KEY)


# -----------------------------
# File extraction
# -----------------------------

def validate_file(file_path: str):
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    if path.suffix.lower() not in [".pdf", ".docx"]:
        raise ValueError("Unsupported file type. Only PDF and DOCX are supported.")


def extract_text_from_pdf(file_path: str) -> str:
    reader = PdfReader(file_path)
    pages = []

    for page in reader.pages:
        try:
            text = page.extract_text(extraction_mode="layout") or ""
        except TypeError:
            text = page.extract_text() or ""

        text = text.replace("\r", "")
        pages.append(text)

    return "\n\n".join(pages)

def extract_text_from_docx(file_path: str) -> str:
    doc = Document(file_path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def extract_text(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()

    if suffix == ".pdf":
        return extract_text_from_pdf(file_path)
    elif suffix == ".docx":
        return extract_text_from_docx(file_path)
    else:
        raise ValueError("Unsupported file type. Only PDF and DOCX are supported.")


# -----------------------------
# Text cleaning
# -----------------------------
def clean_text(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# -----------------------------
# Chunking strategies
# -----------------------------

def chunk_by_paragraph(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def chunk_by_sentence(text: str, max_sentences_per_chunk: int = 5) -> List[str]:
    sentences = re.split(r'(?<=[.!?])\s+', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks = []
    current = []

    for sentence in sentences:
        current.append(sentence)
        if len(current) >= max_sentences_per_chunk:
            chunks.append(" ".join(current))
            current = []

    if current:
        chunks.append(" ".join(current))

    return chunks


def chunk_fixed_size(text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += chunk_size - overlap

    return chunks


def split_text(text: str, strategy: str) -> List[str]:
    if strategy == "paragraph":
        return chunk_by_paragraph(text)
    elif strategy == "sentence":
        return chunk_by_sentence(text)
    elif strategy == "fixed":
        return chunk_fixed_size(text)
    else:
        raise ValueError("Invalid strategy. Use: fixed, sentence, paragraph")


# -----------------------------
# Embeddings
# -----------------------------
def create_embedding(text: str) -> List[float]:
    try:
        response = client.models.embed_content(
            model="gemini-embedding-001",
            contents=text
        )

        # Depending on SDK response shape
        if hasattr(response, "embeddings") and response.embeddings:
            return response.embeddings[0].values

        if hasattr(response, "embedding") and response.embedding:
            return response.embedding.values

        raise ValueError("Failed to generate embedding: empty response")

    except Exception as e:
        raise RuntimeError(f"Embedding generation failed: {e}")

# -----------------------------
# Database
# -----------------------------
def create_table_if_not_exists(conn):
    with conn.cursor() as cur:
        cur.execute("""
            CREATE EXTENSION IF NOT EXISTS vector;

            CREATE TABLE IF NOT EXISTS document_chunks (
                id BIGSERIAL PRIMARY KEY,
                chunk_text TEXT NOT NULL,
                embedding VECTOR(3072),
                filename TEXT NOT NULL,
                split_strategy TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
    conn.commit()


def insert_chunk(conn, chunk_text: str, embedding: List[float], filename: str, strategy: str):
    embedding_str = "[" + ",".join(map(str, embedding)) + "]"

    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO document_chunks (chunk_text, embedding, filename, split_strategy)
            VALUES (%s, %s::vector, %s, %s)
        """, (chunk_text, embedding_str, filename, strategy))



# -----------------------------
# Main flow
# -----------------------------
def process_document(file_path: str, strategy: str):
    raw_text = extract_text(file_path)
    cleaned_text = clean_text(raw_text)
    chunks = split_text(cleaned_text, strategy)

    if not chunks:
        raise ValueError("No chunks were created from the document.")

    filename = Path(file_path).name

    with psycopg.connect(POSTGRES_URL, prepare_threshold=None) as conn:
        create_table_if_not_exists(conn)

        for idx, chunk in enumerate(chunks, start=1):
            embedding = create_embedding(chunk)
            insert_chunk(conn, chunk, embedding, filename, strategy)
            print(f"Inserted chunk {idx}/{len(chunks)}")
        conn.commit()

    print(f"\nDone! Processed {len(chunks)} chunks from file: {filename}")


def main():
    parser = argparse.ArgumentParser(description="Index PDF/DOCX documents into PostgreSQL using Gemini embeddings.")
    parser.add_argument("file_path", help="Path to the input PDF or DOCX file")
    parser.add_argument(
        "--strategy",
        choices=["fixed", "sentence", "paragraph"],
        default="fixed",
        help="Chunking strategy"
    )

    args = parser.parse_args()
    validate_file(args.file_path)
    process_document(args.file_path, args.strategy)
    print("RAW TEXT:")
    print(repr(raw_text[:1000]))
    print("----")


if __name__ == "__main__":
    main()