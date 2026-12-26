# Known limitations

## Not built or not done
- **No installer yet** (M9.5). The app runs from source.
- **No OCR** (M8.1, optional). Scanned PDFs are listed as "Needs OCR" and not read.
- **No model chosen or measured yet** (M3.0, M9.1). Use `colab/` to evaluate.
- **Legal hints not reviewed** by the Legal Cell; **Tamil text not reviewed** by a native speaker.
- No 8-hour soak test; no usability test with an officer.

## Behaviour to know
- The citation guard checks numbers, dates, times, addresses and amounts, not names or reasoning.
- The benchmark is synthetic and was written by the same project; a high score is not evidence of accuracy on real exports.
- The oracle evaluation uses hand-written plans: it tests the tools and templates, not understanding of questions.
- Layouts were tested on synthetic files only. One sheet per workbook is imported.
- "Generate a notice" typed in chat does not create it; use the Documents panel.
- Uploaded templates: placeholders are `{{ name }}`; formatting inside a filled paragraph collapses to its first style. The PDF is plain text layout, not a copy of the Word layout.
- The PDF uses Windows' Nirmala UI font for Tamil.
- A lost or damaged audit head file has no in-app recovery.
- The window's WebView2 component has been seen contacting a Microsoft address.
