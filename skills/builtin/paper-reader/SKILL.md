---
name: paper-reader
description: Read, analyze, and summarize academic papers (especially CV/DL papers). Supports PDF files.
when_to_use: Use when user asks to "read paper", "analyze paper", "summarize paper", "读论文", "分析文献", "论文笔记", "帮我读一下这篇", or provides a PDF file
allowed-tools:
  - read_file
  - write_file
  - list_directory
  - search_files
  - web_fetch
  - run_shell
argument-hint: "[paper path or URL]"
arguments:
  - paper
---

# Paper Reader

Read and analyze academic papers. Specialized for CV/DL papers.

## Steps

### 1. Locate the paper
If `$paper` is a local file path, use `read_file` to read it.
If `$paper` is a URL (arxiv.org, openreview.net, etc.), use `web_fetch` to get the abstract and metadata.
If `$paper` is empty, ask the user which paper to read.

**Success criteria**: Paper content is accessible.

### 2. Read and extract
Read the paper content. Focus on extracting:
- **Title, Authors, Venue, Year**
- **Core Problem**: What problem does this paper solve?
- **Key Method**: What is the proposed approach? (1-2 sentences)
- **Main Results**: Key numbers, benchmarks, comparisons
- **Innovations**: What is new compared to prior work?
- **Limitations**: Stated limitations or obvious gaps

**Success criteria**: All 6 sections have content.

### 3. Generate structured notes
Write a structured note to `paper_notes/<paper_title_short>.md`:

```markdown
# [Paper Title]

- **Authors**: ...
- **Venue**: ... (Year)
- **Link**: ...

## 1. Core Problem
...

## 2. Key Method
...

## 3. Main Results
...

## 4. Innovations
...

## 5. Limitations & Future Work
...

## 6. Personal Notes
(Your own thoughts, relevance to current work, follow-up ideas)
```

**Success criteria**: Note saved with all sections filled.

### 4. Summarize for user
Present a concise summary (3-5 bullet points) to the user in their language.

**Success criteria**: User understands the paper's core contribution in < 1 minute.
