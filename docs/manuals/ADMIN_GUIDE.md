# Administrator guide

The admin manages accounts and the audit log. The admin cannot open cases, chat or create documents.

- **First start:** create the first admin, then one account per officer. Each officer should change the password under "Change my password" after the first login.
- **Locked account:** Users → reset lockout.
- **Audit log:** "Check the log" verifies the hash chain; export as CSV for an outside check. The chain shows edits and deletions; it cannot stop someone with this Windows account from rewriting the whole log, so keep exported copies elsewhere.
- **Anonymised export:** the only way records leave the app. Identifiers are replaced by tokens (a new key each time), free text is left out. Amounts and times are kept, so treat the file as sensitive all the same.
- **Model:** see the deployment guide. Only an administrator of the computer should be able to write to the models folder.
