# Document Indexer with Gemini Embeddings

This project indexes PDF and DOCX documents into PostgreSQL using Gemini embeddings.

## What the script does

The script:

1. Validates the input file type (`.pdf` or `.docx`)
2. Extracts text from the document
3. Cleans the extracted text
4. Splits the text into chunks using one of three strategies:
   - `fixed`
   - `sentence`
   - `paragraph`
5. Creates an embedding for each chunk using `gemini-embedding-001`
6. Stores the chunk text, embedding, filename, split strategy, and timestamp in PostgreSQL

## Supported file types

- PDF
- DOCX

## Chunking strategies

### 1. Fixed
Splits the text by character length with overlap.

### 2. Sentence
Splits the text into sentences and groups up to 5 sentences per chunk.

### 3. Paragraph
Splits the text using blank lines.

## Database schema

The script creates a table called `document_chunks` with the following columns:

- `id`
- `chunk_text`
- `embedding`
- `filename`
- `split_strategy`
- `created_at`

## Notes / Limitations

### PDF paragraph extraction limitation
Paragraph splitting works reliably for DOCX files because Word documents preserve paragraph structure explicitly.

For PDF files, paragraph splitting is less reliable. PDF is a layout-based format, and text extraction libraries do not always preserve the original paragraph boundaries exactly. Because of that:

- a visually separated paragraph in the PDF may sometimes be merged with another paragraph
- paragraph chunking for PDFs may produce fewer or slightly different chunks than expected

This is a known limitation of PDF text extraction and not necessarily a logic error in the chunking code.

### Sentence strategy behavior
The `sentence` strategy currently groups up to 5 sentences into one chunk, so it does **not** create one chunk per sentence.


### Script Parameters

The script accepts the following parameters:

### Required parameter

- `file_path`  
  Path to the input file (PDF or DOCX)

### Optional parameter

- `--strategy`  
  Chunking strategy to use. Options:
  - `fixed` (default)
  - `sentence`
  - `paragraph`

    Example:
    ```bash
    python index_documents.py <file_path> --strategy <strategy>

## Environment variables

Create a `.env` file with:

```env
GEMINI_API_KEY=your_gemini_api_key
POSTGRES_URL=your_postgres_connection_string

