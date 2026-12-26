# Known limitations

## Not built or not done
- **No installer** (M9.5). `make package` builds a folder to copy. There is no setup wizard, firewall rule, BitLocker warning,
  WebView2 check or uninstaller. The packaged program was checked headless; its window has not been tried.
- **No OCR** (M8.1, optional). Scanned PDFs are listed as "Needs OCR" and not read.
- **No model chosen or measured yet** (M3.0, M9.1). Use `colab/` to evaluate.
- **Legal hints not reviewed** by the Legal Cell; **Tamil text not reviewed** by a native speaker.
- No 8-hour soak test; no usability test with an officer.

## Behaviour to know
- The citation guard checks numbers, dates, times, addresses and amounts, not names or reasoning.
- The benchmark is synthetic and was written by the same project; a high score is not evidence of accuracy on real exports.
- The oracle evaluation uses hand-written plans: it tests the tools and templates, not understanding of questions.
- Layouts were tested on synthetic files only. One sheet per workbook is imported.
- "Generate a notice to ..." typed in chat fills the Documents form; the officer still presses Create. Other wordings may be
  treated as a question.
- Follow-up questions need a model; no long-conversation summaries.
- Legal provisions and data that reads like an instruction are listed as stored, never reworded by the model.
- Uploaded templates: placeholders are `{{ name }}`; formatting inside a filled paragraph collapses to its first style. The PDF is plain text layout, not a copy of the Word layout.
- The PDF uses Windows' Nirmala UI font for Tamil.
- A lost or damaged audit head file has no in-app recovery.
- The window's WebView2 component has been seen contacting a Microsoft address.
